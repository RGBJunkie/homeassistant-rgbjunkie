"""Data update coordinator for RGBJunkie Lights3D."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RgbjunkieApi, RgbjunkieApiError, RgbjunkieAuthError
from .const import CONF_TOKEN, DEFAULT_HUD_NAME, DOMAIN, SCAN_INTERVAL_SECONDS
from .hud_api import HudApi, HudApiError, async_probe_hud


class RgbjunkieCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls Lights3D status and catalogs, and HUD when it is running."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: RgbjunkieApi | None,
        entry: ConfigEntry,
        session: Any = None,
    ) -> None:
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
            config_entry=entry,
        )
        self.api = api
        self.entry = entry
        self.effects: list[dict[str, Any]] = []
        self.scenes: list[dict[str, Any]] = []
        self._catalog_ticks = 0
        self.hud_api: HudApi | None = None
        self.hud_status: dict[str, Any] = {}
        self.hud_themes: list[dict[str, Any]] = []
        self.hud_scenes: list[dict[str, Any]] = []
        self.hud_devices: list[dict[str, Any]] = []
        self._hud_host = str(entry.data.get(CONF_HOST) or "").strip()
        self._session = session
        self._hud_catalog_ticks = 0
        self._lights_available = False
        self._lights_seen = False

    @property
    def lights_configured(self) -> bool:
        token = str(self.entry.data.get(CONF_TOKEN) or "").strip()
        return bool(token) and self.api is not None

    @property
    def lights_available(self) -> bool:
        return self._lights_available

    @property
    def desk_present(self) -> bool:
        """True when a Lights3D desk device should exist for via_device links."""
        return self._lights_available or self._lights_seen

    async def _async_update_data(self) -> dict[str, Any]:
        lights_error: Exception | None = None
        status: dict[str, Any] = dict(self.data or {})

        if self.lights_configured and self.api is not None:
            try:
                status = await self.api.get_status()
                self._lights_available = True
                self._lights_seen = True
                self._catalog_ticks += 1
                # Refresh often until both catalogs arrive, then every ~30 s.
                need_catalog = not self.effects or not self.scenes
                if (
                    need_catalog
                    or self._catalog_ticks == 1
                    or self._catalog_ticks % 15 == 0
                ):
                    effects = await self.api.get_effects()
                    scenes = await self.api.get_scenes()
                    if effects:
                        self.effects = effects
                    if scenes:
                        self.scenes = scenes
            except RgbjunkieAuthError as err:
                self._lights_available = False
                lights_error = err
            except RgbjunkieApiError as err:
                self._lights_available = False
                lights_error = err
        else:
            self._lights_available = False
            status = {}

        await self._async_update_hud()

        if self._lights_available or self.hud_available:
            return status if self._lights_available else dict(self.data or {})

        if isinstance(lights_error, RgbjunkieAuthError):
            raise ConfigEntryAuthFailed("Invalid token") from lights_error
        if lights_error is not None:
            raise UpdateFailed(str(lights_error)) from lights_error
        raise UpdateFailed("Could not reach Lights3D or HUD")

    async def _async_update_hud(self) -> None:
        """Poll HUD when it is running. Lights3D stays available if HUD is off."""
        if self._session is None or not self._hud_host:
            self._clear_hud()
            return
        probed = await async_probe_hud(self._session, self._hud_host)
        if probed is None:
            self._clear_hud()
            return
        api, status = probed
        self.hud_api = api
        self.hud_status = status
        self._hud_catalog_ticks += 1
        need_catalog = not self.hud_themes or not self.hud_scenes
        if (
            need_catalog
            or self._hud_catalog_ticks == 1
            or self._hud_catalog_ticks % 15 == 0
        ):
            try:
                themes = await api.get_themes()
                scenes = await api.get_scenes()
                devices = await api.get_devices()
            except HudApiError:
                themes, scenes, devices = [], [], []
            if themes:
                self.hud_themes = themes
            if scenes:
                self.hud_scenes = scenes
            self.hud_devices = [
                row for row in devices if isinstance(row, dict)
            ]
        else:
            try:
                devices = await api.get_devices()
                self.hud_devices = [
                    row for row in devices if isinstance(row, dict)
                ]
            except HudApiError:
                pass

    def _clear_hud(self) -> None:
        self.hud_api = None
        self.hud_status = {}
        self.hud_themes = []
        self.hud_scenes = []
        self.hud_devices = []

    @property
    def hud_available(self) -> bool:
        return self.hud_api is not None and bool(self.hud_status)

    @property
    def hud_name(self) -> str:
        pc = self.pc_name
        if pc and pc != "RGBJunkie Desk":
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

    def hud_theme_names(self) -> list[str]:
        return [
            str(e.get("name") or e.get("id") or "").strip()
            for e in self.hud_themes
            if str(e.get("name") or e.get("id") or "").strip()
        ]

    def hud_scene_names(self) -> list[str]:
        return [
            str(s.get("name") or s.get("id") or "").strip()
            for s in self.hud_scenes
            if str(s.get("name") or s.get("id") or "").strip()
        ]

    def hud_current_scene(self) -> str:
        raw = str(self.hud_status.get("sceneName") or "").strip()
        if not raw:
            return ""
        for row in self.hud_scenes:
            scene_id = str(row.get("id") or "").strip()
            name = str(row.get("name") or "").strip()
            if raw == scene_id or raw == name:
                return name or scene_id
        return raw
