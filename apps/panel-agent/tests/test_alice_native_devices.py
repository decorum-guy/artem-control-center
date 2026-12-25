from __future__ import annotations

import asyncio
import json
import importlib.util
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import httpx
import pytest
import yaml

from panel_agent.home_assistant import HomeAssistantAdapter
from panel_agent.ha_command_clock import HACommandClock
from panel_agent.settings import IntegrationSettings
from panel_agent.alice_native_devices import (
    COMMAND_EVENT, RESULT_EVENT, STATE_EVENT, AliceNativeDevices, parse_command, tv_state,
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
    ("volume-steps", {"steps": [True]}),
    ("volume-steps", {"steps": [1], "relative": True}),
    ("volume-steps", {"steps": list(range(17))}),
    ("youtube-start", {"app": "untrusted"}),
    ("media-play", {"muted": False}),
    ("media-pause", {"target": "other-player"}),
    ("media-pause", {"receipt": 1}),
    ("mute-set", {"muted": False, "receipt": False}),
    ("volume-percent", {"percent": 1, "relative": True, "receipt": True}),
    ("asus-wake", {"off": True}),
    ("asus-sleep", {}),
])
def test_native_payload_has_no_generic_or_shutdown_command(action, params):
    assert parse_command(event(action, **params), NOW) is None
    assert parse_command(event("mute-set", muted=False), NOW)[2].muted is False
    assert parse_command(event("screen-on"), NOW + timedelta(seconds=4)) is None


def test_native_reports_share_transport_and_do_not_replay_after_uncertain_post(tmp_path):
    async def run():
        reports = []
        def handle(request):
            assert request.headers["authorization"] == "Bearer test-token"
            assert request.url.path == "/api/services/artem_panel/report"
            reports.append(json.loads(request.content))
            if len(reports) == 2:
                raise httpx.ReadTimeout("receipt response lost")
            return httpx.Response(200, json={})

        adapter = HomeAssistantAdapter(
            IntegrationSettings(ha_url="http://ha.test", ha_token="test-token",
                                state_cache_path=str(tmp_path / "cache.json")),
            transport=httpx.MockTransport(handle),
        )
        await adapter.publish_native_device_event(STATE_EVENT, {})
        client = adapter._native_report_client
        with pytest.raises(httpx.ReadTimeout):
            await adapter.publish_native_device_event(RESULT_EVENT, {"request_id": "a"*32, "outcome": "accepted"})
        await adapter.publish_native_device_event(RESULT_EVENT, {"request_id": "a"*32, "outcome": "confirmed"})
        assert reports == [
            {"kind": STATE_EVENT, "report": {}},
            {"kind": RESULT_EVENT, "report": {"request_id": "a"*32, "outcome": "accepted"}},
            {"kind": RESULT_EVENT, "report": {"request_id": "a"*32, "outcome": "confirmed"}},
        ]
        assert adapter._native_report_client is client
        with pytest.raises(ValueError):
            await adapter.publish_native_device_event("other", {})
        await adapter.close()
        assert client.is_closed and adapter._native_report_client is None
    asyncio.run(run())


def test_tv_observation_preserves_zero_false_and_unknown():
    status = {
        "availability": "online", "screen": "off", "controls": {"nativeHome": True, "connectHapp": True},
        "minVolume": 2, "maxVolume": 32, "volume": 2, "muted": False, "vpn": False,
        "apps": [{"id": "youtube"}],
    }
    assert tv_state(status) == {
        "tv_online": True, "tv_awake": False, "screen": "off", "volume_percent": 0, "muted": False, "volume_steps_supported": False,
        "playback_supported": False, "media_paused": None, "target_receipts_supported": False,
        "youtube_available": True, "vpn_available": True, "vpn_connected": False,
    }
    status["availability"] = "offline"
    assert tv_state(status)["screen"] is None
    assert tv_state(status)["muted"] is None
    assert not tv_state({"availability": "online", "screen": "off"})["tv_online"]


