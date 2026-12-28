"""Diagnostic sensors on the desk blob and HUD."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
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
        entities: list[SensorEntity] = []
        if coordinator.lights_available and "desk_sensors" not in known:
            known.add("desk_sensors")
            entities.extend(
                [
                    DeskSensor(
                        coordinator,
                        entry,
                        "devices_online",
                        "Devices online",
                        "devicesOnline",
                    ),
                    DeskSensor(
                        coordinator,
                        entry,
                        "devices_total",
                        "Devices total",
                        "devicesTotal",
                    ),
                    DeskSensor(
                        coordinator, entry, "effect_fps", "Effect FPS", "effectFps"
                    ),
                ]
            )
        if coordinator.hud_available and "hud_sensors" not in known:
            known.add("hud_sensors")
            entities.extend(
                [
                    HudSensor(coordinator, entry, "hud_theme", "Theme", "themeName"),
                    HudSensor(coordinator, entry, "hud_scene", "Scene", "scene"),
                    HudSensor(
                        coordinator, entry, "hud_monitoring", "Monitoring", "monitoring"
                    ),
                    HudPanelsSensor(coordinator, entry),
                ]
            )
        if entities:
            async_add_entities(entities)

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class DeskSensor(CoordinatorEntity[RgbjunkieCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        data_key: str,
    ) -> None:
        super().__init__(coordinator)
        self._data_key = data_key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.pc_name,
            manufacturer="RGBJunkie",
            model="Lights3D Desk",
        )
        self._update_from_coordinator()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.lights_available

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_coordinator()
        super()._handle_coordinator_update()

    def _update_from_coordinator(self) -> None:
        value = (self.coordinator.data or {}).get(self._data_key)
        self._attr_native_value = value


class HudSensor(CoordinatorEntity[RgbjunkieCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        data_key: str,
    ) -> None:
        super().__init__(coordinator)
        self._data_key = data_key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = _hud_device_info(coordinator, entry)
        self._update_from_coordinator()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_coordinator()
        super()._handle_coordinator_update()

    def _update_from_coordinator(self) -> None:
        if self._data_key == "scene":
            self._attr_native_value = self.coordinator.hud_current_scene() or None
            return
        value = self.coordinator.hud_status.get(self._data_key)
        if self._data_key == "monitoring":
            self._attr_native_value = "on" if value else "off"
            return
        self._attr_native_value = value or None


class HudPanelsSensor(CoordinatorEntity[RgbjunkieCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Panels online"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: RgbjunkieCoordinator, entry: RgbjunkieConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_hud_panels_online"
        self._attr_device_info = _hud_device_info(coordinator, entry)
        self._update_from_coordinator()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_coordinator()
        super()._handle_coordinator_update()

    def _update_from_coordinator(self) -> None:
        self._attr_native_value = sum(
            1
            for row in self.coordinator.hud_devices
            if isinstance(row, dict) and row.get("connected")
        )
