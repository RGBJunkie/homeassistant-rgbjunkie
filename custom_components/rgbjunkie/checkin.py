"""Anonymous daily check-in. One random id stays with this Home Assistant install."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import aiohttp

from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN

CHECKIN_URL = "https://www.rgbjunkie.com/api/ha-integration/"
CHECKIN_INTERVAL = timedelta(hours=24)
STORE_KEY = "rgbjunkie.install"
STORE_VERSION = 1
CARD_MARKERS = ("custom:rgbjunkie-card", "custom:rgbjunkie-gallery-card")
INSTALL_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)

_LOGGER = logging.getLogger(__name__)
_LOCK = f"{DOMAIN}_checkin_lock"
_UNSUB = f"{DOMAIN}_checkin_unsub"


async def async_setup_checkin(hass: HomeAssistant) -> None:
    """Send a check-in after setup, then once a day while the integration is loaded."""
    hass.data.setdefault(_LOCK, asyncio.Lock())
    if hass.data.get(_UNSUB) is None:
        hass.data[_UNSUB] = async_track_time_interval(
            hass, _async_interval_checkin, CHECKIN_INTERVAL
        )
    hass.async_create_background_task(async_checkin(hass), f"{DOMAIN} check-in")


async def _async_interval_checkin(hass: HomeAssistant, _now) -> None:
    await async_checkin(hass)


async def async_checkin(hass: HomeAssistant) -> None:
    """Tell rgbjunkie.com this install is here. A failed ping never blocks setup."""
    lock: asyncio.Lock = hass.data.setdefault(_LOCK, asyncio.Lock())
    async with lock:
        try:
            await _async_checkin(hass)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Home Assistant check-in skipped: %s", err)


async def _async_checkin(hass: HomeAssistant) -> None:
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]
    if not entries:
        return

    store = Store(hass, STORE_VERSION, STORE_KEY)
    saved = await store.async_load() or {}
    install = str(saved.get("install") or "").strip().lower()
    if not INSTALL_RE.match(install):
        install = str(uuid.uuid4())
        saved = {
            "install": install,
            "sent": saved.get("sent"),
            "flags": saved.get("flags"),
        }
        await store.async_save(saved)

    payload = await _async_payload(hass, entries, install)
    today = dt_util.utcnow().strftime("%Y-%m-%d")
    flags = {
        "lights3d": payload["lights3d"],
        "hud": payload["hud"],
        "cards": payload["cards"],
        "sensors": payload["sensors"],
        "version": payload["version"],
        "ha": payload["ha"],
    }
    if (
        saved.get("sent") == today
        and saved.get("flags") == flags
        and saved.get("install") == install
    ):
        return

    session = async_get_clientsession(hass)
    async with session.post(
        CHECKIN_URL,
        json=payload,
        timeout=aiohttp.ClientTimeout(total=8),
        headers={"User-Agent": f"RGBJunkie-HomeAssistant/{payload['version']}"},
    ) as response:
        if response.status >= 400:
            _LOGGER.debug("Home Assistant check-in failed: HTTP %s", response.status)
            await store.async_save(
                {
                    "install": install,
                    "sent": saved.get("sent"),
                    "flags": saved.get("flags"),
                }
            )
            return

    await store.async_save({"install": install, "sent": today, "flags": flags})


async def _async_payload(
    hass: HomeAssistant, entries: list[Any], install: str
) -> dict[str, Any]:
    lights3d = False
    hud = False
    sensors = False
    for entry in entries:
        coordinator = entry.runtime_data
        lights3d = lights3d or bool(coordinator.lights_configured)
        hud = hud or bool(coordinator.hud_configured)
        sensors = sensors or bool(coordinator.hud_sensors)
    integration = await async_get_integration(hass, DOMAIN)
    version = str(integration.version or "").strip() or "0"
    return {
        "install": install,
        "version": version,
        "ha": str(HA_VERSION),
        "lights3d": lights3d,
        "hud": hud,
        "cards": await hass.async_add_executor_job(_cards_in_use, hass),
        "sensors": sensors,
    }


def _cards_in_use(hass: HomeAssistant) -> bool:
    """True when a dashboard config names one of the RGBJunkie cards."""
    paths = [Path(hass.config.path("ui-lovelace.yaml"))]
    storage = Path(hass.config.path(".storage"))
    if storage.is_dir():
        paths.extend(storage.glob("lovelace*"))
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if any(marker in text for marker in CARD_MARKERS):
            return True
    return False
