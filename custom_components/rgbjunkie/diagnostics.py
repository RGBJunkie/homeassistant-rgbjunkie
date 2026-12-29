"""Diagnostics for RGBJunkie."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant

from . import RgbjunkieConfigEntry
from .const import CONF_HUD_PORT, CONF_HUD_TOKEN, CONF_TOKEN

TO_REDACT = {CONF_TOKEN, CONF_HUD_TOKEN}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RgbjunkieConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    devices = []
    for row in coordinator.devices:
        if not isinstance(row, dict):
            continue
        devices.append(
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "brightnessPercent": row.get("brightnessPercent"),
                "usesDeskEffect": row.get("usesDeskEffect"),
                "effectName": row.get("effectName"),
            }
        )
    return {
        "entry": async_redact_data(
            {
                CONF_HOST: entry.data.get(CONF_HOST),
                CONF_PORT: entry.data.get(CONF_PORT),
                CONF_TOKEN: entry.data.get(CONF_TOKEN),
                CONF_HUD_PORT: entry.data.get(CONF_HUD_PORT),
                CONF_HUD_TOKEN: entry.data.get(CONF_HUD_TOKEN),
                "title": entry.title,
                "unique_id": entry.unique_id,
            },
            TO_REDACT,
        ),
        "lights": {
            "configured": coordinator.lights_configured,
            "available": coordinator.lights_available,
        },
        "status": {
            "pcName": data.get("pcName"),
            "lightsOff": data.get("lightsOff"),
            "brightnessPercent": data.get("brightnessPercent"),
            "paused": data.get("paused"),
            "sceneName": data.get("sceneName"),
            "effectName": data.get("effectName"),
            "devicesOnline": data.get("devicesOnline"),
            "devicesTotal": data.get("devicesTotal"),
            "effectFps": data.get("effectFps"),
        },
        "catalog": {
            "effects": len(coordinator.effects),
            "scenes": len(coordinator.scenes),
        },
        "devices": devices,
        "movedDevices": coordinator.moved_devices,
        "hud": {
            "configured": coordinator.hud_configured,
            "available": coordinator.hud_available,
            "version": coordinator.hud_status.get("version"),
            "themeName": coordinator.hud_status.get("themeName"),
            "sceneName": coordinator.hud_status.get("sceneName"),
            "monitoring": coordinator.hud_status.get("monitoring"),
            "themes": len(coordinator.hud_themes),
            "scenes": len(coordinator.hud_scenes),
            "devices": coordinator.hud_devices,
            "sensors": len(coordinator.hud_sensors),
            "sensorRoles": sorted(
                str(row["role"]) for row in coordinator.hud_sensors.values() if row.get("role")
            ),
        },
    }