@pytest.mark.parametrize(("observed", "expected"), [(False, False), (True, True), (None, None), (0, None)])
def test_playback_observation_requires_an_online_capable_executor(observed, expected):
    status = {"availability": "online", "controls": {"nativeHome": True, "nativePlayback": True},
              "mediaPaused": observed, "screen": "off"}
    assert tv_state(status)["media_paused"] is expected
    status["availability"] = "offline"
    assert tv_state(status)["media_paused"] is None
    assert not tv_state(status)["playback_supported"]


class Executor:
    def __init__(self):
        self.calls = []
        self.response = (200, {"outcome": "confirmed", "audio": {"muted": True}})
        self.release = Event()
        self.release.set()
        self.status = {"availability": "online", "controls": {"nativeHome": True, "connectHapp": True}, "vpn": False}

    def invoke(self, command=None):
        if command is None:
            return 200, self.status
        self.calls.append(command.model_dump(exclude_none=True))
        assert self.release.wait(1)
        return self.response


class Rog:
    def __init__(self):
        self.starts = []
        self.terminal = SimpleNamespace(status="verifying", result={"packetsSent": 1})
        self.device = SimpleNamespace(status="offline", observed_health=lambda **_: False, configured=True)

    def gate_enabled(self, action):
        return True

    def availability(self, action):
        return {"allowed": True}

    async def start(self, request, *, verify_wake_state):
        assert verify_wake_state
        self.starts.append(request.actionId)
        return SimpleNamespace(correlationId="fixture-wake")

    def get(self, correlation_id):
        return self.terminal


class Harness:
    def __init__(self):
        self.reports = []
        self.states = []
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
        if kind == STATE_EVENT:
            self.states.append(payload)
        else:
            self.reports.append((kind, payload["outcome"]))


@pytest.mark.parametrize("offset", [2.109, 3.8, -5.0])
def test_screen_observation_and_dedup_across_wall_clock_step(offset):
    async def check():
        h = Harness()
        local = [NOW - timedelta(seconds=offset)]
        tick = [10.0]
        clock = HACommandClock(lambda: local[0], lambda: tick[0])
        h.bridge.clock = clock
        assert parse_command(event("screen-off"), local[0]) is None
        clock.observe({"Date": format_datetime(NOW, usegmt=True)}, 9.93)
        for key, screen in [("a", "off"), ("b", "on")]:
            h.tv.response = (200, {"outcome": "confirmed", "screen": screen})
            h.tv.status["screen"] = screen
            e = event("screen-" + screen, key)
            h.bridge.handle(e)
            await h.bridge._jobs["tv"]
            local[0] = NOW
            h.bridge.handle(e)
            assert h.states[-1]["screen"] == screen
        h.bridge.handle(event("screen-off", "c"))
        tick[0] += 4
        await h.bridge._jobs["tv"]
        assert [c["action"] for c in h.tv.calls] == ["screen-off", "screen-on"]
        assert [r[1] for r in h.reports] == ["confirmed", "confirmed", "unconfirmed"]
        await h.bridge.close()
    asyncio.run(check())


def test_uncertainty_never_widens_time_limits_or_trusts_bad_or_cached_responses():
    tick = [10.0]
    wall = NOW - timedelta(seconds=2.109)
    clock = HACommandClock(lambda: wall, lambda: tick[0])
    good = {"Date": format_datetime(NOW, usegmt=True)}
    for headers in [{}, {"Date": "invalid"}, {**good, "Age": "1"},
                    {"Date": format_datetime(NOW + timedelta(minutes=5), usegmt=True)}]:
        clock.observe(headers, 9.91)
    clock.observe(good, 8)
    assert clock() == wall
    clock.observe(good, 9.91)
    assert clock.fresh(NOW, 4)
    assert not clock.fresh(NOW - timedelta(seconds=3.1), 4)
    assert not clock.fresh(NOW + timedelta(seconds=2.1), 4)
    before = clock()
    clock.observe({"Date": format_datetime(NOW - timedelta(seconds=6), usegmt=True)}, 9.96)
    assert clock() == before
    tick[0] += 120
    assert clock() == wall and clock.diagnostics()["source"] == "local"


