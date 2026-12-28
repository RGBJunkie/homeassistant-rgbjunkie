"""HTTP client for the RGBJunkie HUD (Turzx Monitor) companion API."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

import aiohttp

from .api import RgbjunkieApiError
from .const import DEFAULT_HUD_PORT


class HudApiError(RgbjunkieApiError):
    """HUD companion request failed."""


class HudApi:
    """Talks to RGBJunkie HUD on the local companion port."""

    def __init__(
        self,
        host: str,
        port: int,
        session: aiohttp.ClientSession,
    ) -> None:
        self._base = f"http://{host}:{port}"
        self._session = session

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | str | None = None,
    ) -> Any:
        url = f"{self._base}{path}"
        kwargs: dict[str, Any] = {
            "headers": self._headers(),
            "timeout": aiohttp.ClientTimeout(total=8),
        }
        if isinstance(body, str):
            kwargs["data"] = body
            kwargs["headers"] = {
                **self._headers(),
                "Content-Type": "text/plain",
            }
        elif body is not None:
            kwargs["json"] = body
        try:
            async with self._session.request(method, url, **kwargs) as resp:
                text = await resp.text()
                if resp.status >= 400:
                    raise HudApiError(f"HTTP {resp.status}: {text[:200]}")
                if not text:
                    return {}
                try:
                    return await resp.json(content_type=None)
                except Exception:
                    return {}
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise HudApiError(str(err)) from err

    async def get_health(self) -> dict[str, Any]:
        data = await self._request("GET", "/health")
        return data if isinstance(data, dict) else {}

    async def get_status(self) -> dict[str, Any]:
        data = await self._request("GET", "/status")
        return data if isinstance(data, dict) else {}

    async def get_themes(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/catalog/themes")
        return data if isinstance(data, list) else []

    async def get_scenes(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/catalog/scenes")
        return data if isinstance(data, list) else []

    async def get_devices(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/devices")
        return data if isinstance(data, list) else []

    async def handoff(self, url: str) -> None:
        await self._request("POST", "/handoff", url)

    async def apply_theme(self, name: str, device_id: str | None = None) -> None:
        link = f"rgbjunkiehud://theme/apply/{quote(name, safe='')}?silent=1"
        if device_id:
            link += f"&device={quote(device_id, safe='')}"
        await self.handoff(link)

    async def apply_scene(self, name: str) -> None:
        await self.handoff(
            f"rgbjunkiehud://scene/apply/{quote(name, safe='')}?silent=1"
        )

    async def theme_step(self, previous: bool, device_id: str | None = None) -> None:
        action = "applyprevious" if previous else "applynext"
        link = f"rgbjunkiehud://theme/{action}?silent=1"
        if device_id:
            link += f"&device={quote(device_id, safe='')}"
        await self.handoff(link)

    async def scene_step(self, previous: bool) -> None:
        action = "applyprevious" if previous else "applynext"
        await self.handoff(f"rgbjunkiehud://scene/{action}?silent=1")

    async def set_brightness(self, percent: int, device_id: str | None = None) -> None:
        value = max(0, min(100, int(percent)))
        link = f"rgbjunkiehud://brightness/set/{value}?silent=1"
        if device_id:
            link += f"&device={quote(device_id, safe='')}"
        await self.handoff(link)

    async def set_monitoring(self, on: bool) -> None:
        action = "start" if on else "stop"
        await self.handoff(f"rgbjunkiehud://monitoring/{action}?silent=1")

    async def restart_device(self, device_id: str) -> None:
        data = await self._request("POST", "/devices/restart", {"id": device_id})
        if isinstance(data, dict) and data.get("ok") is False:
            raise HudApiError(str(data.get("error") or "restart failed"))


def hud_probe_hosts(host: str) -> list[str]:
    """Hosts to try for the HUD companion API: configured host, then loopback."""
    hosts = [host]
    if host not in {"127.0.0.1", "localhost"}:
        hosts.append("127.0.0.1")
    return hosts


async def async_probe_hud(
    session: aiohttp.ClientSession, host: str
) -> tuple[HudApi, dict[str, Any]] | None:
    """Return a live HUD client, probing the configured host then 127.0.0.1."""
    host = str(host or "").strip()
    if not host:
        return None
    for candidate in hud_probe_hosts(host):
        api = HudApi(candidate, DEFAULT_HUD_PORT, session)
        try:
            status = await api.get_status()
        except HudApiError:
            continue
        if status.get("alive") is False:
            continue
        return api, status
    return None
