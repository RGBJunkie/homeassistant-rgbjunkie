"""Next/previous effect, scene, and HUD theme/scene buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RgbjunkieConfigEntry
from .const import DOMAIN
from .coordinator import RgbjunkieCoordinator

PARALLEL_UPDATES = 0


def _hud_device_info(
    coordinator: RgbjunkieCoordinator, entry: RgbjunkieConfigEntry
) -> DeviceInfo:
    info = DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}:hud")},
        name=coordinator.hud_name,
        manufacturer="RGBJunkie",
        model="Turzx Monitor HUD",
    )
    if coordinator.desk_present:
        info["via_device"] = (DOMAIN, entry.entry_id)
    return info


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
            # HUD restart is only supported on serial Turzx panels.
            if not device_id.startswith("serial:") or key in known:
                continue
            known.add(key)
            entities.append(HudRestartButton(coordinator, entry, device_id))
        if entities:
            async_add_entities(entities)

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


class HudStepButton(CoordinatorEntity[RgbjunkieCoordinator], ButtonEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        previous: bool,
        theme: bool,
    ) -> None:
        super().__init__(coordinator)
        self._previous = previous
        self._theme = theme
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = _hud_device_info(coordinator, entry)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    async def async_press(self) -> None:
        api = self.coordinator.hud_api
        if api is None:
            return
        if self._theme:
            await api.theme_step(self._previous)
        else:
            await api.scene_step(self._previous)
        await self.coordinator.async_request_refresh()


class HudRestartButton(CoordinatorEntity[RgbjunkieCoordinator], ButtonEntity):
    """Restart a stuck serial Turzx panel."""

    _attr_has_entity_name = True
    _attr_name = "Restart panel"

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        device_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._device_id = device_id
        self._attr_unique_id = f"{entry.entry_id}_hud_restart_{device_id}"
        self._update_from_coordinator()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_coordinator()
        super()._handle_coordinator_update()

    def _row(self) -> dict:
        for row in self.coordinator.hud_devices:
            if str(row.get("id") or "") == self._device_id:
                return row if isinstance(row, dict) else {}
        return {}

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    def _update_from_coordinator(self) -> None:
        row = self._row()
        name = str(row.get("label") or self._device_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}:hud:{self._device_id}")},
            name=name,
            manufacturer="RGBJunkie",
            model="Turzx Monitor Panel",
            via_device=(DOMAIN, f"{self._entry.entry_id}:hud"),
        )

    async def async_press(self) -> None:
        api = self.coordinator.hud_api
        if api is None:
            return
        await api.restart_device(self._device_id)
        await self.coordinator.async_request_refresh()
