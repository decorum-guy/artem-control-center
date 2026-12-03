"""Single-owner BLE transport for the verified ELK-BLEDDM profile."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .access_policy import AccessPolicyStore
from .contracts import ServicePresentation, ServiceSnapshot

SERVICE_ID = "bedroom-ble-light-strip"
SUFFIX = "-0000-1000-8000-00805f9b34fb"
SERVICE, WRITE, NOTIFY = ("0000" + short + SUFFIX for short in ("fff0", "fff3", "fff4"))
ADDRESS = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")
COLORS = {
    "red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "yellow": (255, 220, 0),
    "purple": (138, 0, 192), "pink": (255, 0, 83), "sky": (60, 156, 255), "sea": (100, 255, 222),
    "white": (255, 56, 139), "lime": (150, 255, 0),
}
POWER = {"on": bytes.fromhex("7e 04 04 f0 00 01 ff 00 ef"), "off": bytes.fromhex("7e 04 04 00 00 00 ff 00 ef")}
SCAN_SECONDS = 4
ATTEMPT_SECONDS = 14
RETRY_SECONDS = 5
HEALTHY_PROBE_SECONDS = 120
MAX_RETRY_SECONDS = 300


class StripNotAdvertising(OSError):
    """The configured controller did not advertise in the scan window."""


class UnexpectedProfile(OSError):
    """The pinned device did not expose its verified write characteristic."""


class DeliveryUncertain(Exception):
    """The write was started and must never be replayed."""


class BleStripCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["on", "off", "color", "brightness"]
    color: str | None = None
    percent: int | None = Field(default=None, strict=True, ge=1, le=100)

    @model_validator(mode="after")
    def validate_parameters(self):
        if self.operation == "color":
            if self.color not in COLORS:
                raise ValueError("Unknown color preset")
        elif self.color is not None:
            raise ValueError("Unexpected color preset")
        if (self.operation == "brightness") != (self.percent is not None):
            raise ValueError("Brightness requires a percentage")
        return self

    @property
    def capability(self) -> str:
        action = f"power_{self.operation}" if self.operation in POWER else f"set_{self.operation}"
        return f"home.light_strip.{action}"

    def packet(self) -> bytes:
        if self.operation in POWER:
            return POWER[self.operation]
        if self.color is not None:
            return bytes((126, 0, 5, 3, *COLORS[self.color], 0, 239))
        assert self.percent is not None
        return bytes((126, 4, 1, self.percent, 255, 0, 255, 0, 239))


async def exchange(address: str, packet: bytes | None, before_write: Callable[[], None]) -> None:
    from bleak import BleakClient, BleakScanner

    def matches(device, advertisement) -> bool:
        name = advertisement.local_name or device.name or ""
        return device.address.upper() == address and name.strip().upper() == "ELK-BLEDDM"

    attempted_write = False
    try:
        async with asyncio.timeout(ATTEMPT_SECONDS):
            device = await BleakScanner.find_device_by_filter(matches, timeout=SCAN_SECONDS)
            if device is None:
                raise StripNotAdvertising
            if packet is None:
                # Presence only. Opening GATT repeatedly for monitoring churns the Windows BLE stack.
                return
            async with BleakClient(device, timeout=8) as client:
                service = client.services.get_service(SERVICE)
                writer = service.get_characteristic(WRITE) if service else None
                reader = service.get_characteristic(NOTIFY) if service else None
                if writer is None or "write-without-response" not in writer.properties or reader is None:
                    raise UnexpectedProfile
                if packet is not None:
                    before_write()
                    attempted_write = True
                    await client.write_gatt_char(writer, packet, response=False)
                    await asyncio.sleep(0.35)
    except Exception as exc:
        if attempted_write:
            raise DeliveryUncertain from exc
        raise


class BleStripManager:
    def __init__(self, address: str, *, transport=exchange):
        if not ADDRESS.fullmatch(address):
            raise ValueError("A verified Windows BLE address is required")
        self.address = address.upper()
        self.transport = transport
        self.lock = asyncio.Lock()
        self.changed: Callable[[], Awaitable[object]] | None = None
        self.available = False
        self.checked_at: str | None = None
        self.last_error: str | None = None
        self.failures = 0
        self._probe: asyncio.Task | None = None
        self._wake = asyncio.Event()
        self._next_probe_at = 0.0

    def start(self) -> None:
        if self._probe is None:
            self._probe = asyncio.create_task(self._watch(), name="ble-strip-link")

    async def close(self) -> None:
        if self._probe is not None:
            self._probe.cancel()
            await asyncio.gather(self._probe, return_exceptions=True)
            self._probe = None

    async def _link(self, available: bool, error: Exception | None = None, *, probe=False) -> None:
        now = datetime.now(timezone.utc)
        recent = self.checked_at and (now - datetime.fromisoformat(self.checked_at)).total_seconds() <= HEALTHY_PROBE_SECONDS + 25
        # A single missed advertisement between radio windows does not prove a disconnect.
        missed_once = not available and probe and isinstance(error, StripNotAdvertising) and not self.failures and recent
        self.available = bool(available or missed_once)
        self.failures = 0 if available else min(12, self.failures + 1)
        self.last_error = (None if available else "ble_not_advertising" if isinstance(error, StripNotAdvertising)
                           else "ble_profile_mismatch" if isinstance(error, UnexpectedProfile)
                           else "ble_write_uncertain" if isinstance(error, DeliveryUncertain) else "ble_link_failed")
        if available:
            self.checked_at = now.isoformat()
        if self.changed:
            await self.changed()

    async def _watch(self) -> None:
        clock = asyncio.get_running_loop().time
        while True:
            async with self.lock:
                self._wake.clear()
                if clock() >= self._next_probe_at:
                    try:
                        await self.transport(self.address, None, lambda: None)
                    except Exception as exc:
                        await self._link(False, exc, probe=True)
                    else:
                        await self._link(True)
                    delay = HEALTHY_PROBE_SECONDS if not self.failures else min(MAX_RETRY_SECONDS, RETRY_SECONDS * 2 ** (self.failures - 1))
                    self._next_probe_at = clock() + delay
                delay = max(0.0, self._next_probe_at - clock())
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=delay)
            except TimeoutError:
                pass

    async def command(self, command: BleStripCommand, allow: Callable[[bool], None]) -> dict:
        allow(self.lock.locked())
        async with self.lock:
            try:
                await self.transport(self.address, command.packet(), lambda: allow(False))
            except HTTPException:
                raise
            except Exception as exc:
                self._next_probe_at = asyncio.get_running_loop().time() + RETRY_SECONDS
                await self._link(False, exc)
                self._wake.set()
                raise
            await self._link(True)
        return {"outcome": "write_completed", "physicalState": "unknown",
                "requested": command.model_dump(exclude_none=True)}

    def snapshot(self) -> ServiceSnapshot:
        summary = "Лента доступна по Bluetooth" if self.available else {
            "ble_not_advertising": "Samsung пока не видит Bluetooth-сигнал ленты. Поиск повторится автоматически.",
            "ble_profile_mismatch": "Лента обнаружена, но её профиль Bluetooth не поддерживает управление.",
            "ble_link_failed": "Samsung не установил Bluetooth-соединение с лентой.",
            "ble_write_uncertain": "Подтверждения отправки команды по Bluetooth нет.",
        }.get(self.last_error, "Samsung ищет ленту по Bluetooth")
        recently_seen = self.available and self.failures > 0
        first_scan_pending = self.checked_at is None and self.last_error is None
        if recently_seen:
            summary = "Лента недавно была на связи. Samsung проверяет Bluetooth-сигнал."
        return ServiceSnapshot(
            id=SERVICE_ID, title="Лента в спальне", dataContract="home.light-strip.v1",
            health="healthy" if self.available else "stale" if first_scan_pending else "offline",
            source="cached" if recently_seen else "live" if self.available else "unavailable",
            summary=summary,
            presentation=ServicePresentation(category="home-device", group="Home infrastructure",
                                             overview="quick-control", priority=75, environment="home"),
            data={"provider": "ble", "available": self.available, "state": "unknown", "lastError": self.last_error,
                  "observedAt": self.checked_at, "initialHealthCheckPending": first_scan_pending},
        )


def build_ble_strip_router(manager: BleStripManager, load_policy: Callable[[], AccessPolicyStore],
                           write_enabled: Callable[[], bool]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/ble-strip")

    @router.post("/action")
    async def action(command: BleStripCommand, request: Request):
        origin = request.headers.get("origin")
        host = request.headers.get("host")
        if (request.client is None or request.client.host not in {"127.0.0.1", "::1"}
                or request.headers.get("x-panel-intent") != "ble-strip"
                or origin is None
                or origin not in {f"http://{host}", f"https://{host}"}
                or not re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]+)?", host or "")):
            raise HTTPException(403, "loopback_origin_required")

        def allow(busy: bool) -> None:
            load_policy().require(command.capability, gate_enabled=write_enabled(), busy=busy)

        try:
            result = await manager.command(command, allow)
        except HTTPException:
            raise
        except DeliveryUncertain as exc:
            load_policy().audit_capability(command.capability, result="delivery_uncertain")
            raise HTTPException(503, "delivery_uncertain") from exc
        except Exception as exc:
            load_policy().audit_capability(command.capability, result="ble_unavailable")
            raise HTTPException(503, "ble_unavailable") from exc
        load_policy().audit_capability(command.capability, result="write_completed")
        return result

    return router
