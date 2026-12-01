from __future__ import annotations

import asyncio
import inspect
import ipaddress
import json
import os
import re
import shutil
import socket
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal, Protocol

import httpx
from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict

from .access_policy import CAPABILITIES, AccessPolicyStore
from .contracts import ActionDescriptor, ServiceSnapshot
from .settings import IntegrationSettings

ROG_G703_TARGET_ID = "rog_g703gi"
ROG_G703_WAKE_ACTION = "system.rog_g703.wake"
ROG_G703_HIBERNATE_ACTION = "system.rog_g703.hibernate"
ROG_G703_SLEEP_ACTION = "system.rog_g703.sleep"

RogActionId = Literal[
    ROG_G703_WAKE_ACTION,
    ROG_G703_HIBERNATE_ACTION,
    ROG_G703_SLEEP_ACTION,
]
RogDeviceStatus = Literal[
    "online",
    "offline",
    "waking",
    "sleeping",
    "hibernating",
    "unavailable",
]
RogActionStatus = Literal[
    "requested",
    "waking",
    "verifying",
    "online",
    "wake_timeout",
    "sleeping",
    "hibernating",
    "offline",
    "failed",
]

CAPABILITIES.setdefault(ROG_G703_WAKE_ACTION, "standard")
CAPABILITIES.setdefault(ROG_G703_HIBERNATE_ACTION, "standard")
CAPABILITIES.setdefault(ROG_G703_SLEEP_ACTION, "standard")

_MAC_SEPARATOR_PATTERN = re.compile(r"[-:.]")
_SAFE_ERROR_CODES = {
    "companion_health_failed",
    "companion_hibernate_failed",
    "companion_sleep_failed",
    "companion_response_too_large",
    "hibernate_timeout",
    "health_unreachable",
    "health_unreachable_persistent",
    "invalid_companion_response",
    "rog_g703_not_configured",
    "ssh_action_rejected",
    "ssh_client_unavailable",
    "ssh_identity_file_missing",
    "ssh_invalid_response",
    "ssh_known_hosts_file_missing",
    "ssh_output_too_large",
    "ssh_timeout",
    "ssh_transport_failed",
    "sleep_timeout",
    "wake_timeout",
    "wol_send_failed",
}
ROG_INCIDENT_ERROR_CODES = (_SAFE_ERROR_CODES - {"health_unreachable"}) | {"action_failed"}
OFFLINE_CONFIRMATIONS = 2


def parse_mac(value: str) -> bytes:
    """Parse the configured MAC without accepting browser-provided values."""

    compact = _MAC_SEPARATOR_PATTERN.sub("", value.strip())
    if not re.fullmatch(r"[0-9a-fA-F]{12}", compact):
        raise ValueError("invalid_rog_g703_mac")
    parsed = bytes.fromhex(compact)
    if parsed == b"\x00" * 6 or parsed[0] & 1:
        raise ValueError("invalid_rog_g703_mac")
    return parsed


def build_magic_packet(mac: str | bytes) -> bytes:
    mac_bytes = parse_mac(mac) if isinstance(mac, str) else mac
    if len(mac_bytes) != 6 or mac_bytes == b"\x00" * 6 or mac_bytes[0] & 1:
        raise ValueError("invalid_rog_g703_mac")
    return b"\xff" * 6 + mac_bytes * 16


class WakeOnLanSender:
    """The only UDP sender used by the ROG integration."""

    def __init__(
        self,
        *,
        mac: bytes,
        broadcast_address: str,
        broadcast_interface: str,
        repeats: int,
        port: int = 9,
    ) -> None:
        self.packet = build_magic_packet(mac)
        self.broadcast_address = str(ipaddress.IPv4Address(broadcast_address))
        self.broadcast_interface = broadcast_interface
        self.repeats = min(3, max(1, repeats))
        self.port = port

    def send(self) -> int:
        sent = 0
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            if self.broadcast_interface:
                connection.bind((self.broadcast_interface, 0))
            for _ in range(self.repeats):
                connection.sendto(self.packet, (self.broadcast_address, self.port))
                sent += 1
        return sent


class RogPowerBackend(Protocol):
    """One selected, server-owned power backend for the fixed ROG actions."""

    async def health(self) -> bool: ...

    async def hibernate(self) -> None: ...

    async def sleep(self) -> None: ...

    def is_configured(self) -> bool: ...


