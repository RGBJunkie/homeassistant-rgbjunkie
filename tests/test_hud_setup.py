"""One entry reads Lights3D and HUD, and each keeps working without the other."""

from __future__ import annotations

import json

import aiohttp
import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.rgbjunkie import RETIRED_HUD_ENTITIES
from custom_components.rgbjunkie.const import CONF_HUD_TOKEN, CONF_TOKEN, DOMAIN
from custom_components.rgbjunkie.diagnostics import async_get_config_entry_diagnostics

pytestmark = pytest.mark.asyncio

LIGHTS = "http://127.0.0.1:14224"
HUD = "http://127.0.0.1:14225"

LIGHTS_STATUS = {
    "pcName": "THE_BEAST",
    "lightsOff": False,
    "brightnessPercent": 80,
    "sceneName": "Night",
    "effectName": "Waves",
    "devices": [
        {
            "id": "dev1",
            "name": "Strip",
            "brightnessPercent": 80,
            "usesDeskEffect": True,
            "effectName": "Waves",
        }
    ],
}
HUD_STATUS = {
    "alive": True,
    "product": "hud",
    "pcName": "THE_BEAST",
    "themeName": "Rogue",
    "sceneName": "Desk Scene",
    "brightnessPercent": 60,
    "monitoring": True,
    "devicesOnline": 2,
    "devices": [
        {
            "id": "serial:COM14",
            "name": "Five Panel",
            "brightnessPercent": 40,
            "themeName": "Rogue",
            "on": True,
            "canRestart": True,
        },
        {
            "id": "usb:1cbe:21:abc",
            "name": "Round Panel",
            "brightnessPercent": 80,
            "themeName": "Dial",
            "on": False,
            "canRestart": False,
        },
    ],
}


def _mock_lights(mock) -> None:
    mock.get(f"{LIGHTS}/ha/status", json=LIGHTS_STATUS)
    mock.get(
        f"{LIGHTS}/ha/catalog/effects",
        json={"effects": [{"id": "waves", "name": "Waves"}]},
    )
    mock.get(f"{LIGHTS}/ha/catalog/scenes", json={"scenes": [{"name": "Night"}]})


def _mock_hud(mock) -> None:
    mock.get(f"{HUD}/ha/status", json=HUD_STATUS)
    mock.get(
        f"{HUD}/ha/catalog/themes",
        json={
            "themes": [
                {"id": "rogue", "name": "Rogue", "deviceIds": ["serial:COM14"]},
                {"id": "rogue-b", "name": "Rogue", "deviceIds": []},
                {"id": "dial", "name": "Dial", "deviceIds": ["usb:1cbe:21:abc"]},
            ]
        },
    )
    mock.get(
        f"{HUD}/ha/catalog/scenes",
        json={"scenes": [{"id": "desk-scene", "name": "Desk Scene"}]},
    )


async def _setup(hass: HomeAssistant, token="secret", hud_token="hudsecret"):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="THE_BEAST",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: 14224,
            CONF_TOKEN: token,
            CONF_HUD_TOKEN: hud_token,
        },
        unique_id="127.0.0.1:14224",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _posts(mock) -> list[tuple[str, dict]]:
    return [
        (url.path, body)
        for method, url, body, _ in mock.mock_calls
        if method == "POST" and url.host != "www.rgbjunkie.com"
    ]


