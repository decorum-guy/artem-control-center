"""The narrow TV contract shared by the loopback panel and phone ingress."""
from __future__ import annotations

import json
import os
import re
from http.client import HTTPException as HTTPClientError
from pathlib import Path
from typing import Annotated, Literal, Optional
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from fastapi import APIRouter, Request as Incoming
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

TVAction = Literal[
    "up", "down", "left", "right", "ok", "back", "home",
    "volume-down", "volume-up", "mute", "screen-on", "screen-off",
    "open-app", "open-link", "saved", "navigate", "volume-set", "vpn-connect",
]
TVNavigationKey = Literal["up", "down", "left", "right", "ok", "back", "home"]


class TVCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: TVAction
    app: Optional[str] = Field(None, max_length=80)
    url: Optional[str] = Field(None, max_length=2048)
    id: Optional[str] = Field(None, max_length=80)
    keys: list[TVNavigationKey] | None = Field(None, min_length=1, max_length=8)
    volume: int | None = Field(None, strict=True, ge=0, le=1000)

    @model_validator(mode="after")
    def check_action_fields(self):
        if (self.action == "navigate") != (self.keys is not None):
            raise ValueError("Navigation requires keys on its own action")
        if (self.action == "volume-set") != (self.volume is not None):
            raise ValueError("Absolute volume requires a value on its own action")
        if self.action in {"navigate", "volume-set", "vpn-connect"} and any(
            value is not None for value in (self.app, self.url, self.id)
        ):
            raise ValueError("Unexpected app arguments for this action")
        return self


class NativeTVCommand(BaseModel):
    """Internal executor commands, separate from the browser and phone contract."""

    model_config = ConfigDict(extra="forbid")
    action: Literal["screen-on", "screen-off", "youtube-start", "vpn-connect", "vpn-start", "youtube-launch", "mute-set",
                    "volume-percent", "volume-steps", "media-pause", "media-play"]
    muted: bool | None = Field(None, strict=True)
    percent: int | None = Field(None, strict=True, ge=-100, le=100)
    relative: bool | None = Field(None, strict=True)
    steps: list[Annotated[int, Field(strict=True, ge=-100, le=100)]] | None = Field(None, min_length=1, max_length=16)
    request_id: str | None = Field(None, strict=True, pattern=r"^[0-9a-f]{32}$")

    @model_validator(mode="after")
    def check_native_fields(self):
        if self.action in {"vpn-start", "youtube-launch"} and self.request_id is None:
            raise ValueError("Missing native receipt ID")
        if self.request_id is not None and self.action not in {"vpn-start", "youtube-launch", "mute-set", "media-pause", "media-play"}:
            raise ValueError("Invalid native receipt ID")
        if (self.action == "mute-set") != (self.muted is not None):
            raise ValueError("Mute requires a target boolean")
        if (self.action == "volume-steps") != (self.steps is not None):
            raise ValueError("Invalid relative volume steps")
        if self.action == "volume-percent":
            if self.relative is None or self.percent is None or (not self.relative and self.percent < 0):
                raise ValueError("Invalid volume percentage")
        elif self.relative is not None or self.percent is not None:
            raise ValueError("Unexpected volume fields")
        return self


class TVExecutorClient:
    def __init__(self, token_file: Path | None, port: int = 38455) -> None:
        self.token_file = token_file
        self.base = f"http://127.0.0.1:{port}/v1/tv/"
        self.opener = build_opener(ProxyHandler({}))

    def invoke(self, command: TVCommand | NativeTVCommand | None = None) -> tuple[int, dict]:
        unavailable = {"outcome": "offline"} if command else {"availability": "offline"}
        path = "command" if command else "status"
        data = command.model_dump_json(exclude_none=True).encode() if command else None
        receipt_command = isinstance(command, NativeTVCommand) and command.request_id is not None
        if isinstance(command, NativeTVCommand) and command.action in {"screen-on", "screen-off"}:
            # A lost reply is inconclusive. Never repeat the physical POST.
            return self._request(path, data, unavailable, 2.5)
        return self._request(path, data, unavailable, 1.1 if receipt_command else (38 if command else 3))

    def receipt(self, request_id: str) -> tuple[int, dict]:
        if not re.fullmatch(r"[0-9a-f]{32}", request_id):
            raise ValueError("Invalid native receipt ID")
        return self._request("receipts/" + request_id, None, {"outcome": "unknown"}, 0.6)

    def _request(self, path: str, data: bytes | None, unavailable: dict, timeout: float) -> tuple[int, dict]:
        if self.token_file is None:
            return 503, unavailable
        try:
            token = self.token_file.read_text(encoding="utf-8-sig").strip()
            if not token:
                return 503, unavailable
        except OSError:
            return 503, unavailable
        try:
            request = Request(self.base + path, data, {
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
            })
            try:
                response = self.opener.open(request, timeout=timeout)
            except HTTPError as error:
                if error.code not in {400, 409, 502, 503} and not (error.code == 404 and path.startswith("receipts/")):
                    error.close()
                    if data is not None and error.code >= 500:
                        return 503, {"outcome": "unconfirmed"}
                    return 503, unavailable
                response = error
            with response:
                body = json.loads(response.read(32768))
                if not isinstance(body, dict):
                    raise ValueError("Invalid TV response")
                return response.code, body
        except (HTTPClientError, OSError, ValueError):
            return 503, {"outcome": "unconfirmed"} if data is not None else unavailable


def same_local_browser(request: Incoming) -> bool:
    if request.headers.get("x-panel-tv") != "1":
        return False
    origin = request.headers.get("origin")
    if not origin:
        return request.headers.get("sec-fetch-site") != "cross-site"
    try:
        address = urlsplit(origin)
        return (address.scheme in {"http", "https"}
                and address.hostname in {"127.0.0.1", "localhost", "::1"}
                and address.netloc == request.headers.get("host"))
    except ValueError:
        return False


def build_tv_router(write_allowed) -> APIRouter:
    router = APIRouter(prefix="/api/tv")
    raw = os.getenv("PANEL_TV_EXECUTOR_TOKEN_FILE")
    executor = TVExecutorClient(Path(raw) if raw else None)

    @router.get("/status")
    def status():
        code, payload = executor.invoke()
        payload.pop("nativeVpn", None)
        payload.pop("nativeYoutube", None)
        return JSONResponse(payload, code, headers={"Cache-Control": "no-store"})

    @router.post("/command")
    def command(body: TVCommand, request: Incoming):
        if not write_allowed() or not same_local_browser(request):
            return JSONResponse({"outcome": "unauthorized"}, 403)
        code, payload = executor.invoke(body)
        return JSONResponse(payload, code, headers={"Cache-Control": "no-store"})

    return router
