"""Lights3D and HUD groups on the integration page.

Each group is a config subentry. Home Assistant has those since 2025.3. On older
versions every device stays in one list.
"""

from __future__ import annotations

from inspect import signature
from types import MappingProxyType

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, GROUP_HUD, GROUP_LIGHTS

try:
    from homeassistant.config_entries import ConfigSubentry
except ImportError:
    ConfigSubentry = None

GROUP_TITLES = {GROUP_LIGHTS: "Lights3D", GROUP_HUD: "HUD"}

# Newer Home Assistant versions keep a device in exactly one subentry and move it
# in one step. The older way of reading and moving devices is deprecated there.
ONE_GROUP_PER_DEVICE = (
    "new_config_subentry_id"
    in signature(dr.DeviceRegistry.async_update_device).parameters
)


def _device_groups(device: dr.DeviceEntry, entry: ConfigEntry) -> set[str | None]:
    if ONE_GROUP_PER_DEVICE:
        return {device.config_subentry_id}
    return set(device.config_entries_subentries[entry.entry_id])


def group_id(entry: ConfigEntry, group: str) -> str | None:
    """Return the subentry id of a group, or None when there is no such group."""
    if ConfigSubentry is None:
        return None
    # Match the type, not the title: people can rename a group.
    for subentry in entry.subentries.values():
        if subentry.subentry_type == group:
            return subentry.subentry_id
    return None


@callback
def async_link_device(
    hass: HomeAssistant, entry: ConfigEntry, device: dr.DeviceEntry | None, parent: str
) -> None:
    """Show a device as connected through its desk or HUD.

    DeviceInfo's via_device did this, but newer Home Assistant versions can refuse
    to add an entity that uses it.
    """
    if device is None:
        return
    devices = dr.async_get(hass)
    for other in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if (DOMAIN, parent) in other.identifiers:
            if device.via_device_id != other.id:
                devices.async_update_device(device.id, via_device_id=other.id)
            return


@callback
def async_setup_groups(
    hass: HomeAssistant, entry: ConfigEntry, groups: list[str]
) -> None:
    """Create missing groups, then move devices that are not in theirs yet."""
    if ConfigSubentry is None:
        return
    for group in groups:
        if group_id(entry, group) is None:
            hass.config_entries.async_add_subentry(
                entry,
                ConfigSubentry(
                    data=MappingProxyType({}),
                    subentry_type=group,
                    title=GROUP_TITLES[group],
                    unique_id=group,
                ),
            )
    _async_move_devices(hass, entry)


@callback
def _async_move_devices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    hud = (DOMAIN, f"{entry.entry_id}:hud")
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        is_hud = any(
            identifier == hud or identifier[1].startswith(f"{hud[1]}:")
            for identifier in device.identifiers
        )
        target = group_id(entry, GROUP_HUD if is_hud else GROUP_LIGHTS)
        old = _device_groups(device, entry) - {target}
        if target is None or not old:
            continue
        # Entities have to move before the device leaves its old place. Home
        # Assistant deletes the ones that are left behind.
        for entity in er.async_entries_for_device(
            entities, device.id, include_disabled_entities=True
        ):
            if entity.config_entry_id == entry.entry_id:
                entities.async_update_entity(
                    entity.entity_id,
                    config_entry_id=entry.entry_id,
                    config_subentry_id=target,
                )
        if ONE_GROUP_PER_DEVICE:
            devices.async_update_device(device.id, new_config_subentry_id=target)
        else:
            devices.async_update_device(
                device.id,
                add_config_entry_id=entry.entry_id,
                add_config_subentry_id=target,
            )
            for subentry_id in old:
                devices.async_update_device(
                    device.id,
                    remove_config_entry_id=entry.entry_id,
                    remove_config_subentry_id=subentry_id,
                )
        if hud in device.identifiers:
            # 0.5.0 and older hung HUD under the Lights3D desk.
            devices.async_update_device(device.id, via_device_id=None)
