from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse, urlunparse

import httpx
import websockets

from .alice_native_devices import COMMAND_EVENT as NATIVE_COMMAND, RESULT_EVENT as NATIVE_RESULT, STATE_EVENT as NATIVE_STATE
from .contracts import ActionDescriptor, ServicePresentation, ServiceSnapshot
from .ha_command_clock import HACommandClock
from .panel_brightness import (
    COMMAND_EVENT as PANEL_BRIGHTNESS_COMMAND_EVENT,
    STATE_EVENT as PANEL_BRIGHTNESS_STATE_EVENT,
    TARGET as PANEL_BRIGHTNESS_TARGET,
)
from .settings import IntegrationSettings

COFFEE_ENTITY = "switch.kofemashina"
WARMUP_ENTITY = "input_number.coffee_warmup_minutes"
LONG_RUNNING_ENTITY = "input_number.coffee_long_running_minutes"
LAST_ON_ENTITY = "input_datetime.coffee_last_turned_on"
TIMING_INITIALIZED_ENTITY = "input_boolean.coffee_timing_initialized"
KETTLE_ENTITY = "water_heater.kukhnia_chainik"
KETTLE_TEA_MODES = (
    "white_tea", "green_tea", "red_tea", "herbal_tea",
    "flower_tea", "puerh_tea", "oolong_tea", "black_tea",
)
KETTLE_MODES = ("on", "off", *KETTLE_TEA_MODES)
CLIMATE_ENTITY = "climate.konditsioner"
LIGHT_STRIP_ENTITY = "light.zal_lenta"
LIGHT_STRIP_SERVICE_ID = "living-room-light-strip"
PSU_1_ENTITY = "switch.bp_1"
PSU_2_ENTITY = "switch.bp_2"
CLIMATE_HVAC_MODES = ("cool", "heat", "fan_only", "dry", "auto", "off")
CLIMATE_FAN_MODES = ("one", "two", "three", "four", "five")
REQUIRED_ENTITIES = (
    COFFEE_ENTITY,
    WARMUP_ENTITY,
    LONG_RUNNING_ENTITY,
    LAST_ON_ENTITY,
    TIMING_INITIALIZED_ENTITY,
)
WATCHED_ENTITIES = (
    *REQUIRED_ENTITIES,
    KETTLE_ENTITY,
    CLIMATE_ENTITY,
    LIGHT_STRIP_ENTITY,
    PSU_1_ENTITY,
    PSU_2_ENTITY,
)

LOGGER = logging.getLogger(__name__)
_STATE_CHANGED_SUBSCRIPTION_ID = 1
_YANDEX_INTENT_SUBSCRIPTION_ID = 2
_YANDEX_SCENARIO_SUBSCRIPTION_ID = 3
_PANEL_BRIGHTNESS_SUBSCRIPTION_ID = 4
_NATIVE_DEVICES_SUBSCRIPTION_ID = 5
_MAX_PRE_ACK_EVENTS = 16
_CACHE_RETRY_DELAYS = (0.025, 0.075, 0.15)
YandexIntentHandler = Callable[[dict[str, Any]], Awaitable[None]]