@pytest.mark.parametrize(("action", "code", "payload", "outcome"), [
    ("media-pause", 200, {"outcome": "confirmed", "mediaPaused": True}, "confirmed"),
    ("media-play", 200, {"outcome": "confirmed", "mediaPaused": False}, "confirmed"),
    ("media-play", 200, {"outcome": "confirmed", "mediaPaused": True}, "unconfirmed"),
    ("media-pause", 200, {"outcome": "confirmed", "mediaPaused": 1}, "unconfirmed"),
    ("media-play", 409, {"outcome": "no-media"}, "no-media"),
    ("media-play", 409, {"outcome": "unsupported"}, "unsupported"),
    ("media-play", 503, {"outcome": "offline"}, "offline"),
])
def test_playback_uses_target_readback_and_receipt_once(action, code, payload, outcome):
    async def check():
        h = Harness()
        h.tv.response = code, payload
        h.bridge.handle(event(action))
        h.bridge.handle(event(action))
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, outcome)]
        assert h.tv.calls == [{"action": action}]
        assert len(h.states) == 1
    asyncio.run(check())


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


@pytest.mark.parametrize(("final", "expected"), [
    ({"outcome": "confirmed", "observed": False}, "confirmed"),
    ({"outcome": "confirmed", "observed": 0}, "unconfirmed"),
    ({"outcome": "unsupported", "reserved": False}, "unsupported"),
])
def test_target_acceptance_requires_matching_reservation_and_boolean(monkeypatch, final, expected):
    async def check():
        h = Harness()
        key = "a" * 32
        proof = {"requestId": key, "action": "media-play", "target": False}
        h.tv.response = 503, {"outcome": "unconfirmed"}
        observations = [
            {"requestId": "b" * 32, "outcome": "running", "action": "media-play", "target": False},
            {**proof, "outcome": "accepted", "action": "media-pause"},
            {**proof, "outcome": "confirmed", "observed": True, "target": True},
            {**proof, "outcome": "checking"},
            {**proof, **final},
        ]
        def read(request_id):
            assert request_id == key
            return 200, observations.pop(0)
        h.tv.receipt = read
        h.bridge.handle(event("media-play", receipt=True))
        h.bridge.handle(event("media-play", receipt=True))
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, expected)] and not observations
        assert h.tv.calls == [{"action": "media-play", "request_id": key}]
        await h.bridge.close()
    monkeypatch.setattr("panel_agent.alice_native_devices.TARGET_POLL_SECONDS", 0)
    asyncio.run(check())


def test_missing_executor_receipt_expires_without_another_post(monkeypatch):
    async def check():
        h = Harness()
        h.tv.response = 503, {"outcome": "unconfirmed"}
        reads = []
        def absent(request_id):
            reads.append(request_id)
            return 404, {"outcome": "unknown"}
        h.tv.receipt = absent
        h.bridge.handle(event("mute-set", muted=True, receipt=True))
        await asyncio.wait_for(h.bridge._jobs["tv"], 1)
        assert reads and set(reads) == {"a" * 32}
        assert len(h.tv.calls) == 1 and h.reports == [(RESULT_EVENT, "unconfirmed")]
        await h.bridge.close()
    monkeypatch.setattr("panel_agent.alice_native_devices.TARGET_COMPLETION_SECONDS", .04)
    monkeypatch.setattr("panel_agent.alice_native_devices.TARGET_POLL_SECONDS", .005)
    asyncio.run(check())


