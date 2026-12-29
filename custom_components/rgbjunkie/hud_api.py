"""HTTP client for the HUD Home Assistant bridge.

HUD speaks the same bridge as Lights3D (bearer token, /ha/* routes) on its own port.
"""

from __future__ import annotations

from typing import Any

from .api import RgbjunkieApi


class HudApi(RgbjunkieApi):
    """Talks to RGBJunkie HUD on its LAN bridge port."""

    async def get_themes(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/ha/catalog/themes")
        rows = data.get("themes") if isinstance(data, dict) else None
        return rows if isinstance(rows, list) else []

    async def get_sensors(self) -> list[dict[str, Any]]:
        """PC telemetry HUD already reads for its themes. HUD 0.3.37 and newer."""
        data = await self._request("GET", "/ha/sensors")
        rows = data.get("sensors") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict) and row.get("id")]

    async def theme_step(self, previous: bool) -> None:
        await self._request("POST", "/ha/theme/step", {"previous": previous})

    async def set_panel_on(self, device_id: str, on: bool) -> None:
        await self._request("POST", "/ha/device/lights", {"deviceId": device_id, "on": on})

    async def set_panel_theme(self, device_id: str, theme_id: str) -> None:
        await self._request(
            "POST", "/ha/device/theme", {"deviceId": device_id, "themeId": theme_id}
        )

    async def restart_panel(self, device_id: str) -> None:
        await self._request("POST", "/ha/device/restart", {"deviceId": device_id})
