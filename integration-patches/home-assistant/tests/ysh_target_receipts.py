"""Run inside the pinned YSH 1.1.3 suite with the patched test Executor (see TV_NATIVE_PLAYBACK.md)."""
import asyncio
import importlib.util
import json
import os
import time
from collections import OrderedDict
from http.client import IncompleteRead
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
import yaml
from homeassistant.core import Context, callback
from homeassistant.setup import async_setup_component

from custom_components.artem_native_devices import DOMAIN
from custom_components.artem_native_devices import native_gateway, volume_cloud
from custom_components.artem_native_devices.native_gateway import COMMAND_EVENT, RESULT_EVENT
from custom_components.yandex_smart_home.config_schema import ENTITY_SCHEMA
from custom_components.yandex_smart_home.device import Device
from custom_components.yandex_smart_home.handlers import async_devices_action
from custom_components.yandex_smart_home.helpers import RequestData, SmartHomePlatform
from custom_components.yandex_smart_home.notifier import NotifierConfig, YandexDirectNotifier
from panel_agent.alice_native_devices import AliceNativeDevices
from panel_agent.tv_api import TVExecutorClient
from tests import MockConfigEntryData, generate_entity_filter

TV = "media_player.artem_native_tv"


def setup_http_fixture():
    root = Path(os.environ["ARTEM_REPO"])
    spec = importlib.util.spec_from_file_location("executor_fixture", root / "integration-patches/home-tv-control/test_native_executor.py")
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    fixture.EXECUTOR = fixture.load_executor(os.environ["ARTEM_TEST_EXECUTOR"])
    http = fixture.NativeExecutorHttpTests("test_native_mute_and_volume_over_http")
    http.setUp()
    return http, fixture.EXECUTOR


class Bench:
    def __init__(self, hass, entry, http, client):
        self.hass, self.entry, self.http, self.client = hass, entry, http, client
        self.commands, self.results, self.writes = [], [], []
        self.allowed = True
        self.timeline = []
        self.lost_reply = False
        invoke = client.invoke

        def invoke_once(command=None):
            if command is not None:
                self.writes.append(command)
            return invoke(command)

        client.invoke = invoke_once
        open_request = client.opener.open

        def open_response(req, timeout):
            response = open_request(req, timeout=timeout)
            if self.lost_reply and response.status == 202:
                self.lost_reply = False
                def truncated(*args):
                    raise IncompleteRead(b"{", 40)
                response.read = truncated
            return response

        client.opener.open = open_response
        access = SimpleNamespace(
            authorize=lambda *_args, **_kw: SimpleNamespace(allowed=self.allowed),
            audit_capability=lambda *_args, **_kw: None,
        )
        rog = SimpleNamespace(device=SimpleNamespace(configured=False, observed_health=lambda **_: False))
        self.bridge = AliceNativeDevices(tv=client, rog=rog, access=access, enabled=lambda: True, subscribed=lambda: True,
                                         publish=self.publish)
        self.remove = hass.bus.async_listen(COMMAND_EVENT, self.on_command)

    @callback
    def on_command(self, event):
        self.commands.append(event.data)
        self.bridge.handle({"event_type": COMMAND_EVENT, "time_fired": event.time_fired.isoformat(),
                            "origin": "LOCAL", "context": {"id": event.context.id}, "data": dict(event.data)})

    async def publish(self, kind, payload):
        if kind == RESULT_EVENT:
            self.results.append((payload["request_id"], payload["outcome"]))
            self.timeline.append((payload["outcome"], time.perf_counter()))
        self.hass.bus.async_fire(kind, payload)

    def state(self):
        device = Device(self.hass, self.entry, TV, self.hass.states.get(TV))
        return {cap.state.instance: cap.state.value for cap in device.query().capabilities}

    async def press(self, instance, target):
        capability = {"type": "devices.capabilities.toggle", "state": {"instance": instance, "value": target}}
        return await self.send(self.message(capability))

    @staticmethod
    def message(capability):
        return json.dumps({"payload": {"devices": [{"id": TV, "capabilities": [capability]}]}})

    async def send(self, message):
        request = RequestData(self.entry, Context(), SmartHomePlatform.YANDEX, "fixture", "fixture")
        response = await async_devices_action(self.hass, request, message)
        [device] = response.devices
        return (device.capabilities[0].state.action_result if device.capabilities else device.action_result).status

    async def settle(self):
        await asyncio.gather(*self.bridge._jobs.values())
        await self.hass.async_block_till_done()


