"""Next/previous effect, scene, and HUD theme/scene buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RgbjunkieConfigEntry
from .const import DOMAIN
from .coordinator import RgbjunkieCoordinator
from .entity import HudEntity, HudPanelEntity, async_add_grouped

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RgbjunkieConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    def _sync() -> None:
        entities: list[ButtonEntity] = []
        if coordinator.lights_available and "desk_buttons" not in known:
            known.add("desk_buttons")
            entities.extend(
                [
                    StepButton(
                        coordinator, entry, "next_effect", "Next effect", False, True
                    ),
                    StepButton(
                        coordinator,
                        entry,
                        "previous_effect",
                        "Previous effect",
                        True,
                        True,
                    ),
                    StepButton(
                        coordinator, entry, "next_scene", "Next scene", False, False
                    ),
                    StepButton(
                        coordinator,
                        entry,
                        "previous_scene",
                        "Previous scene",
                        True,
                        False,
                    ),
                ]
            )
        if coordinator.hud_available and "hud_buttons" not in known:
            known.add("hud_buttons")
            entities.extend(
                [
                    HudStepButton(
                        coordinator, entry, "hud_next_theme", "Next theme", False, True
                    ),
                    HudStepButton(
                        coordinator,
                        entry,
                        "hud_previous_theme",
                        "Previous theme",
                        True,
                        True,
                    ),
                    HudStepButton(
                        coordinator, entry, "hud_next_scene", "Next scene", False, False
                    ),
                    HudStepButton(
                        coordinator,
                        entry,
                        "hud_previous_scene",
                        "Previous scene",
                        True,
                        False,
                    ),
                ]
            )
        for row in coordinator.hud_devices:
            device_id = str(row.get("id") or "").strip()
            key = f"hud_restart_{device_id}"
            if not device_id or not row.get("canRestart") or key in known:
                continue
            known.add(key)
            entities.append(HudRestartButton(coordinator, entry, device_id, key))
        async_add_grouped(entry, async_add_entities, entities)

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class StepButton(CoordinatorEntity[RgbjunkieCoordinator], ButtonEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        previous: bool,
        effect: bool,
    ) -> None:
        super().__init__(coordinator)
        self._previous = previous
        self._effect = effect
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.pc_name,
            manufacturer="RGBJunkie",
            model="Lights3D Desk",
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.lights_available

    async def async_press(self) -> None:
        api = self.coordinator.api
        if api is None:
            return
        if self._effect:
            await api.effect_step(self._previous)
        else:
            await api.scene_step(self._previous)
        await self.coordinator.async_request_refresh()


class HudStepButton(HudEntity, ButtonEntity):
    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        previous: bool,
        theme: bool,
    ) -> None:
        self._previous = previous
        self._theme = theme
        self._attr_name = name
        super().__init__(coordinator, entry, key)

    async def async_press(self) -> None:
        if self._theme:
            await self._send(self._api.theme_step(self._previous))
        else:
            await self._send(self._api.scene_step(self._previous))


class HudRestartButton(HudPanelEntity, ButtonEntity):
    """Restart a stuck serial panel."""

    _attr_name = "Restart panel"

    async def async_press(self) -> None:
        await self._send(self._api.restart_panel(self._device_id))
