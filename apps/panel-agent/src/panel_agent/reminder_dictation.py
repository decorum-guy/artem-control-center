"""Bounded localhost speech-to-text for the Alice reminder editor."""

from __future__ import annotations

import asyncio
import io
import os
import subprocess
import tempfile
import wave
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response

from .station_reminders import CREATE_CAPABILITY, EDIT_CAPABILITY

_RATE = 16_000
_MAX_SECONDS = 30
_MAX_BYTES = _MAX_SECONDS * _RATE * 2 + 1024


def _valid_clip(clip: bytes) -> bool:
    try:
        with wave.open(io.BytesIO(clip)) as source:
            frames = source.getnframes()
            return (
                source.getnchannels() == 1 and source.getsampwidth() == 2 and source.getframerate() == _RATE
                and _RATE // 4 <= frames <= _RATE * _MAX_SECONDS and len(source.readframes(frames)) == frames * 2
            )
    except (EOFError, wave.Error):
        return False


def build_reminder_dictation_router(allowed: Callable[[str], bool]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/station/reminder-dictation")
    executable = Path(os.getenv("PANEL_REMINDER_WHISPER_EXECUTABLE", ""))
    model = Path(os.getenv("PANEL_REMINDER_WHISPER_MODEL", ""))
    lock = asyncio.Lock()

    def available() -> bool:
        return all(path.is_absolute() and path.is_file() for path in (executable, model))

    @router.get("")
    async def status(response: Response) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return {"available": available() and (allowed(CREATE_CAPABILITY) or allowed(EDIT_CAPABILITY))}

    @router.post("")
    async def transcribe(request: Request, response: Response) -> dict:
        try:
            origin = urlsplit(request.headers.get("origin", ""))
        except ValueError as exc:
            raise HTTPException(403, "local_panel_required") from exc
        if (request.headers.get("x-panel-intent") != "reminder-dictation"
                or request.headers.get("sec-fetch-site") == "cross-site"
                or origin.scheme not in {"http", "https"}
                or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
                or origin.netloc != request.headers.get("host")):
            raise HTTPException(403, "local_panel_required")
        capability = {"create": CREATE_CAPABILITY, "edit": EDIT_CAPABILITY}.get(request.headers.get("x-reminder-mode"))
        if capability is None or not allowed(capability):
            raise HTTPException(403, "dictation_not_allowed")
        if not available():
            raise HTTPException(503, "dictation_unavailable")
        if request.headers.get("content-type") != "audio/wav":
            raise HTTPException(415, "invalid_audio")
        if lock.locked():
            raise HTTPException(409, "dictation_busy")
        async with lock:
            clip = bytearray()
            try:
                async with asyncio.timeout(8):
                    async for chunk in request.stream():
                        if len(clip) + len(chunk) > _MAX_BYTES:
                            raise HTTPException(413, "audio_too_long")
                        clip.extend(chunk)
            except TimeoutError as exc:
                raise HTTPException(408, "invalid_audio") from exc
            if not _valid_clip(clip):
                raise HTTPException(422, "invalid_audio")
            if not allowed(capability):
                raise HTTPException(403, "dictation_not_allowed")
            try:
                with tempfile.TemporaryDirectory(prefix="artem-reminder-") as folder:
                    source = Path(folder) / "clip.wav"
                    output = Path(folder) / "text"
                    source.write_bytes(clip)
                    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
                    process = await asyncio.create_subprocess_exec(
                        str(executable), "-m", str(model), "-f", str(source), "-of", str(output),
                        "-otxt", "-l", "ru", "-t", "2", "-ng", "-np", "-sns",
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, **options,
                    )
                    try:
                        code = await asyncio.wait_for(process.wait(), timeout=45)
                    finally:
                        if process.returncode is None:
                            try:
                                process.kill()
                            except ProcessLookupError:
                                pass
                            await process.wait()
                    result = output.with_suffix(".txt")
                    if code or not result.is_file() or result.stat().st_size > 8192:
                        raise OSError("Whisper did not produce a bounded transcript")
                    text = " ".join(result.read_text(encoding="utf-8-sig").split())
            except (OSError, TimeoutError, UnicodeError) as exc:
                raise HTTPException(503, "dictation_unavailable") from exc
        if not allowed(capability):
            raise HTTPException(403, "dictation_not_allowed")
        response.headers["Cache-Control"] = "no-store"
        return {"text": text[:200]}

    return router
