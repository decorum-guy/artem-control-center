"""State cache failures must not stop scheduled HA reconciliation or event handling."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from panel_agent import home_assistant as ha
from panel_agent.settings import IntegrationSettings


def adapter(path: Path, states: list[str]) -> ha.HomeAssistantAdapter:
    def get(request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) == ("GET", "/api/states")
        return httpx.Response(200, json=[{"entity_id": ha.COFFEE_ENTITY, "state": states.pop(0)}])

    return ha.HomeAssistantAdapter(
        IntegrationSettings(ha_url="http://ha.test", ha_token="fixture", state_cache_path=str(path)),
        panel_mode="production", transport=httpx.MockTransport(get),
    )


def test_reconcile_survives_windows_replace_denial(tmp_path, monkeypatch, caplog):
    path = tmp_path / "panel-state-cache.json"
    states = ["off", "on", "on", "off"]
    client = adapter(path, states)
    asyncio.run(client.fetch_initial_snapshot())
    old = path.read_bytes()
    replace = Path.replace
    attempts = 0

    def busy(src, dst):
        nonlocal attempts
        if dst == path:
            attempts += 1
            if attempts <= 2:
                raise PermissionError("test-private-path")
        return replace(src, dst)

    async def ticks(_delay):
        if not states:
            raise asyncio.CancelledError
        if attempts:
            assert path.read_bytes() == old
            assert client.coffee_confirmation()["state"] == "on"
            assert client.mutation_transport_available()
            assert not list(tmp_path.glob("*.tmp"))

    notified = AsyncMock()
    client.set_on_change(notified)
    monkeypatch.setattr(Path, "replace", busy)
    monkeypatch.setattr(ha, "asyncio", SimpleNamespace(sleep=ticks, CancelledError=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(client._watch_staleness())
    assert attempts == 3 and notified.await_count == 3
    assert "test-private-path" not in caplog.text
    assert caplog.text.count("HA state cache publication failed") == 1
    latest = json.loads(path.read_bytes())
    assert latest["states"][ha.COFFEE_ENTITY]["state"] == "off"
    assert latest["observedAt"] == client.coffee_confirmation()["observedAt"]


def test_directory_failure_does_not_drop_event_or_forge_liveness(tmp_path):
    parent = tmp_path / "not-a-directory"
    client = adapter(parent / "state.json", [])
    parent.write_text("unchanged", encoding="utf-8")
    notified = AsyncMock()
    client.set_on_change(notified)
    for state in ("on", "off"):
        assert asyncio.run(client.apply_state_changed(
            ha.COFFEE_ENTITY, {"entity_id": ha.COFFEE_ENTITY, "state": state}
        ))
        assert client.coffee_confirmation()["state"] == state
        assert not client.mutation_transport_available()
    assert notified.await_count == 2
    assert parent.read_text(encoding="utf-8") == "unchanged"
