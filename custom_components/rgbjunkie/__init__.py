"""RGBJunkie Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RgbjunkieApi
from .cards import async_setup_cards
from .checkin import async_setup_checkin
from .const import (
    CONF_HUD_PORT,
    CONF_HUD_TOKEN,
    CONF_TOKEN,
    DEFAULT_HUD_PORT,
    DEFAULT_PORT,
    DOMAIN,
    GROUP_HUD,
    GROUP_LIGHTS,
    PLATFORMS,
)
from .coordinator import RgbjunkieCoordinator
from .groups import async_setup_groups
from .hud_api import HudApi
from .stale import async_find_moved, async_join_copies, is_in_use

type RgbjunkieConfigEntry = ConfigEntry[RgbjunkieCoordinator]

RETIRED_HUD_ENTITIES = (
    # A theme belongs to one panel, so only the panels have one.
    (Platform.SELECT, "hud_theme"),
    (Platform.SENSOR, "hud_theme"),
    # The same on/off as the HUD light.
    (Platform.SWITCH, "hud_monitoring"),
    (Platform.SENSOR, "hud_monitoring"),
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what every entry shares: the dashboard cards."""
    await async_setup_cards(hass)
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
    _async_remove_retired(hass, entry)
    coordinator = RgbjunkieCoordinator(hass, api, hud_api, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    async_join_copies(hass, entry, coordinator)

    @callback
    def _reload_when_moved() -> None:
        moved = set(async_find_moved(hass, entry, coordinator))
        if moved - coordinator.held_devices:
            # The setup above joins them. Hold the new id back until then, or
            # it would be added as a second device first.
            coordinator.held_devices |= moved
            hass.config_entries.async_schedule_reload(entry.entry_id)

    # Listeners run in order, so this has to come before the platforms.
    entry.async_on_unload(coordinator.async_add_listener(_reload_when_moved))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await async_setup_checkin(hass)
    return True


@callback
def _async_remove_retired(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> None:
    """Remove HUD entities that 0.6.0 and older had for the whole PC."""
    registry = er.async_get(hass)
    for platform, key in RETIRED_HUD_ENTITIES:
        if entity_id := registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: RgbjunkieConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Let people delete a device that its app no longer lists."""
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None or is_in_use(coordinator, entry, device):
        return False
    # Forget it was ever added, so it comes back if it is plugged in again.
    hass.config_entries.async_schedule_reload(entry.entry_id)
    return True


async def async_reload_entry(hass: HomeAssistant, entry: RgbjunkieConfigEntry) -> None:
    """Reload when the config entry is updated (reauth / reconfigure)."""
    await hass.config_entries.async_reload(entry.entry_id)
