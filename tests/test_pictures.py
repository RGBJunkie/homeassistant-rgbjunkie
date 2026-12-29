"""Pictures: what is showing now, and the galleries."""

from __future__ import annotations

from copy import deepcopy

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .test_hud_setup import HUD, HUD_STATUS, LIGHTS, LIGHTS_STATUS, _posts, _setup

pytestmark = pytest.mark.asyncio

ROUND = "usb:1cbe:21:abc"


def _mock(mock, *, images: bool = True) -> None:
    lights = deepcopy(LIGHTS_STATUS) | {"effectId": "waves", "images": images}
    lights["devices"].append(
        {
            "id": "dev2",
            "name": "Fan",
            "brightnessPercent": 80,
            "usesDeskEffect": False,
            "effectId": "Plain",
            "effectName": "Plain",
        }
    )
    hud = deepcopy(HUD_STATUS) | {"images": images}
    hud["devices"][0]["themeId"] = "rogue"
    hud["devices"][1]["themeId"] = "dial"
    mock.get(f"{LIGHTS}/ha/status", json=lights)
    mock.get(
        f"{LIGHTS}/ha/catalog/effects",
        json={
            "effects": [
                {"id": "waves", "name": "Waves", "imageVersion": 7},
                {"id": "plain", "name": "Plain"},
            ]
        },
    )
    mock.get(
        f"{LIGHTS}/ha/catalog/scenes",
        json={"scenes": [{"id": "s1", "name": "Night", "effectId": "waves"}]},
    )
    mock.get(f"{HUD}/ha/status", json=hud)
    mock.get(
        f"{HUD}/ha/catalog/themes",
        json={
            "themes": [
                {
                    "id": "rogue",
                    "name": "Rogue",
                    "deviceIds": ["serial:COM14"],
                    "imageVersion": "abc",
                },
                {"id": "dial", "name": "Dial", "deviceIds": [ROUND]},
            ]
        },
    )
    mock.get(
        f"{HUD}/ha/catalog/scenes",
        json={
            "scenes": [
                {"id": "desk", "name": "Desk Scene", "themeIds": ["dial", "rogue"]}
            ]
        },
    )
    mock.get(f"{LIGHTS}/ha/image/effect?id=waves", content=b"waves-jpeg")
    mock.get(f"{HUD}/ha/image/theme?id=rogue", content=b"rogue-jpeg")


async def _browse(ws, entity: str, kind: str | None = None) -> dict:
    message = {"type": "media_player/browse_media", "entity_id": entity}
    if kind:
        message |= {"media_content_type": "folder", "media_content_id": kind}
    await ws.send_json_auto_id(message)
    reply = await ws.receive_json()
    assert reply["success"], reply
    return reply["result"]


async def test_pictures_show_what_is_on(
    hass: HomeAssistant, aioclient_mock, hass_client, caplog
) -> None:
    _mock(aioclient_mock)
    await _setup(hass)
    client = await hass_client()

    async def picture(entity: str) -> bytes:
        url = hass.states.get(entity).attributes["entity_picture"]
        response = await client.get(url)
        assert response.status == 200
        return await response.read()

    assert await picture("image.the_beast_effect_picture") == b"waves-jpeg"
    # This controller follows the desk, the next one has its own effect.
    assert await picture("image.strip_effect_picture") == b"waves-jpeg"
    assert hass.states.get("image.fan_effect_picture").state == "unavailable"
    assert await picture("image.five_panel_theme_picture") == b"rogue-jpeg"
    assert hass.states.get("image.round_panel_theme_picture").state == "unavailable"

    desk = hass.states.get("media_player.the_beast_gallery")
    assert desk.state == "playing"
    assert desk.attributes["media_title"] == "Waves"
    assert await picture("media_player.the_beast_gallery") == b"waves-jpeg"
    assert await picture("media_player.the_beast_hud_gallery") == b"rogue-jpeg"
    assert await picture("media_player.five_panel_gallery") == b"rogue-jpeg"
    panel = hass.states.get("media_player.round_panel_gallery")
    assert panel.state == "idle"
    assert "entity_picture" not in panel.attributes

    # Each picture is read from the app once.
    fetched = [url for _, url, _, _ in aioclient_mock.mock_calls if "/image/" in url.path]
    assert len(fetched) == 2
    assert "Error adding entity" not in caplog.text
    assert "deprecated" not in caplog.text


async def test_browse_galleries(
    hass: HomeAssistant, aioclient_mock, hass_client, hass_ws_client
) -> None:
    _mock(aioclient_mock)
    await _setup(hass)
    ws = await hass_ws_client()

    root = await _browse(ws, "media_player.the_beast_gallery")
    assert [row["title"] for row in root["children"]] == ["Effects", "Scenes"]
    effects = await _browse(ws, "media_player.the_beast_gallery", "effect")
    assert [(r["title"], bool(r["thumbnail"])) for r in effects["children"]] == [
        ("Plain", False),
        ("Waves", True),
    ]
    scenes = await _browse(ws, "media_player.the_beast_gallery", "scene")
    assert scenes["children"][0]["thumbnail"]

    client = await hass_client()
    response = await client.get(effects["children"][1]["thumbnail"])
    assert await response.read() == b"waves-jpeg"

    # HUD has only scenes and a panel only its own themes, so they open right away.
    hud = await _browse(ws, "media_player.the_beast_hud_gallery")
    assert [row["title"] for row in hud["children"]] == ["Desk Scene"]
    panel = await _browse(ws, "media_player.round_panel_gallery")
    assert [row["title"] for row in panel["children"]] == ["Dial"]


async def test_picking_applies_it(hass: HomeAssistant, aioclient_mock) -> None:
    _mock(aioclient_mock)
    await _setup(hass)
    for base, path in (
        (LIGHTS, "effect"),
        (LIGHTS, "scene"),
        (HUD, "scene"),
        (HUD, "device/theme"),
    ):
        aioclient_mock.post(f"{base}/ha/{path}", json={"ok": True})

    async def pick(entity: str, kind: str, item: str) -> None:
        await hass.services.async_call(
            "media_player",
            "play_media",
            {
                "entity_id": entity,
                "media_content_type": kind,
                "media_content_id": item,
            },
            blocking=True,
        )

    await pick("media_player.the_beast_gallery", "effect", "plain")
    await pick("media_player.the_beast_gallery", "scene", "s1")
    await pick("media_player.the_beast_hud_gallery", "scene", "desk")
    await pick("media_player.five_panel_gallery", "theme", "rogue")
    assert _posts(aioclient_mock) == [
        ("/ha/effect", {"name": "plain"}),
        ("/ha/scene", {"name": "Night"}),
        ("/ha/scene", {"name": "Desk Scene"}),
        ("/ha/device/theme", {"deviceId": "serial:COM14", "themeId": "rogue"}),
    ]
    # A theme for another screen shape is refused.
    with pytest.raises(HomeAssistantError, match="no theme called dial"):
        await pick("media_player.five_panel_gallery", "theme", "dial")


async def test_older_apps_get_no_empty_pictures(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock(aioclient_mock, images=False)
    await _setup(hass)
    assert hass.states.async_entity_ids("image") == []
    assert hass.states.async_entity_ids("media_player") == []
    assert hass.states.get("light.the_beast").state == "on"
