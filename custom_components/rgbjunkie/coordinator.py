"""Data update coordinator for RGBJunkie."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from time import monotonic
from typing import Any, NamedTuple

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RgbjunkieApi, RgbjunkieApiError, RgbjunkieAuthError
from .const import (
    AUTH_RETRY_ATTEMPTS,
    AUTH_RETRY_DELAY_SECONDS,
    DEFAULT_HUD_NAME,
    DOMAIN,
    HUD_SENSOR_TICKS,
    MAX_PICTURES,
    SCAN_INTERVAL_SECONDS,
    SLOW_RETRY_SECONDS,
)
from .hud_api import HudApi


class Picture(NamedTuple):
    """A picture one of the apps can send. The version changes when it does."""

    kind: str
    id: str
    version: str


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
        # PC sensors by entity key: the role when HUD marks one, else HUD's sensor id.
        self.hud_sensors: dict[str, dict[str, Any]] = {}
        self._hud_sensor_ticks = 0
        # Devices that wait for a reload before they get entities.
        self.held_devices: set[str] = set()
        self._catalog_ticks = 0
        self._hud_catalog_ticks = 0
        self._lights_available = False
        self._retry_at: dict[str, float] = {}
        self._reauth_asked = False
        self._pictures: dict[Picture, bytes] = {}
        # A gallery asks for every picture at once. Two at a time leaves room for
        # the status updates and does not make HUD's panels stutter.
        self._picture_slots = {
            "effect": asyncio.Semaphore(2),
            "theme": asyncio.Semaphore(2),
        }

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
    def lights_have_pictures(self) -> bool:
        """Older Lights3D versions cannot send pictures."""
        return self._lights_available and bool((self.data or {}).get("images"))

    @property
    def hud_has_pictures(self) -> bool:
        """Older HUD versions cannot send pictures."""
        return bool(self.hud_status.get("images"))

    def effect_picture(self, effect_id: Any) -> Picture | None:
        return _picture("effect", self.effects, effect_id)

    def theme_picture(self, theme_id: Any) -> Picture | None:
        return _picture("theme", self.hud_themes, theme_id)

    def hud_scene_picture(self, scene: dict[str, Any]) -> Picture | None:
        """A scene has no picture of its own. Use the first theme in it that has one."""
        pictures = (self.theme_picture(theme) for theme in scene.get("themeIds") or [])
        return next((picture for picture in pictures if picture), None)

    async def async_fetch_picture(self, picture: Picture) -> bytes | None:
        api = self.api if picture.kind == "effect" else self.hud_api
        if api is None:
            return None
        async with self._picture_slots[picture.kind]:
            if (data := self._pictures.get(picture)) is None:
                try:
                    data = await api.get_picture(picture.kind, picture.id)
                except RgbjunkieApiError as err:
                    self.logger.debug("No picture for %s: %s", picture.id, err)
                    return None
                while len(self._pictures) >= MAX_PICTURES:
                    self._pictures.pop(next(iter(self._pictures)))
                self._pictures[picture] = data
        return data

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
                self._async_clear_reauth()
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

    def _async_clear_reauth(self) -> None:
        """Drop a leftover prompt once the same tokens work again."""
        if not self._reauth_asked:
            return
        self._reauth_asked = False
        for flow in self.hass.config_entries.flow.async_progress():
            context = flow.get("context") or {}
            if (
                flow.get("handler") == DOMAIN
                and context.get("source") == "reauth"
                and context.get("entry_id") == self.entry.entry_id
            ):
                self.hass.config_entries.flow.async_abort(flow["flow_id"])

    async def _retry_rejected_token(self, fetch) -> Any:
        """Try the same token again before treating a 401 as a changed token."""
        last_auth: RgbjunkieAuthError | None = None
        for attempt in range(AUTH_RETRY_ATTEMPTS):
            try:
                return await fetch()
            except RgbjunkieAuthError as err:
                last_auth = err
                if attempt + 1 < AUTH_RETRY_ATTEMPTS:
                    await asyncio.sleep(AUTH_RETRY_DELAY_SECONDS)
        raise last_auth or RgbjunkieAuthError("unauthorized")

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

        async def fetch() -> dict[str, Any]:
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
            return status

        try:
            status = await self._retry_rejected_token(fetch)
        except RgbjunkieApiError as err:
            self._lights_available = False
            self._note_failure("lights", started)
            return last, err
        self._lights_available = True
        return status, None

    async def _async_update_hud(self) -> RgbjunkieApiError | None:
        if self.hud_api is None:
            return None
        if self._waiting("hud"):
            return RgbjunkieApiError("HUD did not answer")
        started = monotonic()

        async def fetch() -> dict[str, Any]:
            status = await self.hud_api.get_status()
            self._hud_catalog_ticks += 1
            if not self.hud_themes or self._hud_catalog_ticks % 15 == 0:
                self.hud_themes = await self.hud_api.get_themes() or self.hud_themes
                self.hud_scenes = await self.hud_api.get_scenes()
            return status

        try:
            status = await self._retry_rejected_token(fetch)
        except RgbjunkieApiError as err:
            self.hud_status = {}
            self.hud_sensors = {}
            self._note_failure("hud", started)
            return err
        self.hud_status = status
        await self._async_update_hud_sensors()
        return None

    async def _async_update_hud_sensors(self) -> None:
        """PC telemetry. Older HUD builds do not send it, and that is fine."""
        if self.hud_api is None or not self.hud_status.get("sensors"):
            self.hud_sensors = {}
            return
        self._hud_sensor_ticks += 1
        if self.hud_sensors and self._hud_sensor_ticks % HUD_SENSOR_TICKS:
            return
        try:
            rows = await self.hud_api.get_sensors()
        except RgbjunkieApiError as err:
            # Panels keep working. Only the sensors go unavailable.
            self.logger.debug("HUD sent no sensors: %s", err)
            self.hud_sensors = {}
            return
        self.hud_sensors = {hud_sensor_key(row): row for row in rows}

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
        if not isinstance(rows, list):
            return []
        return [row for row in rows if row.get("id") not in self.held_devices]

    @property
    def moved_devices(self) -> dict[str, str]:
        """Old device ids and the ids they have now. Older versions send none."""
        moves = (self.data or {}).get("movedDevices")
        return moves if isinstance(moves, dict) else {}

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

    def hud_themes_for(self, device_id: str) -> list[dict[str, Any]]:
        fits = [
            row for row in self.hud_themes if device_id in (row.get("deviceIds") or [])
        ]
        # A panel plugged in since the last catalog read is not listed yet.
        return fits or self.hud_themes

    def hud_theme_names(self, device_id: str) -> list[str]:
        """Theme names, once each. The same theme can exist in several sizes."""
        names = (str(r.get("name") or "").strip() for r in self.hud_themes_for(device_id))
        return list(dict.fromkeys(name for name in names if name))

    def hud_theme_id(self, name: str, device_id: str) -> str:
        for row in self.hud_themes_for(device_id):
            if str(row.get("name") or "").strip() == name:
                return str(row.get("id") or name)
        return name

    def hud_scene_names(self) -> list[str]:
        names = (str(row.get("name") or "").strip() for row in self.hud_scenes)
        return list(dict.fromkeys(name for name in names if name))


def hud_sensor_key(row: dict[str, Any]) -> str:
    """A main reading keeps its entity when the hardware behind it changes."""
    return str(row.get("role") or row.get("id") or "")


def _picture(kind: str, rows: list[dict[str, Any]], wanted: Any) -> Picture | None:
    key = str(wanted or "").casefold()
    if not key:
        return None
    for row in rows:
        if str(row.get("id") or "").casefold() == key:
            version = row.get("imageVersion")
            return None if version is None else Picture(kind, str(row["id"]), str(version))
    return None