@pytest.mark.parametrize(("action", "params", "response", "expected"), [
    ("screen-off", {}, (200, {"outcome": "confirmed", "screen": "off"}), "confirmed"),
    ("screen-off", {}, (200, {"outcome": "confirmed", "screen": "on"}), "unconfirmed"),
    ("volume-percent", {"percent": 70, "relative": False}, (200, {"outcome": "confirmed", "audio": {"volume": 33}}), "confirmed"),
    ("volume-percent", {"percent": -3, "relative": True}, (503, {"outcome": "offline"}), "offline"),
    ("volume-steps", {"steps": [1, -1, 4]}, (200, {"outcome": "confirmed", "audio": {"volume": 33}}), "confirmed"),
    ("volume-steps", {"steps": [1, 1]}, (200, {"outcome": "accepted"}), "unconfirmed"),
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



@pytest.mark.parametrize("final", ["confirmed", "unconfirmed"])
def test_vpn_receipt_precedes_independent_state(final):
    async def check():
        h = Harness()
        key = "a" * 32
        h.tv.response = (202, {"outcome": "accepted", "requestId": key})
        h.tv.status["nativeVpn"] = {"requestId": key, "outcome": "running"}
        h.bridge.handle(event("vpn-connect"))
        async with asyncio.timeout(1):
            while not h.reports:
                await asyncio.sleep(.01)
        assert h.reports == [(RESULT_EVENT, "accepted")]
        assert h.states == []
        h.bridge.handle(event("vpn-connect", "b"))
        await h.bridge._jobs["busy-tv"]
        h.tv.status.update(vpn=final == "confirmed", nativeVpn={"requestId": key, "outcome": final})
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, "accepted"), (RESULT_EVENT, "busy"), (RESULT_EVENT, final)]
        assert h.tv.calls == [{"action": "vpn-start", "request_id": key}]
        assert h.states[-1]["vpn_connected"] is (final == "confirmed")
        await h.bridge.close()

    asyncio.run(check())


def test_youtube_requires_access_and_an_executor_receipt():
    async def check():
        h = Harness()
        h.enabled = False
        h.bridge.handle(event("youtube-start"))
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, "blocked")]
        assert h.tv.calls == []
        h.enabled = True
        h.tv.response = (202, {"outcome": "accepted", "requestId": "c" * 32})
        h.bridge.handle(event("youtube-start", "b"))
        await h.bridge._jobs["tv"]
        assert h.reports[-1] == (RESULT_EVENT, "unconfirmed")
        assert h.tv.calls == [{"action": "youtube-launch", "request_id": "b" * 32}]
        await h.bridge.close()

    asyncio.run(check())


def test_unavailable_tv_executor_cannot_acknowledge():
    async def check():
        h = Harness()
        h.tv.response = (503, {"outcome": "offline"})
        h.bridge.handle(event("vpn-connect"))
        await h.bridge._jobs["tv"]
        assert h.reports == [(RESULT_EVENT, "offline")]
        await h.bridge.close()

    asyncio.run(check())

def test_asus_acknowledgement_precedes_verified_health():
    async def check():
        h = Harness()
        h.bridge.handle(event("asus-wake"))
        await asyncio.sleep(0)
        assert h.rog.starts == ["system.rog_g703.wake"]
        assert h.reports == [(RESULT_EVENT, "accepted")]
        assert h.states == []
        h.rog.terminal = SimpleNamespace(status="online", result={"onlineConfirmed": True})
        h.rog.device.observed_health = lambda **_: True
        await h.bridge._jobs["asus"]
        assert h.reports == [(RESULT_EVENT, "accepted"), (RESULT_EVENT, "confirmed")]
        assert h.states[-1]["asus_ready"] is True
        await h.bridge.close()

    asyncio.run(check())


