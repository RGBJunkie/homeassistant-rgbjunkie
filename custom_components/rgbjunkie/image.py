"""The picture of the effect or theme that is showing now."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import RgbjunkieConfigEntry
from .coordinator import Picture, RgbjunkieCoordinator
from .entity import (
    DeskEntity,
    HudPanelEntity,
    LightsDeviceEntity,
    async_add_grouped,
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RgbjunkieConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    def _sync() -> None:
        entities: list[ImageEntity] = []
        if coordinator.lights_have_pictures:
            if "desk" not in known:
                known.add("desk")
                entities.append(DeskImage(hass, coordinator, entry, "effect_picture"))
            for row in coordinator.devices:
                device_id = str(row.get("id") or "").strip()
                key = f"{device_id}_effect_picture"
                if not device_id or key in known:
                    continue
                known.add(key)
                entities.append(DeviceImage(hass, coordinator, entry, device_id, key))
        if coordinator.hud_has_pictures:
            for row in coordinator.hud_devices:
                device_id = str(row.get("id") or "").strip()
                key = f"hud_{device_id}_theme_picture"
                if not device_id or key in known:
                    continue
                known.add(key)
                entities.append(PanelImage(hass, coordinator, entry, device_id, key))
        async_add_grouped(entry, async_add_entities, entities)

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class PictureImage(ImageEntity):
    """Shows one picture from Lights3D or HUD. Unavailable when there is none."""

    coordinator: RgbjunkieCoordinator
    _attr_content_type = "image/jpeg"
    _picture: Picture | None = None

    def __init__(self, hass: HomeAssistant, *args: object) -> None:
        ImageEntity.__init__(self, hass)
        super(ImageEntity, self).__init__(*args)

    @property
    def available(self) -> bool:
        return super().available and self._picture is not None

    @callback
    def _show(self, picture: Picture | None) -> None:
        if picture == self._picture:
            return
        self._picture = picture
        self._attr_image_last_updated = dt_util.utcnow() if picture else None

    async def async_image(self) -> bytes | None:
        if self._picture is None:
            return None
        return await self.coordinator.async_fetch_picture(self._picture)


class DeskImage(PictureImage, DeskEntity):
    _attr_name = "Effect picture"

    def _update_from_coordinator(self) -> None:
        data = self.coordinator.data or {}
        self._show(self.coordinator.effect_picture(data.get("effectId")))


class DeviceImage(PictureImage, LightsDeviceEntity):
    """The effect on one controller, which is the desk effect unless it has its own."""

    _attr_name = "Effect picture"

    def _update_from_coordinator(self) -> None:
        source = self._row
        if source.get("usesDeskEffect"):
            source = self.coordinator.data or {}
        self._show(self.coordinator.effect_picture(source.get("effectId")))


class PanelImage(PictureImage, HudPanelEntity):
    _attr_name = "Theme picture"

    def _update_from_coordinator(self) -> None:
        self._show(self.coordinator.theme_picture(self._row.get("themeId")))
