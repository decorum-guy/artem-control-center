"""Launch-only Home Assistant entities with blocking executor acknowledgement."""

from homeassistant.components.button import ButtonEntity

from . import DOMAIN, execute_native

BUTTONS = (
    ("artem_tv_youtube", "YouTube на телевизоре", "youtube-start"),
    ("artem_tv_vpn", "VPN телевизора", "vpn-connect"),
    ("artem_asus_wake", "ASUS", "asus-wake"),
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities(NativeButton(hass.data[DOMAIN], *button) for button in BUTTONS)


class NativeButton(ButtonEntity):
    _attr_should_poll = False

    def __init__(self, gateway, object_id, name, action):
        self.gateway = gateway
        self.entity_id = f"button.{object_id}"
        self._attr_unique_id = object_id
        self._attr_name = name
        self.action = action

    async def async_added_to_hass(self):
        self.async_on_remove(self.gateway.listen(self.async_write_ha_state))

    @property
    def available(self):
        return self.gateway.available(self.action)

    async def async_press(self):
        await execute_native(self.gateway, self.action)
