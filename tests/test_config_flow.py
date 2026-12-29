"""Config flow: one entry per PC, with a Lights3D token, a HUD token, or both."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rgbjunkie.const import (
    CONF_HUD_PORT,
    CONF_HUD_TOKEN,
    CONF_TOKEN,
    DOMAIN,
)

pytestmark = pytest.mark.asyncio

HOST = "192.168.68.85"
LIGHTS = f"http://{HOST}:14224/ha/status"
HUD = f"http://{HOST}:14225/ha/status"
STATUS = {"pcName": "THE_BEAST"}


@pytest.fixture(autouse=True)
def no_setup():
    with patch(
        "custom_components.rgbjunkie.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        yield


async def _add(hass: HomeAssistant, **tokens: str):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, **tokens}
    )


def _old_entry(hass: HomeAssistant, token: str = "abc") -> MockConfigEntry:
    """An entry saved by 0.4.0, which knew nothing about a HUD token."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="THE_BEAST",
        data={CONF_HOST: HOST, CONF_PORT: 14224, CONF_TOKEN: token},
        unique_id=f"{HOST}:14224",
    )
    entry.add_to_hass(hass)
    return entry


async def test_both_apps(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(LIGHTS, json=STATUS)
    aioclient_mock.get(HUD, json=STATUS)
    result = await _add(hass, token="abc", hud_token="def")
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "THE_BEAST"
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_PORT: 14224,
        CONF_TOKEN: "abc",
        CONF_HUD_PORT: 14225,
        CONF_HUD_TOKEN: "def",
    }
    assert result["result"].unique_id == f"{HOST}:14224"


async def test_lights_only(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(LIGHTS, json=STATUS)
    result = await _add(hass, token="abc")
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HUD_TOKEN] == ""


async def test_hud_only(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(HUD, json=STATUS)
    result = await _add(hass, hud_token="def")
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_TOKEN] == ""
    assert result["result"].unique_id == f"{HOST}:14225"


async def test_no_token(hass: HomeAssistant) -> None:
    result = await _add(hass)
    assert result["errors"] == {"base": "missing_token"}


async def test_errors_name_the_app(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(LIGHTS, status=401)
    aioclient_mock.get(HUD, exc=aiohttp.ClientConnectionError("down"))
    result = await _add(hass, token="abc", hud_token="def")
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {
        CONF_TOKEN: "invalid_auth_lights",
        CONF_HUD_TOKEN: "cannot_connect_hud",
    }


async def test_same_pc_twice(hass: HomeAssistant) -> None:
    _old_entry(hass)
    result = await _add(hass, hud_token="def")
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_add_hud_to_an_existing_lights_entry(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(LIGHTS, json=STATUS)
    aioclient_mock.get(HUD, json=STATUS)
    entry = _old_entry(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "abc", CONF_HUD_TOKEN: "def"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_TOKEN] == "abc"
    assert entry.data[CONF_HUD_TOKEN] == "def"
    assert entry.unique_id == f"{HOST}:14224"


async def test_reconfigure_reports_an_unreachable_hud(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(LIGHTS, json=STATUS)
    aioclient_mock.get(HUD, exc=aiohttp.ClientConnectionError("down"))
    entry = _old_entry(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "abc", CONF_HUD_TOKEN: "def"}
    )
    assert result["errors"] == {CONF_HUD_TOKEN: "cannot_connect_hud"}
    assert CONF_HUD_TOKEN not in entry.data


async def test_hud_can_be_added_while_lights_is_closed(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(LIGHTS, exc=aiohttp.ClientConnectionError("down"))
    aioclient_mock.get(HUD, json=STATUS)
    entry = _old_entry(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_TOKEN: "abc", CONF_HUD_TOKEN: "def"}
    )
    assert result["reason"] == "reconfigure_successful"


async def test_reauth(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(HUD, json=STATUS)
    entry = _old_entry(hass, token="")
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_HUD_TOKEN: "def"}
    )
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_HUD_TOKEN] == "def"
