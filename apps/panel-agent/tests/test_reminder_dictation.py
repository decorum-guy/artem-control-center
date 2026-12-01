import io
import wave

from fastapi import FastAPI
from fastapi.testclient import TestClient

from panel_agent.reminder_dictation import _valid_clip, build_reminder_dictation_router


def wav_clip(*, samples=8000, rate=16_000):
    result = io.BytesIO()
    with wave.open(result, "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(samples * 2))
    return result.getvalue()


def test_only_bounded_16khz_pcm_is_accepted():
    clip = wav_clip()
    assert _valid_clip(clip)
    assert not _valid_clip(clip[:-5])
    assert not _valid_clip(wav_clip(rate=44_100))
    assert not _valid_clip(wav_clip(samples=3999))
    assert not _valid_clip(wav_clip(samples=480_001))
    assert not _valid_clip(b"headers without audio")


def test_unconfigured_and_foreign_origins_never_start_recognizer(monkeypatch):
    monkeypatch.delenv("PANEL_REMINDER_WHISPER_EXECUTABLE", raising=False)
    monkeypatch.delenv("PANEL_REMINDER_WHISPER_MODEL", raising=False)
    app = FastAPI()
    app.include_router(build_reminder_dictation_router(lambda _: True))
    client = TestClient(app, base_url="http://127.0.0.1:8787")
    path = "/api/v1/station/reminder-dictation"
    assert client.get(path).json() == {"available": False}
    headers = {"Origin": "https://example.test", "X-Panel-Intent": "reminder-dictation", "X-Reminder-Mode": "create"}
    assert client.post(path, content=wav_clip(), headers=headers).status_code == 403
    headers["Origin"] = "http://127.0.0.1:8787"
    assert client.post(path, content=wav_clip(), headers=headers).status_code == 503
