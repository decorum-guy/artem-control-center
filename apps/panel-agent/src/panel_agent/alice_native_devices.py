"""Fixed HA smart-home commands over the existing private Panel Agent connection."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from pydantic import ValidationError

from .access_policy import AccessPolicyStore, parse_datetime
from .rog_g703_power import ROG_G703_WAKE_ACTION, RogG703ActionExecutor, RogG703ActionRequest
from .tv_api import NativeTVCommand, TVExecutorClient
from .tv_voice import CAPABILITY as TV_CAPABILITY

COMMAND_EVENT = "artem_panel_native_command"
RESULT_EVENT = "artem_panel_native_result"
STATE_EVENT = "artem_panel_native_state"
ACTIONS = {"screen-on", "screen-off", "mute-set", "volume-percent", "youtube-start", "vpn-connect", "asus-wake"}
OUTCOMES = {"confirmed", "blocked", "busy", "offline", "unconfirmed"}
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
    minimum, maximum = status.get("minVolume"), status.get("maxVolume")
    has_volume = (online and all(type(value) is int for value in (volume, minimum, maximum))
                  and 0 <= minimum < maximum <= 1000 and minimum <= volume <= maximum)
    apps = status.get("apps")
    has_youtube = isinstance(apps, list) and any(
        isinstance(app, dict) and app.get("id") == "youtube" for app in apps
    )
    return {
        "tv_online": online,
        "screen": screen if online and screen in ("on", "off") else None,
        "volume_percent": round((volume - minimum) * 100 / (maximum - minimum), 4) if has_volume else None,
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
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._closed = False

    def start(self) -> None:
        self._monitor = asyncio.create_task(self._monitor_state(), name="alice-native-state")

    def handle(self, event: dict[str, Any]) -> None:
        parsed = parse_command(event, self.clock())
        if self._closed or not self.subscribed() or parsed is None:
            return
        request_id, action, command, fired = parsed
        group = "asus" if command is None else "tv"
        if request_id in self._seen:
            return
        running = self._jobs.get(group)
        busy = running is not None and not running.done()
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
        if (self.clock() - fired).total_seconds() >= 4:
            return "unconfirmed"
        code, data = self.tv.invoke(command)
        outcome = data.get("outcome")
        if code != 200:
            return outcome if outcome in ("busy", "offline") else "unconfirmed"
        if command.action in ("screen-on", "screen-off"):
            matched = outcome == "confirmed" and data.get("screen") == command.action.removeprefix("screen-")
        elif command.action == "youtube-start":
            matched = outcome == "app-open"
        elif command.action == "vpn-connect":
            matched = outcome in ("vpn-connected", "vpn-already-connected")
        elif command.action == "mute-set":
            matched = outcome == "confirmed" and (data.get("audio") or {}).get("muted") is command.muted
        else:
            # The executor performs the absolute/relative conversion and compares
            # the observed stream index with its computed target under one lock.
            matched = outcome == "confirmed" and type((data.get("audio") or {}).get("volume")) is int
        return "confirmed" if matched else "unconfirmed"

    async def _wake_asus(self) -> str:
        if self._closed or not self.enabled() or not self.subscribed() or not self.access.authorize(
            ROG_G703_WAKE_ACTION, gate_enabled=self.rog.gate_enabled(ROG_G703_WAKE_ACTION),
        ).allowed:
            return "blocked"
        if self.rog.device.status == "online":
            return "confirmed" if await self.rog.device.refresh() else "unconfirmed"
        availability = self.rog.availability(ROG_G703_WAKE_ACTION)
        if not availability.get("allowed"):
            return "busy" if availability.get("availability") == "busy" else "blocked"
        try:
            run = await self.rog.start(RogG703ActionRequest(actionId=ROG_G703_WAKE_ACTION))
        except HTTPException:
            return "blocked"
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
        try:
            if not busy and (self.clock() - fired).total_seconds() < 4:
                if command is None:
                    outcome = await self._wake_asus()
                else:
                    outcome = await asyncio.to_thread(self._execute_tv, command, fired)
            capability = ROG_G703_WAKE_ACTION if command is None else TV_CAPABILITY
            self.access.audit_capability(capability, result=f"alice-native:{action}:{outcome}", correlation_id=request_id)
        except Exception:
            LOGGER.warning("Native Alice device command failed", exc_info=False)
        LOGGER.info("Native Alice route %s %s", action, outcome)
        await self._publish(RESULT_EVENT, {"request_id": request_id, "outcome": outcome})

    async def _publish(self, kind: str, payload: dict[str, Any]) -> None:
        try:
            await self.publish(kind, payload)
        except Exception:
            LOGGER.warning("Native Alice device report unavailable")

    async def _monitor_state(self) -> None:
        while not self._closed:
            try:
                if self.subscribed():
                    code, status = await asyncio.to_thread(self.tv.invoke)
                    state = tv_state(status if code == 200 else {})
                    await self._publish(STATE_EVENT, {
                        **state, "observed_at": self.clock().isoformat(),
                        "tv_writable": self._tv_allowed(),
                        "asus_available": self.enabled() and self.rog.device.configured and self.access.authorize(
                            ROG_G703_WAKE_ACTION, gate_enabled=self.rog.gate_enabled(ROG_G703_WAKE_ACTION),
                        ).allowed,
                    })
            except Exception:
                LOGGER.warning("Native Alice device state unavailable")
            await asyncio.sleep(8)

    async def close(self) -> None:
        self._closed = True
        if self._monitor is not None:
            self._monitor.cancel()
            await asyncio.gather(self._monitor, return_exceptions=True)
        await asyncio.gather(*self._jobs.values(), return_exceptions=True)