@pytest_asyncio.fixture
async def bench(hass_platform, config_entry_cloud, tmp_path, socket_enabled):
    hass = hass_platform
    config = yaml.safe_load(Path(__file__).with_name("artem-native-yandex.yaml").read_text())
    entry = MockConfigEntryData(hass, config_entry_cloud, entity_config={
        TV: ENTITY_SCHEMA(config["yandex_smart_home"]["entity_config"][TV]),
    }, entity_filter=generate_entity_filter(include_entity_globs=[TV]))
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {}})
    await hass.async_block_till_done()
    http, module = setup_http_fixture()
    http.tv.screen = "on"
    http.tv.playback = 3
    http.executor.refresh()
    token = tmp_path / "loopback-fixture-token"
    token.write_text(http.token)
    b = Bench(hass, entry, http, TVExecutorClient(token, http.server.server_port))
    b.executor_module = module
    try:
        await b.bridge._publish_state()
        await hass.async_block_till_done()
        yield b
    finally:
        b.remove()
        await b.bridge.close()
        hass.data[DOMAIN].close()
        await asyncio.to_thread(http.doCleanups)


@pytest.mark.parametrize("delay", [4.24, 5.2])
@pytest.mark.parametrize(("instance", "target"), [("mute", False), ("pause", True), ("pause", False)])
async def test_late_physical_readback_returns_early_and_reports_actual_state(bench, monkeypatch, delay, instance, target):
    b = bench
    android = b.http.tv
    android.muted = instance == "mute"
    android.playback = 2 if instance == "pause" and not target else 3
    b.http.executor.refresh()
    await b.bridge._publish_state()
    await b.hass.async_block_till_done()
    assert b.state()[instance] is not target
    # The key arrives promptly. Android publishes the new state only after the specified delay.
    shell = android.shell
    due = None
    def delayed(command, *, timeout):
        nonlocal due
        if command in ("input keyevent KEYCODE_VOLUME_MUTE", "cmd media_session dispatch pause", "cmd media_session dispatch play"):
            old = android.muted, android.playback
            result = shell(command, timeout=timeout)
            android.muted, android.playback = old
            due = time.perf_counter() + delay
            return result
        if due is not None and time.perf_counter() >= due:
            if instance == "mute":
                android.muted = target
            else:
                android.playback = 2 if target else 3
            due = None
        return shell(command, timeout=timeout)
    monkeypatch.setattr(android, "shell", delayed)
    b.lost_reply = delay > 5  # Discard the real POST reply after the Executor has reserved the action.
    notifier = YandexDirectNotifier(b.hass, b.entry, NotifierConfig(user_id="fixture", token="fixture", skill_id="fixture"),
                                    b.entry._get_trackable_templates(), b.entry._get_trackable_entity_states())
    sent = AsyncMock()
    monkeypatch.setattr(notifier, "_async_send_request", sent)
    with patch("custom_components.yandex_smart_home.notifier.async_call_later"):
        await notifier.async_setup()
        try:
            t = time.perf_counter()
            assert await b.press(instance, target) == "DONE"
            admission = time.perf_counter() - t
            assert admission < 1.65 and b.commands[0]["receipt"] is True
            [request] = b.commands
            key = request["request_id"]
            assert b.results == [(key, "accepted")] and b.state()[instance] is not target
            assert await b.press(instance, target) == "ERROR"  # Group still reserved.
            await b.settle()
            await notifier._async_report_states()
            await asyncio.sleep(0)
            assert b.results == [(key, "accepted"), (key, "confirmed")]
            assert b.state()[instance] is target and len(b.writes) == len(android.effects) == 1
            callbacks = [c.state.value for call in sent.await_args_list for dev in call.args[1].payload.devices
                         for c in (dev.capabilities or []) if c.state.instance == instance]
            assert callbacks == [target]
            final = b.timeline[-1][1] - t
            assert final >= delay
            assert await b.press(instance, target) == "DONE"
            await b.settle()
            assert len(android.effects) == 1 and b.results[-1][1] == "confirmed"
            print(f"physical fixture {instance}={target} delay={delay}s accepted={admission:.3f}s final={final:.3f}s keys=1")
        finally:
            await notifier.async_unload()


@pytest.mark.parametrize(("instance", "target"), [("mute", True), ("pause", True), ("pause", False)])
async def test_missing_readback_after_acceptance_never_replays_a_key(bench, monkeypatch, instance, target):
    b = bench
    android = b.http.tv
    android.playback = 2 if not target else 3
    release = Event()
    shell = android.shell

    def lose_observation(command, *, timeout):
        result = shell(command, timeout=timeout)
        if android.effects and command.startswith("dumpsys"):
            release.wait(2)
            return ""
        return result

    monkeypatch.setattr(android, "shell", lose_observation)
    monkeypatch.setattr(b.executor_module, "TARGET_READBACK", 0.1)
    try:
        assert await b.press(instance, target) == "DONE"
        assert [outcome for _, outcome in b.results] == ["accepted"]
    finally:
        release.set()
    await b.settle()
    key = b.commands[0]["request_id"]
    assert b.results == [(key, "accepted"), (key, "unconfirmed")]
    assert b.state().get(instance) is None
    group = "mute" if instance == "mute" else "playback"
    assert b.hass.states.get(TV).attributes[group + "_command_outcome"] == "unconfirmed"
    assert not b.hass.data[DOMAIN].pending and not b.http.executor.command_lock.locked()
    assert len(b.writes) == len(android.effects) == 1


