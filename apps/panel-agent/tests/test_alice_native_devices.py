from __future__ import annotations

import asyncio
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
import yaml

from panel_agent.alice_native_devices import (
    COMMAND_EVENT, RESULT_EVENT, AliceNativeDevices, parse_command, tv_state,
)

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
CONFIG = Path(__file__).resolve().parents[3] / "integration-patches/home-assistant"


def event(action, key="a", **params):
    return {
        "event_type": COMMAND_EVENT, "origin": "LOCAL", "time_fired": NOW.isoformat(),
        "context": {"id": "local-ha-context"},
        "data": {"request_id": key * 32, "action": action, **params},
    }


@pytest.mark.parametrize(("action", "params"), [
    ("mute-set", {"muted": "false"}),
    ("volume-percent", {"percent": -5, "relative": False}),
    ("volume-percent", {"percent": 5}),
    ("youtube-start", {"app": "untrusted"}),
    ("asus-wake", {"off": True}),
    ("asus-sleep", {}),
])
def test_native_payload_has_no_generic_or_shutdown_command(action, params):
    assert parse_command(event(action, **params), NOW) is None
    assert parse_command(event("mute-set", muted=False), NOW)[2].muted is False
    assert parse_command(event("screen-on"), NOW + timedelta(seconds=4)) is None


def test_tv_observation_preserves_zero_false_and_unknown():
    status = {
        "availability": "online", "screen": "off", "controls": {"nativeHome": True, "connectHapp": True},
        "minVolume": 2, "maxVolume": 32, "volume": 2, "muted": False, "vpn": False,
        "apps": [{"id": "youtube"}],
    }
    assert tv_state(status) == {
        "tv_online": True, "screen": "off", "volume_percent": 0, "muted": False,
        "youtube_available": True, "vpn_available": True, "vpn_connected": False,
    }
    status["availability"] = "offline"
    assert tv_state(status)["screen"] is None
    assert tv_state(status)["muted"] is None
    assert not tv_state({"availability": "online", "screen": "off"})["tv_online"]


class Executor:
    def __init__(self):
        self.calls = []
        self.response = (200, {"outcome": "confirmed", "audio": {"muted": True}})
        self.release = Event()
        self.release.set()

    def invoke(self, command):
        self.calls.append(command.model_dump(exclude_none=True))
        assert self.release.wait(1)
        return self.response


class Rog:
    def __init__(self):
        self.starts = []
        self.terminal = SimpleNamespace(status="verifying", result={"packetsSent": 1})
        self.device = SimpleNamespace(status="offline", refresh=self.refresh, configured=True)

    async def refresh(self):
        return True

    def gate_enabled(self, action):
        return True

    def availability(self, action):
        return {"allowed": True}

    async def start(self, request):
        self.starts.append(request.actionId)
        return SimpleNamespace(correlationId="fixture-wake")

    def get(self, correlation_id):
        return self.terminal


class Harness:
    def __init__(self):
        self.reports = []
        self.enabled = True
        self.tv, self.rog = Executor(), Rog()
        self.access = SimpleNamespace(
            authorize=lambda *args, **kwargs: SimpleNamespace(allowed=True),
            audit_capability=lambda *args, **kwargs: None,
        )
        self.bridge = AliceNativeDevices(
            tv=self.tv, rog=self.rog, access=self.access, enabled=lambda: self.enabled,
            subscribed=lambda: True, publish=self.publish, clock=lambda: NOW,
        )

    async def publish(self, kind, payload):
        self.reports.append((kind, payload["outcome"]))


def test_only_one_tv_write_for_duplicate_and_busy_requests():
    async def check():
        h = Harness()
        h.tv.release.clear()
        h.bridge.handle(event("mute-set", muted=True))
        h.bridge.handle(event("mute-set", muted=True))
        h.bridge.handle(event("volume-percent", "b", percent=-3, relative=True))
        await h.bridge._jobs["busy-tv"]
        h.tv.release.set()
        await h.bridge._jobs["tv"]
        assert h.tv.calls == [{"action": "mute-set", "muted": True}]
        assert h.reports == [(RESULT_EVENT, "busy"), (RESULT_EVENT, "confirmed")]
        await h.bridge.close()

    asyncio.run(check())


