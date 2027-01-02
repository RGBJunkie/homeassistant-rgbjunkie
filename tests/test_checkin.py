"""The check-in id is random, and the same install keeps the same id."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from custom_components.rgbjunkie.checkin import CHECKIN_URL, INSTALL_RE, STORE_KEY, STORE_VERSION

from .test_hud_setup import _mock_hud, _mock_lights, _setup

pytestmark = pytest.mark.asyncio


def _checkins(mock) -> list[dict]:
    bodies = []
    for method, url, body, _ in mock.mock_calls:
        if method == "POST" and str(url).startswith(CHECKIN_URL.rstrip("/")):
            bodies.append(body if isinstance(body, dict) else json.loads(body))
    return bodies


async def test_checkin_uses_a_random_install_id(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    await _setup(hass)

    bodies = _checkins(aioclient_mock)
    assert len(bodies) == 1
    payload = bodies[0]
    assert INSTALL_RE.match(payload["install"])
    assert payload["version"] == "0.9.2"
    assert payload["lights3d"] is True
    assert payload["hud"] is True
    assert payload["cards"] is False
    assert "token" not in payload
    assert "host" not in payload

    saved = await Store(hass, STORE_VERSION, STORE_KEY).async_load()
    assert saved["install"] == payload["install"]


async def test_the_same_install_keeps_its_id(
    hass: HomeAssistant, aioclient_mock
) -> None:
    first = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    await Store(hass, STORE_VERSION, STORE_KEY).async_save({"install": first})
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    assert (await Store(hass, STORE_VERSION, STORE_KEY).async_load())["install"] == first

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    aioclient_mock.clear_requests()
    aioclient_mock.post(CHECKIN_URL, json={"ok": True})
    _mock_lights(aioclient_mock)
    _mock_hud(aioclient_mock)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    saved = await Store(hass, STORE_VERSION, STORE_KEY).async_load()
    assert saved["install"] == first
    # Same day, same setup: no second ping.
    assert _checkins(aioclient_mock) == []


async def test_a_failed_checkin_does_not_block_setup(
    hass: HomeAssistant, aioclient_mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*_args, **_kwargs) -> None:
        raise RuntimeError("site down")

    monkeypatch.setattr("custom_components.rgbjunkie.checkin._async_checkin", boom)
    _mock_lights(aioclient_mock)
    entry = await _setup(hass, hud_token="")
    assert entry.state.value == "loaded"
    assert hass.states.get("light.the_beast").state == "on"
