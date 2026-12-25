from __future__ import annotations

import logging
from pathlib import Path

from . import main as panel_main
from .alice_native_devices import AliceNativeDevices
from .tv_api import TVExecutorClient

from .access_middleware import AccessPolicyMiddleware
from .access_policy import build_access_router
from .avalar_actions import AvalarActionExecutor, build_avalar_action_router
from .connectivity_actions import (
    ConnectivityActionExecutor,
    build_connectivity_action_router,
)
from .home_assistant_actions import (
    HomeAssistantActionExecutor,
    build_home_assistant_action_router,
)
from .home_assistant_maintenance import (
    HomeServerMaintenanceExecutor,
    build_home_assistant_maintenance_router,
)
from .main import SETTINGS, access_policy, app, backup_service, effective_immediate_capability_enabled, runtime, station_playback, music_library
from .rog_g703_power import RogG703ActionExecutor, build_rog_g703_action_router
from .yandex_rog_voice import YandexRogVoiceBridge
from .samsung_update_requests import add_samsung_update_routes
from .static_dashboard import install_dashboard_routes
from .system_update import build_system_update_router
from .station_actions import StationActionExecutor, build_station_action_router

logging.getLogger("uvicorn.access").disabled = True

avalar_actions = AvalarActionExecutor(
    SETTINGS,
    access_policy,
    details_provider=runtime.avalar_ssh,
    refresh_callback=runtime.refresh_avalar,
    backup_service=backup_service,
)
runtime.set_project_action_availability_provider(avalar_actions.action_available)
connectivity_actions = ConnectivityActionExecutor(
    SETTINGS,
    access_policy,
    runtime=runtime,
)
home_assistant_actions = HomeAssistantActionExecutor(
    SETTINGS,
    access_policy,
    runtime.home_assistant,
    gate_provider=effective_immediate_capability_enabled,
)
station_actions = StationActionExecutor(
    SETTINGS, access_policy,
    lambda: any(service.id == "alice-tg-bot" and service.health == "healthy" and service.source == "live"
                for service in runtime.http.services()),
    station=station_playback,
    playlist_navigation=music_library.navigate_playlist if music_library is not None else None,
)
home_assistant_maintenance = HomeServerMaintenanceExecutor(
    SETTINGS,
    access_policy,
)
rog_g703_actions = RogG703ActionExecutor(
    SETTINGS,
    access_policy,
    device=runtime.rog_g703,
)
if panel_main.MODE == "production" and SETTINGS.alice_native_devices_enabled and runtime.home_assistant.configured:
    token_file = Path(panel_main.tv_executor_token) if panel_main.tv_executor_token else None
    panel_main.native_alice_devices = AliceNativeDevices(
        tv=TVExecutorClient(token_file),
        rog=rog_g703_actions,
        access=access_policy,
        enabled=lambda: panel_main.startup_lifecycle.phase == "ready"
        and panel_main._write_allowed(SETTINGS.alice_native_devices_enabled),
        subscribed=lambda: runtime.home_assistant.native_devices_subscribed,
        publish=runtime.home_assistant.publish_native_device_event,
        clock=runtime.home_assistant.command_clock,
    )
    runtime.home_assistant.set_native_devices_handler(panel_main.native_alice_devices.handle)
if SETTINGS.rog_g703_alice_enabled:
    runtime.home_assistant.set_yandex_intent_handler(
        YandexRogVoiceBridge(SETTINGS, rog_g703_actions, runtime.home_assistant).handle
    )

app.add_middleware(AccessPolicyMiddleware, store=access_policy)
app.include_router(build_access_router(access_policy))
app.include_router(build_avalar_action_router(avalar_actions))
app.include_router(build_connectivity_action_router(connectivity_actions))
app.include_router(build_home_assistant_action_router(home_assistant_actions))
app.include_router(build_station_action_router(station_actions))
app.include_router(build_home_assistant_maintenance_router(home_assistant_maintenance))
app.include_router(build_rog_g703_action_router(rog_g703_actions))
app.include_router(build_system_update_router(access_policy))
if panel_main.MODE == "production":
    add_samsung_update_routes(app)
install_dashboard_routes(app)
