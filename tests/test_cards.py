"""The dashboard cards the integration brings along."""

from __future__ import annotations

from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.rgbjunkie.cards import CARDS_FILE, async_setup_cards

pytestmark = pytest.mark.asyncio

ADD_URL = "custom_components.rgbjunkie.cards.add_extra_js_url"


async def test_dashboards_load_the_cards(
    hass: HomeAssistant, hass_client_no_auth
) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")
    with patch(ADD_URL) as add_url:
        await async_setup_cards(hass)

    url = add_url.call_args.args[1]
    assert "?v=" in url
    client = await hass_client_no_auth()
    response = await client.get(url)
    assert response.status == 200
    assert "javascript" in response.headers["Content-Type"]
    assert await response.read() == CARDS_FILE.read_bytes()


async def test_no_cards_without_dashboards(hass: HomeAssistant) -> None:
    with patch(ADD_URL) as add_url:
        await async_setup_cards(hass)
    add_url.assert_not_called()