@pytest.mark.parametrize(("action", "params", "response", "expected"), [
    ("screen-off", {}, (200, {"outcome": "confirmed", "screen": "off"}), "confirmed"),
    ("screen-off", {}, (200, {"outcome": "confirmed", "screen": "on"}), "unconfirmed"),
    ("volume-percent", {"percent": 70, "relative": False}, (200, {"outcome": "confirmed", "audio": {"volume": 33}}), "confirmed"),
    ("volume-percent", {"percent": -3, "relative": True}, (503, {"outcome": "offline"}), "offline"),
    ("vpn-connect", {}, (200, {"outcome": "app-open"}), "unconfirmed"),
    ("vpn-connect", {}, (200, {"outcome": "vpn-already-connected"}), "confirmed"),
    ("youtube-start", {}, (200, {"outcome": "app-open"}), "confirmed"),
    ("mute-set", {"muted": False}, (200, {"outcome": "confirmed", "audio": {"muted": True}}), "unconfirmed"),
])
def test_tv_result_has_action_specific_confirmation(action, params, response, expected):
    async def check():
        h = Harness()
        h.tv.response = response
        h.bridge.handle(event(action, **params))
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, expected)]
        assert h.tv.calls == [{"action": action, **params}]
        h.enabled = False
        h.bridge.handle(event(action, "b", **params))
        await h.bridge._jobs["tv"]
        assert h.reports[-1] == (RESULT_EVENT, "blocked")
        assert len(h.tv.calls) == 1
        await h.bridge.close()

    asyncio.run(check())


def test_asus_reports_health_not_delivery_and_online_is_idempotent():
    async def check():
        h = Harness()
        h.bridge.handle(event("asus-wake"))
        await asyncio.sleep(0)
        assert h.rog.starts == ["system.rog_g703.wake"]
        assert h.reports == []  # WOL sent; health has not returned.
        h.rog.terminal = SimpleNamespace(status="online", result={"onlineConfirmed": True})
        await h.bridge._jobs["asus"]
        assert h.reports == [(RESULT_EVENT, "confirmed")]
        h.rog.device.status = "online"
        h.bridge.handle(event("asus-wake", "b"))
        await h.bridge._jobs["asus"]
        assert len(h.rog.starts) == 1
        assert h.reports == [(RESULT_EVENT, "confirmed")] * 2
        await h.bridge.close()

    asyncio.run(check())


def test_ha_gateway_timeout_ignores_late_result_and_requires_correlated_confirmation():
    path = CONFIG / "config/custom_components/artem_native_devices/native_gateway.py"
    spec = importlib.util.spec_from_file_location("native_gateway_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    async def check():
        requests = []
        gateway = module.NativeGateway(requests.append, timeout=0.02)
        gateway.state({
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "tv_online": True, "tv_writable": True, "vpn_available": True,
        })
        with pytest.raises(module.NativeDeviceError, match="unconfirmed"):
            await gateway.execute("vpn-connect")
        assert len(requests) == 1
        gateway.result({"request_id": requests[0]["request_id"], "outcome": "confirmed"})
        next_command = asyncio.create_task(gateway.execute("vpn-connect"))
        await asyncio.sleep(0)
        gateway.result({"request_id": requests[0]["request_id"], "outcome": "confirmed"})
        assert not next_command.done()
        gateway.result({"request_id": requests[1]["request_id"], "outcome": "confirmed"})
        await next_command
        gateway.expire()
        with pytest.raises(module.NativeDeviceError, match="offline"):
            await gateway.execute("vpn-connect")
        gateway.close()

    asyncio.run(check())


def test_export_is_only_tv_and_launch_buttons_and_uses_signed_native_volume():
    config = yaml.safe_load((CONFIG / "native-devices-yandex.example.yaml").read_text())
    exporter = config["yandex_smart_home"]
    entities = exporter["entity_config"]
    assert set(exporter["filter"]["include_entities"]) == set(entities) == {
        "media_player.artem_native_tv", "button.artem_tv_youtube", "button.artem_tv_vpn", "button.artem_asus_wake",
    }
    television = entities["media_player.artem_native_tv"]
    assert television["type"] == "devices.types.media_device.tv"
    volume = television["custom_ranges"]["volume"]
    assert {mode: volume[mode]["action"] for mode in ("set_value", "increase_value", "decrease_value")} == {
        "set_value": "artem_native_devices.set_tv_volume",
        "increase_value": "artem_native_devices.adjust_tv_volume",
        "decrease_value": "artem_native_devices.adjust_tv_volume",
    }
    assert all(volume[mode]["data"] == {"percent": "{{ value }}"}
               for mode in ("set_value", "increase_value", "decrease_value"))
    assert all(not entry.get("slow") for entry in entities.values())
    assert all(entry.get("turn_off") is False for key, entry in entities.items() if key.startswith("button."))
