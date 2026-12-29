"""Lights3D and HUD devices sit in their own group on the integration page."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.rgbjunkie import groups

from .test_hud_setup import _mock_hud, _mock_lights, _setup

pytestmark = pytest.mark.asyncio

needs_groups = pytest.mark.skipif(
    not hasattr(config_entries, "ConfigSubentry"),
    reason="Home Assistant older than 2025.3",
)

GROUPED = {
    "Lights3D": {"THE_BEAST", "Strip"},
    "HUD": {"THE_BEAST HUD", "Five Panel", "Round Panel"},
}
LINKS = {
    "THE_BEAST": None,
    "Strip": "THE_BEAST",
    "THE_BEAST HUD": None,
    "Five Panel": "THE_BEAST HUD",
    "Round Panel": "THE_BEAST HUD",
}


def _layout(hass: HomeAssistant, entry) -> dict[str | None, set[str]]:
    """Device names by group title. Fails if a device is in two places."""
    titles = {None: None} | {s.subentry_id: s.title for s in entry.subentries.values()}
    layout: dict[str | None, set[str]] = {}
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        (subentry_id,) = groups._device_groups(device, entry)
        layout.setdefault(titles[subentry_id], set()).add(device.name)
        for entity in er.async_entries_for_device(
            er.async_get(hass), device.id, include_disabled_entities=True
        ):
            assert entity.config_subentry_id == subentry_id
    return layout


@pytest.fixture(autouse=True)
def no_failed_entities(caplog: pytest.LogCaptureFixture):
    """Home Assistant logs an entity it could not add and carries on."""
    yield
    messages = [record.getMessage() for record in caplog.get_records("call")]
    assert not [text for text in messages if "Error adding entity" in text]
    assert not [text for text in messages if "Detected that custom" in text]


def _links(hass: HomeAssistant, entry) -> dict[str, str | None]:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    names = {None: None} | {device.id: device.name for device in devices}
    return {device.name: names[device.via_device_id] for device in devices}


def _ids(hass: HomeAssistant, entry) -> dict[str, tuple[str, str]]:
    return {
        entity.unique_id + entity.domain: (entity.entity_id, entity.device_id)
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    }


@needs_groups
async def test_new_setup_is_grouped(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    assert _layout(hass, entry) == GROUPED
    assert _links(hass, entry) == LINKS

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(entry.subentries) == 2
    assert _layout(hass, entry) == GROUPED


@needs_groups
async def test_only_apps_in_use_get_a_group(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    entry = await _setup(hass, hud_token="")
    assert _layout(hass, entry) == {"Lights3D": GROUPED["Lights3D"]}
    assert len(entry.subentries) == 1


@needs_groups
async def test_upgrade_keeps_entities(
    hass: HomeAssistant, aioclient_mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    with monkeypatch.context() as old:
        old.setattr(groups, "ConfigSubentry", None)
        entry = await _setup(hass)
    assert not entry.subentries

    devices, entities = dr.async_get(hass), er.async_get(hass)
    by_name = {
        device.name: device
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id)
    }
    desk, hud = by_name["THE_BEAST"], by_name["THE_BEAST HUD"]
    devices.async_update_device(hud.id, via_device_id=desk.id)
    entities.async_update_entity(
        "light.strip_brightness", new_entity_id="light.my_strip", name="My strip"
    )
    entities.async_update_entity(
        "button.the_beast_next_scene", disabled_by=er.RegistryEntryDisabler.USER
    )
    before = _ids(hass, entry)
    removed: list[str] = []
    hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED,
        lambda event: event.data["action"] == "remove"
        and removed.append(event.data["entity_id"]),
    )

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert _layout(hass, entry) == GROUPED
    assert _ids(hass, entry) == before
    assert removed == []
    assert entities.async_get("light.my_strip").name == "My strip"
    assert entities.async_get("button.the_beast_next_scene").disabled
    assert hass.states.get("light.my_strip").state == "on"
    assert _links(hass, entry) == LINKS


@needs_groups
async def test_deleted_group_comes_back(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    er.async_get(hass).async_update_entity(
        "light.five_panel", new_entity_id="light.my_panel"
    )
    before = _ids(hass, entry)

    hass.config_entries.async_remove_subentry(entry, groups.group_id(entry, "hud"))
    await hass.async_block_till_done()

    assert _layout(hass, entry) == GROUPED
    assert _ids(hass, entry) == before
    assert hass.states.get("light.my_panel").state == "on"


@needs_groups
async def test_renamed_group_is_kept(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    hud = entry.subentries[groups.group_id(entry, "hud")]
    hass.config_entries.async_update_subentry(entry, hud, title="Screens")
    await hass.async_block_till_done()
    assert set(_layout(hass, entry)) == {"Lights3D", "Screens"}


async def test_older_home_assistant_keeps_one_list(
    hass: HomeAssistant, aioclient_mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(groups, "ConfigSubentry", None)
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    await _setup(hass)
    assert hass.states.get("light.the_beast").state == "on"
    assert hass.states.get("light.five_panel").state == "on"
