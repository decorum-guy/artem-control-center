"""Launch-only devices with state drawn from verified executor observations."""

from homeassistant.components.button import ButtonEntity

from . import DOMAIN, execute_native
from .native_gateway import ASYNC_ACTIONS, STATE_KEYS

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
        return self.gateway.available(self.action) and (
            self.action not in STATE_KEYS or self.gateway.confirmed_state(self.action) is not None
        )

    @property
    def extra_state_attributes(self):
        if self.action in ASYNC_ACTIONS:
            result = {"execution_outcome": self.gateway.outcomes.get(self.action)}
            if self.action in STATE_KEYS:
                result["confirmed_on"] = self.gateway.confirmed_state(self.action)
            return result
        return None

    async def async_press(self):
        await execute_native(self.gateway, self.action)
