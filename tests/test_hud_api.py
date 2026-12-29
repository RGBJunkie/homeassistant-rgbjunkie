"""HUD bridge client: routes, token, and error text."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.rgbjunkie.api import RgbjunkieApiError, RgbjunkieAuthError
from custom_components.rgbjunkie.hud_api import HudApi

pytestmark = pytest.mark.asyncio

BASE = "http://192.168.1.10:14225"


@pytest.fixture
def api(hass: HomeAssistant, aioclient_mock) -> HudApi:
    return HudApi("192.168.1.10", 14225, "hud-secret", async_get_clientsession(hass))


async def test_status_sends_the_hud_token(api: HudApi, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/ha/status", json={"product": "hud"})
    assert (await api.get_status())["product"] == "hud"
    headers = aioclient_mock.mock_calls[0][3]
    assert headers["Authorization"] == "Bearer hud-secret"


async def test_rejected_token(api: HudApi, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/ha/status", status=401)
    with pytest.raises(RgbjunkieAuthError):
        await api.get_status()


async def test_hud_error_text_is_kept(api: HudApi, aioclient_mock) -> None:
    aioclient_mock.post(
        f"{BASE}/ha/device/theme",
        status=400,
        json={"ok": False, "error": "That theme does not fit this panel."},
    )
    with pytest.raises(RgbjunkieApiError, match="does not fit this panel"):
        await api.set_panel_theme("usb:1", "round")


async def test_sensors_keep_only_rows_with_an_id(api: HudApi, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{BASE}/ha/sensors",
        json={
            "status": "ready",
            "sensors": [
                {"id": "amdcpu/0/load/0", "role": "cpu_load", "value": 12.3},
                {"name": "no id"},
                "junk",
            ],
        },
    )
    assert await api.get_sensors() == [
        {"id": "amdcpu/0/load/0", "role": "cpu_load", "value": 12.3}
    ]


@pytest.mark.parametrize(
    ("call", "path", "body"),
    [
        (lambda a: a.set_lights(True), "/ha/lights", {"on": True}),
        (lambda a: a.set_brightness(40), "/ha/brightness", {"percent": 40}),
        (lambda a: a.set_scene("Desk"), "/ha/scene", {"name": "Desk"}),
        (lambda a: a.theme_step(True), "/ha/theme/step", {"previous": True}),
        (lambda a: a.scene_step(False), "/ha/scene/step", {"previous": False}),
        (
            lambda a: a.set_device_brightness("usb:1", 40),
            "/ha/device/brightness",
            {"deviceId": "usb:1", "percent": 40},
        ),
        (
            lambda a: a.set_panel_on("usb:1", False),
            "/ha/device/lights",
            {"deviceId": "usb:1", "on": False},
        ),
        (
            lambda a: a.restart_panel("serial:COM14"),
            "/ha/device/restart",
            {"deviceId": "serial:COM14"},
        ),
    ],
)
async def test_commands(api: HudApi, aioclient_mock, call, path, body) -> None:
    aioclient_mock.post(f"{BASE}{path}", json={"ok": True})
    await call(api)
    assert aioclient_mock.mock_calls[0][2] == body
