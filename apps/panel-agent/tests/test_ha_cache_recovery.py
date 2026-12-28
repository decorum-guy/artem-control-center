import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from panel_agent.home_assistant import COFFEE_ENTITY, HomeAssistantAdapter
from panel_agent.settings import IntegrationSettings


def adapter_for(path):
    def states(request):
        assert request.method == "GET"
        row = {"entity_id": COFFEE_ENTITY, "state": "off"}
        return httpx.Response(200, json=[row] if request.url.path == "/api/states" else row)

    return HomeAssistantAdapter(
        IntegrationSettings(ha_url="http://ha.test", ha_token="synthetic",
                            state_cache_path=str(path), ha_stale_after_seconds=3),
        transport=httpx.MockTransport(states),
    )


def transport(adapter):
    return next(s for s in adapter.services() if s.id == "home-assistant").data["transport"]


async def until(check):
    async def poll():
        while not check():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows reader denies FILE_SHARE_DELETE")
def test_windows_reader_cannot_kill_polling(tmp_path):
    async def run():
        path = tmp_path / "panel-state-cache.json"
        ha = adapter_for(path)
        await ha.fetch_initial_snapshot()
        await ha._mark_websocket_connected()
        previous = transport(ha)["lastSuccessfulRestAt"]
        ha._stale_task = asyncio.create_task(ha._watch_staleness())
        try:
            with path.open("rb") as reader:
                original = reader.read()
                await until(lambda: ha._stale_task.done() or
                            transport(ha).get("stateCache", {}).get("consecutiveFailures"))
                if ha._stale_task.done():
                    ha._stale_task.result()
                info = transport(ha)
                assert info["websocketConnected"] and info["lastSuccessfulRestAt"] != previous
                assert info["stateCache"]["consecutiveFailures"] == 1
                assert path.read_bytes() == original
            await until(lambda: path.read_bytes() != original)
            await until(lambda: transport(ha)["stateCache"]["consecutiveFailures"] == 0)
            assert transport(ha)["reconciliation"]["running"]
            assert json.loads(path.read_bytes())["observedAt"] == ha.coffee_confirmation()["observedAt"]
        finally:
            await ha.close()
        assert not transport(ha)["reconciliation"]["running"]
        assert list(tmp_path.iterdir()) == [path]

    asyncio.run(run())


def test_sharing_violation_retries_without_blocking_or_restamping(tmp_path, monkeypatch):
    async def run():
        path = tmp_path / "cache.json"
        ha = adapter_for(path)
        await ha.fetch_initial_snapshot()
        previous = path.read_bytes()
        observed = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
        now = observed
        ha._clock = lambda: now
        original = Path.replace
        loop = asyncio.get_running_loop()
        locked = asyncio.Event()
        calls = 0

        def replace(file, dest):
            nonlocal calls
            calls += 1
            if calls == 1:
                loop.call_soon_threadsafe(locked.set)
                error = OSError("private")
                error.winerror = 32
                raise error
            return original(file, dest)

        monkeypatch.setattr(Path, "replace", replace)
        task = asyncio.create_task(ha.apply_state_changed(COFFEE_ENTITY, {"state": "on"}))
        await asyncio.wait_for(locked.wait(), 2)
        assert not task.done()
        assert path.read_bytes() == previous
        now += timedelta(seconds=100)
        assert await task
        assert calls == 2
        assert transport(ha)["stateCache"]["retries"] == 1
        assert json.loads(path.read_bytes())["observedAt"] == observed.isoformat()
        assert transport(ha)["stateCache"]["lastSavedAt"] == now.isoformat()

    asyncio.run(run())


def test_retry_must_not_overwrite_newer_event_at_equal_clock(tmp_path, monkeypatch):
    async def run():
        path = tmp_path / "cache.json"
        ha = adapter_for(path)
        ha._clock = lambda: datetime(2026, 12, 28, tzinfo=timezone.utc)
        original = Path.replace
        writes = []

        def replace(file, dest):
            state = json.loads(file.read_bytes())["states"][COFFEE_ENTITY]["state"]
            writes.append(state)
            if len(writes) == 1:
                raise PermissionError()
            return original(file, dest)

        monkeypatch.setattr(Path, "replace", replace)
        older = asyncio.create_task(ha.fetch_initial_snapshot())
        await until(lambda: transport(ha)["stateCache"]["retries"])
        await ha.apply_state_changed(COFFEE_ENTITY, {"state": "on"})
        await older
        assert writes == ["off", "on"]
        assert json.loads(path.read_bytes())["states"][COFFEE_ENTITY]["state"] == "on"
        assert list(tmp_path.iterdir()) == [path]

    asyncio.run(run())


def test_persistent_failure_preserves_last_good_and_all_live_paths(tmp_path, monkeypatch, caplog):
    async def run():
        path = tmp_path / "cache.json"
        ha = adapter_for(path)
        changes = []

        async def changed():
            changes.append(ha.coffee_confirmation()["state"])

        ha.set_on_change(changed)
        await ha.fetch_initial_snapshot()
        await ha._mark_websocket_connected()
        previous = path.read_bytes()
        initial = transport(ha)["stateCache"]
        attempts = 0

        def blocked(*args):
            nonlocal attempts
            attempts += 1
            raise PermissionError(13, "sensitive-private-info")

        with monkeypatch.context() as m:
            m.setattr(Path, "replace", blocked)
            await ha.fetch_initial_snapshot()
            assert await ha.apply_state_changed(COFFEE_ENTITY, {"state": "on"})
            assert (await ha.fetch_entity(COFFEE_ENTITY))["state"] == "off"
            assert changes[-3:] == ["off", "on", "off"]
            info = transport(ha)
            cache = info["stateCache"]
            assert info["websocketConnected"] and info["snapshotConfirmed"]
            assert cache["consecutiveFailures"] == 3 and cache["retries"] == 9
            assert attempts == 12 and cache["lastFailureAt"]
            assert cache["lastSavedAt"] == initial["lastSavedAt"]
            assert cache["observedAt"] == initial["observedAt"]
            assert path.read_bytes() == previous
            assert list(tmp_path.iterdir()) == [path]
            assert "sensitive-private-info" not in caplog.text + json.dumps(info)
            assert caplog.text.count("cache save failed") == 1
        await ha.fetch_initial_snapshot()
        assert transport(ha)["stateCache"]["consecutiveFailures"] == 0
        assert path.read_bytes() != previous

    asyncio.run(run())


def test_live_start_and_next_poll_survive_bad_path_and_callback(tmp_path, monkeypatch, caplog):
    async def run():
        directory = tmp_path / "blocked"
        directory.write_text("not a directory")
        path = directory / "cache.json"
        ha = adapter_for(path)
        pending = asyncio.Event()
        monkeypatch.setattr(ha, "_subscribe_forever", pending.wait)
        await ha.start()
        try:
            assert transport(ha)["stateCache"]["consecutiveFailures"] == 1
            assert transport(ha)["reconciliation"]["running"]
            directory.unlink()

            async def fail_once():
                ha.set_on_change(None)
                raise RuntimeError("sensitive-private-info")

            ha.set_on_change(fail_once)
            await until(lambda: transport(ha)["reconciliation"]["consecutiveFailures"] == 1)
            assert "sensitive-private-info" not in caplog.text
            first = path.read_bytes()
            await until(lambda: transport(ha)["reconciliation"]["consecutiveFailures"] == 0)
            assert path.read_bytes() != first
            assert transport(ha)["reconciliation"]["lastFailureAt"]
        finally:
            await ha.close()
        assert "stopped unexpectedly" not in caplog.text

    asyncio.run(run())