class HomeAssistantAdapter:
    def __init__(
        self,
        settings: IntegrationSettings,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        panel_mode: str = "read_only",
        on_change: Callable[[], Awaitable[None]] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport
        self._states: Dict[str, Dict[str, Any]] = {}
        self._light_usage: Dict[str, Dict[str, Any]] = {}
        self._light_selection_sequence = 0
        self._observed_at: Optional[datetime] = None
        self._last_successful_rest_at: Optional[datetime] = None
        self._last_transport_connected_at: Optional[datetime] = None
        self._last_transport_failure_at: Optional[datetime] = None
        self._websocket_connected = False
        self._snapshot_confirmed_for_transport = False
        self._source = "unavailable"
        self._latency_ms: Optional[int] = None
        self._task: Optional[asyncio.Task[None]] = None
        self._stale_task: Optional[asyncio.Task[None]] = None
        self._last_poll_at: datetime | None = None
        self._last_poll_failure_at: datetime | None = None
        self._poll_failures = 0
        self._cache_generation = 0
        self._cache_writer = threading.Lock()
        self._cache_saved_at: datetime | None = None
        self._cache_observed_at: datetime | None = None
        self._cache_failure_at: datetime | None = None
        self._cache_failures = 0
        self._cache_retries = 0
        self._cache_error: str | None = None
        self._panel_mode = panel_mode
        self._on_change = on_change
        self._yandex_scenario_handler: Callable[[dict[str, Any]], None] | None = None
        self._yandex_scenario_subscribed = False
        self._native_devices_handler: Callable[[dict[str, Any]], None] | None = None
        self._native_devices_subscribed = False
        self._native_report_client: httpx.AsyncClient | None = None
        self._panel_brightness_handler: Callable[[dict[str, Any]], None] | None = None
        self._panel_brightness_subscribed = False
        self._yandex_intent_handler: YandexIntentHandler | None = None
        self._yandex_intent_subscribed = False
        self._yandex_intent_status = "disabled"
        self._last_yandex_intent_failure_at: Optional[datetime] = None
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.command_clock = HACommandClock(self._clock)
        self._command_activity: dict[str, dict] = {}
        self._load_cache()

    @property
    def configured(self) -> bool:
        return bool(self._settings.ha_url and self._settings.ha_token)

    def set_on_change(
        self,
        callback: Callable[[], Awaitable[None]] | None,
    ) -> None:
        self._on_change = callback

    def set_yandex_intent_handler(
        self,
        handler: YandexIntentHandler | None,
    ) -> None:
        """Install the narrow handler for HA's yandex_dialogs ingress."""

        self._yandex_intent_handler = handler

    def set_yandex_scenario_handler(self, handler: Callable[[dict[str, Any]], None]) -> None:
        self._yandex_scenario_handler = handler

    def set_native_devices_handler(self, handler: Callable[[dict[str, Any]], None]) -> None:
        self._native_devices_handler = handler

    @property
    def native_devices_subscribed(self) -> bool:
        return self._websocket_connected and self._native_devices_subscribed

    async def publish_native_device_event(self, kind: str, report: dict[str, Any]) -> None:
        if kind not in (NATIVE_RESULT, NATIVE_STATE):
            raise ValueError("Unexpected native device event")
        await self._report(kind, report)

    async def _report(self, kind: str, report: dict[str, Any]) -> None:
        # The regular state report keeps this private connection warm for the
        # next acceptance receipt. Creating the SSL context blocks the event loop.
        if self._native_report_client is None:
            self._native_report_client = httpx.AsyncClient(
                base_url=self._settings.ha_url,
                headers={"Authorization": f"Bearer {self._settings.ha_token}"},
                timeout=3, follow_redirects=False, trust_env=False, transport=self._transport,
                limits=httpx.Limits(max_connections=4, max_keepalive_connections=2, keepalive_expiry=40),
            )
        started = self.command_clock.tick()
        response = await self._native_report_client.post("/api/services/artem_panel/report", json={"kind": kind, "report": report})
        response.raise_for_status()
        self.command_clock.observe(response.headers, started)
        route = "brightness" if kind == PANEL_BRIGHTNESS_STATE_EVENT else "native"
        receipt = kind == NATIVE_RESULT or (route == "brightness" and report.get("request_id") is not None)
        self._command_activity[route + ("Result" if receipt else "Report")] = {
            "at": _iso(self.command_clock()), "durationMs": round((self.command_clock.tick() - started) * 1000),
        }

    def set_panel_brightness_handler(self, handler: Callable[[dict[str, Any]], None]) -> None:
        self._panel_brightness_handler = handler

    @property
    def panel_brightness_subscribed(self) -> bool:
        return self._websocket_connected and self._panel_brightness_subscribed

    async def publish_panel_brightness_state(self, report: dict[str, Any]) -> None:
        """Publish only the fixed display-state event through the private HA API."""
        allowed = {"target", "available", "value", "writable", "observed_at", "request_id", "outcome"}
        value, request_id = report.get("value"), report.get("request_id")
        if (set(report) != allowed or report.get("target") != PANEL_BRIGHTNESS_TARGET
                or type(report.get("available")) is not bool or type(report.get("writable")) is not bool
                or (value is not None and (type(value) is not int or not 0 <= value <= 100))
                or (report.get("available") and value is None)
                or (report.get("writable") and not report.get("available"))
                or (request_id is not None and (not isinstance(request_id, str)
                                               or re.fullmatch(r"[A-Za-z0-9_-]{8,80}", request_id) is None))
                or report.get("outcome") not in {"observed", "confirmed", "unconfirmed", "blocked", "busy", "expired"}
                or not isinstance(report.get("observed_at"), str)
                or len(report["observed_at"]) > 40):
            raise ValueError("Invalid panel brightness state")
        await self._report(PANEL_BRIGHTNESS_STATE_EVENT, report)

    async def respond_to_yandex_intent(self, text: str) -> None:
        """Send one fixed yandex_dialogs response event to Home Assistant."""

        async with httpx.AsyncClient(
            base_url=self._settings.ha_url,
            headers={"Authorization": f"Bearer {self._settings.ha_token}"},
            timeout=5,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            response = await client.post(
                "/api/events/yandex_intent_response",
                json={"text": text, "end_session": True},
            )
            response.raise_for_status()

    async def speak_on_station(self, entity: str, phrase: str) -> None:
        """Say a server-selected confirmation through the Station integration."""
        if (not self.configured or not re.fullmatch(r"media_player\.[a-z0-9_]+", entity)
                or not 0 < len(phrase) <= 90 or "://" in phrase):
            raise ValueError("Invalid Station confirmation")
        async with httpx.AsyncClient(
            base_url=self._settings.ha_url,
            headers={"Authorization": f"Bearer {self._settings.ha_token}"},
            timeout=4,
            follow_redirects=False,
            trust_env=False,
            transport=self._transport,
        ) as client:
            response = await client.post("/api/services/media_player/play_media", json={
                "entity_id": entity,
                "media_content_type": "text",
                "media_content_id": phrase,
            })
            response.raise_for_status()

    async def start(self) -> None:
        if not self.configured:
            return
        try:
            await self.fetch_initial_snapshot()
        except (httpx.HTTPError, ValueError):
            await self._mark_cached_or_unavailable()
        self._task = asyncio.create_task(self._subscribe_forever())
        self._stale_task = asyncio.create_task(self._watch_staleness())
        self._stale_task.add_done_callback(self._poller_stopped)

    def _poller_stopped(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()  # Consume without logging exception text or payloads.
            LOGGER.error("HA reconciliation stopped unexpectedly")

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._task = None
        if self._stale_task:
            self._stale_task.cancel()
            await asyncio.gather(self._stale_task, return_exceptions=True)
        self._stale_task = None
        if self._native_report_client is not None:
            await self._native_report_client.aclose()
            self._native_report_client = None

    async def fetch_initial_snapshot(self) -> None:
        started = self._clock()
        async with httpx.AsyncClient(
            base_url=self._settings.ha_url,
            headers={"Authorization": f"Bearer {self._settings.ha_token}"},
            timeout=10,
            transport=self._transport,
        ) as client:
            sent_at = self.command_clock.tick()
            response = await client.get("/api/states")
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, list):
            raise ValueError("Home Assistant states response must be a list")
        self.command_clock.observe(response.headers, sent_at)
        self._replace_states(payload)
        self._last_successful_rest_at = self._clock()
        self._snapshot_confirmed_for_transport = True
        self._source = "live"
        self._latency_ms = int(
            (self._clock() - started).total_seconds() * 1000
        )
        await self._save_cache()
        await self._notify_change()

    async def fetch_entity(self, entity_id: str) -> dict[str, Any]:
        """Read one server-owned entity through the bounded HA allow-list."""

        if entity_id not in WATCHED_ENTITIES:
            raise ValueError("Home Assistant entity is not allow-listed")
        async with httpx.AsyncClient(
            base_url=self._settings.ha_url,
            headers={"Authorization": f"Bearer {self._settings.ha_token}"},
            timeout=10,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            response = await client.get(f"/api/states/{entity_id}")
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Home Assistant entity response must be an object")

        sanitized = _sanitize_state(entity_id, payload)
        self._record_light_selection(self._states.get(entity_id), sanitized)
        self._states[entity_id] = sanitized
        await self._save_cache()
        await self._notify_change()
        return dict(sanitized)

    def mutation_transport_available(self) -> bool:
        """Return whether a current authenticated HA transport can be used."""

        return bool(
            self.configured
            and self._snapshot_confirmed_for_transport
            and self._transport_is_live()
        )

    def mutation_entity_state(self, entity_id: str) -> str | None:
        """Expose only a bounded current state for action availability."""

        if entity_id not in WATCHED_ENTITIES:
            return None
        state = self._states.get(entity_id, {}).get("state")
        return state if isinstance(state, str) else None

    def mutation_entity_current(self, entity_id: str) -> bool:
        if not self.mutation_transport_available():
            return False
        if entity_id == KETTLE_ENTITY:
            return _kettle_state(self._states.get(KETTLE_ENTITY)) != "unavailable"
        state = self.mutation_entity_state(entity_id)
        return state not in {None, "unknown", "unavailable"}

    def coffee_confirmation(self) -> dict[str, Any]:
        coffee = self._states.get(COFFEE_ENTITY) or {}
        return {
            "state": coffee.get("state"),
            "warmupMinutes": _state_minutes(self._states.get(WARMUP_ENTITY)),
            "longRunningMinutes": _state_minutes(
                self._states.get(LONG_RUNNING_ENTITY)
            ),
            "observedAt": self._observed_at.isoformat()
            if self._observed_at
            else None,
        }

    def coffee_action_allowed(self, action: str) -> bool:
        coffee = self._states.get(COFFEE_ENTITY) or {}
        state = coffee.get("state")
        expected = "off" if action == "turn_on" else "on"
        return bool(
            self._settings.writes_enabled
            and self._settings.coffee_actions_enabled
            and self._panel_mode in {"production", "integration_test", "fixtures"}
            and self.configured
            and self._transport_is_live()
            and self._snapshot_confirmed_for_transport
            and state == expected
            and state not in {"unknown", "unavailable"}
            and self._settings.alice_base_url
            and self._settings.alice_control_center_token
        )

    async def apply_state_changed(
        self,
        entity_id: str,
        new_state: Dict[str, Any],
    ) -> bool:
        if entity_id not in WATCHED_ENTITIES:
            return False
        sanitized = _sanitize_state(entity_id, new_state)
        if self._states.get(entity_id) == sanitized and self._source == "live":
            return False
        self._record_light_selection(self._states.get(entity_id), sanitized)
        self._states[entity_id] = sanitized
        self._observed_at = self._clock()
        if self._transport_is_live():
            self._source = "live"
        await self._save_cache()
        await self._notify_change()
        return True

    def services(self) -> List[ServiceSnapshot]:
        observed = self._observed_at or self._clock()
        stale = self._is_stale()
        source = self._current_source()
        missing = [entity for entity in REQUIRED_ENTITIES if entity not in self._states]
        ha_health = (
            "offline"
            if not self._states
            else "stale"
            if stale
            else "degraded"
            if missing
            else "healthy"
        )
        freshness = (
            "WebSocket подключен"
            if self._websocket_connected and self._transport_is_live()
            else _freshness_label(observed, now=self._clock())
        )

        coffee = self._states.get(COFFEE_ENTITY)
        available = bool(
            coffee and coffee.get("state") not in {"unknown", "unavailable"}
        )
        machine_state = (
            "stale"
            if stale and coffee
            else str(coffee.get("state"))
            if available
            else "unavailable"
        )
        if machine_state not in {"on", "off", "stale"}:
            machine_state = "unavailable"
        turned_on_at = _valid_datetime_state(self._states.get(LAST_ON_ENTITY))
        warmup = _minutes_to_seconds(self._states.get(WARMUP_ENTITY))
        long_running = _minutes_to_seconds(self._states.get(LONG_RUNNING_ENTITY))
        timing_initialized = (
            self._states.get(TIMING_INITIALIZED_ENTITY, {}).get("state") == "on"
        )
        timing_available = (
            timing_initialized and warmup is not None and long_running is not None
        )
        coffee_health = (
            "offline"
            if not available
            else "stale"
            if stale
            else "degraded"
            if not timing_available
            else "healthy"
        )

        kettle = self._states.get(KETTLE_ENTITY)
        kettle_state = _kettle_state(kettle)
        kettle_attributes = (kettle or {}).get("attributes", {})
        kettle_health = (
            "stale"
            if stale and kettle
            else "offline"
            if kettle_state == "unavailable"
            else "healthy"
        )

        light = self._states.get(LIGHT_STRIP_ENTITY)
        light_attributes = (light or {}).get("attributes", {})
        light_state = (light or {}).get("state")
        light_available = light_state in {"on", "off"}
        light_health = "stale" if stale and light else "healthy" if light_available else "offline"
        light_actions_enabled = bool(
            self._settings.writes_enabled
            and self._settings.light_strip_actions_enabled
            and self.mutation_transport_available()
            and light_available
        )
        light_actions = [
            ActionDescriptor(id=action_id, title=title, enabled=light_actions_enabled, risk="low")
            for action_id, title in (
                ("home.light_strip.power_on", "Включить ленту"),
                ("home.light_strip.power_off", "Выключить ленту"),
                ("home.light_strip.set_brightness", "Изменить яркость"),
                ("home.light_strip.set_color", "Выбрать цвет"),
                ("home.light_strip.set_temperature", "Выбрать оттенок белого"),
                ("home.light_strip.set_effect", "Выбрать режим"),
            )
        ]

        coffee_actions = [
            ActionDescriptor(
                id="home.coffee.turn_on",
                title="Включить",
                enabled=self.coffee_action_allowed("turn_on"),
                risk="medium",
            ),
            ActionDescriptor(
                id="home.coffee.turn_off",
                title="Выключить",
                enabled=self.coffee_action_allowed("turn_off"),
                risk="low",
            ),
        ]
        climate = self._states.get(CLIMATE_ENTITY)
        climate_state = _climate_state(climate)
        climate_available = climate_state in CLIMATE_HVAC_MODES
        climate_health = (
            "offline"
            if not climate or not climate_available
            else "stale"
            if stale
            else "healthy"
        )
        climate_actions = [
            ActionDescriptor(
                id="home.climate.power_on",
                title="Включить кондиционер",
                enabled=self._climate_action_descriptor_enabled(climate_available),
                risk="low",
            ),
            ActionDescriptor(
                id="home.climate.power_off",
                title="Выключить кондиционер",
                enabled=self._climate_action_descriptor_enabled(climate_available),
                risk="low",
            ),
            ActionDescriptor(
                id="home.climate.set_temperature",
                title="Установить температуру",
                enabled=self._climate_action_descriptor_enabled(climate_available),
                risk="low",
            ),
            ActionDescriptor(
                id="home.climate.set_mode",
                title="Установить режим",
                enabled=self._climate_action_descriptor_enabled(climate_available),
                risk="low",
            ),
            ActionDescriptor(
                id="home.climate.set_fan_mode",
                title="Установить скорость вентилятора",
                enabled=self._climate_action_descriptor_enabled(climate_available),
                risk="low",
            ),
        ]
        psu1 = self._states.get(PSU_1_ENTITY)
        psu2 = self._states.get(PSU_2_ENTITY)
        psu1_state = _psu_state(psu1)
        psu2_state = _psu_state(psu2)
        psu_available = psu1_state in {"on", "off"} and psu2_state in {"on", "off"}
        psu_health = (
            "offline"
            if not psu_available
            else "stale"
            if stale
            else "healthy"
        )
        psu_actions = [
            ActionDescriptor(
                id="system.rog_g703.psu.mode.normal",
                title="Обычный режим",
                enabled=self._psu_action_descriptor_enabled(psu_available),
                risk="low",
            ),
            ActionDescriptor(
                id="system.rog_g703.psu.mode.full",
                title="Полная мощность",
                enabled=self._psu_action_descriptor_enabled(psu_available),
                risk="low",
            ),
            ActionDescriptor(
                id="system.rog_g703.psu.bp1.on",
                title="Включить БП 1",
                enabled=self._psu_action_descriptor_enabled(psu_available),
                risk="low",
            ),
            ActionDescriptor(
                id="system.rog_g703.psu.bp1.off",
                title="Выключить БП 1",
                enabled=self._psu_action_descriptor_enabled(
                    psu_available and psu2_state == "on"
                ),
                risk="low",
            ),
            ActionDescriptor(
                id="system.rog_g703.psu.bp2.on",
                title="Включить БП 2",
                enabled=self._psu_action_descriptor_enabled(psu_available),
                risk="low",
            ),
            ActionDescriptor(
                id="system.rog_g703.psu.bp2.off",
                title="Выключить БП 2",
                enabled=self._psu_action_descriptor_enabled(
                    psu_available and psu1_state == "on"
                ),
                risk="low",
            ),
        ]

        services = [
            ServiceSnapshot(
                id="home-assistant",
                title="Home Assistant",
                health=ha_health,
                summary=(
                    "Canonical home state available"
                    if ha_health == "healthy"
                    else "Home Assistant data unavailable or incomplete"
                ),
                dataContract="service.health.v1",
                actions=[],
                source=source,
                presentation=ServicePresentation(
                    category="home-infrastructure",
                    group="Home infrastructure",
                    overview="aggregate",
                    priority=80,
                    environment="home",
                    freshnessLabel=freshness,
                    latencyMs=self._latency_ms,
                    role="home-authority",
                ),
                data={
                    "adapter": "home-assistant-rest-websocket",
                    "maintenanceTarget": "homeAssistant",
                    "missingEntities": missing,
                    "writesEnabled": self._settings.writes_enabled,
                    "transport": {
                        "websocketConnected": self._websocket_connected,
                        "snapshotConfirmed": self._snapshot_confirmed_for_transport,
                        "yandexIntentSubscribed": self._yandex_intent_subscribed,
                        "yandexIntentStatus": self._yandex_intent_status,
                        "panelBrightnessSubscribed": self.panel_brightness_subscribed,
                        "nativeDevicesSubscribed": self.native_devices_subscribed,
                        "commandClock": self.command_clock.diagnostics(),
                        "commandActivity": dict(self._command_activity),
                        "lastSuccessfulRestAt": _iso(self._last_successful_rest_at),
                        "reconciliation": {
                            "running": self._stale_task is not None and not self._stale_task.done(),
                            "lastAttemptAt": _iso(self._last_poll_at),
                            "lastFailureAt": _iso(self._last_poll_failure_at),
                            "consecutiveFailures": self._poll_failures,
                        },
                        "stateCache": {
                            "enabled": bool(self._settings.state_cache_path),
                            "lastSavedAt": _iso(self._cache_saved_at),
                            "observedAt": _iso(self._cache_observed_at),
                            "lastFailureAt": _iso(self._cache_failure_at),
                            "lastError": self._cache_error,
                            "consecutiveFailures": self._cache_failures,
                            "retries": self._cache_retries,
                        },
                        "lastTransportConnectedAt": _iso(
                            self._last_transport_connected_at
                        ),
                        "lastTransportFailureAt": _iso(
                            self._last_transport_failure_at
                        ),
                    },
                },
            ),
            ServiceSnapshot(
                id="coffee-machine",
                title="Кофемашина",
                health=coffee_health,
                summary=_coffee_summary(machine_state, timing_available),
                dataContract="home.coffee-machine.v1",
                actions=coffee_actions,
                source=source,
                presentation=ServicePresentation(
                    category="home-device",
                    group="Home infrastructure",
                    overview="primary",
                    priority=100,
                    environment="home",
                    freshnessLabel=freshness,
                ),
                data={
                    "machine": {
                        "entityId": COFFEE_ENTITY,
                        "authority": "home-assistant",
                        "state": machine_state,
                        "available": available,
                        "turnedOnAt": turned_on_at,
                        "entityLastChangedAt": (coffee or {}).get("last_changed"),
                        "observedAt": observed.isoformat(),
                        "stale": stale,
                    },
                    "timingPolicy": {
                        "source": "home-assistant",
                        "warmupDurationSeconds": warmup,
                        "longRunningThresholdSeconds": long_running,
                        "fetchedAt": observed.isoformat() if timing_available else None,
                        "stale": stale,
                        "sourceAvailable": timing_available and not stale,
                        "initialized": timing_initialized,
                        "sourceRevision": _timing_revision(
                            self._states.get(WARMUP_ENTITY),
                            self._states.get(LONG_RUNNING_ENTITY),
                        ),
                    },
                },
            ),
            ServiceSnapshot(
                id="kettle",
                title="Чайник",
                health=kettle_health,
                summary={
                    "on": "Включен",
                    "off": "Выключен",
                    "unavailable": "Недоступен",
                }[kettle_state],
                dataContract="home.kettle.v1",
                actions=[
                    ActionDescriptor(id="home.kettle.boil", title="Включить", enabled=self._kettle_action_descriptor_enabled(kettle_state != "unavailable"), risk="medium"),
                    ActionDescriptor(id="home.kettle.set_tea_mode", title="Выбрать чай", enabled=self._kettle_action_descriptor_enabled(kettle_state != "unavailable"), risk="medium"),
                    ActionDescriptor(id="home.kettle.stop", title="Остановить", enabled=self._kettle_action_descriptor_enabled(kettle_state != "unavailable"), risk="low"),
                ],
                source=source,
                presentation=ServicePresentation(
                    category="home-device",
                    group="Home infrastructure",
                    overview="quick-control",
                    priority=70,
                    environment="home",
                    freshnessLabel=freshness,
                ),
                data={
                    "stage": kettle_state,
                    "entityId": KETTLE_ENTITY,
                    "authority": "home-assistant",
                    "available": kettle_state != "unavailable" and not stale,
                    "currentTemperature": kettle_attributes.get("current_temperature"),
                    "targetTemperature": kettle_attributes.get("temperature"),
                    "operationMode": kettle_attributes.get("operation_mode"),
                    "availableTeaModes": kettle_attributes.get("operation_list", []),
                    "observedAt": observed.isoformat(),
                    "stale": stale,
                },
            ),
        ]
        services.append(ServiceSnapshot(
            id=LIGHT_STRIP_SERVICE_ID,
            title="Лента в зале",
            enabled=light is not None,
            health=light_health,
            summary="Включена" if light_state == "on" else "Выключена" if light_state == "off" else "Недоступна",
            dataContract="home.light-strip.v1",
            actions=light_actions,
            source=source,
            presentation=ServicePresentation(
                category="home-device", group="Home infrastructure", overview="quick-control",
                priority=75, environment="home", freshnessLabel=freshness,
            ),
            data={
                "entityId": LIGHT_STRIP_ENTITY,
                "state": light_state if light_available else "unavailable",
                "available": light_available and not stale,
                "stale": stale,
                "observedAt": observed.isoformat(),
                "brightness": light_attributes.get("brightness"),
                "hsColor": light_attributes.get("hs_color"),
                "rgbColor": light_attributes.get("rgb_color"),
                "colorTempKelvin": light_attributes.get("color_temp_kelvin"),
                "minColorTempKelvin": light_attributes.get("min_color_temp_kelvin"),
                "maxColorTempKelvin": light_attributes.get("max_color_temp_kelvin"),
                "effect": light_attributes.get("effect"),
                "effects": light_attributes.get("effect_list", []),
                "supportedColorModes": light_attributes.get("supported_color_modes", []),
                "favorites": sorted(self._light_usage.values(), key=lambda item: (-item["count"], -item.get("lastSelectionOrder", 0), -item["lastSelectedAt"]))[:4],
            },
        ))
        target_temperature = _climate_number(
            (climate or {}).get("attributes", {}).get("temperature")
        )
        current_temperature = _climate_number(
            (climate or {}).get("attributes", {}).get("current_temperature")
        )
        climate_attributes = (climate or {}).get("attributes", {})
        hvac_modes = _climate_modes(climate_attributes.get("hvac_modes"), CLIMATE_HVAC_MODES)
        fan_modes = _climate_modes(climate_attributes.get("fan_modes"), CLIMATE_FAN_MODES)
        services.append(
            ServiceSnapshot(
                id="climate-main",
                title="Кондиционер",
                enabled=climate is not None,
                health=climate_health,
                summary=_climate_summary(
                    climate_state,
                    target_temperature,
                ),
                dataContract="home.climate.v1",
                actions=climate_actions,
                source=source,
                presentation=ServicePresentation(
                    category="home-device",
                    group="Home infrastructure",
                    overview="quick-control",
                    priority=95,
                    environment="home",
                    freshnessLabel=freshness,
                ),
                data={
                    "authority": "home-assistant",
                    "state": climate_state,
                    "available": climate_available,
                    "stale": stale,
                    "observedAt": observed.isoformat(),
                    "targetTemperature": target_temperature,
                    "currentTemperature": current_temperature,
                    "minTemperature": _climate_number(climate_attributes.get("min_temp")),
                    "maxTemperature": _climate_number(climate_attributes.get("max_temp")),
                    "temperatureStep": _climate_number(
                        climate_attributes.get("target_temp_step")
                    ),
                    "hvacModes": hvac_modes,
                    "fanMode": climate_attributes.get("fan_mode")
                    if climate_attributes.get("fan_mode") in CLIMATE_FAN_MODES
                    else None,
                    "fanModes": fan_modes,
                    "supportedFeatures": _bounded_int(
                        climate_attributes.get("supported_features"), 0, 4095
                    ),
                },
            )
        )
        psu_mode = _psu_mode(psu1_state, psu2_state)
        services.append(
            ServiceSnapshot(
                id="rog-g703-psu",
                title="Питание ASUS ROG",
                enabled=psu1 is not None or psu2 is not None,
                health=psu_health,
                summary=_psu_summary(psu_mode),
                dataContract="system.rog-g703-psu.v1",
                actions=psu_actions,
                source=source,
                presentation=ServicePresentation(
                    category="system",
                    group="System",
                    overview="none",
                    priority=58,
                    environment="home",
                    freshnessLabel=freshness,
                ),
                data={
                    "authority": "home-assistant",
                    "observedAt": observed.isoformat(),
                    "stale": stale,
                    "preferredPsu": "bp1",
                    "mode": psu_mode,
                    "psu1": {
                        "state": psu1_state,
                        "available": psu1_state in {"on", "off"},
                    },
                    "psu2": {
                        "state": psu2_state,
                        "available": psu2_state in {"on", "off"},
                    },
                },
            )
        )
        return services

    def _climate_action_descriptor_enabled(self, entity_available: bool) -> bool:
        return bool(
            self._settings.writes_enabled
            and self._settings.home_climate_actions_enabled
            and self.mutation_transport_available()
            and entity_available
        )

    def _kettle_action_descriptor_enabled(self, entity_available: bool) -> bool:
        return bool(
            self._settings.writes_enabled
            and self._settings.kettle_actions_enabled
            and self.mutation_transport_available()
            and entity_available
        )

    def _psu_action_descriptor_enabled(self, entity_available: bool) -> bool:
        return bool(
            self._settings.writes_enabled
            and self._settings.rog_g703_psu_actions_enabled
            and self.mutation_transport_available()
            and entity_available
        )

    async def _subscribe_forever(self) -> None:
        delay = 1
        while True:
            try:
                async with websockets.connect(
                    _websocket_url(self._settings.ha_url),
                    open_timeout=10,
                    close_timeout=5,
                ) as socket:
                    hello = json.loads(await socket.recv())
                    if hello.get("type") != "auth_required":
                        raise ValueError("Unexpected Home Assistant WebSocket greeting")
                    await socket.send(
                        json.dumps({"type": "auth", "access_token": self._settings.ha_token})
                    )
                    auth = json.loads(await socket.recv())
                    if auth.get("type") != "auth_ok":
                        raise ValueError("Home Assistant WebSocket authentication failed")
                    await self._subscribe_socket(socket)
                    delay = 1
                    raise ConnectionError("Home Assistant WebSocket closed")
            except asyncio.CancelledError:
                raise
            except Exception:
                await self._mark_websocket_disconnected()
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)

    async def _subscribe_socket(self, socket: Any) -> None:
        """Keep core HA state transport independent from optional voice ingress."""

        await socket.send(json.dumps({
            "id": _STATE_CHANGED_SUBSCRIPTION_ID,
            "type": "subscribe_events",
            "event_type": "state_changed",
        }))
        pre_ack_events: list[dict[str, Any]] = []
        await self._await_subscription_ack(
            socket, _STATE_CHANGED_SUBSCRIPTION_ID, pre_ack_events, required=True,
        )
        await self._mark_websocket_connected()
        try:
            await self.fetch_initial_snapshot()
        except (httpx.HTTPError, ValueError):
            await self._mark_cached_or_unavailable()

        if self._settings.rog_g703_alice_enabled and self._yandex_intent_handler:
            await socket.send(json.dumps({
                "id": _YANDEX_INTENT_SUBSCRIPTION_ID,
                "type": "subscribe_events",
                "event_type": "yandex_intent",
            }))
            subscribed = await self._await_subscription_ack(
                socket, _YANDEX_INTENT_SUBSCRIPTION_ID, pre_ack_events, required=False,
            )
            self._yandex_intent_subscribed = subscribed
            self._yandex_intent_status = "subscribed" if subscribed else self._yandex_failure_status
        else:
            self._yandex_intent_subscribed = False
            self._yandex_intent_status = "disabled"
        self._yandex_scenario_subscribed = False
        scenario_requested = self._yandex_scenario_handler is not None
        if scenario_requested:
            await socket.send(json.dumps({
                "id": _YANDEX_SCENARIO_SUBSCRIPTION_ID,
                "type": "subscribe_events",
                "event_type": "yandex_scenario",
            }))
        self._panel_brightness_subscribed = False
        brightness_requested = self._panel_brightness_handler is not None
        if brightness_requested:
            await socket.send(json.dumps({
                "id": _PANEL_BRIGHTNESS_SUBSCRIPTION_ID,
                "type": "artem_panel/subscribe",
                "event_type": PANEL_BRIGHTNESS_COMMAND_EVENT,
            }))
        self._native_devices_subscribed = False
        native_requested = self._native_devices_handler is not None
        if native_requested:
            await socket.send(json.dumps({
                "id": _NATIVE_DEVICES_SUBSCRIPTION_ID,
                "type": "artem_panel/subscribe",
                "event_type": NATIVE_COMMAND,
            }))
        for message in pre_ack_events:
            await self._handle_websocket_event(message)
        async for raw in socket:
            try:
                message = json.loads(raw)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if (scenario_requested and isinstance(message, dict)
                    and message.get("type") == "result" and message.get("id") == _YANDEX_SCENARIO_SUBSCRIPTION_ID):
                self._yandex_scenario_subscribed = message.get("success") is True
                if not self._yandex_scenario_subscribed:
                    LOGGER.warning("TV voice HA subscription denied")
                continue
            if (brightness_requested and isinstance(message, dict)
                    and message.get("type") == "result" and message.get("id") == _PANEL_BRIGHTNESS_SUBSCRIPTION_ID):
                self._panel_brightness_subscribed = message.get("success") is True
                if not self._panel_brightness_subscribed:
                    LOGGER.warning("Panel brightness HA subscription denied")
                continue
            if (native_requested and isinstance(message, dict)
                    and message.get("type") == "result" and message.get("id") == _NATIVE_DEVICES_SUBSCRIPTION_ID):
                self._native_devices_subscribed = message.get("success") is True
                if not self._native_devices_subscribed:
                    LOGGER.warning("Native Alice device HA subscription denied")
                continue
            await self._handle_websocket_event(message)

    _yandex_failure_status = "subscription_failed"

    async def _await_subscription_ack(
        self, socket: Any, subscription_id: int, pre_ack_events: list[dict[str, Any],], *, required: bool,
    ) -> bool:
        """Await exactly one bounded subscription result without dropping events."""
        while True:
            try:
                message = json.loads(await socket.recv())
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if not isinstance(message, dict):
                continue
            if message.get("type") == "result":
                if message.get("id") != subscription_id:
                    raise ValueError("Unexpected Home Assistant WebSocket result")
                if message.get("success") is not True:
                    if required:
                        raise ValueError("Home Assistant WebSocket subscription failed")
                    self._last_yandex_intent_failure_at = self._clock()
                    error = message.get("error")
                    self._yandex_failure_status = (
                        "unauthorized"
                        if isinstance(error, dict) and error.get("code") == "unauthorized"
                        else "subscription_failed"
                    )
                    return False
                return True
            if message.get("type") == "event":
                if len(pre_ack_events) >= _MAX_PRE_ACK_EVENTS:
                    raise ValueError("Home Assistant WebSocket setup event limit exceeded")
                pre_ack_events.append(message)

    async def _handle_websocket_event(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        event = message.get("event")
        if not isinstance(event, dict):
            return
        event_type = event.get("event_type")
        data = event.get("data")
        if not isinstance(data, dict):
            return
        if event_type == "state_changed":
            entity_id = data.get("entity_id")
            new_state = data.get("new_state")
            if entity_id in WATCHED_ENTITIES and isinstance(new_state, dict):
                await self.apply_state_changed(entity_id, new_state)
            return
        if event_type == "yandex_intent":
            await self._dispatch_yandex_intent(data)
        if (event_type == "yandex_scenario" and message.get("id") == _YANDEX_SCENARIO_SUBSCRIPTION_ID
                and self._yandex_scenario_subscribed and self._yandex_scenario_handler):
            try:
                self._yandex_scenario_handler(event)
            except Exception:
                LOGGER.warning("TV voice HA event handler failed")
        if (event_type == PANEL_BRIGHTNESS_COMMAND_EVENT and message.get("type") == "event"
                and message.get("id") == _PANEL_BRIGHTNESS_SUBSCRIPTION_ID
                and self.panel_brightness_subscribed and self._panel_brightness_handler):
            try:
                self._command_activity["brightnessEvent"] = {"at": _iso(self.command_clock())}
                self._panel_brightness_handler(event)
            except Exception:
                LOGGER.warning("Panel brightness HA event handler failed")

        if (event_type == NATIVE_COMMAND and message.get("type") == "event"
                and message.get("id") == _NATIVE_DEVICES_SUBSCRIPTION_ID
                and self.native_devices_subscribed and self._native_devices_handler):
            self._command_activity["nativeEvent"] = {"at": _iso(self.command_clock())}
            try:
                self._native_devices_handler(event)
            except Exception:
                LOGGER.warning("Native Alice device HA event handler failed")

    async def _dispatch_yandex_intent(self, data: dict[str, Any]) -> None:
        handler = self._yandex_intent_handler
        if handler is None:
            return
        try:
            await handler(dict(data))
        except Exception:
            # Never include owner speech or the raw HA event in logs.
            LOGGER.warning("Yandex intent handler failed")

    async def _watch_staleness(self) -> None:
        was_stale = self._is_stale()
        interval = max(1.0, min(15.0, self._settings.ha_stale_after_seconds / 3))
        while True:
            await asyncio.sleep(interval)
            self._last_poll_at = self._clock()
            try:
                # The WebSocket is the fast path, but a live connection can
                # still miss an individual state_changed event. Reconcile
                # the complete allow-listed snapshot on the existing bounded
                # HA watcher cadence so external controller changes recover
                # without a climate-specific poller.
                try:
                    await self.fetch_initial_snapshot()
                except (httpx.HTTPError, ValueError):
                    if not self._transport_is_live():
                        await self._mark_cached_or_unavailable()
                    self._poll_failed("snapshot")
                else:
                    self._poll_failures = 0
                stale = self._is_stale()
                if stale != was_stale:
                    was_stale = stale
                    await self._notify_change()
            except asyncio.CancelledError:
                raise
            except Exception:
                # A bad sample or a consumer callback must not kill future polls.
                self._poll_failed("iteration")

    def _poll_failed(self, stage: str) -> None:
        self._last_poll_failure_at = self._clock()
        self._poll_failures += 1
        if self._poll_failures == 1:
            LOGGER.warning("HA reconciliation failed (%s); continuing on schedule", stage)

    def _replace_states(self, payload: Iterable[Any]) -> None:
        allowlist = set(WATCHED_ENTITIES)
        next_states = {
            str(item["entity_id"]): _sanitize_state(str(item["entity_id"]), item)
            for item in payload
            if isinstance(item, dict) and item.get("entity_id") in allowlist
        }
        self._record_light_selection(self._states.get(LIGHT_STRIP_ENTITY), next_states.get(LIGHT_STRIP_ENTITY))
        self._states = next_states
        self._observed_at = self._clock()

    def _is_stale(self) -> bool:
        if self._transport_is_live():
            return False
        if not self._states:
            return True
        anchor = (
            self._last_transport_failure_at
            or self._last_successful_rest_at
            or self._observed_at
        )
        if anchor is None:
            return True
        age = (self._clock() - anchor).total_seconds()
        return age > self._settings.ha_stale_after_seconds

    def _transport_is_live(self) -> bool:
        if self._websocket_connected and self._snapshot_confirmed_for_transport:
            return True
        if not self._last_successful_rest_at:
            return False
        if (
            self._last_transport_failure_at
            and self._last_transport_failure_at >= self._last_successful_rest_at
        ):
            return False
        age = (self._clock() - self._last_successful_rest_at).total_seconds()
        return age <= self._settings.ha_stale_after_seconds

    def _current_source(self) -> str:
        if not self._states:
            return "unavailable"
        if self._transport_is_live():
            return "live"
        if self._is_stale():
            return "stale"
        return "cached"

    async def _mark_websocket_connected(self) -> None:
        changed = not self._websocket_connected
        self._websocket_connected = True
        self._last_transport_connected_at = self._clock()
        if self._snapshot_confirmed_for_transport:
            self._source = "live"
        if changed:
            await self._notify_change()

    async def _mark_websocket_disconnected(self) -> None:
        was_connected = self._websocket_connected
        should_record_failure = was_connected or self._source == "live"
        self._websocket_connected = False
        self._yandex_scenario_subscribed = False
        self._panel_brightness_subscribed = False
        self._native_devices_subscribed = False
        self._yandex_intent_subscribed = False
        self._yandex_intent_status = "disabled"
        self._snapshot_confirmed_for_transport = False
        if should_record_failure:
            self._last_transport_failure_at = self._clock()
        await self._mark_cached_or_unavailable(force_notify=was_connected)

    async def _mark_cached_or_unavailable(
        self,
        *,
        force_notify: bool = False,
    ) -> None:
        next_source = "cached" if self._states else "unavailable"
        if self._source != next_source or force_notify:
            self._source = next_source
            await self._notify_change()

    async def _notify_change(self) -> None:
        if self._on_change is not None:
            await self._on_change()

    def _load_cache(self) -> None:
        if not self._settings.state_cache_path:
            return
        path = Path(self._settings.state_cache_path)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            self._states = {
                entity: _sanitize_state(entity, state)
                for entity, state in payload.get("states", {}).items()
                if entity in WATCHED_ENTITIES and isinstance(state, dict)
            }
            self._light_usage = {
                key: value for key, value in payload.get("lightUsage", {}).items()
                if isinstance(key, str) and isinstance(value, dict)
                and isinstance(value.get("count"), int) and value["count"] > 0
                and isinstance(value.get("lastSelectedAt"), (int, float))
            }
            self._light_selection_sequence = max(
                (value.get("lastSelectionOrder", 0) for value in self._light_usage.values()
                 if isinstance(value.get("lastSelectionOrder", 0), int)), default=0
            )
            self._observed_at = datetime.fromisoformat(payload["observedAt"])
            self._cache_observed_at = self._observed_at
            self._source = "cached" if self._states else "unavailable"
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            self._states = {}
            self._observed_at = None

    async def _save_cache(self) -> None:
        if not self._settings.state_cache_path or not self._observed_at:
            return
        path = Path(self._settings.state_cache_path)
        self._cache_generation += 1
        generation = self._cache_generation
        observed = self._observed_at
        # Freeze the allow-listed snapshot before yielding to a concurrent WS/REST update.
        try:
            data = json.dumps({
                "observedAt": observed.isoformat(),
                "states": self._states,
                "lightUsage": self._light_usage,
            }, ensure_ascii=False)
            for attempt in range(len(_CACHE_RETRY_DELAYS) + 1):
                if generation != self._cache_generation:
                    return
                try:
                    await asyncio.to_thread(self._write_cache, path, data, generation)
                    break
                except OSError as exc:
                    locked = isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (5, 32, 33)
                    if not locked or attempt == len(_CACHE_RETRY_DELAYS):
                        raise
                    self._cache_retries += 1
                    await asyncio.sleep(_CACHE_RETRY_DELAYS[attempt])
        except (OSError, ValueError, TypeError) as exc:
            if generation != self._cache_generation:
                return
            self._cache_failure_at = self._clock()
            self._cache_failures += 1
            code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
            self._cache_error = f"io_{code}" if isinstance(code, int) else "write_failed"
            if self._cache_failures == 1:
                LOGGER.warning("HA state cache save failed (%s); polling continues", self._cache_error)
            return
        if generation == self._cache_generation:
            if self._cache_failures:
                LOGGER.info("HA state cache recovered")
            self._cache_failures = 0
            self._cache_saved_at = self._clock()
            self._cache_observed_at = observed

    def _write_cache(self, path: Path, data: str, generation: int) -> None:
        # Cancellation cannot stop a worker thread. Keep serialization in the worker
        # so even a cancelled writer cannot replace a newer snapshot after it commits.
        with self._cache_writer:
            if generation != self._cache_generation:
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            file = tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False,
            )
            temporary = Path(file.name)
            committed = False
            try:
                with file:
                    file.write(data)
                if generation == self._cache_generation:
                    temporary.replace(path)
                    committed = True
            finally:
                if not committed:
                    temporary.unlink(missing_ok=True)

    def _record_light_selection(self, old: Dict[str, Any] | None, new: Dict[str, Any] | None) -> None:
        if not old or not new or new.get("state") != "on":
            return
        selected = _light_selection(new)
        if selected is None or (old.get("state") == "on" and _light_selection(old) == selected):
            return
        key = selected["key"]
        previous = self._light_usage.get(key, {})
        self._light_selection_sequence += 1
        self._light_usage[key] = {
            **selected,
            "count": previous.get("count", 0) + 1,
            "lastSelectedAt": self._clock().timestamp(),
            "lastSelectionOrder": self._light_selection_sequence,
        }


def _websocket_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    return urlunparse((scheme, parsed.netloc, "/api/websocket", "", "", ""))


def _sanitize_state(entity_id: str, state: Dict[str, Any]) -> Dict[str, Any]:
    attributes: Dict[str, Any] = {}
    raw_attributes = state.get("attributes")
    if not isinstance(raw_attributes, dict):
        raw_attributes = {}
    raw_state = state.get("state")
    if entity_id == LIGHT_STRIP_ENTITY:
        hs = raw_attributes.get("hs_color")
        rgb = raw_attributes.get("rgb_color")
        effects = raw_attributes.get("effect_list")
        modes = raw_attributes.get("supported_color_modes")
        effect = raw_attributes.get("effect")
        return {
            "entity_id": entity_id,
            "state": raw_state if raw_state in {"on", "off", "unknown", "unavailable"} else "unknown",
            "last_changed": state.get("last_changed"),
            "last_updated": state.get("last_updated"),
            "attributes": {
                "brightness": _bounded_int(raw_attributes.get("brightness"), 1, 255),
                "hs_color": [round(float(hs[0])), round(float(hs[1]))]
                if isinstance(hs, (list, tuple)) and len(hs) == 2
                and all(isinstance(v, (int, float)) and math.isfinite(v) for v in hs)
                and 0 <= hs[0] <= 360 and 0 <= hs[1] <= 100 else None,
                "rgb_color": list(rgb) if isinstance(rgb, (list, tuple)) and len(rgb) == 3
                and all(type(v) is int and 0 <= v <= 255 for v in rgb) else None,
                "color_temp_kelvin": _bounded_int(raw_attributes.get("color_temp_kelvin"), 2000, 10000),
                "min_color_temp_kelvin": _bounded_int(raw_attributes.get("min_color_temp_kelvin"), 2000, 10000),
                "max_color_temp_kelvin": _bounded_int(raw_attributes.get("max_color_temp_kelvin"), 2000, 10000),
                "effect": effect if isinstance(effect, str) and len(effect) <= 64 else None,
                "effect_list": [item for item in effects[:64] if isinstance(item, str) and len(item) <= 64]
                if isinstance(effects, list) else [],
                "supported_color_modes": [item for item in modes if isinstance(item, str) and item in {"hs", "color_temp", "brightness", "onoff"}]
                if isinstance(modes, list) else [],
            },
        }
    if entity_id == KETTLE_ENTITY:
        normalized_state = raw_state if raw_state in KETTLE_MODES or raw_state in {"unknown", "unavailable"} else "unknown"
        mode = raw_attributes.get("operation_mode")
        return {
            "entity_id": entity_id,
            "state": normalized_state,
            "last_changed": state.get("last_changed"),
            "last_updated": state.get("last_updated"),
            "attributes": {
                "current_temperature": _kettle_number(raw_attributes.get("current_temperature")),
                "temperature": _kettle_number(raw_attributes.get("temperature")),
                "operation_mode": mode if mode in KETTLE_MODES else None,
                "operation_list": [item for item in KETTLE_TEA_MODES if item in raw_attributes.get("operation_list", [])] if isinstance(raw_attributes.get("operation_list"), list) else [],
            },
        }
    if entity_id == CLIMATE_ENTITY:
        normalized_state = (
            raw_state
            if raw_state in CLIMATE_HVAC_MODES or raw_state in {"unknown", "unavailable"}
            else "unknown"
        )
        hvac_modes = _climate_modes(raw_attributes.get("hvac_modes"), CLIMATE_HVAC_MODES)
        fan_modes = _climate_modes(raw_attributes.get("fan_modes"), CLIMATE_FAN_MODES)
        attributes = {
            "hvac_modes": hvac_modes,
            "min_temp": _bounded_int(raw_attributes.get("min_temp"), 16, 32),
            "max_temp": _bounded_int(raw_attributes.get("max_temp"), 16, 32),
            "target_temp_step": _bounded_int(
                raw_attributes.get("target_temp_step"), 1, 1
            ),
            "fan_modes": fan_modes,
            "current_temperature": _climate_number(
                raw_attributes.get("current_temperature"), allow_none=True
            ),
            "temperature": _bounded_int(raw_attributes.get("temperature"), 16, 32),
            "fan_mode": (
                raw_attributes.get("fan_mode")
                if raw_attributes.get("fan_mode") in CLIMATE_FAN_MODES
                else None
            ),
            "supported_features": _bounded_int(
                raw_attributes.get("supported_features"), 0, 4095
            ),
        }
        attributes = {
            key: value
            for key, value in attributes.items()
            if value is not None or key == "current_temperature"
        }
        return {
            "entity_id": entity_id,
            "state": normalized_state,
            "last_changed": state.get("last_changed"),
            "last_updated": state.get("last_updated"),
            "attributes": attributes,
        }
    if entity_id in {PSU_1_ENTITY, PSU_2_ENTITY}:
        normalized_state = (
            raw_state
            if raw_state in {"on", "off", "unknown", "unavailable"}
            else "unknown"
        )
        return {
            "entity_id": entity_id,
            "state": normalized_state,
            "last_changed": state.get("last_changed"),
            "last_updated": state.get("last_updated"),
            "attributes": {},
        }
    if entity_id == LAST_ON_ENTITY:
        timestamp = raw_attributes.get("timestamp")
        if isinstance(timestamp, (int, float)) and math.isfinite(float(timestamp)):
            attributes["timestamp"] = timestamp
    return {
        "entity_id": entity_id,
        "state": state.get("state"),
        "last_changed": state.get("last_changed"),
        "last_updated": state.get("last_updated"),
        "attributes": attributes,
    }


def _light_selection(state: Dict[str, Any]) -> Dict[str, Any] | None:
    attributes = state.get("attributes", {})
    effect = attributes.get("effect")
    if effect:
        return {"key": f"effect:{effect}", "effect": effect, "hsColor": None, "colorTempKelvin": None}
    kelvin = attributes.get("color_temp_kelvin")
    if isinstance(kelvin, int):
        return {"key": f"temperature:{kelvin}", "effect": None, "hsColor": None, "colorTempKelvin": kelvin}
    hs = attributes.get("hs_color")
    if isinstance(hs, list) and len(hs) == 2:
        return {"key": f"hs:{hs[0]}:{hs[1]}", "effect": None, "hsColor": hs, "colorTempKelvin": None}
    return None


def _climate_modes(value: Any, allowed: tuple[str, ...]) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item in allowed]


def _kettle_number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0 or number > 120:
        return None
    return int(number) if number.is_integer() else number


def _bounded_int(value: Any, minimum: int, maximum: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    if not math.isfinite(numeric) or not numeric.is_integer():
        return None
    integer = int(numeric)
    if integer < minimum or integer > maximum:
        return None
    return integer


def _climate_number(value: Any, *, allow_none: bool = False) -> int | float | None:
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < -50 or numeric > 80:
        return None
    return int(numeric) if numeric.is_integer() else numeric


def _climate_state(state: Optional[Dict[str, Any]]) -> str:
    value = (state or {}).get("state")
    if value in CLIMATE_HVAC_MODES:
        return value
    return "unavailable"


def _climate_summary(state: str, target_temperature: int | float | None) -> str:
    labels = {
        "off": "Выключен",
        "cool": "Охлаждение",
        "heat": "Обогрев",
        "fan_only": "Вентиляция",
        "dry": "Осушение",
        "auto": "Авто",
    }
    label = labels.get(state, "Состояние неизвестно")
    return f"{label} · {target_temperature:g} °C" if target_temperature is not None else label


def _psu_state(state: Optional[Dict[str, Any]]) -> str:
    value = (state or {}).get("state")
    return value if value in {"on", "off"} else "unavailable"


def _psu_mode(psu1_state: str, psu2_state: str) -> str:
    if psu1_state == "on" and psu2_state == "on":
        return "full"
    if psu1_state == "on" and psu2_state == "off":
        return "normal"
    if psu1_state == "off" and psu2_state == "on":
        return "secondary_only"
    if psu1_state == "off" and psu2_state == "off":
        return "off"
    return "unavailable"


def _psu_summary(mode: str) -> str:
    return {
        "full": "Полная мощность · 2 БП",
        "normal": "Обычная мощность · БП 1",
        "secondary_only": "Один БП · БП 2",
        "off": "Оба БП выключены",
        "unavailable": "Состояние питания неизвестно",
    }[mode]


def _minutes_to_seconds(state: Optional[Dict[str, Any]]) -> Optional[int]:
    try:
        minutes = float((state or {})["state"])
    except (KeyError, TypeError, ValueError):
        return None
    if minutes <= 0:
        return None
    return int(minutes * 60)


def _state_minutes(state: Optional[Dict[str, Any]]) -> Optional[int]:
    seconds = _minutes_to_seconds(state)
    return seconds // 60 if seconds is not None else None


def _valid_datetime_state(state: Optional[Dict[str, Any]]) -> Optional[str]:
    timestamp = (state or {}).get("attributes", {}).get("timestamp")
    if isinstance(timestamp, (int, float)) and timestamp > 0:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()
    value = str((state or {}).get("state", ""))
    if not value or value in {"unknown", "unavailable", "1970-01-01 00:00:00"}:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat()


def _timing_revision(
    warmup: Optional[Dict[str, Any]],
    long_running: Optional[Dict[str, Any]],
) -> Optional[str]:
    if not warmup or not long_running:
        return None
    return "|".join(
        str(value)
        for value in (
            warmup.get("state"),
            long_running.get("state"),
            warmup.get("last_updated"),
            long_running.get("last_updated"),
        )
    )


def _kettle_state(state: Optional[Dict[str, Any]]) -> str:
    value = (state or {}).get("state")
    mode = (state or {}).get("attributes", {}).get("operation_mode")
    if value in {"unknown", "unavailable", None} or (value not in KETTLE_MODES):
        return "unavailable"
    if mode not in KETTLE_MODES:
        return "unavailable"
    if value == "off" and mode == "off":
        return "off"
    if value != "off" and mode != "off":
        return "on"
    return "unavailable"


def _coffee_summary(state: str, timing_available: bool) -> str:
    if state == "off":
        return "Выключена"
    if state == "on" and timing_available:
        return "Включена; timing policy получена из Home Assistant"
    if state == "on":
        return "Включена; timing policy недоступна"
    if state == "stale":
        return "Состояние Home Assistant устарело"
    return "Home Assistant entity недоступна"


def _freshness_label(
    observed_at: datetime,
    *,
    now: datetime | None = None,
) -> str:
    seconds = max(
        0,
        int(((now or datetime.now(timezone.utc)) - observed_at).total_seconds()),
    )
    return "только что" if seconds < 10 else f"{seconds} сек назад"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
