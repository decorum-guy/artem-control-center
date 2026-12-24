"""Correlate HA device commands with the Samsung executor's result."""

from __future__ import annotations

import asyncio
import math
import uuid
from datetime import datetime, timezone

COMMAND_EVENT = "artem_panel_native_command"
RESULT_EVENT = "artem_panel_native_result"
STATE_EVENT = "artem_panel_native_state"
TIMEOUT = 4.0
ACCEPT_TIMEOUT = 1.65
STATE_KEYS = {"vpn-connect": "vpn_connected", "asus-wake": "asus_ready"}
ASYNC_ACTIONS = {"youtube-start", *STATE_KEYS}
TARGET_ACTIONS = {"mute-set", "media-pause", "media-play"}
TARGET_TIMEOUT = 38
COMPLETION_TIMEOUT = 330
FRESH_SECONDS = 20
MAX_VOLUME_STEPS = 16
VOLUME_QUEUE_TIMEOUT = 2.4


class NativeDeviceError(Exception):
    pass


class NativeGateway:
    def __init__(self, fire, *, timeout=TIMEOUT, accept_timeout=ACCEPT_TIMEOUT):
        self.fire = fire
        self.timeout = timeout
        self.accept_timeout = accept_timeout
        self.pending = {}
        self.outcomes = {}
        self.listeners = set()
        self.snapshot = {}
        self.expiry = None
        self.volume_waiting = []
        self.volume_worker = None

    def listen(self, callback):
        self.listeners.add(callback)
        return lambda: self.listeners.discard(callback)

    def _notify(self):
        for listener in tuple(self.listeners):
            listener()

    def state(self, data):
        try:
            observed = datetime.fromisoformat(data["observed_at"])
            age = (datetime.now(timezone.utc) - observed).total_seconds()
        except (KeyError, TypeError, ValueError):
            return
        if not -2 <= age < FRESH_SECONDS:
            return
        if self.snapshot and observed <= self.snapshot["observed_at"]:
            return
        volume = data.get("volume_percent")
        playback = data.get("tv_online") is True and data.get("playback_supported") is True
        self.snapshot = {
            "observed_at": observed,
            "tv_online": data.get("tv_online") is True,
            "tv_writable": data.get("tv_writable") is True,
            "tv_awake": data.get("tv_awake") is True and data.get("screen") in (None, "on", "off"),
            "screen": data["screen"] if data.get("screen") in ("on", "off") else None,
            "volume_percent": volume if type(volume) in (int, float) and 0 <= volume <= 100 else None,
            "volume_steps_supported": data.get("volume_steps_supported") is True,
            "muted": data["muted"] if type(data.get("muted")) is bool else None,
            "playback_supported": playback,
            "target_receipts_supported": data.get("target_receipts_supported") is True,
            "media_paused": data["media_paused"] if playback and type(data.get("media_paused")) is bool else None,
            "youtube_available": data.get("youtube_available") is True,
            "vpn_available": data.get("vpn_available") is True,
            "vpn_connected": data["vpn_connected"] if type(data.get("vpn_connected")) is bool else None,
            "asus_available": data.get("asus_available") is True,
            "asus_ready": data["asus_ready"] if type(data.get("asus_ready")) is bool else None,
        }
        if self.expiry is not None:
            self.expiry.cancel()
        self.expiry = asyncio.get_running_loop().call_later(FRESH_SECONDS - age, self.expire)
        self._notify()

    def expire(self):
        self.snapshot = {}
        self._notify()

    def result(self, data):
        request_id = data.get("request_id")
        if not isinstance(request_id, str):
            return
        for group, (active_id, action, future, expiry) in tuple(self.pending.items()):
            if request_id != active_id:
                continue
            outcome = data.get("outcome")
            if outcome == "accepted":
                if expiry is not None:
                    self.outcomes[self.outcome_key(action)] = "running"
                    self._notify()
                    if not future.done():
                        future.set_result("accepted")
                return
            self._forget(group, request_id)
            outcome = outcome if outcome in ("confirmed", "blocked", "busy", "offline", "no-media", "unsupported") else "unconfirmed"
            if expiry is not None:
                self.outcomes[self.outcome_key(action)] = outcome
                self._notify()
            if not future.done():
                future.set_result(outcome)
            return

    def _forget(self, group, request_id):
        entry = self.pending.get(group)
        if entry is not None and entry[0] == request_id:
            _, _, _, expiry = self.pending.pop(group)
            if expiry is not None:
                expiry.cancel()

    def _expire_pending(self, group, request_id):
        entry = self.pending.get(group)
        if entry is not None and entry[0] == request_id:
            _, action, future, _ = entry
            self._forget(group, request_id)
            self.outcomes[self.outcome_key(action)] = "unconfirmed"
            if not future.done():
                future.set_result("unconfirmed")
            self._notify()

    @staticmethod
    def outcome_key(action):
        return "playback" if action in {"media-play", "media-pause"} else action

    def confirmed_state(self, action):
        key = STATE_KEYS.get(action)
        return self.snapshot.get(key)

    def available(self, action):
        state = self.snapshot
        if action == "asus-wake":
            return state.get("asus_available") is True
        if not (state.get("tv_online") and state.get("tv_writable")):
            return False
        if action == "youtube-start":
            return state.get("youtube_available") is True
        if action == "vpn-connect":
            return state.get("vpn_available") is True
        if action == "mute-set":
            return state.get("muted") is not None
        if action in ("media-play", "media-pause"):
            return state.get("playback_supported") is True
        if action in ("volume-percent", "volume-steps"):
            return state.get("volume_percent") is not None
        # Absolute commands can be verified by their own readback. Keep the
        # entity state unknown until the driver supplies an actual on/off value.
        if action in ("screen-on", "screen-off"):
            return state.get("screen") in ("on", "off") or state.get("tv_awake") is True
        return False

    async def execute(self, action, **params):
        if action == "volume-percent" and params.get("relative") is True:
            await self._adjust_volume(params["percent"])
            return
        if action != "asus-wake" and self.volume_worker is not None:
            raise NativeDeviceError("busy")
        await self._execute_one(action, params)

    async def _adjust_volume(self, percent):
        if not self.available("volume-percent"):
            raise NativeDeviceError("offline")
        if ("tv" in self.pending and self.volume_worker is None) or len(self.volume_waiting) >= MAX_VOLUME_STEPS:
            raise NativeDeviceError("busy")
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        self.volume_waiting.append((percent, loop.time(), future))
        if self.volume_worker is None:
            worker = loop.create_task(self._drain_volume())
            self.volume_worker = None if worker.done() else worker
        try:
            outcome = await asyncio.wait_for(future, self.timeout)
        except TimeoutError as exc:
            raise NativeDeviceError("unconfirmed") from exc
        if outcome != "confirmed":
            raise NativeDeviceError(outcome)

    async def _drain_volume(self):
        loop = asyncio.get_running_loop()
        try:
            while self.volume_waiting:
                limit = MAX_VOLUME_STEPS if self.snapshot.get("volume_steps_supported") else 1
                waiting = self.volume_waiting[:limit]
                del self.volume_waiting[:limit]
                batch = []
                for step, received, future in waiting:
                    if future.done():
                        continue
                    if loop.time() - received >= min(self.timeout, VOLUME_QUEUE_TIMEOUT):
                        future.set_result("busy")
                    else:
                        batch.append((step, received, future))
                if not batch:
                    continue
                steps = [p for p, _, _ in batch]
                action = "volume-percent" if len(steps) == 1 else "volume-steps"
                params = {"percent": steps[0], "relative": True} if len(steps) == 1 else {"steps": steps}
                outcome = "unconfirmed"
                try:
                    async with asyncio.timeout_at(batch[0][1] + self.timeout):
                        await self._execute_one(action, params)
                    outcome = "confirmed"
                except NativeDeviceError as exc:
                    outcome = str(exc)
                except TimeoutError:
                    outcome = "unconfirmed"
                finally:
                    # The next batch is eligible only after a correlated readback.
                    # Never redispatch this batch, including after a lost reply.
                    for _, _, future in batch:
                        if not future.done():
                            future.set_result(outcome)
                if outcome != "confirmed":
                    break
        finally:
            for _, _, future in self.volume_waiting:
                if not future.done():
                    future.set_result("busy")
            self.volume_waiting.clear()
            self.volume_worker = None

    async def _execute_one(self, action, params):
        if not self.available(action):
            raise NativeDeviceError("offline")
        group = "asus" if action == "asus-wake" else "tv"
        if group in self.pending:
            raise NativeDeviceError("busy")
        request_id = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        target_receipt = action in TARGET_ACTIONS and self.snapshot.get("target_receipts_supported") is True
        deferred = action in ASYNC_ACTIONS or target_receipt
        completion_timeout = TARGET_TIMEOUT if target_receipt else COMPLETION_TIMEOUT
        expiry = loop.call_later(completion_timeout, self._expire_pending, group, request_id) if deferred else None
        self.pending[group] = request_id, action, future, expiry
        try:
            event = {"request_id": request_id, "action": action, **params}
            if target_receipt:
                event["receipt"] = True
            self.fire(event)
            outcome = await asyncio.wait_for(future, self.accept_timeout if deferred else self.timeout)
            if outcome != "confirmed" and not (deferred and outcome == "accepted"):
                raise NativeDeviceError(outcome)
        except TimeoutError as exc:
            raise NativeDeviceError("unconfirmed") from exc
        finally:
            # After an acknowledgement or timeout, an async job can still be active.
            # Only a correlated terminal result or expiry releases its reservation.
            if not deferred:
                self._forget(group, request_id)

    def close(self):
        if self.expiry is not None:
            self.expiry.cancel()
        for group, (request_id, _, future, _) in tuple(self.pending.items()):
            self._forget(group, request_id)
            if not future.done():
                future.set_result("unconfirmed")
        self.expire()


def validate_volume_value(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("Invalid volume")
    try:
        level = float(value)
    except ValueError as exc:
        raise ValueError("Invalid volume") from exc
    if not math.isfinite(level) or not level.is_integer() or not -100 <= level <= 100:
        raise ValueError("Invalid volume")
    return int(level)