@pytest.fixture
def gateway_module():
    path = CONFIG / "config/custom_components/artem_native_devices/native_gateway.py"
    spec = importlib.util.spec_from_file_location("native_gateway_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ha_access_after_wake_does_not_invent_a_screen_state(gateway_module, caplog):
    async def check():
        h = Harness()
        requests = []
        gateway = gateway_module.NativeGateway(requests.append)
        h.tv.status.update(wakefulness="Awake", screen="unknown", volume=10, minVolume=0, maxVolume=20)
        h.bridge.clock = lambda: datetime.now(timezone.utc)
        for _ in range(2):
            await h.bridge._publish_state()
        assert caplog.text.count("Native Alice HA report accepted") == 1
        assert "volume=10" not in caplog.text
        report = h.states[-1]
        assert report["tv_awake"] and report["screen"] is None
        gateway.state(report)
        assert gateway.available("screen-on") and gateway.available("screen-off")
        assert gateway.available("volume-percent") and gateway.snapshot["screen"] is None
        assert not gateway.available("media-pause")
        assert not gateway.available("unrecognized-action")
        gateway.expire()
        assert not gateway.available("screen-on")
        assert requests == [] and h.tv.calls == []
        gateway.close()
        await h.bridge.close()

    with caplog.at_level("INFO"):
        asyncio.run(check())


@pytest.mark.parametrize(("status", "writable", "allowed"), [
    ({"availability": "connecting"}, True, False),
    ({"availability": "offline"}, True, False),
    ({"controls": {}}, True, False),
    ({"screen": "sleeping"}, True, False),
    ({"wakefulness": "Asleep"}, True, False),
    ({"wakefulness": "Asleep", "screen": "on"}, True, False),
    ({"wakefulness": None}, True, False),
    ({"screen": None}, True, False),
    ({}, False, False),
    ({"screen": "off", "wakefulness": None}, True, True),
    ({"screen": "on"}, True, True),
    ({}, True, True),
])
def test_ha_screen_requires_verified_wake_or_known_backlight(gateway_module, status, writable, allowed):
    async def check():
        gateway = gateway_module.NativeGateway(lambda _: pytest.fail("unexpected action"))
        raw = dict(availability="online", controls={"nativeHome": True}, screen="unknown", wakefulness="Awake")
        gateway.state({**tv_state({**raw, **status}), "tv_writable": writable,
                       "observed_at": datetime.now(timezone.utc).isoformat()})
        assert gateway.available("screen-on") is allowed
        assert gateway.available("screen-off") is allowed
        gateway.close()
    asyncio.run(check())


def test_ha_ignores_old_or_malformed_wake(gateway_module):
    async def check():
        gateway = gateway_module.NativeGateway(lambda _: pytest.fail("unexpected action"))
        base = dict(tv_online=True, tv_writable=True, screen=None)
        stale = datetime.now(timezone.utc) - timedelta(seconds=gateway_module.FRESH_SECONDS + 1)
        gateway.state({**base, "tv_awake": True, "observed_at": stale.isoformat()})
        assert not gateway.available("screen-on")
        for extra in ({}, {"tv_awake": "true"}, {"tv_awake": True, "screen": "sleeping"}):
            gateway.state({**base, **extra, "observed_at": datetime.now(timezone.utc).isoformat()})
            assert not gateway.available("screen-on")
        gateway.close()
    asyncio.run(check())


def test_ha_gateway_timeout_ignores_late_result_and_requires_correlated_confirmation(gateway_module):
    module = gateway_module

    async def check():
        requests = []
        gateway = module.NativeGateway(requests.append, accept_timeout=0.02)
        gateway.state({
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "tv_online": True, "tv_writable": True, "vpn_available": True,
        })
        with pytest.raises(module.NativeDeviceError, match="unconfirmed"):
            await gateway.execute("vpn-connect")
        assert len(requests) == 1
        with pytest.raises(module.NativeDeviceError, match="busy"):
            await gateway.execute("vpn-connect")
        gateway.result({"request_id": requests[0]["request_id"], "outcome": "confirmed"})
        next_command = asyncio.create_task(gateway.execute("vpn-connect"))
        await asyncio.sleep(0)
        gateway.result({"request_id": requests[0]["request_id"], "outcome": "confirmed"})
        assert not next_command.done()
        gateway.result({"request_id": requests[1]["request_id"], "outcome": "accepted"})
        await next_command
        with pytest.raises(module.NativeDeviceError, match="busy"):
            await gateway.execute("vpn-connect")
        gateway.result({"request_id": requests[1]["request_id"], "outcome": "confirmed"})
        gateway.expire()
        with pytest.raises(module.NativeDeviceError, match="offline"):
            await gateway.execute("vpn-connect")
        gateway.close()

    asyncio.run(check())


def online_volume_gateway(module, requests, *, timeout=1):
    gateway = module.NativeGateway(requests.put_nowait, timeout=timeout)
    gateway.state({"observed_at": datetime.now(timezone.utc).isoformat(),
                   "tv_online": True, "tv_writable": True, "volume_percent": 20, "volume_steps_supported": True})
    return gateway


@pytest.mark.parametrize("steps", [[1, 1, 1, 1], [-1, -1, -1, -1], [1, -1, 1, -1]])
def test_ha_volume_presses_wait_for_their_ordered_batch_readback(gateway_module, steps):
    async def check():
        requests = asyncio.Queue()
        gateway = online_volume_gateway(gateway_module, requests)
        def tap(step):
            return asyncio.create_task(gateway.execute("volume-percent", percent=step, relative=True))
        first = tap(steps[0])
        one = await asyncio.wait_for(requests.get(), 1)
        assert one["action"] == "volume-percent" and one["percent"] == steps[0]
        following = [tap(step) for step in steps[1:]]
        await asyncio.sleep(0)
        with pytest.raises(gateway_module.NativeDeviceError, match="busy"):
            await gateway.execute("volume-percent", percent=60, relative=False)
        gateway.result({"request_id": one["request_id"], "outcome": "confirmed"})
        await first
        batch = await asyncio.wait_for(requests.get(), 1)
        assert batch["action"] == "volume-steps" and batch["steps"] == steps[1:]
        assert one["request_id"] != batch["request_id"]
        gateway.result({"request_id": one["request_id"], "outcome": "confirmed"})
        gateway.result({"request_id": batch["request_id"], "outcome": "accepted"})
        assert not any(task.done() for task in following)
        gateway.result({"request_id": batch["request_id"], "outcome": "confirmed"})
        await asyncio.gather(*following)
        assert requests.empty()
        gateway.close()
    asyncio.run(check())


def test_unknown_volume_result_stops_queued_presses_and_ignores_late_receipt(gateway_module):
    async def check():
        requests = asyncio.Queue()
        gateway = online_volume_gateway(gateway_module, requests, timeout=0.1)
        def tap():
            return asyncio.create_task(gateway.execute("volume-percent", percent=1, relative=True))
        first = tap()
        sent = await asyncio.wait_for(requests.get(), 1)
        waiting = [tap() for _ in range(gateway_module.MAX_VOLUME_STEPS)]
        await asyncio.sleep(0)
        with pytest.raises(gateway_module.NativeDeviceError, match="busy"):
            await tap()
        with pytest.raises(gateway_module.NativeDeviceError, match="unconfirmed"):
            await first
        errors = await asyncio.gather(*waiting, return_exceptions=True)
        assert all(isinstance(exc, gateway_module.NativeDeviceError) for exc in errors)
        gateway.result({"request_id": sent["request_id"], "outcome": "confirmed"})
        assert requests.empty()
        gateway.close()
    asyncio.run(check())


def test_cancelled_volume_press_is_not_sent_when_executor_becomes_free(gateway_module):
    async def check():
        requests = asyncio.Queue()
        gateway = online_volume_gateway(gateway_module, requests)
        first = asyncio.create_task(gateway.execute("volume-percent", percent=1, relative=True))
        sent = await asyncio.wait_for(requests.get(), 1)
        cancelled = asyncio.create_task(gateway.execute("volume-percent", percent=-1, relative=True))
        await asyncio.sleep(0)
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
        gateway.result({"request_id": sent["request_id"], "outcome": "confirmed"})
        await first
        assert requests.empty()
        gateway.close()
    asyncio.run(check())


def test_older_executor_receives_individual_relative_commands(gateway_module):
    async def check():
        requests = asyncio.Queue()
        gateway = online_volume_gateway(gateway_module, requests)
        gateway.snapshot.pop("volume_steps_supported")
        steps = [1, -1, 1]
        callers = [asyncio.create_task(gateway.execute("volume-percent", percent=v, relative=True)) for v in steps]
        for expected in steps:
            command = await asyncio.wait_for(requests.get(), 1)
            assert (command["action"], command["percent"], command["relative"]) == ("volume-percent", expected, True)
            assert requests.empty()
            gateway.result({"request_id": command["request_id"], "outcome": "confirmed"})
        await asyncio.gather(*callers)
        gateway.close()
    asyncio.run(check())


def test_queue_deadline_drops_only_unsent_presses(gateway_module, monkeypatch):
    monkeypatch.setattr(gateway_module, "VOLUME_QUEUE_TIMEOUT", .01)
    async def check():
        requests = asyncio.Queue()
        gateway = online_volume_gateway(gateway_module, requests)
        first = asyncio.create_task(gateway.execute("volume-percent", percent=1, relative=True))
        sent = await asyncio.wait_for(requests.get(), 1)
        waiting = asyncio.create_task(gateway.execute("volume-percent", percent=1, relative=True))
        await asyncio.sleep(.035)
        gateway.result({"request_id": sent["request_id"], "outcome": "confirmed"})
        await first
        with pytest.raises(gateway_module.NativeDeviceError, match="busy"):
            await waiting
        assert requests.empty()
        gateway.close()
    asyncio.run(check())


@pytest.mark.skipif(not hasattr(asyncio, "eager_task_factory"), reason="Eager tasks require Python 3.12")
def test_immediate_executor_refusal_releases_the_volume_worker(gateway_module):
    async def check():
        gateway = online_volume_gateway(gateway_module, asyncio.Queue())
        gateway.fire = lambda payload: gateway.result({"request_id": payload["request_id"], "outcome": "blocked"})
        loop = asyncio.get_running_loop()
        original_factory = loop.get_task_factory()
        loop.set_task_factory(asyncio.eager_task_factory)
        try:
            for _ in range(2):
                with pytest.raises(gateway_module.NativeDeviceError, match="blocked"):
                    await gateway.execute("volume-percent", percent=1, relative=True)
                assert gateway.volume_worker is None
        finally:
            loop.set_task_factory(original_factory)
            gateway.close()
    asyncio.run(check())


def test_next_volume_request_can_arrive_during_previous_http_result_publication():
    async def check():
        h = Harness()
        h.tv.response = (200, {"outcome": "confirmed", "audio": {"volume": 21}})
        reported, release = asyncio.Event(), asyncio.Event()
        async def late_return(kind, payload):
            await h.publish(kind, payload)
            if payload["request_id"] == "a" * 32:
                reported.set()
                await release.wait()
        h.bridge.publish = late_return
        h.bridge.handle(event("volume-percent", percent=1, relative=True))
        await asyncio.wait_for(reported.wait(), 1)
        h.bridge.handle(event("volume-steps", "b", steps=[1, 1]))
        try:
            await asyncio.wait_for(h.bridge._jobs["tv"], 1)
            assert h.reports == [(RESULT_EVENT, "confirmed")] * 2
        finally:
            release.set()
            await h.bridge.close()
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
