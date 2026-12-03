"""Expose the TV screen, audio controls and observed Android playback."""

from homeassistant.components.media_player import (
    ATTR_MEDIA_VOLUME_MUTED, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState,
)

from . import DOMAIN, execute_native


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None:
        async_add_entities([NativeTelevision(hass.data[DOMAIN])])


class NativeTelevision(MediaPlayerEntity):
    entity_id = "media_player.artem_native_tv"
    _attr_unique_id = "artem_native_tv"
    _attr_name = "Телевизор"
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_should_poll = False
    # Yandex uses custom native range handlers to preserve signed relative requests.
    @property
    def supported_features(self):
        features = (MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
                    | MediaPlayerEntityFeature.VOLUME_MUTE)
        if self.gateway.snapshot.get("playback_supported"):
            features |= MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE
        return features

    def __init__(self, gateway):
        self.gateway = gateway

    async def async_added_to_hass(self):
        self.async_on_remove(self.gateway.listen(self.async_write_ha_state))

    @property
    def available(self):
        return self.gateway.available("screen-on")

    @property
    def state(self):
        screen = self.gateway.snapshot.get("screen")
        return {"on": MediaPlayerState.ON, "off": MediaPlayerState.OFF}.get(screen)

    @property
    def is_volume_muted(self):
        return self.gateway.snapshot.get("muted")

    @property
    def extra_state_attributes(self):
        attributes = {"volume_percent": self.gateway.snapshot.get("volume_percent"),
                      "media_paused": self.gateway.snapshot.get("media_paused")}
        for key, name in (("mute-set", "mute_command_outcome"), ("playback", "playback_command_outcome")):
            if key in self.gateway.outcomes:
                attributes[name] = self.gateway.outcomes[key]
        # HA's MediaPlayerEntity omits the audio attributes while off. The
        # executor switches only the display, so audio can still be observed.
        if self.is_volume_muted is not None:
            attributes[ATTR_MEDIA_VOLUME_MUTED] = self.is_volume_muted
        return attributes

    async def async_turn_on(self):
        await execute_native(self.gateway, "screen-on")

    async def async_turn_off(self):
        await execute_native(self.gateway, "screen-off")

    async def async_mute_volume(self, mute):
        await execute_native(self.gateway, "mute-set", muted=mute)

    async def async_media_pause(self):
        await execute_native(self.gateway, "media-pause")

    async def async_media_play(self):
        await execute_native(self.gateway, "media-play")
