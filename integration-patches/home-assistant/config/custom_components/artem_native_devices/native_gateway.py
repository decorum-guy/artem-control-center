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
ASYNC_ACTIONS = {"vpn-connect", "asus-wake"}
COMPLETION_TIMEOUT = 330
FRESH_SECONDS = 20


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
        self.snapshot = {
            "observed_at": observed,
            "tv_online": data.get("tv_online") is True,
            "tv_writable": data.get("tv_writable") is True,
            "screen": data["screen"] if data.get("screen") in ("on", "off") else None,
            "volume_percent": volume if type(volume) in (int, float) and 0 <= volume <= 100 else None,
            "muted": data["muted"] if type(data.get("muted")) is bool else None,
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
                    self.outcomes[action] = "running"
                    self._notify()
                    if not future.done():
                        future.set_result("accepted")
                return
            self._forget(group, request_id)
            outcome = outcome if outcome in ("confirmed", "blocked", "busy", "offline") else "unconfirmed"
            if expiry is not None:
                self.outcomes[action] = outcome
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
            _, action, _, _ = entry
            self._forget(group, request_id)
            self.outcomes[action] = "unconfirmed"
            self._notify()

    def confirmed_state(self, action):
        key = {"vpn-connect": "vpn_connected", "asus-wake": "asus_ready"}.get(action)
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
        if action == "volume-percent":
            return state.get("volume_percent") is not None
        return state.get("screen") in ("on", "off")

    async def execute(self, action, **params):
        if not self.available(action):
            raise NativeDeviceError("offline")
        group = "asus" if action == "asus-wake" else "tv"
        if group in self.pending:
            raise NativeDeviceError("busy")
        request_id = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        deferred = action in ASYNC_ACTIONS
        expiry = loop.call_later(COMPLETION_TIMEOUT, self._expire_pending, group, request_id) if deferred else None
        self.pending[group] = request_id, action, future, expiry
        try:
            self.fire({"request_id": request_id, "action": action, **params})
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