async def test_one_entry_reads_both(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    assert hass.states.get("light.the_beast").state == "on"
    hud = hass.states.get("light.the_beast_hud")
    assert hud.state == "on"
    assert hud.attributes["brightness"] == 153  # HUD's real 60 percent
    # A theme belongs to one panel. Scenes cover the whole PC.
    assert hass.states.get("select.the_beast_hud_theme") is None
    assert hass.states.get("sensor.the_beast_hud_theme") is None
    assert hass.states.get("select.five_panel_theme").state == "Rogue"
    assert hass.states.get("select.the_beast_hud_scene").state == "Desk Scene"
    # The HUD light is the on/off for every panel.
    assert hass.states.get("switch.the_beast_hud_monitoring") is None
    assert hass.states.get("sensor.the_beast_hud_monitoring") is None
    assert hass.states.get("sensor.the_beast_hud_panels_online").state == "2"
    assert hass.states.get("button.the_beast_hud_next_theme") is not None

    panel = hass.states.get("light.five_panel")
    assert panel.state == "on"
    assert panel.attributes["brightness"] == 102
    assert hass.states.get("light.round_panel").state == "off"
    assert hass.states.get("select.round_panel_theme").attributes["options"] == ["Dial"]
    assert hass.states.get("button.five_panel_restart_panel") is not None
    assert hass.states.get("button.round_panel_restart_panel") is None


async def test_retired_entities_are_removed(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    registry = er.async_get(hass)
    for domain, key in RETIRED_HUD_ENTITIES:
        registry.async_get_or_create(
            domain, DOMAIN, f"{entry.entry_id}_{key}", config_entry=entry
        )
    count = len(er.async_entries_for_config_entry(registry, entry.entry_id))

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    left = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(left) == count - 4
    retired = {f"{entry.entry_id}_{key}" for _, key in RETIRED_HUD_ENTITIES}
    assert not [e for e in left if e.unique_id in retired]
    assert hass.states.get("select.five_panel_theme").state == "Rogue"


async def test_commands_reach_hud(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    await _setup(hass)
    for path in ("lights", "brightness", "device/lights", "device/brightness", "device/theme"):
        aioclient_mock.post(f"{HUD}/ha/{path}", json={"ok": True})

    async def call(domain: str, service: str, entity: str, **data) -> None:
        await hass.services.async_call(
            domain, service, {"entity_id": entity, **data}, blocking=True
        )

    await call("light", "turn_on", "light.the_beast_hud", brightness_pct=50)
    await call("light", "turn_off", "light.the_beast_hud")
    await call("light", "turn_on", "light.round_panel", brightness_pct=20)
    await call("select", "select_option", "select.five_panel_theme", option="Rogue")
    assert _posts(aioclient_mock) == [
        ("/ha/brightness", {"percent": 50}),
        ("/ha/lights", {"on": True}),
        ("/ha/lights", {"on": False}),
        ("/ha/device/brightness", {"deviceId": "usb:1cbe:21:abc", "percent": 20}),
        ("/ha/device/lights", {"deviceId": "usb:1cbe:21:abc", "on": True}),
        ("/ha/device/theme", {"deviceId": "serial:COM14", "themeId": "rogue"}),
    ]


async def test_hud_error_reaches_the_user(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_hud(aioclient_mock)
    await _setup(hass, token="")
    aioclient_mock.post(
        f"{HUD}/ha/brightness",
        status=400,
        json={"ok": False, "error": "No panel is connected."},
    )
    with pytest.raises(HomeAssistantError, match="No panel is connected"):
        await hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": "light.the_beast_hud", "brightness_pct": 50},
            blocking=True,
        )


async def test_lights_without_hud(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    aioclient_mock.get(f"{HUD}/ha/status", exc=aiohttp.ClientConnectionError("down"))
    await _setup(hass)
    assert hass.states.get("light.the_beast").state == "on"
    assert hass.states.get("light.the_beast_hud") is None


async def test_hud_without_lights(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{LIGHTS}/ha/status", exc=aiohttp.ClientConnectionError("down"))
    _mock_hud(aioclient_mock)
    await _setup(hass)
    assert hass.states.get("light.the_beast_hud").state == "on"
    assert hass.states.get("light.the_beast") is None


async def test_old_lights_entry_never_calls_hud(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    entry = await _setup(hass, hud_token="")
    assert entry.state is ConfigEntryState.LOADED
    assert all(
        url.port == 14224
        for _, url, _, _ in aioclient_mock.mock_calls
        if url.host != "www.rgbjunkie.com"
    )


async def test_bad_hud_token_asks_once_and_keeps_lights(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    aioclient_mock.get(f"{HUD}/ha/status", status=401)
    entry = await _setup(hass)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("light.the_beast").state == "on"
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_one_rejected_hud_token_is_tried_again(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A single 401 while HUD starts is not a changed token."""
    _mock_lights(aioclient_mock)
    calls = {"n": 0}

    async def hud_status(method, url, data):
        calls["n"] += 1
        if calls["n"] == 1:
            return AiohttpClientMockResponse(method, URL(url), status=401)
        return AiohttpClientMockResponse(method, URL(url), json=HUD_STATUS)

    aioclient_mock.get(f"{HUD}/ha/status", side_effect=hud_status)
    aioclient_mock.get(
        f"{HUD}/ha/catalog/themes",
        json={
            "themes": [
                {"id": "rogue", "name": "Rogue", "deviceIds": ["serial:COM14"]},
                {"id": "dial", "name": "Dial", "deviceIds": ["usb:1cbe:21:abc"]},
            ]
        },
    )
    aioclient_mock.get(
        f"{HUD}/ha/catalog/scenes",
        json={"scenes": [{"id": "desk-scene", "name": "Desk Scene"}]},
    )
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("light.the_beast_hud").state == "on"
    assert hass.config_entries.flow.async_progress() == []


async def test_reauth_goes_away_when_the_same_hud_token_works(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    aioclient_mock.get(f"{HUD}/ha/status", status=401)
    entry = await _setup(hass)
    await hass.async_block_till_done()
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == [
        "reauth"
    ]

    aioclient_mock.clear_requests()
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("light.the_beast_hud").state == "on"
    assert hass.config_entries.flow.async_progress() == []


async def test_entry_without_tokens_asks_for_one(
    hass: HomeAssistant, aioclient_mock
) -> None:
    entry = await _setup(hass, token="", hud_token="")
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_diagnostics_hide_both_tokens(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert "secret" not in text
    assert "Five Panel" in text
