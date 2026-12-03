"""Copy to tests/test_artem_native_actions.py in the unmodified YSH v1.1.3 checkout."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import yaml
from aiohttp import WSMessage, WSMsgType
from homeassistant.core import Context
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component

from custom_components.artem_native_devices import DOMAIN
from custom_components.artem_native_devices.native_gateway import COMMAND_EVENT, RESULT_EVENT, STATE_EVENT
from custom_components.yandex_smart_home.cloud import CloudManager
from custom_components.yandex_smart_home.config_schema import ENTITY_SCHEMA
from custom_components.yandex_smart_home.device import Device
from custom_components.yandex_smart_home.handlers import async_devices_action
from custom_components.yandex_smart_home.helpers import RequestData, SmartHomePlatform
from custom_components.yandex_smart_home.notifier import NotifierConfig, YandexDirectNotifier
from custom_components.yandex_smart_home.schema import ResponseCode
from tests import MockConfigEntryData, generate_entity_filter

VPN = "button.artem_tv_vpn"
ASUS = "button.artem_asus_wake"


async def test_native_launch_acceptance_and_report(hass_platform, monkeypatch):
    hass = hass_platform
    config_path = Path(__file__).with_name("artem-native-yandex.yaml")
    config = yaml.safe_load(config_path.read_text())["yandex_smart_home"]["entity_config"]
    for entity in (VPN, ASUS):
        config[entity]["state_template"] = Template(config[entity]["state_template"], hass)
    entry = MockConfigEntryData(hass=hass, entity_config={entity: config[entity] for entity in (VPN, ASUS)},
                                entity_filter=generate_entity_filter(include_entity_globs=["button.artem_*"]))
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {}})
    await hass.async_block_till_done()

    def observation(vpn, asus):
        hass.bus.async_fire(STATE_EVENT, {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "tv_online": True, "tv_writable": True, "vpn_available": True, "vpn_connected": vpn,
            "asus_available": True, "asus_ready": asus,
        })

    def device(entity):
        return Device(hass, entry, entity, hass.states.get(entity))

    async def action_request(entity, value):
        request = RequestData(entry, Context(), SmartHomePlatform.YANDEX, "fixture", "fixture")
        payload = json.dumps({"payload": {"devices": [{"id": entity, "capabilities": [
            {"type": "devices.capabilities.on_off", "state": {"instance": "on", "value": value}}
        ]}]}})
        response = await async_devices_action(hass, request, payload)
        [result] = response.devices
        return result.capabilities[0].state.action_result if result.capabilities else result.action_result

    async def report():
        await hass.async_block_till_done()
        await notifier._async_report_states()
        await asyncio.sleep(0)

    observation(False, False)
    await hass.async_block_till_done()
    for entity in (VPN, ASUS):
        assert device(entity).query().capabilities[0].state.value is False
        capability, = device(entity).get_capabilities()
        assert capability.retrievable and capability.reportable

    notifier = YandexDirectNotifier(hass, entry, NotifierConfig(user_id="fixture", token="fixture", skill_id="fixture"),
                                    entry._get_trackable_templates(), entry._get_trackable_entity_states())
    send = AsyncMock()
    monkeypatch.setattr(notifier, "_async_send_request", send)
    with patch("custom_components.yandex_smart_home.notifier.async_call_later"):
        await notifier.async_setup()
        actions = []
        release = asyncio.Event()
        async def physical(event):
            request_id = event.data["request_id"]
            action = event.data["action"]
            actions.append(action)
            if action == "asus-wake":
                hass.bus.async_fire(RESULT_EVENT, {"request_id": request_id, "outcome": "accepted"})
                await release.wait()
                hass.bus.async_fire(RESULT_EVENT, {"request_id": request_id, "outcome": "unconfirmed"})
                return
            hass.bus.async_fire(RESULT_EVENT, {"request_id": request_id, "outcome": "accepted"})
            await release.wait()
            observation(True, False)
            hass.bus.async_fire(RESULT_EVENT, {"request_id": request_id, "outcome": "confirmed"})

        remove = hass.bus.async_listen(COMMAND_EVENT, physical)
        try:
            loop = asyncio.get_running_loop()
            started = loop.time()
            assert (await asyncio.wait_for(action_request(VPN, True), 1.8)).status == "DONE"
            assert (await asyncio.wait_for(action_request(ASUS, True), 1.8)).status == "DONE"
            assert hass.states.get(VPN).attributes["execution_outcome"] == "running"
            print(f"YSH action acknowledgements: {loop.time() - started:.3f}s for two actions")
            assert device(VPN).query().capabilities[0].state.value is False
            assert device(ASUS).query().capabilities[0].state.value is False
            assert notifier._pending.empty
            assert (await action_request(VPN, True)).status == "ERROR"
            assert (await action_request(ASUS, False)).status == "ERROR"
            assert (await action_request(VPN, False)).status == "ERROR"
            assert actions == ["vpn-connect", "asus-wake"]
            await asyncio.sleep(3.1)
            assert not release.is_set() and notifier._pending.empty
            release.set()
            await report()
            assert device(VPN).query().capabilities[0].state.value is True
            assert device(ASUS).query().capabilities[0].state.value is False
            assert hass.states.get(ASUS).attributes["execution_outcome"] == "unconfirmed"
            send.assert_awaited_once()
            assert send.call_args.args[0].endswith("/callback/state")
            [change] = send.call_args.args[1].payload.devices
            assert change.id == VPN and change.capabilities[0].state.value is True

            send.reset_mock()
            observation(None, None)
            await report()
            assert device(VPN).query().error_code == ResponseCode.DEVICE_UNREACHABLE
            assert device(ASUS).query().error_code == ResponseCode.DEVICE_UNREACHABLE
            assert send.await_count == 0, "Availability loss generated a false off notification"
            assert (await action_request(VPN, True)).error_code == ResponseCode.DEVICE_UNREACHABLE
            assert actions == ["vpn-connect", "asus-wake"]

            observation(True, None)
            await hass.async_block_till_done()
            observation(None, None)
            await report()
            send.assert_not_awaited()

            observation(False, None)
            await report()
            send.assert_awaited_once()
            assert send.call_args.args[1].payload.devices[0].capabilities[0].state.value is False
        finally:
            release.set()
            remove()
            await notifier.async_unload()


async def test_youtube_button_reports_acceptance_then_late_failure(hass_platform):
    hass = hass_platform
    entity = "button.artem_tv_youtube"
    config = yaml.safe_load(Path(__file__).with_name("artem-native-yandex.yaml").read_text())
    entry = MockConfigEntryData(hass=hass, entity_config={entity: config["yandex_smart_home"]["entity_config"][entity]},
                                entity_filter=generate_entity_filter(include_entity_globs=[entity]))
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {}})
    await hass.async_block_till_done()
    hass.bus.async_fire(STATE_EVENT, {"observed_at": datetime.now(timezone.utc).isoformat(),
                                     "tv_online": True, "tv_writable": True, "youtube_available": True})
    await hass.async_block_till_done()
    ids = []

    async def accept(event):
        assert event.data["action"] == "youtube-start"
        ids.append(event.data["request_id"])
        hass.bus.async_fire(RESULT_EVENT, {"request_id": ids[-1], "outcome": "accepted"})

    async def invoke(on):
        request = RequestData(entry, Context(), SmartHomePlatform.YANDEX, "fixture", "fixture")
        payload = {"payload": {"devices": [{"id": entity, "capabilities": [
            {"type": "devices.capabilities.on_off", "state": {"instance": "on", "value": on}}
        ]}]}}
        response = await async_devices_action(hass, request, json.dumps(payload))
        [device] = response.devices
        return device.capabilities[0].state.action_result if device.capabilities else device.action_result

    remove = hass.bus.async_listen(COMMAND_EVENT, accept)
    try:
        assert (await asyncio.wait_for(invoke(True), 1.65)).status == "DONE"
        assert hass.states.get(entity).attributes["execution_outcome"] == "running"
        assert "confirmed_on" not in hass.states.get(entity).attributes
        assert (await invoke(False)).status == "ERROR"
        assert (await invoke(True)).status == "ERROR"
        assert len(ids) == 1
        hass.bus.async_fire(RESULT_EVENT, {"request_id": ids[0], "outcome": "unconfirmed"})
        await hass.async_block_till_done()
        assert hass.states.get(entity).attributes["execution_outcome"] == "unconfirmed"
    finally:
        remove()


async def test_cloud_volume_frames_wait_for_confirmed_ordered_batches(hass_platform, config_entry_cloud):
    hass = hass_platform
    entity = "media_player.artem_native_tv"
    config = yaml.safe_load(Path(__file__).with_name("artem-native-yandex.yaml").read_text())
    entry = MockConfigEntryData(hass, config_entry_cloud, entity_config={
        entity: ENTITY_SCHEMA(config["yandex_smart_home"]["entity_config"][entity]),
    }, entity_filter=generate_entity_filter(include_entity_globs=[entity]))
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {}})
    await hass.async_block_till_done()
    hass.bus.async_fire(STATE_EVENT, {
        "observed_at": datetime.now(timezone.utc).isoformat(), "tv_online": True, "tv_writable": True,
        "screen": "on", "volume_percent": 20, "volume_steps_supported": True,
    })
    await hass.async_block_till_done()
    frames, replies, commands = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()

    class Socket:
        closed = False
        close_code = None

        async def __aiter__(self):
            while (frame := await frames.get()) is not None:
                yield WSMessage(WSMsgType.TEXT, json.dumps(frame), "")
            self.closed = True

        async def send_str(self, response):
            replies.put_nowait(json.loads(response))

    async def record(event):
        commands.put_nowait(event.data)

    def press(key, step):
        capability = {"type": "devices.capabilities.range", "state": {"instance": "volume", "relative": True, "value": step}}
        message = {"payload": {"devices": [{"id": entity, "capabilities": [capability]}]}}
        frames.put_nowait({"request_id": key, "platform": "yandex", "action": "/user/devices/action",
                           "message": json.dumps(message)})

    remove = hass.bus.async_listen(COMMAND_EVENT, record)
    manager = CloudManager(hass, entry)
    manager._session = AsyncMock()
    manager._session.ws_connect.return_value = Socket()
    connection = asyncio.create_task(manager.async_connect())
    try:
        for index, steps in enumerate(([1, 1, 1, 1], [-1, -1, -1, -1], [1, -1, 1, -1])):
            keys = [f"press-{index}-{i}" for i in range(len(steps))]
            press(keys[0], steps[0])
            one = await asyncio.wait_for(commands.get(), 1)
            press(keys[0], steps[0])  # Same request ID while in flight.
            if index == 1:
                frames.put_nowait({"request_id": "read-between", "platform": "yandex", "action": "/user/devices/query",
                                   "message": json.dumps({"devices": [{"id": entity}]})})
            for key, step in zip(keys[1:], steps[1:]):
                press(key, step)
            async with asyncio.timeout(1):
                while len(hass.data[DOMAIN].volume_waiting) != len(steps) - 1:
                    await asyncio.sleep(.001)
            if index == 1:
                query = await asyncio.wait_for(replies.get(), 1)
                assert query["request_id"] == "read-between"
                caps = query["payload"]["devices"][0]["capabilities"]
                volume, = [c["state"]["value"] for c in caps if c["state"]["instance"] == "volume"]
                assert volume == hass.states.get(entity).attributes["volume_percent"]
            assert one["percent"] == steps[0] and one["relative"] is True and replies.empty()
            hass.bus.async_fire(RESULT_EVENT, {"request_id": one["request_id"], "outcome": "confirmed"})
            batch = await asyncio.wait_for(commands.get(), 1)
            assert batch["action"] == "volume-steps" and batch["steps"] == steps[1:]
            first = await asyncio.wait_for(replies.get(), 1)
            assert first["request_id"] == keys[0] and replies.empty()
            hass.bus.async_fire(RESULT_EVENT, {"request_id": batch["request_id"], "outcome": "confirmed"})
            results = [first] + [await asyncio.wait_for(replies.get(), 1) for _ in steps[1:]]
            assert {r["request_id"] for r in results} == set(keys)
            assert all(r["payload"]["devices"][0]["capabilities"][0]["state"]["action_result"]["status"] == "DONE"
                       for r in results)
            press(keys[0], steps[0])  # A redelivery after completion returns the original receipt.
            assert await asyncio.wait_for(replies.get(), 1) == first
            press(keys[0], -steps[0])
            conflict = await asyncio.wait_for(replies.get(), 1)
            assert conflict["payload"]["devices"][0]["action_result"]["error_code"] == "INVALID_ACTION"
            assert commands.empty()
    finally:
        remove()
        hass.data[DOMAIN].close()
        frames.put_nowait(None)
        await asyncio.wait_for(connection, 5)


async def test_tv_pause_on_existing_card_uses_current_android_playback(hass_platform, config_entry_cloud):
    hass = hass_platform
    entity = "media_player.artem_native_tv"
    config = yaml.safe_load(Path(__file__).with_name("artem-native-yandex.yaml").read_text())
    entry = MockConfigEntryData(hass, config_entry_cloud, entity_config={
        entity: ENTITY_SCHEMA(config["yandex_smart_home"]["entity_config"][entity]),
    }, entity_filter=generate_entity_filter(include_entity_globs=[entity]))
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {}})
    await hass.async_block_till_done()

    def observation(paused):
        hass.bus.async_fire(STATE_EVENT, {
            "observed_at": datetime.now(timezone.utc).isoformat(), "tv_online": True, "tv_writable": True,
            "screen": "on", "playback_supported": True, "media_paused": paused,
        })

    def device():
        return Device(hass, entry, entity, hass.states.get(entity))

    async def act(paused):
        request = RequestData(entry, Context(), SmartHomePlatform.YANDEX, "fixture", "fixture")
        payload = {"payload": {"devices": [{"id": entity, "capabilities": [{
            "type": "devices.capabilities.toggle", "state": {"instance": "pause", "value": paused},
        }]}]}}
        response = await async_devices_action(hass, request, json.dumps(payload))
        [result] = response.devices
        return result.capabilities[0].state.action_result if result.capabilities else result.action_result

    observation(None)
    await hass.async_block_till_done()
    assert len([c for c in device().get_capabilities() if c.instance == "pause"]) == 1
    assert {c.state.instance: c.state.value for c in device().query().capabilities}.get("on") is True
    assert "pause" not in {c.state.instance for c in device().query().capabilities}
    commands = asyncio.Queue()
    async def capture(event):
        commands.put_nowait(event.data)
    remove = hass.bus.async_listen(COMMAND_EVENT, capture)
    try:
        for target, outcome in [(True, "no-media"), (True, "confirmed"), (False, "confirmed")]:
            job = asyncio.create_task(act(target))
            command = await asyncio.wait_for(commands.get(), 1)
            assert command["action"] == ("media-pause" if target else "media-play")
            assert not job.done()
            if outcome == "confirmed":
                observation(target)
            hass.bus.async_fire(RESULT_EVENT, {"request_id": command["request_id"], "outcome": outcome})
            result = await asyncio.wait_for(job, 1)
            assert result.status == ("DONE" if outcome == "confirmed" else "ERROR")
            await hass.async_block_till_done()
            values = {c.state.instance: c.state.value for c in device().query().capabilities}
            assert values["on"] is True
            assert values.get("pause") is (target if outcome == "confirmed" else None)
        assert commands.empty()
    finally:
        remove()
        hass.data[DOMAIN].close()
