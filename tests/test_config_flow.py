"""Config flow tests (requires pytest-homeassistant-custom-component)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.rgbjunkie.const import CONF_TOKEN, DOMAIN

pytestmark = pytest.mark.asyncio

LIGHTS_STATUS = {"pcName": "THE_BEAST"}
HUD_STATUS = {
    "alive": True,
    "themeName": "Rogue",
    "sceneName": "desk-scene",
    "monitoring": True,
}


async def test_user_flow_success(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM

    with (
        patch(
            "custom_components.rgbjunkie.config_flow._validate",
            new=AsyncMock(return_value={"title": "THE_BEAST"}),
        ),
        patch(
            "custom_components.rgbjunkie.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.68.85",
                CONF_PORT: 14224,
                CONF_TOKEN: "abc",
            },
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "THE_BEAST"
    assert result["data"][CONF_HOST] == "192.168.68.85"
    assert result["data"][CONF_PORT] == 14224
    assert result["data"][CONF_TOKEN] == "abc"


async def test_user_flow_invalid_auth(hass: HomeAssistant) -> None:
    from custom_components.rgbjunkie.api import RgbjunkieAuthError

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(
        "custom_components.rgbjunkie.config_flow._validate",
        new=AsyncMock(side_effect=RgbjunkieAuthError("bad")),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.68.85",
                CONF_PORT: 14224,
                CONF_TOKEN: "bad",
            },
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "invalid_auth"


async def test_user_flow_hud_only_without_token(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get("http://127.0.0.1:14222/status", json=HUD_STATUS)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(
        "custom_components.rgbjunkie.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "127.0.0.1"},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "RGBJunkie HUD"
    assert result["data"][CONF_HOST] == "127.0.0.1"
    assert result["data"][CONF_PORT] == 14224
    assert result["data"][CONF_TOKEN] == ""
    assert result["result"].unique_id == "127.0.0.1:14222"


async def test_user_flow_lights_unreachable_hud_ok(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(
        "http://192.168.68.85:14224/ha/status",
        exc=aiohttp.ClientConnectionError("lights down"),
    )
    aioclient_mock.get("http://192.168.68.85:14222/status", json=HUD_STATUS)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(
        "custom_components.rgbjunkie.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.68.85",
                CONF_PORT: 14224,
                CONF_TOKEN: "abc",
            },
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_TOKEN] == "abc"
    assert result["result"].unique_id == "192.168.68.85:14222"


async def test_user_flow_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        "http://127.0.0.1:14224/ha/status",
        exc=aiohttp.ClientConnectionError("lights down"),
    )
    aioclient_mock.get(
        "http://127.0.0.1:14222/status",
        exc=aiohttp.ClientConnectionError("hud down"),
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_HOST: "127.0.0.1",
            CONF_PORT: 14224,
            CONF_TOKEN: "abc",
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_connect"


async def test_user_flow_lights_keeps_host_port_unique_id(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get("http://127.0.0.1:14224/ha/status", json=LIGHTS_STATUS)
    aioclient_mock.get(
        "http://127.0.0.1:14222/status",
        exc=aiohttp.ClientConnectionError("hud down"),
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch(
        "custom_components.rgbjunkie.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "127.0.0.1",
                CONF_PORT: 14224,
                CONF_TOKEN: "abc",
            },
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "127.0.0.1:14224"
