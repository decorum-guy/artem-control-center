"""Fixed HA smart-home commands over the existing private Panel Agent connection."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import OrderedDict
from datetime import datetime, timezone
from time import monotonic
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from pydantic import ValidationError

from .access_policy import AccessPolicyStore, parse_datetime
from .ha_command_clock import fresh
from .rog_g703_power import ROG_G703_WAKE_ACTION, RogG703ActionExecutor, RogG703ActionRequest
from .tv_api import NativeTVCommand, TVExecutorClient
from .tv_voice import CAPABILITY as TV_CAPABILITY

COMMAND_EVENT = "artem_panel_native_command"
RESULT_EVENT = "artem_panel_native_result"
STATE_EVENT = "artem_panel_native_state"
PLAYBACK_ACTIONS = {"media-pause", "media-play"}
TARGET_ACTIONS = {"mute-set", *PLAYBACK_ACTIONS}
TARGET_POLL_SECONDS = 0.15
TARGET_COMPLETION_SECONDS = 32
ACTIONS = {"screen-on", "screen-off", "mute-set", "volume-percent", "volume-steps", "youtube-start", "vpn-connect", "asus-wake",
           *PLAYBACK_ACTIONS}
DEFERRED_ACTIONS = {"youtube-start", "vpn-connect", "asus-wake"}
VOLUME_ACTIONS = {"volume-percent", "volume-steps"}
SCREEN_ACTIONS = {"screen-on", "screen-off"}
ID = re.compile(r"[0-9a-f]{32}\Z")
LOGGER = logging.getLogger(__name__)


def parse_command(event: dict[str, Any], now: datetime) -> tuple[str, str, NativeTVCommand | None, datetime] | None:
    if event.get("event_type") != COMMAND_EVENT or event.get("origin") != "LOCAL":
        return None
    data, context = event.get("data"), event.get("context")
    fired = parse_datetime(event.get("time_fired"))
    if not isinstance(data, dict) or not isinstance(context, dict) or not isinstance(context.get("id"), str):
        return None
    if fired is None or not -2 <= (now - fired).total_seconds() < 4:
        return None
    request_id, action = data.get("request_id"), data.get("action")
    if not isinstance(request_id, str) or not ID.fullmatch(request_id):
        return None
    if not isinstance(action, str) or action not in ACTIONS:
        return None
    params = {key: value for key, value in data.items() if key not in {"request_id", "action"}}
    if "receipt" in params:
        if action not in TARGET_ACTIONS or params.pop("receipt") is not True:
            return None
        params["request_id"] = request_id
    if action == "asus-wake":
        return (request_id, action, None, fired) if not params else None
    try:
        command = NativeTVCommand(action=action, **params)
    except ValidationError:
        return None
    return request_id, action, command, fired


def tv_state(status: dict[str, Any]) -> dict[str, Any]:
    controls = status.get("controls")
    online = status.get("availability") == "online" and isinstance(controls, dict) and controls.get("nativeHome") is True
    screen, volume = status.get("screen"), status.get("volume")
    # A transport can survive sleep. Conversely a confirmed wake may precede
    # physical backlight readback. Neither case supplies a screen on/off value.
    wake = status.get("wakefulness")
    online = online and screen != "sleeping" and wake != "Asleep"
    minimum, maximum = status.get("minVolume"), status.get("maxVolume")
    has_volume = (online and all(type(value) is int for value in (volume, minimum, maximum))
                  and 0 <= minimum < maximum <= 1000 and minimum <= volume <= maximum)
    has_playback = online and controls.get("nativePlayback") is True
    apps = status.get("apps")
    has_youtube = isinstance(apps, list) and any(
        isinstance(app, dict) and app.get("id") == "youtube" for app in apps
    )
    return {
        "tv_online": online,
        "tv_awake": online and wake == "Awake" and screen in ("on", "off", "unknown"),
        "screen": screen if online and screen in ("on", "off") else None,
        "playback_supported": has_playback,
        "target_receipts_supported": online and controls.get("nativeTargetReceipts") is True,
        "media_paused": status.get("mediaPaused") if has_playback and type(status.get("mediaPaused")) is bool else None,
        "volume_percent": round((volume - minimum) * 100 / (maximum - minimum), 4) if has_volume else None,
        "volume_steps_supported": has_volume and controls.get("nativeVolumeSteps") is True,
        "muted": status.get("muted") if online and type(status.get("muted")) is bool else None,
        "youtube_available": online and has_youtube,
        "vpn_available": online and controls.get("connectHapp") is True,
        "vpn_connected": status.get("vpn") if online and type(status.get("vpn")) is bool else None,
    }


class AliceNativeDevices:
    def __init__(
        self, *, tv: TVExecutorClient, rog: RogG703ActionExecutor, access: AccessPolicyStore,
        enabled: Callable[[], bool], subscribed: Callable[[], bool],
        publish: Callable[[str, dict[str, Any]], Awaitable[None]],
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.tv, self.rog, self.access = tv, rog, access
        self.enabled, self.subscribed, self.publish, self.clock = enabled, subscribed, publish, clock
        self._monitor: asyncio.Task | None = None
        self._jobs: dict[str, asyncio.Task] = {}
        self._finished_reports: set[asyncio.Task] = set()
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._reported_tv: tuple | None = None
        self._closed = False

    def start(self) -> None:
        self._monitor = asyncio.create_task(self._monitor_state(), name="alice-native-state")

    def handle(self, event: dict[str, Any]) -> None:
        parsed = parse_command(event, self.clock())
        if self._closed or not self.subscribed() or parsed is None:
            if parsed is None:
                LOGGER.info("Native Alice event rejected at validation")
            return
        request_id, action, command, fired = parsed
        group = "asus" if command is None else "tv"
        if request_id in self._seen:
            return
        running = self._jobs.get(group)
        busy = running is not None and not running.done() and running not in self._finished_reports
        if (action in VOLUME_ACTIONS | SCREEN_ACTIONS or (command and command.request_id)) and len(self._finished_reports) >= 16:
            busy = True
        # Bound in-flight publications even if an authenticated HA client floods the bus.
        self._seen[request_id] = None
        if len(self._seen) > 256:
            self._seen.popitem(last=False)
        reply = self._jobs.get("busy-" + group)
        if busy and reply is not None and not reply.done():
            return
        slot = "busy-" + group if busy else group
        self._jobs[slot] = asyncio.create_task(self._run(request_id, action, command, busy, fired))

    def _tv_allowed(self) -> bool:
        return not self._closed and self.enabled() and self.subscribed() and self.access.authorize(
            TV_CAPABILITY, gate_enabled=True,
        ).allowed

    def _execute_tv(self, command: NativeTVCommand, fired: datetime) -> str:
        if not self._tv_allowed():
            return "blocked"
        if not fresh(self.clock, fired, 2 if command.action in SCREEN_ACTIONS else 4):
            return "unconfirmed"
        code, data = self.tv.invoke(command)
        outcome = data.get("outcome")
        if code != 200:
            if code == 409 and command.action in PLAYBACK_ACTIONS and outcome in ("no-media", "unsupported"):
                return outcome
            return outcome if outcome in ("busy", "offline") else "unconfirmed"
        if command.action in ("screen-on", "screen-off"):
            matched = outcome == "confirmed" and data.get("screen") == command.action.removeprefix("screen-")
        elif command.action == "mute-set":
            matched = outcome == "confirmed" and (data.get("audio") or {}).get("muted") is command.muted
        elif command.action in PLAYBACK_ACTIONS:
            matched = outcome == "confirmed" and data.get("mediaPaused") is (command.action == "media-pause")
        else:
            # The executor performs the absolute/relative conversion and compares
            # the observed stream index with its computed target under one lock.
            matched = outcome == "confirmed" and type((data.get("audio") or {}).get("volume")) is int
        return "confirmed" if matched else "unconfirmed"

    async def _accepted(self, request_id: str, action: str) -> None:
        capability = ROG_G703_WAKE_ACTION if action == "asus-wake" else TV_CAPABILITY
        self.access.audit_capability(capability, result=f"alice-native:{action}:accepted", correlation_id=request_id)
        await self._publish(RESULT_EVENT, {"request_id": request_id, "outcome": "accepted"})

    async def _start_target(self, command: NativeTVCommand, fired: datetime) -> str:
        if not self._tv_allowed():
            return "blocked"
        if not fresh(self.clock, fired, 1.5):
            return "unconfirmed"
        request_id = command.request_id
        assert request_id is not None
        target = command.muted if command.action == "mute-set" else command.action == "media-pause"
        deadline = asyncio.get_running_loop().time() + TARGET_COMPLETION_SECONDS
        code, result = await asyncio.to_thread(self.tv.invoke, command)
        if code not in (200, 202):
            outcome = result.get("outcome")
            if outcome in {"offline", "busy", "unsupported", "no-media"}:
                return outcome
            if outcome != "unconfirmed" or result.get("reserved") is False:
                return "unconfirmed"
            code, result = await asyncio.to_thread(self.tv.receipt, request_id)
        acknowledged = False
        while not self._closed:
            if (code in (200, 202) and result.get("requestId") == request_id
                    and result.get("action") == command.action and result.get("target") is target):
                outcome = result.get("outcome")
                if outcome == "confirmed":
                    return "confirmed" if result.get("observed") is target else "unconfirmed"
                if outcome in {"offline", "busy", "unsupported", "no-media"}:
                    return outcome
                if outcome not in ("checking", "running", "accepted"):
                    return "unconfirmed"
                if outcome != "checking" and not acknowledged:
                    await self._accepted(request_id, command.action)
                    acknowledged = True
            if asyncio.get_running_loop().time() >= deadline:
                break
            # A POST may have reached the device even if its response was lost.
            # Only the private, ID-specific GET is allowed from this point.
            await asyncio.sleep(TARGET_POLL_SECONDS)
            code, result = await asyncio.to_thread(self.tv.receipt, request_id)
        return "unconfirmed"

    async def _start_tv_job(self, request_id: str, action: str, fired: datetime) -> str:
        if not self._tv_allowed():
            return "blocked"
        if not fresh(self.clock, fired, 1.5):
            return "unconfirmed"
        youtube = action == "youtube-start"
        command = NativeTVCommand(action="youtube-launch" if youtube else "vpn-start", request_id=request_id)
        code, result = await asyncio.to_thread(self.tv.invoke, command)
        accepted = code == 202 and result.get("outcome") == "accepted" and result.get("requestId") == request_id
        if accepted:
            await self._accepted(request_id, action)
        elif result.get("outcome") in {"busy", "offline"}:
            return result["outcome"]
        elif result.get("outcome") != "unconfirmed":
            return "unconfirmed"

        # A lost POST reply can follow an actual launch. Read only the receipt
        # for this request, without issuing a second mutation.
        key = "nativeYoutube" if youtube else "nativeVpn"
        deadline = asyncio.get_running_loop().time() + 40
        while not self._closed and asyncio.get_running_loop().time() < deadline:
            code, status = await asyncio.to_thread(self.tv.invoke)
            receipt = status.get(key) if code == 200 else None
            if isinstance(receipt, dict) and receipt.get("requestId") == request_id:
                outcome = receipt.get("outcome")
                if outcome in {"confirmed", "offline", "unconfirmed"}:
                    return outcome
                if outcome == "running" and not accepted:
                    accepted = True
                    await self._accepted(request_id, action)
            await asyncio.sleep(0.25)
        return "unconfirmed"

    async def _wake_asus(self, request_id: str) -> str:
        if self._closed or not self.enabled() or not self.subscribed():
            return "blocked"
        try:
            run = await self.rog.start(RogG703ActionRequest(actionId=ROG_G703_WAKE_ACTION), verify_wake_state=True)
        except HTTPException as error:
            return {"busy": "busy", "integration_unavailable": "offline"}.get(error.detail, "blocked")
        await self._accepted(request_id, "asus-wake")
        while not self._closed:
            result = self.rog.get(run.correlationId)
            if result.status == "online":
                return "confirmed" if (result.result or {}).get("onlineConfirmed") is True else "unconfirmed"
            if result.status in {"offline", "wake_timeout", "failed"}:
                return "unconfirmed"
            await asyncio.sleep(0.25)
        return "unconfirmed"

    async def _run(
        self, request_id: str, action: str, command: NativeTVCommand | None, busy: bool, fired: datetime,
    ) -> None:
        outcome = "busy" if busy else "unconfirmed"
        started = monotonic()
        age_ms = round((self.clock() - fired).total_seconds() * 1000)
        target_receipt = command is not None and command.request_id is not None
        try:
            max_age = 1.5 if action in DEFERRED_ACTIONS or target_receipt else 4
            if not busy and fresh(self.clock, fired, max_age):
                if command is None:
                    outcome = await self._wake_asus(request_id)
                elif action in {"youtube-start", "vpn-connect"}:
                    outcome = await self._start_tv_job(request_id, action, fired)
                elif target_receipt:
                    outcome = await self._start_target(command, fired)
                else:
                    outcome = await asyncio.to_thread(self._execute_tv, command, fired)
            capability = ROG_G703_WAKE_ACTION if command is None else TV_CAPABILITY
            self.access.audit_capability(capability, result=f"alice-native:{action}:{outcome}", correlation_id=request_id)
        except Exception:
            LOGGER.warning("Native Alice device command failed", exc_info=False)
        LOGGER.info("Native Alice route %s %s age_ms=%d execution_ms=%d",
                    action, outcome, age_ms, round((monotonic() - started) * 1000))
        # HA may receive the correlated event before the publication request returns.
        # The physical action has finished before its terminal report is delivered.
        task = asyncio.current_task()
        if not busy and (action in VOLUME_ACTIONS | SCREEN_ACTIONS or target_receipt):
            self._finished_reports.add(task)
        try:
            await self._publish(RESULT_EVENT, {"request_id": request_id, "outcome": outcome})
            if not busy and not self._closed and (
                action in DEFERRED_ACTIONS or action in PLAYBACK_ACTIONS or target_receipt
                or (action in VOLUME_ACTIONS | SCREEN_ACTIONS and outcome == "confirmed")
            ):
                await self._publish_state()
        finally:
            self._finished_reports.discard(task)

    async def _publish(self, kind: str, payload: dict[str, Any]) -> None:
        try:
            await self.publish(kind, payload)
        except Exception:
            if kind == STATE_EVENT:
                self._reported_tv = None
            LOGGER.warning("Native Alice device report unavailable")
            return
        if kind == STATE_EVENT:
            observation = (payload["tv_online"], payload["tv_awake"], payload["tv_writable"],
                           payload["screen"] is not None, payload["volume_percent"] is not None)
            if observation != self._reported_tv:
                self._reported_tv = observation
                LOGGER.info("Native Alice HA report accepted online=%s awake=%s writable=%s screen_known=%s volume_known=%s",
                            *observation)

    async def _publish_state(self) -> None:
        if not self.subscribed():
            return
        observed_at = self.clock()
        try:
            code, status = await asyncio.to_thread(self.tv.invoke)
            state = tv_state(status if code == 200 else {})
            await self._publish(STATE_EVENT, {
                **state, "observed_at": observed_at.isoformat(),
                "tv_writable": self._tv_allowed(),
                "asus_available": self.enabled() and self.rog.device.configured and self.access.authorize(
                    ROG_G703_WAKE_ACTION, gate_enabled=self.rog.gate_enabled(ROG_G703_WAKE_ACTION),
                ).allowed,
                "asus_ready": self.rog.device.observed_health(max_age_seconds=20),
            })
        except Exception:
            LOGGER.warning("Native Alice device state unavailable")

    async def _monitor_state(self) -> None:
        while not self._closed:
            await self._publish_state()
            await asyncio.sleep(8)

    async def close(self) -> None:
        self._closed = True
        if self._monitor is not None:
            self._monitor.cancel()
            await asyncio.gather(self._monitor, return_exceptions=True)
        await asyncio.gather(*self._jobs.values(), *self._finished_reports, return_exceptions=True)
