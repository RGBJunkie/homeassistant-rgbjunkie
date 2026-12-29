"""Devices that moved to a new address, or that are gone."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.rgbjunkie import async_remove_config_entry_device
from custom_components.rgbjunkie.const import DOMAIN

from .test_hud_setup import LIGHTS, LIGHTS_STATUS, _mock_hud, _mock_lights, _setup

pytestmark = pytest.mark.asyncio

OLD = "wled:192.168.68.82@192.168.68.82"
NEW = "wled:192.168.68.90@192.168.68.90"
STRIP = LIGHTS_STATUS["devices"][0]


@pytest.fixture(autouse=True)
def no_failed_entities(caplog: pytest.LogCaptureFixture):
    """Home Assistant logs an entity it could not add and carries on."""
    yield
    messages = [record.getMessage() for record in caplog.get_records("call")]
    assert not [text for text in messages if "does not generate unique IDs" in text]
    assert not [text for text in messages if "Error adding entity" in text]


def _wled(device_id: str, name: str = "Skadis Wall") -> dict:
    return {**STRIP, "id": device_id, "name": name}


def _list_devices(mock, *devices: dict, moved: dict[str, str] | None = None) -> None:
    status = {**LIGHTS_STATUS, "devices": list(devices)}
    if moved is not None:
        status["movedDevices"] = moved
    mock.clear_requests()
    mock.get(f"{LIGHTS}/ha/status", json=status)
    _mock_lights(mock)
    _mock_hud(mock)


def _device(hass: HomeAssistant, entry, device_id: str) -> dr.DeviceEntry | None:
    return next(
        (
            device
            for device in dr.async_entries_for_config_entry(
                dr.async_get(hass), entry.entry_id
            )
            if (DOMAIN, f"{entry.entry_id}:{device_id}") in device.identifiers
        ),
        None,
    )


async def _refresh(hass: HomeAssistant, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_new_address_keeps_the_entities(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _list_devices(aioclient_mock, _wled(OLD))
    entry = await _setup(hass)
    er.async_get(hass).async_update_entity(
        "light.skadis_wall_brightness", new_entity_id="light.my_wall"
    )
    await hass.async_block_till_done()
    before = _device(hass, entry, OLD)

    _list_devices(aioclient_mock, _wled(NEW))
    await _refresh(hass, entry)

    assert _device(hass, entry, OLD) is None
    assert _device(hass, entry, NEW).id == before.id
    assert hass.states.get("light.my_wall").state == "on"
    assert hass.states.get("select.skadis_wall_effect").state != "unavailable"
    assert hass.states.get("select.skadis_wall_effect_2") is None


async def test_leftover_copy_is_removed(hass: HomeAssistant, aioclient_mock) -> None:
    """The new copy is the one with an area, so that one stays."""
    _list_devices(aioclient_mock, _wled(OLD), _wled(NEW, "Other"))
    entry = await _setup(hass)
    kept = _device(hass, entry, NEW).id
    area = ar.async_get(hass).async_create("Office").id
    dr.async_get(hass).async_update_device(kept, area_id=area)

    _list_devices(aioclient_mock, _wled(NEW))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert _device(hass, entry, OLD) is None
    assert _device(hass, entry, NEW).id == kept
    assert hass.states.get("light.other_brightness").state == "on"
    assert hass.states.get("light.skadis_wall_brightness") is None


def _usb(device_id: str, name: str) -> dict:
    return {**STRIP, "id": device_id, "name": name}


def _add_old_copy(hass: HomeAssistant, entry, device_id: str, name: str) -> str:
    """Register what a version without this fix left behind. Returns the device."""
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{entry.entry_id}:{device_id}")},
        name=name,
    )
    for platform, key in (("light", "light"), ("select", "effect")):
        er.async_get(hass).async_get_or_create(
            platform,
            DOMAIN,
            f"{entry.entry_id}_{device_id}_{key}",
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=f"old_{name}_{key}",
        )
    return device.id


@pytest.mark.parametrize(
    ("old", "new", "name"),
    [
        ("asrock@usb:26ce:01a2", "asrock@usb:26ce:01a2:A02019100900", "ASRock"),
        (
            "nollie@serial:3a59:2a32:COM20",
            "nollie@serial:3a59:2a32:F22763",
            "Nollie 32",
        ),
        ("mouse@docked:usb:1532:00f1", "mouse@docked:usb:1532:00f1:6326", "Basilisk"),
        (OLD, NEW, "Skadis Wall"),
    ],
)
async def test_second_copy_joins_the_one_that_was_set_up(
    hass: HomeAssistant, aioclient_mock, old: str, new: str, name: str
) -> None:
    """The new id already has a device, and the old one has the area."""
    _list_devices(aioclient_mock, _usb(new, name))
    entry = await _setup(hass)
    area = ar.async_get(hass).async_create("PC").id
    kept = _add_old_copy(hass, entry, old, name)
    dr.async_get(hass).async_update_device(kept, area_id=area)

    # No restart needed.
    await _refresh(hass, entry)
    assert _device(hass, entry, old) is None
    device = _device(hass, entry, new)
    assert (device.id, device.area_id) == (kept, area)
    rows = er.async_entries_for_device(er.async_get(hass), kept)
    slug = name.lower().replace(" ", "_")
    ids = {row.entity_id for row in rows}
    assert {f"light.old_{slug}_light", f"select.old_{slug}_effect"} <= ids
    assert all(hass.states.get(i).state != "unavailable" for i in ids)
    assert all("restored" not in hass.states.get(i).attributes for i in ids)
    assert hass.states.get(f"light.{slug}_brightness") is None


async def test_serial_replaces_plug_order_while_running(
    hass: HomeAssistant, aioclient_mock
) -> None:
    old, new = "asrock@usb:26ce:01a2", "asrock@usb:26ce:01a2:A02019100900"
    _list_devices(aioclient_mock, _usb(old, "Board"))
    entry = await _setup(hass)
    before = _device(hass, entry, old)
    _list_devices(aioclient_mock, _usb(new, "Board"))
    await _refresh(hass, entry)
    assert _device(hass, entry, old) is None
    assert _device(hass, entry, new).id == before.id
    assert hass.states.get("light.board_brightness").state == "on"


async def test_identical_controllers_need_their_own_name(
    hass: HomeAssistant, aioclient_mock
) -> None:
    prism = "prism.mini@usb:16d0:1407"
    _list_devices(
        aioclient_mock,
        _usb(f"{prism}:56A522", "LED Bars"),
        _usb(f"{prism}:878C23", "Prism Mini 2"),
    )
    entry = await _setup(hass)
    # The same number, but plug order gave it to another box back then.
    _add_old_copy(hass, entry, prism, "Prism Mini")
    _add_old_copy(hass, entry, f"{prism}#1", "LED Bars")
    _add_old_copy(hass, entry, f"{prism}#2", "Prism Mini 2")
    _add_old_copy(hass, entry, f"{prism}:4E9C23", "RGBJunkie")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _device(hass, entry, f"{prism}#1") is None
    for kept in ("", "#2", ":4E9C23", ":56A522", ":878C23"):
        assert _device(hass, entry, f"{prism}{kept}") is not None


@pytest.mark.parametrize(
    ("old", "new", "moved"),
    [
        (
            "nollie.32-nos@usb:16d5:2a32",
            "nollie.32-fw3@serial:3a59:2a32:F227",
            {"nollie.32-nos@usb:16d5:2a32": "nollie.32-fw3@serial:3a59:2a32:F227"},
        ),
        (
            "prism.mini@usb:16d0:1407#2",
            "prism.mini@usb:16d0:1407:878C23",
            {"usb:16d0:1407#2": "usb:16d0:1407:878C23"},
        ),
        (OLD, NEW, {OLD: NEW}),
        (
            "govee.lan@govee:1.1.1.1",
            "govee.lan@govee:1.1.1.2",
            {"govee:1.1.1.1": "govee:1.1.1.2"},
        ),
    ],
)
async def test_lights3d_says_which_device_it_is(
    hass: HomeAssistant, aioclient_mock, old: str, new: str, moved: dict
) -> None:
    """The name changed too, so only the list can tell."""
    _list_devices(aioclient_mock, _usb(old, "Before"), moved={})
    entry = await _setup(hass)
    before = _device(hass, entry, old)
    _list_devices(aioclient_mock, _usb(new, "After"), moved=moved)
    await _refresh(hass, entry)
    assert _device(hass, entry, old) is None
    assert _device(hass, entry, new).id == before.id
    assert hass.states.get("light.before_brightness").state == "on"
    assert hass.states.get("light.after_brightness") is None


async def test_copies_of_an_unplugged_device_become_one(
    hass: HomeAssistant, aioclient_mock
) -> None:
    prism = "prism.mini@usb:16d0:1407"
    moved = {"usb:16d0:1407": "usb:16d0:1407:4E9C23"}
    _list_devices(aioclient_mock, STRIP, moved={})
    entry = await _setup(hass)
    area = ar.async_get(hass).async_create("PC").id
    kept = _add_old_copy(hass, entry, prism, "RGBJunkie")
    dr.async_get(hass).async_update_device(kept, area_id=area)
    _add_old_copy(hass, entry, f"{prism}:4E9C23", "RGBJunkie")

    _list_devices(aioclient_mock, STRIP, moved=moved)
    await _refresh(hass, entry)
    assert _device(hass, entry, prism) is None
    assert _device(hass, entry, f"{prism}:4E9C23").id == kept

    # Plugged in again.
    row = _usb(f"{prism}:4E9C23", "RGBJunkie")
    _list_devices(aioclient_mock, STRIP, row, moved=moved)
    await _refresh(hass, entry)
    assert hass.states.get("light.old_rgbjunkie_light").state == "on"


async def test_an_old_id_that_is_in_use_stays(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _list_devices(
        aioclient_mock, _wled(OLD, "One"), _wled(NEW, "Two"), moved={OLD: NEW}
    )
    entry = await _setup(hass)
    await _refresh(hass, entry)
    assert hass.states.get("light.one_brightness").state == "on"
    assert hass.states.get("light.two_brightness").state == "on"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (_usb("p@usb:1:2:AAA", "Prism"), _usb("p@usb:1:2:BBB", "Prism")),
        (_usb("p@usb:1:2", "Prism"), _usb("p@usb:1:2:BBB", "Other")),
        (_wled(OLD), _wled(NEW, "Shelves")),
        (_wled(OLD, "WLED"), _wled(NEW, "WLED")),
        ({**STRIP, "id": "prism@usb:1"}, {**STRIP, "id": "prism@usb:2"}),
    ],
    ids=["other serial", "other usb name", "other name", "factory name", "usb"],
)
async def test_unplugged_device_is_kept(
    hass: HomeAssistant, aioclient_mock, old: dict, new: dict
) -> None:
    _list_devices(aioclient_mock, old)
    entry = await _setup(hass)
    _list_devices(aioclient_mock, new)
    await _refresh(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _device(hass, entry, old["id"]) is not None
    assert _device(hass, entry, new["id"]) is not None


async def test_only_missing_devices_can_be_deleted(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _list_devices(aioclient_mock, STRIP, _wled(OLD))
    entry = await _setup(hass)
    _list_devices(aioclient_mock, STRIP)
    await _refresh(hass, entry)

    async def can_delete(device_id: str) -> bool:
        device = _device(hass, entry, device_id)
        return await async_remove_config_entry_device(hass, entry, device)

    assert not await can_delete("dev1")
    assert not await can_delete("hud")
    assert not await can_delete("hud:serial:COM14")
    (desk,) = (
        device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if (DOMAIN, entry.entry_id) in device.identifiers
    )
    assert not await async_remove_config_entry_device(hass, entry, desk)

    assert await can_delete(OLD)
    dr.async_get(hass).async_remove_device(_device(hass, entry, OLD).id)
    await hass.async_block_till_done()
    assert _device(hass, entry, OLD) is None

    # Plugged in again.
    _list_devices(aioclient_mock, STRIP, _wled(OLD))
    await _refresh(hass, entry)
    assert hass.states.get("light.skadis_wall_brightness").state == "on"
