"""Devices that Lights3D or HUD no longer lists.

A missing device is usually just off or unplugged, so it stays until someone
deletes it. The exception is a controller that got a new id: a WLED controller at
a new address, or a USB controller that Lights3D now tells apart by its serial.
Home Assistant would show it as a second device and leave the first one dead.
Lights3D sends which old id is which device now. Versions before that do not, so
for those the name has to tell.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import RgbjunkieCoordinator

WLED = "wled:"
HUD = "hud"
USB_ID = re.compile(
    r"(?P<type>[^@]+@(?:docked:)?(?:usb|rawusb|serial):[0-9a-f]+:[0-9a-f]+)"
    r"(?::(?P<tail>[^:#]+))?(?:#\d+)?",
    re.IGNORECASE,
)
COM_PORT = re.compile(r"COM\d+", re.IGNORECASE)
NUMBERED = re.compile(r"(.+) \d+")


def _app_id(entry: ConfigEntry, device: dr.DeviceEntry) -> str:
    """Return the id the app uses for a device. The desk has none."""
    prefix = f"{entry.entry_id}:"
    for identifier in device.identifiers:
        if identifier[0] == DOMAIN and identifier[1].startswith(prefix):
            return identifier[1][len(prefix) :]
    return ""


def _ids(rows: list[dict]) -> set[str]:
    return {str(row.get("id") or "").strip() for row in rows} - {""}


def is_in_use(
    coordinator: RgbjunkieCoordinator, entry: ConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Return True when deleting the device would only make it come back."""
    app_id = _app_id(entry, device)
    if not app_id:
        return coordinator.lights_configured
    if app_id == HUD:
        return coordinator.hud_configured
    if app_id.startswith(f"{HUD}:"):
        return app_id[len(HUD) + 1 :] in _ids(coordinator.hud_devices)
    return app_id in _ids(coordinator.devices)


def _name(raw: object) -> str:
    return str(raw or "").strip().casefold()


def _split_usb(app_id: str) -> tuple[str, str]:
    """Split a USB id into the controller type and its serial, if it has one.

    Older Lights3D versions told controllers apart by plug order or COM port:
    `usb:16d0:1407`, `usb:16d0:1407#1`, `serial:3a59:2a32:COM20`. Newer ones use
    the serial: `usb:16d0:1407:E6635C46`. The type is empty for other ids.
    """
    if not (match := USB_ID.fullmatch(app_id)):
        return "", ""
    serial = match["tail"] or ""
    return match["type"], "" if COM_PORT.fullmatch(serial) else serial


def _find_copies(old: dict[str, str], live: dict[str, str]) -> dict[str, str]:
    """Match ids that are gone to the live id of the same controller.

    Both arguments are names by id.
    """
    found: dict[str, str] = {}
    for old_id, name in old.items():
        if not name:
            continue
        if old_id.startswith(WLED):
            # WLED is the factory name, so it does not say which one it is.
            if name == "wled":
                continue
            same = [i for i, n in live.items() if i.startswith(WLED) and n == name]
        else:
            kind, serial = _split_usb(old_id)
            # Another serial is another controller.
            if not kind or serial:
                continue
            twins = {i: n for i, n in (old | live).items() if _split_usb(i)[0] == kind}
            if len(twins) > 2 and _is_numbered(name, twins.values()):
                continue
            same = [
                i for i in twins if i in live and _split_usb(i)[1] and live[i] == name
            ]
        if len(same) == 1:
            found[old_id] = same[0]
    return found


def _is_numbered(name: str, names: Iterable[str]) -> bool:
    """Lights3D numbers identical controllers by plug order, which can change."""
    return bool(NUMBERED.fullmatch(name)) or any(
        (match := NUMBERED.fullmatch(other)) and match[1] == name for other in names
    )


def _moved_id(moves: dict[str, str], app_id: str) -> str:
    """Look up an id Lights3D gave away. The list has whole ids, or the part after
    the `@` when only that changed."""
    if new_id := moves.get(app_id):
        return new_id
    kind, _, signature = app_id.partition("@")
    new_signature = moves.get(signature)
    return f"{kind}@{new_signature}" if new_signature else ""


def _registered(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, dr.DeviceEntry]:
    """Return the Lights3D devices in the registry by their id."""
    return {
        app_id: device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if (app_id := _app_id(entry, device))
        and app_id != HUD
        and not app_id.startswith(f"{HUD}:")
    }


@callback
def async_find_moved(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: RgbjunkieCoordinator
) -> dict[str, list[str]]:
    """Return the old ids in the registry for every device that has a new one."""
    live = {
        app_id: _name(row.get("name"))
        for row in coordinator.devices
        if (app_id := str(row.get("id") or "").strip())
    }
    if not live:
        return {}
    registered = _registered(hass, entry)
    gone = {i: _name(d.name) for i, d in registered.items() if i not in live}
    found = _find_copies(gone, live)
    moves = coordinator.moved_devices
    found |= {i: new_id for i in gone if (new_id := _moved_id(moves, i))}
    copies: dict[str, list[str]] = {}
    for old_id, new_id in found.items():
        # The new id can be an old one too, when only its name tells.
        copies.setdefault(found.get(new_id, new_id), []).append(old_id)
    return copies


@callback
def async_join_copies(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: RgbjunkieCoordinator
) -> None:
    """Keep one device per controller when the app gives it a new id.

    Only while the entities are not running: they hold on to the id they have.
    """
    copies = async_find_moved(hass, entry, coordinator)
    registered = _registered(hass, entry)
    for new_id, ids in copies.items():
        if new_id in registered and new_id not in ids:
            ids.append(new_id)
        # The one with an area or a name is the one people set up. After that,
        # the oldest is the one their dashboards and automations use.
        ids.sort(
            key=lambda i: (
                not (registered[i].area_id or registered[i].name_by_user),
                registered[i].created_at,
            )
        )
        keep, *extra = ids
        _async_remove_extra(hass, registered[keep], [registered[i] for i in extra])
        if keep != new_id:
            _async_change_id(hass, entry, registered[keep], keep, new_id)


@callback
def _async_remove_extra(
    hass: HomeAssistant, keep: dr.DeviceEntry, extra: list[dr.DeviceEntry]
) -> None:
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    area_id, name = keep.area_id, keep.name_by_user
    for device in extra:
        area_id = area_id or device.area_id
        name = name or device.name_by_user
        for entity in er.async_entries_for_device(
            entities, device.id, include_disabled_entities=True
        ):
            if entity.platform == DOMAIN:
                entities.async_remove(entity.entity_id)
        devices.async_remove_device(device.id)
    if (area_id, name) != (keep.area_id, keep.name_by_user):
        devices.async_update_device(keep.id, area_id=area_id, name_by_user=name)


@callback
def _async_change_id(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device: dr.DeviceEntry,
    old_id: str,
    new_id: str,
) -> None:
    entities = er.async_get(hass)
    old_prefix = f"{entry.entry_id}_{old_id}_"
    for entity in er.async_entries_for_device(
        entities, device.id, include_disabled_entities=True
    ):
        if entity.platform == DOMAIN and entity.unique_id.startswith(old_prefix):
            key = entity.unique_id[len(old_prefix) :]
            entities.async_update_entity(
                entity.entity_id, new_unique_id=f"{entry.entry_id}_{new_id}_{key}"
            )
    dr.async_get(hass).async_update_device(
        device.id, new_identifiers={(DOMAIN, f"{entry.entry_id}:{new_id}")}
    )
