"""Data update coordinator for RGBJunkie."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from time import monotonic
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RgbjunkieApi, RgbjunkieApiError, RgbjunkieAuthError
from .const import (
    DEFAULT_HUD_NAME,
    DOMAIN,
    SCAN_INTERVAL_SECONDS,
    SLOW_RETRY_SECONDS,
)
from .hud_api import HudApi


class RgbjunkieCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the Lights3D and HUD bridges. Either app can be off."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: RgbjunkieApi | None,
        hud_api: HudApi | None,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
            config_entry=entry,
        )
        self.api = api
        self.hud_api = hud_api
        self.entry = entry
        self.effects: list[dict[str, Any]] = []
        self.scenes: list[dict[str, Any]] = []
        self.hud_status: dict[str, Any] = {}
        self.hud_themes: list[dict[str, Any]] = []
        self.hud_scenes: list[dict[str, Any]] = []
        self._catalog_ticks = 0
        self._hud_catalog_ticks = 0
        self._lights_available = False
        self._lights_seen = False
        self._retry_at: dict[str, float] = {}
        self._reauth_asked = False

    @property
    def lights_configured(self) -> bool:
        return self.api is not None

    @property
    def hud_configured(self) -> bool:
        return self.hud_api is not None

    @property
    def lights_available(self) -> bool:
        return self._lights_available

    @property
    def hud_available(self) -> bool:
        return bool(self.hud_status)

    @property
    def desk_present(self) -> bool:
        """True when a Lights3D desk device should exist for via_device links."""
        return self._lights_available or self._lights_seen

    async def _async_update_data(self) -> dict[str, Any]:
        if self.api is None and self.hud_api is None:
            # Set up before HUD had a token. Ask for one.
            raise ConfigEntryAuthFailed("Add a Lights3D or HUD token")

        (status, lights_error), hud_error = await asyncio.gather(
            self._async_update_lights(), self._async_update_hud()
        )
        errors = [err for err in (lights_error, hud_error) if err is not None]
        auth_error = next(
            (err for err in errors if isinstance(err, RgbjunkieAuthError)), None
        )

        if self._lights_available or self.hud_available:
            if auth_error is None:
                self._reauth_asked = False
            elif not self._reauth_asked:
                # Keep the app that works running while asking for the other token.
                self._reauth_asked = True
                self.entry.async_start_reauth(self.hass)
            return status

        if auth_error is not None:
            raise ConfigEntryAuthFailed("Invalid token") from auth_error
        raise UpdateFailed(
            "; ".join(str(err) for err in errors) or "Could not reach Lights3D or HUD"
        )

    def _waiting(self, app: str) -> bool:
        return monotonic() < self._retry_at.get(app, 0)

    def _note_failure(self, app: str, started: float) -> None:
        # A refused connection answers at once. Only back off when it hangs.
        if monotonic() - started > SCAN_INTERVAL_SECONDS:
            self._retry_at[app] = monotonic() + SLOW_RETRY_SECONDS

    async def _async_update_lights(
        self,
    ) -> tuple[dict[str, Any], RgbjunkieApiError | None]:
        last = dict(self.data or {})
        if self.api is None:
            return {}, None
        if self._waiting("lights"):
            return last, RgbjunkieApiError("Lights3D did not answer")
        started = monotonic()
        try:
            status = await self.api.get_status()
            self._catalog_ticks += 1
            # Refresh often until both catalogs arrive, then every ~30 s.
            if (
                not self.effects
                or not self.scenes
                or self._catalog_ticks % 15 == 0
            ):
                self.effects = await self.api.get_effects() or self.effects
                self.scenes = await self.api.get_scenes() or self.scenes
        except RgbjunkieApiError as err:
            self._lights_available = False
            self._note_failure("lights", started)
            return last, err
        self._lights_available = True
        self._lights_seen = True
        return status, None

    async def _async_update_hud(self) -> RgbjunkieApiError | None:
        if self.hud_api is None:
            return None
        if self._waiting("hud"):
            return RgbjunkieApiError("HUD did not answer")
        started = monotonic()
        try:
            status = await self.hud_api.get_status()
            self._hud_catalog_ticks += 1
            if not self.hud_themes or self._hud_catalog_ticks % 15 == 0:
                self.hud_themes = await self.hud_api.get_themes() or self.hud_themes
                self.hud_scenes = await self.hud_api.get_scenes()
        except RgbjunkieApiError as err:
            self.hud_status = {}
            self._note_failure("hud", started)
            return err
        self.hud_status = status
        return None

    @property
    def hud_devices(self) -> list[dict[str, Any]]:
        rows = self.hud_status.get("devices")
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]

    @property
    def hud_name(self) -> str:
        for source in (self.data or {}, self.hud_status):
            pc = str(source.get("pcName") or "").strip()
            if pc:
                return f"{pc} HUD"
        return DEFAULT_HUD_NAME

    @property
    def pc_name(self) -> str:
        data = self.data or {}
        name = str(data.get("pcName") or "").strip()
        return name or "RGBJunkie Desk"

    @property
    def devices(self) -> list[dict[str, Any]]:
        if not self._lights_available:
            return []
        rows = (self.data or {}).get("devices")
        return rows if isinstance(rows, list) else []

    def effect_names(self) -> list[str]:
        return [
            str(e.get("name") or e.get("id") or "").strip()
            for e in self.effects
            if str(e.get("name") or e.get("id") or "").strip()
        ]

    def scene_names(self) -> list[str]:
        return [
            str(s.get("name") or "").strip()
            for s in self.scenes
            if str(s.get("name") or "").strip()
        ]

    def _hud_themes_for(self, device_id: str | None) -> list[dict[str, Any]]:
        if device_id is None:
            return self.hud_themes
        fits = [
            row for row in self.hud_themes if device_id in (row.get("deviceIds") or [])
        ]
        # A panel plugged in since the last catalog read is not listed yet.
        return fits or self.hud_themes

    def hud_theme_names(self, device_id: str | None = None) -> list[str]:
        """Theme names, once each. The same theme can exist in several sizes."""
        names = (str(r.get("name") or "").strip() for r in self._hud_themes_for(device_id))
        return list(dict.fromkeys(name for name in names if name))

    def hud_theme_id(self, name: str, device_id: str) -> str:
        for row in self._hud_themes_for(device_id):
            if str(row.get("name") or "").strip() == name:
                return str(row.get("id") or name)
        return name

    def hud_scene_names(self) -> list[str]:
        names = (str(row.get("name") or "").strip() for row in self.hud_scenes)
        return list(dict.fromkeys(name for name in names if name))
