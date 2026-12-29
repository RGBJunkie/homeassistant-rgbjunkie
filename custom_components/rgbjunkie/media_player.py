"""Picture galleries. Browse effects, scenes, and themes, and tap one to use it."""

from __future__ import annotations

from hashlib import sha256
from typing import Any, NamedTuple

from homeassistant.components.media_player import (
    BrowseError,
    BrowseMedia,
    MediaClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RgbjunkieConfigEntry
from .coordinator import Picture, RgbjunkieCoordinator
from .entity import DeskEntity, HudEntity, HudPanelEntity, async_add_grouped

PARALLEL_UPDATES = 0

EFFECT = "effect"
SCENE = "scene"
THEME = "theme"
FOLDER = "folder"
FOLDER_TITLES = {EFFECT: "Effects", SCENE: "Scenes", THEME: "Themes"}


class GalleryItem(NamedTuple):
    id: str
    name: str
    picture: Picture | None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RgbjunkieConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    def _sync() -> None:
        entities: list[MediaPlayerEntity] = []
        if coordinator.lights_have_pictures and "desk" not in known:
            known.add("desk")
            entities.append(DeskGallery(coordinator, entry, "gallery"))
        if coordinator.hud_has_pictures:
            if "hud" not in known:
                known.add("hud")
                entities.append(HudGallery(coordinator, entry, "hud_gallery"))
            for row in coordinator.hud_devices:
                device_id = str(row.get("id") or "").strip()
                key = f"hud_{device_id}_gallery"
                if not device_id or key in known:
                    continue
                known.add(key)
                entities.append(PanelGallery(coordinator, entry, device_id, key))
        async_add_grouped(entry, async_add_entities, entities)

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class Gallery(MediaPlayerEntity):
    """A media player that shows pictures instead of playing sound."""

    coordinator: RgbjunkieCoordinator
    _attr_name = "Gallery"
    _attr_translation_key = "gallery"
    _attr_supported_features = (
        MediaPlayerEntityFeature.BROWSE_MEDIA | MediaPlayerEntityFeature.PLAY_MEDIA
    )
    _picture: Picture | None = None

    def _folders(self) -> dict[str, list[GalleryItem]]:
        """Everything that can be picked, by kind."""
        raise NotImplementedError

    async def _apply(self, kind: str, item: GalleryItem) -> None:
        raise NotImplementedError

    @callback
    def _show(
        self, state: MediaPlayerState, title: Any, picture: Picture | None
    ) -> None:
        self._attr_state = state
        self._attr_media_title = str(title or "").strip() or None
        self._picture = picture
        self._attr_media_image_hash = (
            sha256(repr(picture).encode()).hexdigest()[:16] if picture else None
        )

    def _find(self, kind: str, item_id: str) -> GalleryItem | None:
        items = self._folders().get(kind, [])
        name = item_id.strip().casefold()
        return next((item for item in items if item.id == item_id), None) or next(
            (item for item in items if item.name.casefold() == name), None
        )

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        return await self._image(self._picture)

    async def async_get_browse_image(
        self,
        media_content_type: str,
        media_content_id: str,
        media_image_id: str | None = None,
    ) -> tuple[bytes | None, str | None]:
        item = self._find(media_content_type, media_content_id)
        return await self._image(item.picture if item else None)

    async def _image(self, picture: Picture | None) -> tuple[bytes | None, str | None]:
        data = await self.coordinator.async_fetch_picture(picture) if picture else None
        return (data, "image/jpeg") if data else (None, None)

    async def async_browse_media(
        self,
        media_content_type: str | None = None,
        media_content_id: str | None = None,
    ) -> BrowseMedia:
        folders = self._folders()
        if media_content_id:
            if media_content_id not in folders:
                raise BrowseError(f"Not found: {media_content_id}")
            return self._folder(media_content_id, folders[media_content_id])
        if len(folders) == 1:
            return self._folder(*next(iter(folders.items())))
        return BrowseMedia(
            media_class=MediaClass.DIRECTORY,
            media_content_type=FOLDER,
            media_content_id="",
            title="Gallery",
            can_play=False,
            can_expand=True,
            children=[self._folder(kind, None) for kind in folders],
            children_media_class=MediaClass.DIRECTORY,
        )

    def _folder(self, kind: str, items: list[GalleryItem] | None) -> BrowseMedia:
        children = None
        if items is not None:
            children = [
                BrowseMedia(
                    media_class=MediaClass.IMAGE,
                    media_content_type=kind,
                    media_content_id=item.id,
                    title=item.name,
                    can_play=True,
                    can_expand=False,
                    thumbnail=(
                        self.get_browse_image_url(kind, item.id, item.picture.version)
                        if item.picture
                        else None
                    ),
                )
                for item in sorted(items, key=lambda item: item.name.casefold())
            ]
        return BrowseMedia(
            media_class=MediaClass.DIRECTORY,
            media_content_type=FOLDER,
            media_content_id=kind,
            title=FOLDER_TITLES[kind],
            can_play=False,
            can_expand=True,
            children=children,
            children_media_class=MediaClass.IMAGE,
        )

    async def async_play_media(
        self, media_type: str, media_id: str, **kwargs: Any
    ) -> None:
        item = self._find(media_type, media_id)
        if item is None:
            raise HomeAssistantError(f"There is no {media_type} called {media_id} here")
        await self._apply(media_type, item)


class DeskGallery(Gallery, DeskEntity):
    """Lights3D effects and scenes."""

    def _update_from_coordinator(self) -> None:
        data = self.coordinator.data or {}
        if data.get("lightsOff"):
            state = MediaPlayerState.IDLE
        elif data.get("paused"):
            state = MediaPlayerState.PAUSED
        else:
            state = MediaPlayerState.PLAYING
        picture = self.coordinator.effect_picture(data.get("effectId"))
        self._show(state, data.get("effectName"), picture)

    def _folders(self) -> dict[str, list[GalleryItem]]:
        coordinator = self.coordinator
        return {
            EFFECT: _items(
                coordinator.effects, lambda row: coordinator.effect_picture(row.get("id"))
            ),
            SCENE: _items(
                coordinator.scenes,
                lambda row: coordinator.effect_picture(row.get("effectId")),
            ),
        }

    async def _apply(self, kind: str, item: GalleryItem) -> None:
        if kind == SCENE:
            await self._send(self._api.set_scene(item.name))
        else:
            await self._send(self._api.set_effect(item.id))


class HudGallery(Gallery, HudEntity):
    """HUD scenes, which cover every panel. Each panel has its own themes."""

    def _update_from_coordinator(self) -> None:
        status = self.coordinator.hud_status
        name = str(status.get("sceneName") or "").strip()
        row = next(
            (row for row in self.coordinator.hud_scenes if name and row.get("name") == name),
            {},
        )
        self._show(
            _on_state(status.get("monitoring")),
            name,
            self.coordinator.hud_scene_picture(row),
        )

    def _folders(self) -> dict[str, list[GalleryItem]]:
        coordinator = self.coordinator
        return {SCENE: _items(coordinator.hud_scenes, coordinator.hud_scene_picture)}

    async def _apply(self, kind: str, item: GalleryItem) -> None:
        await self._send(self._api.set_scene(item.name))


class PanelGallery(Gallery, HudPanelEntity):
    """Themes that fit one HUD panel."""

    def _update_from_coordinator(self) -> None:
        self._show(
            _on_state(self._row.get("on")),
            self._row.get("themeName"),
            self.coordinator.theme_picture(self._row.get("themeId")),
        )

    def _folders(self) -> dict[str, list[GalleryItem]]:
        coordinator = self.coordinator
        return {
            THEME: _items(
                coordinator.hud_themes_for(self._device_id),
                lambda row: coordinator.theme_picture(row.get("id")),
            )
        }

    async def _apply(self, kind: str, item: GalleryItem) -> None:
        await self._send(self._api.set_panel_theme(self._device_id, item.id))


def _on_state(on: Any) -> MediaPlayerState:
    return MediaPlayerState.PLAYING if on else MediaPlayerState.IDLE


def _items(rows: list[dict[str, Any]], picture: Any) -> list[GalleryItem]:
    items = []
    for row in rows:
        name = str(row.get("name") or row.get("id") or "").strip()
        if name:
            items.append(GalleryItem(str(row.get("id") or name), name, picture(row)))
    return items
