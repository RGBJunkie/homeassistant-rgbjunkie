"""Dashboard cards. The integration brings them along, so nothing else is installed."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

CARDS_FILE = Path(__file__).parent / "www" / "rgbjunkie-cards.js"
CARDS_URL = f"/{DOMAIN}/{CARDS_FILE.name}"


async def async_setup_cards(hass: HomeAssistant) -> None:
    """Serve the cards and load them on every dashboard."""
    if "frontend" not in hass.config.components:
        return
    code = await hass.async_add_executor_job(CARDS_FILE.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(CARDS_FILE), True)]
    )
    # Browsers keep the file for a month. A new address makes them read an update.
    add_extra_js_url(hass, f"{CARDS_URL}?v={sha256(code).hexdigest()[:12]}")
