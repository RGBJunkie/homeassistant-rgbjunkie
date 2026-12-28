"""Unit tests for the RGBJunkie HUD companion HTTP client."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from urllib.parse import quote

import pytest

_API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "rgbjunkie"
    / "hud_api.py"
)
_BASE_API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "rgbjunkie"
    / "api.py"
)


def _load_module(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# hud_api imports RgbjunkieApiError from .api; load a stub package path.
_pkg = "rgbjunkie_hud_under_test"
if _pkg not in sys.modules:
    pkg = type(sys)(_pkg)
    pkg.__path__ = [str(_API_PATH.parent)]
    sys.modules[_pkg] = pkg
    api_mod = _load_module(f"{_pkg}.api", _BASE_API_PATH)
    sys.modules[f"{_pkg}.api"] = api_mod

hud_mod = _load_module(f"{_pkg}.hud_api", _API_PATH)
HudApi = hud_mod.HudApi
HudApiError = hud_mod.HudApiError


class _FakeResponse:
    def __init__(self, status: int, payload: Any = None, text: str = "") -> None:
        self.status = status
        self._payload = payload
        self._text = text

    async def text(self) -> str:
        if self._text:
            return self._text
        if self._payload is None:
            return ""
        return "json"

    async def json(self, content_type: str | None = None) -> Any:
        return self._payload

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


@pytest.mark.asyncio
async def test_get_status_ok() -> None:
    session = MagicMock()
    session.request = MagicMock(
        return_value=_FakeResponse(
            200,
            {
                "alive": True,
                "themeName": "Rogue",
                "sceneName": "desk",
                "monitoring": True,
            },
        )
    )
    api = HudApi("127.0.0.1", 14222, session)
    status = await api.get_status()
    assert status["themeName"] == "Rogue"
    assert status["monitoring"] is True
    args, kwargs = session.request.call_args
    assert args[0] == "GET"
    assert args[1].endswith("/status")


@pytest.mark.asyncio
async def test_catalog_and_devices() -> None:
    session = MagicMock()
    session.request = MagicMock(
        side_effect=[
            _FakeResponse(200, [{"id": "rogue", "name": "Rogue"}]),
            _FakeResponse(200, [{"id": "desk", "name": "Desk"}]),
            _FakeResponse(
                200, [{"id": "serial:COM14", "label": '5" Panel', "connected": True}]
            ),
        ]
    )
    api = HudApi("127.0.0.1", 14222, session)
    themes = await api.get_themes()
    scenes = await api.get_scenes()
    devices = await api.get_devices()
    assert themes[0]["name"] == "Rogue"
    assert scenes[0]["name"] == "Desk"
    assert devices[0]["id"] == "serial:COM14"


@pytest.mark.asyncio
async def test_handoff_theme_and_brightness() -> None:
    session = MagicMock()
    session.request = MagicMock(return_value=_FakeResponse(200, {"ok": True}))
    api = HudApi("127.0.0.1", 14222, session)
    await api.apply_theme("Back to the Future")
    args, kwargs = session.request.call_args
    assert args[0] == "POST"
    assert args[1].endswith("/handoff")
    assert kwargs["data"] == (
        f"rgbjunkiehud://theme/apply/{quote('Back to the Future', safe='')}?silent=1"
    )

    await api.set_brightness(80)
    args, kwargs = session.request.call_args
    assert kwargs["data"] == "rgbjunkiehud://brightness/set/80?silent=1"

    await api.set_monitoring(True)
    args, kwargs = session.request.call_args
    assert kwargs["data"] == "rgbjunkiehud://monitoring/start?silent=1"


@pytest.mark.asyncio
async def test_restart_device() -> None:
    session = MagicMock()
    session.request = MagicMock(return_value=_FakeResponse(200, {"ok": True}))
    api = HudApi("127.0.0.1", 14222, session)
    await api.restart_device("serial:COM14")
    args, kwargs = session.request.call_args
    assert args[1].endswith("/devices/restart")
    assert kwargs["json"] == {"id": "serial:COM14"}


@pytest.mark.asyncio
async def test_http_error() -> None:
    session = MagicMock()
    session.request = MagicMock(return_value=_FakeResponse(500, text="boom"))
    api = HudApi("127.0.0.1", 14222, session)
    with pytest.raises(HudApiError):
        await api.get_status()


def test_hud_probe_hosts() -> None:
    hud_probe_hosts = hud_mod.hud_probe_hosts
    assert hud_probe_hosts("127.0.0.1") == ["127.0.0.1"]
    assert hud_probe_hosts("192.168.1.10") == ["192.168.1.10", "127.0.0.1"]