class RogPowerBackendError(RuntimeError):
    def __init__(self, code: str, *, unreachable: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.unreachable = unreachable


class CompanionRequestError(RogPowerBackendError):
    """Compatibility name for the existing HTTP companion error contract."""


async def _read_bounded_response(response: httpx.Response, limit: int) -> bytes:
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body.extend(chunk)
        if len(body) > limit:
            raise CompanionRequestError("companion_response_too_large")
    return bytes(body)


class HttpRogCompanion:
    """Fixed-origin, fixed-route client for the ASUS companion."""

    def __init__(
        self,
        settings: IntegrationSettings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = settings.rog_g703_companion_base_url
        self.secret = settings.rog_g703_companion_secret
        self.timeout = settings.rog_g703_http_timeout_seconds
        self.response_limit = settings.rog_g703_response_limit_bytes
        self.transport = transport

    def is_configured(self) -> bool:
        return bool(self.base_url and self.secret)

    async def health(self) -> bool:
        payload = await self._request("GET", "/health", expected_status=200)
        if payload.get("ok") is not True or payload.get("status") != "online":
            raise CompanionRequestError("invalid_companion_response")
        return True

    async def hibernate(self) -> None:
        payload = await self._request(
            "POST",
            "/hibernate",
            expected_status=202,
            failure_code="companion_hibernate_failed",
        )
        if payload.get("accepted") is not True or payload.get("operation") != "hibernate":
            raise CompanionRequestError("companion_hibernate_failed")

    async def sleep(self) -> None:
        payload = await self._request(
            "POST",
            "/sleep",
            expected_status=202,
            failure_code="companion_sleep_failed",
        )
        if payload.get("accepted") is not True or payload.get("operation") != "sleep":
            raise CompanionRequestError("companion_sleep_failed")

    async def _request(
        self,
        method: Literal["GET", "POST"],
        path: Literal["/health", "/hibernate", "/sleep"],
        *,
        expected_status: int,
        failure_code: str | None = None,
    ) -> dict[str, Any]:
        # The origin and the two paths are constants. No browser input reaches
        # this client, and redirects are deliberately not followed.
        headers = {"Authorization": f"Bearer {self.secret}"}
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                follow_redirects=False,
                limits=httpx.Limits(max_connections=1, max_keepalive_connections=0),
                transport=self.transport,
            ) as client:
                async with client.stream(method, path, headers=headers) as response:
                    body = await _read_bounded_response(response, self.response_limit)
                    if response.status_code != expected_status:
                        raise CompanionRequestError(
                            "companion_health_failed" if method == "GET" else failure_code or "companion_request_failed"
                        )
        except CompanionRequestError:
            raise
        except (httpx.TimeoutException, httpx.NetworkError, OSError, TimeoutError) as exc:
            del exc
            raise CompanionRequestError("companion_unreachable", unreachable=True) from None
        except httpx.HTTPError as exc:
            del exc
            raise CompanionRequestError(
                "companion_health_failed" if method == "GET" else failure_code or "companion_request_failed"
            ) from None

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            del exc
            raise CompanionRequestError("invalid_companion_response") from None
        if not isinstance(payload, dict):
            raise CompanionRequestError("invalid_companion_response")
        return payload


SshRogOperation = Literal["health", "sleep", "hibernate"]
_SSH_OPERATIONS = frozenset({"health", "sleep", "hibernate"})
ROG_G703_SSH_HELPER_PATH = (
    "C:/ProgramData/ArtemControlCenter/RogG703Ssh/rog-g703-ssh-helper.ps1"
)
_SSH_HOSTNAME_PATTERN = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)"
    r"(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*$"
)
_SSH_USER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class SshRogPowerBackend:
    """Pinned-key SSH implementation of the fixed ROG power backend.

    All connection data is loaded from server-owned settings.  The remote
    command consists solely of the repository-owned helper and one fixed
    allow-listed operation; browser input never reaches this subprocess.
    """

    def __init__(
        self,
        settings: IntegrationSettings,
        *,
        executable_finder: Callable[[str], str | None] | None = None,
    ) -> None:
        self.host = settings.rog_g703_ssh_host
        self.user = settings.rog_g703_ssh_user
        self.port = settings.rog_g703_ssh_port
        self.identity_file = settings.rog_g703_ssh_identity_file
        self.known_hosts_file = settings.rog_g703_ssh_known_hosts_file
        self.connect_timeout = settings.rog_g703_ssh_connect_timeout_seconds
        self.command_timeout = settings.rog_g703_ssh_command_timeout_seconds
        self.output_limit = settings.rog_g703_ssh_output_limit_bytes
        self._executable_finder = executable_finder or shutil.which

    def is_configured(self) -> bool:
        return bool(
            _valid_ssh_host(self.host)
            and _SSH_USER_PATTERN.fullmatch(self.user)
            and 1 <= self.port <= 65535
            and self.identity_file
            and self.known_hosts_file
            and not _contains_control_character(self.identity_file)
            and not _contains_control_character(self.known_hosts_file)
            and Path(self.identity_file).is_file()
            and Path(self.known_hosts_file).is_file()
        )

    async def health(self) -> bool:
        payload = await self._run("health")
        if set(payload) != {"schemaVersion", "ok", "status"}:
            raise RogPowerBackendError("ssh_invalid_response")
        if (
            payload.get("schemaVersion") != 1
            or payload.get("ok") is not True
            or payload.get("status") != "online"
        ):
            raise RogPowerBackendError("ssh_invalid_response")
        return True

    async def hibernate(self) -> None:
        await self._accepted("hibernate")

    async def sleep(self) -> None:
        await self._accepted("sleep")

    async def _accepted(self, operation: Literal["sleep", "hibernate"]) -> None:
        payload = await self._run(operation)
        if set(payload) != {"schemaVersion", "accepted", "operation"}:
            raise RogPowerBackendError("ssh_action_rejected")
        if (
            payload.get("schemaVersion") != 1
            or payload.get("accepted") is not True
            or payload.get("operation") != operation
        ):
            raise RogPowerBackendError("ssh_action_rejected")

    async def _run(self, operation: SshRogOperation | str) -> dict[str, Any]:
        if operation not in _SSH_OPERATIONS:
            raise RogPowerBackendError("ssh_action_rejected")
        executable = self._runtime_executable()
        self._validate_runtime_files()
        argv = self._argv(executable, operation)
        try:
            process = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError:
            raise RogPowerBackendError("ssh_client_unavailable") from None
        except (OSError, ValueError):
            raise RogPowerBackendError("ssh_transport_failed", unreachable=True) from None

        stdout_task = asyncio.create_task(
            _read_limited_stream(process.stdout, self.output_limit)
        )
        stderr_task = asyncio.create_task(
            _read_limited_stream(process.stderr, self.output_limit)
        )
        wait_task = asyncio.create_task(process.wait())
        tasks = (stdout_task, stderr_task, wait_task)
        try:
            stdout, stderr, returncode = await asyncio.wait_for(
                asyncio.gather(*tasks),
                timeout=self.command_timeout,
            )
        except asyncio.TimeoutError:
            await _kill_and_reap(process, tasks)
            raise RogPowerBackendError("ssh_timeout", unreachable=True) from None
        except RogPowerBackendError:
            await _kill_and_reap(process, tasks)
            raise
        except (OSError, ValueError):
            await _kill_and_reap(process, tasks)
            raise RogPowerBackendError("ssh_transport_failed", unreachable=True) from None

        if len(stdout) > self.output_limit or len(stderr) > self.output_limit:
            raise RogPowerBackendError("ssh_output_too_large")
        if returncode != 0:
            raise RogPowerBackendError("ssh_transport_failed", unreachable=True)
        try:
            payload = json.loads(stdout.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RogPowerBackendError("ssh_invalid_response") from None
        if not isinstance(payload, dict):
            raise RogPowerBackendError("ssh_invalid_response")
        return payload

    def _runtime_executable(self) -> str:
        executable = self._executable_finder("ssh")
        if not executable:
            raise RogPowerBackendError("ssh_client_unavailable")
        return executable

    def _validate_runtime_files(self) -> None:
        if not _valid_ssh_host(self.host) or not _SSH_USER_PATTERN.fullmatch(self.user):
            raise RogPowerBackendError("ssh_transport_failed")
        if not 1 <= self.port <= 65535:
            raise RogPowerBackendError("ssh_transport_failed")
        if _contains_control_character(self.identity_file) or _contains_control_character(
            self.known_hosts_file
        ):
            raise RogPowerBackendError("ssh_transport_failed")
        if not Path(self.identity_file).is_file():
            raise RogPowerBackendError("ssh_identity_file_missing")
        if not Path(self.known_hosts_file).is_file():
            raise RogPowerBackendError("ssh_known_hosts_file_missing")

    def _argv(
        self,
        executable: str,
        operation: SshRogOperation | str,
    ) -> tuple[str, ...]:
        if operation not in _SSH_OPERATIONS:
            raise RogPowerBackendError("ssh_action_rejected")
        destination = f"{self.user}@{self.host}"
        return (
            executable,
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={self.known_hosts_file}",
            "-o",
            f"GlobalKnownHostsFile={os.devnull}",
            "-o",
            f"ConnectTimeout={self.connect_timeout}",
            "-o",
            "ConnectionAttempts=1",
            "-o",
            "NumberOfPasswordPrompts=0",
            "-o",
            "PasswordAuthentication=no",
            "-o",
            "KbdInteractiveAuthentication=no",
            "-i",
            self.identity_file,
            "-p",
            str(self.port),
            destination,
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ROG_G703_SSH_HELPER_PATH,
            operation,
        )


def _contains_control_character(value: str) -> bool:
    return not value or any(ord(character) < 32 for character in value)


def _valid_ssh_host(value: str) -> bool:
    if (
        not value
        or "@" in value
        or any(character.isspace() or ord(character) < 32 for character in value)
    ):
        return False
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return bool(_SSH_HOSTNAME_PATTERN.fullmatch(value))
    return True


async def _read_limited_stream(
    stream: asyncio.StreamReader | None,
    limit: int,
) -> bytes:
    if stream is None:
        return b""
    data = bytearray()
    while True:
        chunk = await stream.read(min(4096, limit + 1 - len(data)))
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if len(data) > limit:
            raise RogPowerBackendError("ssh_output_too_large")


async def _kill_and_reap(
    process: asyncio.subprocess.Process,
    tasks: tuple[asyncio.Task[Any], ...],
) -> None:
    if process.returncode is None:
        process.kill()
    await asyncio.gather(process.wait(), return_exceptions=True)
    for task in tasks:
        if not task.done():
            task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def _selected_rog_power_backend(settings: IntegrationSettings) -> RogPowerBackend:
    """Choose exactly one configured backend; no health/action fallback exists."""

    if settings.rog_g703_transport == "http":
        return HttpRogCompanion(settings)
    if settings.rog_g703_transport == "ssh":
        return SshRogPowerBackend(settings)
    raise ValueError("invalid_rog_g703_transport")


ChangeCallback = Callable[[], Awaitable[None]]


class RogG703Device:
    def __init__(
        self,
        settings: IntegrationSettings,
        *,
        companion: RogPowerBackend | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self.settings = settings
        self.companion: RogPowerBackend = companion or _selected_rog_power_backend(settings)
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self.status: RogDeviceStatus = "unavailable"
        self.last_error: str | None = None
        self._missed_probes = 0
        self._expected_offline = False
        self._health_observation: tuple[float, bool | None] | None = None
        self.observed_at = _iso()
        self.last_transition_at = self.observed_at
        self._on_change: ChangeCallback | None = None
        self._poll_task: asyncio.Task[None] | None = None
        self._poll_loop: asyncio.AbstractEventLoop | None = None

    @property
    def enabled(self) -> bool:
        return self.settings.rog_g703_enabled

    @property
    def configured(self) -> bool:
        return bool(
            self.enabled
            and self.settings.rog_g703_target_id == ROG_G703_TARGET_ID
            and self.companion.is_configured()
        )

    def set_on_change(self, callback: ChangeCallback | None) -> None:
        self._on_change = callback

    async def start(self) -> None:
        if not self.enabled:
            return
        await self.refresh()
        loop = asyncio.get_running_loop()
        self._poll_loop = loop
        self._poll_task = asyncio.create_task(self._poll_forever())

    async def close(self) -> None:
        task = self._poll_task
        self._poll_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    def observed_health(self, max_age_seconds: float) -> bool | None:
        observation = self._health_observation
        if observation is None or self._clock() - observation[0] >= max_age_seconds:
            return None
        return observation[1]

    async def _probe_health(self) -> tuple[bool, str | None]:
        try:
            online, error = await self.companion.health(), None
        except RogPowerBackendError as exc:
            online, error = False, None if exc.unreachable else exc.code
        except (ConnectionError, OSError, TimeoutError):
            online, error = False, None
        except Exception:
            online, error = False, "action_failed"
        # This is backend readiness. Invalid or unauthorized replies are unknown.
        self._health_observation = (self._clock(), None if error else online)
        return online, error

    async def refresh(self) -> bool:
        if not self.enabled or self.status in {"waking", "sleeping", "hibernating"}:
            return self.status == "online"
        transition = self.last_transition_at
        online, error = await self._probe_health()
        if self.last_transition_at != transition:
            return self.status == "online"
        if online:
            await self.set_status("online")
        elif error:
            self._missed_probes = 0
            self._expected_offline = False
            await self.set_status("unavailable", error=error)
        else:
            self._missed_probes = min(OFFLINE_CONFIRMATIONS, self._missed_probes + 1)
            if self._missed_probes < OFFLINE_CONFIRMATIONS:
                # Keep the previous confirmed state and its timestamp for one missed poll.
                return False
            error = None if self._expected_offline else "health_unreachable_persistent"
            await self.set_status("offline", error=error)
        return online

    async def set_status(
        self,
        value: RogDeviceStatus,
        *,
        error: str | None = None,
    ) -> None:
        if value in {"online", "waking"}:
            self._missed_probes = 0
            self._expected_offline = False
        elif value == "offline" and not error and self.status in {"sleeping", "hibernating"}:
            self._expected_offline = True
        changed = self.status != value or self.last_error != error
        if self.status != value:
            self.last_transition_at = _iso()
        self.status = value
        self.last_error = error if error in _SAFE_ERROR_CODES or error is None else "action_failed"
        self.observed_at = _iso()
        if changed and self._on_change is not None:
            await self._on_change()

    async def wait_until_online(self, timeout_seconds: int) -> bool:
        deadline = self._clock() + timeout_seconds
        delay = 0.25
        while self._clock() < deadline:
            online, _ = await self._probe_health()
            if online:
                await self.set_status("online")
                return True
            remaining = deadline - self._clock()
            if remaining <= 0:
                break
            await self._sleep(min(delay, remaining))
            delay = min(2.0, delay * 2)
        await self.set_status("offline", error="wake_timeout")
        return False

    async def wait_until_offline(self, timeout_seconds: int) -> bool:
        deadline = self._clock() + timeout_seconds
        delay = 0.25
        missed = 0
        while self._clock() < deadline:
            online, error = await self._probe_health()
            missed = missed + 1 if not online and error is None else 0
            if missed >= OFFLINE_CONFIRMATIONS:
                await self.set_status("offline")
                return True
            remaining = deadline - self._clock()
            if remaining <= 0:
                break
            await self._sleep(min(delay, remaining))
            delay = min(2.0, delay * 2)
        return False

    def public_state(self) -> dict[str, Any]:
        return {
            "targetId": ROG_G703_TARGET_ID,
            "status": self.status,
            "observedAt": self.observed_at,
            "lastTransitionAt": self.last_transition_at,
            "lastError": self.last_error,
        }

    def service_snapshot(self) -> ServiceSnapshot:
        status_to_health = {
            "online": "healthy",
            "offline": "offline",
            "waking": "degraded",
            "sleeping": "degraded",
            "hibernating": "degraded",
            "unavailable": "degraded",
        }
        summaries = {
            "online": "В сети",
            "offline": "Переход в сон подтверждён" if self._expected_offline else "Нет ответа на проверку связи с ASUS",
            "waking": "Проверяем появление ASUS в сети",
            "sleeping": "Переходит в сон Windows",
            "hibernating": "Переходит в гибернацию Windows S4",
            "unavailable": "Исполнитель ASUS недоступен",
        }
        write_enabled = self.settings.writes_enabled and self.enabled and self.configured
        actions = [
            ActionDescriptor(
                id=ROG_G703_WAKE_ACTION,
                title="Включить",
                enabled=write_enabled and self.status in {"offline", "unavailable"},
                risk="low",
            ),
            ActionDescriptor(
                id=ROG_G703_HIBERNATE_ACTION,
                title="Гибернация",
                enabled=write_enabled and self.status == "online",
                risk="medium",
            ),
            ActionDescriptor(
                id=ROG_G703_SLEEP_ACTION,
                title="Сон",
                enabled=write_enabled and self.status == "online",
                risk="medium",
            ),
        ]
        return ServiceSnapshot(
            id=ROG_G703_TARGET_ID,
            title="ASUS ROG G703GI",
            enabled=True,
            dataContract="system.rog-g703.v1",
            health=status_to_health[self.status],
            source="live" if self.status != "unavailable" else "unavailable",
            summary=summaries[self.status],
            actions=actions,
            data=self.public_state(),
            presentation={
                "category": "system",
                "group": "System",
                "overview": "none",
                "priority": 85,
                "environment": "LAN",
                "freshnessLabel": "только что",
                "incidents": int(self.last_error in ROG_INCIDENT_ERROR_CODES),
            },
        )

    async def _poll_forever(self) -> None:
        while True:
            await asyncio.sleep(self.settings.rog_g703_health_poll_seconds)
            if self.status not in {"waking", "sleeping", "hibernating"}:
                await self.refresh()


class RogG703ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actionId: RogActionId


class RogG703ActionExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schemaVersion: Literal[1] = 1
    correlationId: str
    targetId: Literal[ROG_G703_TARGET_ID] = ROG_G703_TARGET_ID
    actionId: RogActionId
    status: RogActionStatus
    requestedAt: str
    updatedAt: str
    finishedAt: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


class RogG703ActionExecutor:
    def __init__(
        self,
        settings: IntegrationSettings,
        access: AccessPolicyStore,
        *,
        device: RogG703Device,
        wol_sender: Callable[[], int | Awaitable[int]] | None = None,
    ) -> None:
        self.settings = settings
        self.access = access
        self.device = device
        self._wol_sender = wol_sender
        if self._wol_sender is None and settings.rog_g703_enabled:
            sender = WakeOnLanSender(
                mac=parse_mac(settings.rog_g703_mac),
                broadcast_address=settings.rog_g703_broadcast_address,
                broadcast_interface=settings.rog_g703_broadcast_interface,
                repeats=settings.rog_g703_wol_repeats,
            )
            self._wol_sender = sender.send
        self.executions: OrderedDict[str, RogG703ActionExecution] = OrderedDict()
        self.cooldowns: dict[str, datetime] = {}
        self.active_correlation_id: str | None = None
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None

    def gate_enabled(self, action_id: str) -> bool:
        del action_id
        return bool(self.settings.writes_enabled and self.settings.rog_g703_enabled)

    def _integration_available(self, action_id: str) -> bool:
        if not self.device.configured:
            return False
        if action_id == ROG_G703_WAKE_ACTION:
            return self._wol_sender is not None
        return action_id in {ROG_G703_HIBERNATE_ACTION, ROG_G703_SLEEP_ACTION}

    def _precondition_ok(self, action_id: str) -> bool:
        if action_id in {ROG_G703_HIBERNATE_ACTION, ROG_G703_SLEEP_ACTION}:
            return self.device.status == "online"
        return self.device.status in {"offline", "unavailable"}

    def availability(self, action_id: RogActionId) -> dict[str, Any]:
        cooldown_until = self.cooldowns.get(action_id)
        cooldown = cooldown_until is not None and cooldown_until > _now()
        decision = self.access.authorize(
            action_id,
            gate_enabled=self.gate_enabled(action_id),
            integration_available=self._integration_available(action_id),
            busy=self.active_correlation_id is not None,
            cooldown=cooldown,
            precondition_ok=self._precondition_ok(action_id),
        )
        payload = decision.as_dict()
        payload["cooldownUntil"] = _iso(cooldown_until) if cooldown else None
        payload["targetId"] = ROG_G703_TARGET_ID
        payload["status"] = self.device.status
        return payload

    async def start(
        self, request: RogG703ActionRequest, *, verify_wake_state: bool = False,
    ) -> RogG703ActionExecution:
        action_id = request.actionId
        verify_wake_state = verify_wake_state and action_id == ROG_G703_WAKE_ACTION
        self.access.require(
            action_id,
            gate_enabled=self.gate_enabled(action_id),
            integration_available=self._integration_available(action_id),
            busy=self.active_correlation_id is not None,
            cooldown=(
                self.cooldowns.get(action_id) is not None
                and self.cooldowns[action_id] > _now()
            ),
            precondition_ok=self._precondition_ok(action_id) or (verify_wake_state and self.device.status == "online"),
        )
        correlation_id = str(uuid.uuid4())
        execution = RogG703ActionExecution(
            correlationId=correlation_id,
            actionId=action_id,
            status="requested",
            requestedAt=_iso(),
            updatedAt=_iso(),
        )
        self.executions[correlation_id] = execution
        while len(self.executions) > 50:
            self.executions.popitem(last=False)
        self.active_correlation_id = correlation_id
        self.access.audit_capability(
            action_id,
            result="accepted",
            correlation_id=correlation_id,
        )
        asyncio.create_task(self._execute(correlation_id, verify_wake_state=verify_wake_state))
        return execution.model_copy(deep=True)

    def get(self, correlation_id: str) -> RogG703ActionExecution:
        execution = self.executions.get(correlation_id)
        if execution is None:
            raise HTTPException(status_code=404, detail="action_not_found")
        return execution.model_copy(deep=True)

    def _update(
        self,
        correlation_id: str,
        status_value: RogActionStatus,
        *,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        current = self.executions[correlation_id]
        finished = status_value in {"online", "offline", "wake_timeout", "failed"}
        self.executions[correlation_id] = current.model_copy(
            update={
                "status": status_value,
                "updatedAt": _iso(),
                "finishedAt": _iso() if finished else None,
                "result": result,
                "error": error,
            }
        )

    async def _execute(self, correlation_id: str, *, verify_wake_state: bool = False) -> None:
        execution = self.executions[correlation_id]
        action_id = execution.actionId
        try:
            loop = asyncio.get_running_loop()
            if self._lock is None or self._lock_loop is not loop:
                self._lock = asyncio.Lock()
                self._lock_loop = loop
            async with self._lock:
                if action_id == ROG_G703_WAKE_ACTION:
                    await self._execute_wake(correlation_id, verify_wake_state=verify_wake_state)
                elif action_id == ROG_G703_HIBERNATE_ACTION:
                    await self._execute_hibernate(correlation_id)
                elif action_id == ROG_G703_SLEEP_ACTION:
                    await self._execute_sleep(correlation_id)
                else:
                    raise RuntimeError("rog_g703_action_failed")
        except Exception as exc:
            error = _sanitize_error(exc)
            self._update(correlation_id, "failed", error=error)
            await self.device.set_status(
                "offline" if action_id == ROG_G703_WAKE_ACTION else "online",
                error=error,
            )
            self.access.audit_capability(
                action_id,
                result=error,
                correlation_id=correlation_id,
            )
        finally:
            if self.active_correlation_id == correlation_id:
                self.active_correlation_id = None

    async def _execute_wake(self, correlation_id: str, *, verify_wake_state: bool = False) -> None:
        if verify_wake_state:
            online, error = await self.device._probe_health()
            if online:
                await self.device.set_status("online")
                self._update(correlation_id, "online", result={"packetsSent": 0, "onlineConfirmed": True})
                self.access.audit_capability(ROG_G703_WAKE_ACTION, result="success", correlation_id=correlation_id)
                return
            if error:
                self._update(correlation_id, "failed", error=error)
                await self.device.set_status("unavailable", error=error)
                self.access.audit_capability(ROG_G703_WAKE_ACTION, result=error, correlation_id=correlation_id)
                return
        self._update(correlation_id, "waking")
        await self.device.set_status("waking")
        try:
            assert self._wol_sender is not None
            result = self._wol_sender()
            packets_sent = await result if inspect.isawaitable(result) else result
            if not isinstance(packets_sent, int) or not 1 <= packets_sent <= 3:
                raise RuntimeError("wol_send_failed")
        except Exception as exc:
            raise RuntimeError("wol_send_failed") from exc

        self.cooldowns[ROG_G703_WAKE_ACTION] = _now() + timedelta(
            seconds=self.settings.rog_g703_wol_cooldown_seconds
        )
        self._update(
            correlation_id,
            "verifying",
            result={"packetsSent": packets_sent},
        )
        online = await self.device.wait_until_online(
            self.settings.rog_g703_health_timeout_seconds
        )
        if not online:
            self._update(
                correlation_id,
                "wake_timeout",
                result={"packetsSent": packets_sent, "onlineConfirmed": False},
                error="wake_timeout",
            )
            self.access.audit_capability(
                ROG_G703_WAKE_ACTION,
                result="wake_timeout",
                correlation_id=correlation_id,
            )
            return

        self._update(
            correlation_id,
            "online",
            result={"packetsSent": packets_sent, "onlineConfirmed": True},
        )
        self.access.audit_capability(
            ROG_G703_WAKE_ACTION,
            result="success",
            correlation_id=correlation_id,
        )

    async def _execute_hibernate(self, correlation_id: str) -> None:
        self._update(correlation_id, "hibernating")
        await self.device.set_status("hibernating")
        try:
            await self.device.companion.hibernate()
        except RogPowerBackendError as exc:
            raise RuntimeError(exc.code) from None
        except Exception as exc:
            raise RuntimeError("companion_hibernate_failed") from exc

        self.cooldowns[ROG_G703_HIBERNATE_ACTION] = _now() + timedelta(
            seconds=self.settings.rog_g703_hibernate_cooldown_seconds
        )
        offline = await self.device.wait_until_offline(
            self.settings.rog_g703_hibernate_timeout_seconds
        )
        if not offline:
            self._update(
                correlation_id,
                "failed",
                result={"offlineConfirmed": False},
                error="hibernate_timeout",
            )
            await self.device.set_status("online", error="hibernate_timeout")
            self.access.audit_capability(
                ROG_G703_HIBERNATE_ACTION,
                result="hibernate_timeout",
                correlation_id=correlation_id,
            )
            return

        self._update(
            correlation_id,
            "offline",
            result={"offlineConfirmed": True},
        )
        self.access.audit_capability(
            ROG_G703_HIBERNATE_ACTION,
            result="success",
            correlation_id=correlation_id,
        )

    async def _execute_sleep(self, correlation_id: str) -> None:
        self._update(correlation_id, "sleeping")
        await self.device.set_status("sleeping")
        try:
            await self.device.companion.sleep()
        except RogPowerBackendError as exc:
            raise RuntimeError(exc.code) from None
        except Exception as exc:
            raise RuntimeError("companion_sleep_failed") from exc

        self.cooldowns[ROG_G703_SLEEP_ACTION] = _now() + timedelta(
            seconds=self.settings.rog_g703_sleep_cooldown_seconds
        )
        offline = await self.device.wait_until_offline(
            self.settings.rog_g703_sleep_timeout_seconds
        )
        if not offline:
            self._update(
                correlation_id,
                "failed",
                result={"offlineConfirmed": False},
                error="sleep_timeout",
            )
            await self.device.set_status("online", error="sleep_timeout")
            self.access.audit_capability(
                ROG_G703_SLEEP_ACTION,
                result="sleep_timeout",
                correlation_id=correlation_id,
            )
            return

        self._update(
            correlation_id,
            "offline",
            result={"offlineConfirmed": True},
        )
        self.access.audit_capability(
            ROG_G703_SLEEP_ACTION,
            result="success",
            correlation_id=correlation_id,
        )


def build_rog_g703_action_router(executor: RogG703ActionExecutor) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/actions/system/rog-g703",
        tags=["rog-g703-actions"],
    )

    @router.get("/availability")
    def availability(response: Response) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return {
            "schemaVersion": 1,
            "targetId": ROG_G703_TARGET_ID,
            "status": executor.device.public_state(),
            "actions": {
                ROG_G703_WAKE_ACTION: executor.availability(ROG_G703_WAKE_ACTION),
                ROG_G703_HIBERNATE_ACTION: executor.availability(
                    ROG_G703_HIBERNATE_ACTION
                ),
                ROG_G703_SLEEP_ACTION: executor.availability(ROG_G703_SLEEP_ACTION),
            },
        }

    @router.post("", response_model=RogG703ActionExecution, status_code=status.HTTP_202_ACCEPTED)
    async def start_action(
        payload: RogG703ActionRequest,
        response: Response,
    ) -> RogG703ActionExecution:
        response.headers["Cache-Control"] = "no-store"
        return await executor.start(payload)

    @router.get("/{correlation_id}", response_model=RogG703ActionExecution)
    def get_action(correlation_id: str, response: Response) -> RogG703ActionExecution:
        response.headers["Cache-Control"] = "no-store"
        return executor.get(correlation_id)

    return router


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


def _sanitize_error(error: Exception) -> str:
    value = str(error)
    return value if value in _SAFE_ERROR_CODES else "rog_g703_action_failed"
