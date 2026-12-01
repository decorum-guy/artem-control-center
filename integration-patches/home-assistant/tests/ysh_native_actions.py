"""Copy to tests/test_artem_native_actions.py in the unmodified YSH v1.1.3 checkout."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import yaml
from homeassistant.core import Context
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component

from custom_components.artem_native_devices import DOMAIN
from custom_components.artem_native_devices.native_gateway import COMMAND_EVENT, RESULT_EVENT, STATE_EVENT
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