async def test_expired_result_cannot_complete_next_command(bench, monkeypatch):
    b = bench
    gateway = b.hass.data[DOMAIN]
    monkeypatch.setattr(native_gateway, "TARGET_TIMEOUT", .35)

    async def hold_terminal(kind, data):
        if kind != RESULT_EVENT or data["outcome"] == "accepted":
            await b.publish(kind, data)

    b.bridge.publish = hold_terminal
    assert await b.press("mute", True) == "DONE"
    await b.settle()
    first = b.commands[-1]["request_id"]
    assert gateway.outcomes["mute-set"] == "running" and gateway.pending["tv"][0] == first
    await asyncio.sleep(.40)
    assert gateway.outcomes["mute-set"] == "unconfirmed" and not gateway.pending
    assert b.state()["mute"] is True  # Independently measured even though the terminal event was lost.
    assert await b.press("mute", False) == "DONE"
    second = b.commands[-1]["request_id"]
    gateway.result({"request_id": first, "outcome": "confirmed"})
    assert gateway.pending["tv"][0] == second and gateway.outcomes["mute-set"] == "running"
    await b.settle()
    assert b.http.receipt(second)[1]["observed"] is False
    gateway.result({"request_id": second, "outcome": "confirmed"})
    assert not gateway.pending and b.state()["mute"] is False
    assert len(b.writes) == len(b.http.tv.effects) == 2


@pytest.mark.parametrize("reason", ["no-media", "unsupported", "blocked", "offline", "busy"])
async def test_preflight_refusal_never_acknowledges_execution(bench, monkeypatch, reason):
    b = bench
    if reason == "no-media":
        b.http.tv.playback = None
    elif reason == "unsupported":
        b.http.tv.media_actions = 512
    elif reason == "blocked":
        b.allowed = False
    elif reason == "offline":
        def disconnected(*_args, **_kwargs):
            raise b.executor_module.DeviceUnavailable()
        monkeypatch.setattr(b.http.tv, "shell", disconnected)
    else:
        b.http.executor.command_lock.acquire()
    try:
        assert await b.press("pause", True) == "ERROR"
    finally:
        if reason == "busy":
            b.http.executor.command_lock.release()
    await b.settle()
    assert b.results == [(b.commands[0]["request_id"], reason)]
    assert not b.http.tv.effects and not b.hass.data[DOMAIN].pending


@pytest.mark.parametrize(("following", "action"), [
    ("absolute", "volume-percent"), ("mute", "mute-set"), ("pause", "media-pause"), ("play", "media-play"),
])
async def test_relative_frame_finishes_before_next_tv_mutation(bench, monkeypatch, following, action):
    b = bench
    android = b.http.tv
    if following == "play":
        android.playback = 2
    applied, release = Event(), Event()
    shell = android.shell

    def hold_first_volume_write(command, *, timeout):
        result = shell(command, timeout=timeout)
        if command.startswith("cmd media_session volume") and not applied.is_set():
            applied.set()
            release.wait(2)
        return result

    monkeypatch.setattr(android, "shell", hold_first_volume_write)
    socket = SimpleNamespace(closed=False, send_str=AsyncMock())
    def frame(key, kind, **state):
        return SimpleNamespace(request_id=key, platform="yandex", action="/user/devices/action",
                               message=b.message({"type": "devices.capabilities." + kind, "state": state}))

    first = frame("relative", "range", instance="volume", relative=True, value=10)
    if following == "absolute":
        next_frame = frame("next", "range", instance="volume", relative=False, value=50)
    else:
        next_frame = frame("next", "toggle", instance="mute" if following == "mute" else "pause", value=following != "play")
    async with volume_cloud.volume_messages(socket, OrderedDict()) as dispatch:
        await dispatch(first, lambda: b.send(first.message))
        try:
            assert await asyncio.to_thread(applied.wait, 1)
            barrier = asyncio.create_task(dispatch(next_frame, lambda: b.send(next_frame.message)))
            await asyncio.sleep(.02)
            assert len(b.commands) == 1 and not barrier.done()
        finally:
            release.set()
        await asyncio.wait_for(barrier, 2)
    await b.settle()
    assert [c["action"] for c in b.commands] == ["volume-percent", action]
    assert [call.args[0] for call in socket.send_str.await_args_list] == ["DONE", "DONE"]
    assert b.results[0] == (b.commands[0]["request_id"], "confirmed")
    assert b.results[-1] == (b.commands[1]["request_id"], "confirmed")
    assert len(b.writes) == len(android.effects) == 2
