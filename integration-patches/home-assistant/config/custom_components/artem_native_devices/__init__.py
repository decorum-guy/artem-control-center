"""Home Assistant exports for the Samsung TV and ASUS command bridge."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import discovery

from .native_gateway import (
    COMMAND_EVENT, RESULT_EVENT, STATE_EVENT, NativeDeviceError, NativeGateway, validate_volume_value,
)
from .volume_cloud import volume_messages

DOMAIN = "artem_native_devices"
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({})}, extra=vol.ALLOW_EXTRA)


async def execute_native(gateway, action, **params):
    try:
        await gateway.execute(action, **params)
    except NativeDeviceError as exc:
        messages = {
            "busy": "Команда уже выполняется.",
            "blocked": "Действие заблокировано профилем доступа.",
            "offline": "Устройство или исполнитель сейчас недоступны.",
            "no-media": "На телевизоре нет активного плеера с доступным состоянием.",
            "unsupported": "Текущий плеер телевизора не поддерживает эту команду.",
            "unconfirmed": "Исполнение пока не подтверждено. Автоматического повтора нет.",
        }
        raise HomeAssistantError(messages.get(str(exc), messages["unconfirmed"])) from exc


def _volume_schema(data):
    data = vol.Schema({
        vol.Required("percent"): vol.Any(int, float, str),
    }, extra=vol.PREVENT_EXTRA)(data)
    try:
        data["percent"] = validate_volume_value(data["percent"])
    except ValueError as exc:
        raise vol.Invalid("Invalid TV volume percentage") from exc
    return data


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    if DOMAIN in hass.data:
        return True
    native = NativeGateway(lambda payload: hass.bus.async_fire(COMMAND_EVENT, payload))
    hass.data[DOMAIN] = native
    hass.data[f"{DOMAIN}.volume_messages"] = volume_messages

    @callback
    def on_native_state(event):
        native.state(event.data)

    @callback
    def on_native_result(event):
        native.result(event.data)

    remove_state = hass.bus.async_listen(STATE_EVENT, on_native_state)
    remove_result = hass.bus.async_listen(RESULT_EVENT, on_native_result)

    volume_services = ("set_tv_volume", "adjust_tv_volume")

    async def tv_volume(call: ServiceCall):
        relative = call.service == "adjust_tv_volume"
        percent = call.data["percent"]
        if not relative and percent < 0:
            raise HomeAssistantError("Абсолютная громкость не может быть отрицательной.")
        await execute_native(native, "volume-percent", percent=percent, relative=relative)

    for service in volume_services:
        hass.services.async_register(DOMAIN, service, tv_volume, schema=_volume_schema)

    @callback
    def stop_native(_):
        remove_state()
        remove_result()
        native.close()
        for service in volume_services:
            hass.services.async_remove(DOMAIN, service)
        hass.data.pop(DOMAIN, None)
        hass.data.pop(f"{DOMAIN}.volume_messages", None)

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop_native)
    for platform in ("media_player", "button"):
        hass.async_create_task(discovery.async_load_platform(hass, platform, DOMAIN, {"bridge": DOMAIN}, config))
    return True
