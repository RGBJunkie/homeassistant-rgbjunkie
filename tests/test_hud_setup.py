"""Home Assistant setup exposes Turzx Monitor HUD entities."""

from __future__ import annotations

import aiohttp
import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rgbjunkie.const import CONF_TOKEN, DOMAIN

pytestmark = pytest.mark.asyncio

LIGHTS_STATUS = {
    "pcName": "THE_BEAST",
    "lightsOff": False,
    "brightnessPercent": 80,
    "paused": False,
    "sceneName": "Night",
    "effectName": "Waves",
    "devicesOnline": 1,
    "devicesTotal": 1,
    "effectFps": 30,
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


def _mock_lights(aioclient_mock) -> None:
    aioclient_mock.get("http://127.0.0.1:14224/ha/status", json=LIGHTS_STATUS)
    aioclient_mock.get(
        "http://127.0.0.1:14224/ha/catalog/effects",
        json={"effects": [{"id": "waves", "name": "Waves"}]},
    )
    aioclient_mock.get(
        "http://127.0.0.1:14224/ha/catalog/scenes",
        json={"scenes": [{"name": "Night"}]},
    )


def _mock_hud(aioclient_mock) -> None:
    aioclient_mock.get(
        "http://127.0.0.1:14222/status",
        json={
            "alive": True,
            "themeName": "Rogue",
            "sceneName": "desk-scene",
            "monitoring": True,
        },
    )
    aioclient_mock.get(
        "http://127.0.0.1:14222/catalog/themes",
        json=[{"id": "rogue", "name": "Rogue"}],
    )
    aioclient_mock.get(
        "http://127.0.0.1:14222/catalog/scenes",
        json=[{"id": "desk-scene", "name": "Desk Scene"}],
    )
    aioclient_mock.get(
        "http://127.0.0.1:14222/devices",
        json=[
            {"id": "serial:COM14", "label": '5" Panel', "connected": True},
            {"id": "usb:1cbe:21:abc", "label": '8.8" Panel', "connected": True},
        ],
    )


async def _setup_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="THE_BEAST",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: 14224, CONF_TOKEN: "secret"},
        unique_id="127.0.0.1:14224",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_hud_entities_created(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup_entry(hass)

    hud_light = hass.states.get("light.the_beast_hud")
    assert hud_light is not None
    assert hud_light.state == "on"

    theme = hass.states.get("select.the_beast_hud_theme")
    assert theme is not None
    assert theme.state == "Rogue"

    scene = hass.states.get("select.the_beast_hud_scene")
    assert scene is not None
    assert scene.state == "Desk Scene"

    monitoring = hass.states.get("switch.the_beast_hud_monitoring")
    assert monitoring is not None
    assert monitoring.state == "on"

    theme_sensor = hass.states.get("sensor.the_beast_hud_theme")
    assert theme_sensor is not None
    assert theme_sensor.state == "Rogue"

    assert hass.states.get("button.the_beast_hud_next_theme") is not None
    assert hass.states.get("button.5_panel_restart_panel") is not None
    assert hass.states.get("button.8_8_panel_restart_panel") is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_lights_setup_when_hud_is_down(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    aioclient_mock.get(
        "http://127.0.0.1:14222/status",
        exc=aiohttp.ClientConnectionError("hud down"),
    )
    entry = await _setup_entry(hass)

    assert hass.states.get("light.the_beast") is not None
    assert hass.states.get("light.the_beast_hud") is None
    assert hass.states.get("select.the_beast_hud_theme") is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_hud_setup_when_lights_are_down(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(
        "http://127.0.0.1:14224/ha/status",
        exc=aiohttp.ClientConnectionError("lights down"),
    )
    _mock_hud(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="RGBJunkie HUD",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: 14224, CONF_TOKEN: "secret"},
        unique_id="127.0.0.1:14224",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    hud_light = hass.states.get("light.rgbjunkie_hud")
    assert hud_light is not None
    assert hud_light.state == "on"
    assert hass.states.get("select.rgbjunkie_hud_theme") is not None
    assert hass.states.get("switch.rgbjunkie_hud_monitoring") is not None
    assert hass.states.get("light.rgbjunkie_desk") is None
    assert hass.states.get("light.the_beast") is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_hud_only_setup_without_token(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_hud(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="RGBJunkie HUD",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: 14224, CONF_TOKEN: ""},
        unique_id="127.0.0.1:14222",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    hud_light = hass.states.get("light.rgbjunkie_hud")
    assert hud_light is not None
    assert hud_light.state == "on"
    theme = hass.states.get("select.rgbjunkie_hud_theme")
    assert theme is not None
    assert theme.state == "Rogue"
    scene = hass.states.get("select.rgbjunkie_hud_scene")
    assert scene is not None
    assert scene.state == "Desk Scene"
    monitoring = hass.states.get("switch.rgbjunkie_hud_monitoring")
    assert monitoring is not None
    assert monitoring.state == "on"
    assert hass.states.get("light.rgbjunkie_desk") is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
