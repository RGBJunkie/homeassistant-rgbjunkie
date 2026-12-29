"""RGBJunkie Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RgbjunkieApi
from .const import (
    CONF_HUD_PORT,
    CONF_HUD_TOKEN,
    CONF_TOKEN,
    DEFAULT_HUD_PORT,
    DEFAULT_PORT,
    GROUP_HUD,
    GROUP_LIGHTS,
    PLATFORMS,
)
from .coordinator import RgbjunkieCoordinator
from .groups import async_setup_groups
from .hud_api import HudApi

type RgbjunkieConfigEntry = ConfigEntry[RgbjunkieCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the RGBJunkie integration (config entry only)."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> bool:
    """Set up RGBJunkie from a config entry."""
    session = async_get_clientsession(hass)
    token = str(entry.data.get(CONF_TOKEN) or "").strip()
    api: RgbjunkieApi | None = None
    if token:
        api = RgbjunkieApi(
            host=entry.data[CONF_HOST],
            port=int(entry.data.get(CONF_PORT) or DEFAULT_PORT),
            token=token,
            session=session,
        )
    hud_token = str(entry.data.get(CONF_HUD_TOKEN) or "").strip()
    hud_api: HudApi | None = None
    if hud_token:
        hud_api = HudApi(
            host=entry.data[CONF_HOST],
            port=int(entry.data.get(CONF_HUD_PORT) or DEFAULT_HUD_PORT),
            token=hud_token,
            session=session,
        )
    groups = [
        group
        for group, client in ((GROUP_LIGHTS, api), (GROUP_HUD, hud_api))
        if client is not None
    ]
    async_setup_groups(hass, entry, groups)
    coordinator = RgbjunkieCoordinator(hass, api, hud_api, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> None:
    """Reload when the config entry is updated (reauth / reconfigure)."""
    await hass.config_entries.async_reload(entry.entry_id)
