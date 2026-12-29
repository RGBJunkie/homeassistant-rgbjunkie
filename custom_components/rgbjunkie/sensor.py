"""Diagnostic sensors on the desk blob and HUD, and the PC sensors HUD reads."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    UnitOfDataRate,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
    UnitOfInformation,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import RgbjunkieConfigEntry
from .const import DOMAIN, HUD_SENSOR_ROLES
from .coordinator import RgbjunkieCoordinator
from .entity import HudEntity, async_add_grouped

PARALLEL_UPDATES = 0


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
                    HudSensor(coordinator, entry, "hud_scene", "Scene", "sceneName"),
                    HudPanelsSensor(coordinator, entry, "hud_panels_online"),
                ]
            )
        if coordinator.hud_available:
            # HUD lists a reading once LibreHardwareMonitor finds it, so add as they come.
            for key, row in coordinator.hud_sensors.items():
                if f"hud_sensor:{key}" in known:
                    continue
                known.add(f"hud_sensor:{key}")
                entities.append(HudPcSensor(coordinator, entry, key, row))
        async_add_grouped(entry, async_add_entities, entities)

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


class HudSensor(HudEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        name: str,
        data_key: str,
    ) -> None:
        self._data_key = data_key
        self._attr_name = name
        super().__init__(coordinator, entry, key)

    def _update_from_coordinator(self) -> None:
        value = self.coordinator.hud_status.get(self._data_key)
        self._attr_native_value = value or None


class HudPanelsSensor(HudEntity, SensorEntity):
    _attr_name = "Panels online"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def _update_from_coordinator(self) -> None:
        self._attr_native_value = self.coordinator.hud_status.get("devicesOnline")


# How each kind of HUD reading maps onto Home Assistant: device class by unit, and
# the decimals to show. A unit Home Assistant does not know for that class keeps
# the unit and drops the class, so the entity still works.
_DEVICE_CLASS_UNITS: dict[str, tuple[SensorDeviceClass, dict[str, str]]] = {
    "temperature": (
        SensorDeviceClass.TEMPERATURE,
        {"°C": UnitOfTemperature.CELSIUS, "°F": UnitOfTemperature.FAHRENHEIT},
    ),
    "power": (SensorDeviceClass.POWER, {"W": UnitOfPower.WATT}),
    "voltage": (SensorDeviceClass.VOLTAGE, {"V": UnitOfElectricPotential.VOLT}),
    "current": (SensorDeviceClass.CURRENT, {"A": UnitOfElectricCurrent.AMPERE}),
    "clock": (
        SensorDeviceClass.FREQUENCY,
        {"MHz": UnitOfFrequency.MEGAHERTZ, "GHz": UnitOfFrequency.GIGAHERTZ},
    ),
    "data": (
        SensorDeviceClass.DATA_SIZE,
        {
            "B": UnitOfInformation.BYTES,
            "KB": UnitOfInformation.KILOBYTES,
            "MB": UnitOfInformation.MEGABYTES,
            "GB": UnitOfInformation.GIGABYTES,
            "TB": UnitOfInformation.TERABYTES,
        },
    ),
    "throughput": (
        SensorDeviceClass.DATA_RATE,
        {
            "B/s": UnitOfDataRate.BYTES_PER_SECOND,
            "KB/s": UnitOfDataRate.KILOBYTES_PER_SECOND,
            "MB/s": UnitOfDataRate.MEGABYTES_PER_SECOND,
            "kbps": UnitOfDataRate.KILOBITS_PER_SECOND,
            "Mbps": UnitOfDataRate.MEGABITS_PER_SECOND,
            "Gbps": UnitOfDataRate.GIGABITS_PER_SECOND,
        },
    ),
}
_PLAIN_UNITS = {"%": PERCENTAGE, "RPM": REVOLUTIONS_PER_MINUTE, "rpm": REVOLUTIONS_PER_MINUTE}
_PRECISION = {
    "temperature": 1,
    "load": 1,
    "clock": 0,
    "fan": 0,
    "power": 1,
    "voltage": 3,
    "current": 2,
    "data": 1,
    "throughput": 2,
}
# Added to a reading's own name when it does not say what it is, so the GPU Core
# load, temperature, clock and power do not all end up named "GPU Core".
_KIND_WORDS = {
    "temperature": "temperature",
    "load": "load",
    "clock": "clock",
    "fan": "fan",
    "power": "power",
    "voltage": "voltage",
    "current": "current",
}
_ICONS = {"load": "mdi:gauge", "fan": "mdi:fan"}


def _hud_sensor_name(key: str, row: dict[str, Any]) -> str:
    if key in HUD_SENSOR_ROLES:
        return HUD_SENSOR_ROLES[key][0]
    name = str(row.get("name") or row.get("id") or key).strip()
    word = _KIND_WORDS.get(str(row.get("kind") or ""))
    if word and word not in name.lower():
        name = f"{name} {word}"
    hardware = str(row.get("hardware") or "").strip()
    return f"{hardware} {name}" if hardware else name


class HudPcSensor(HudEntity, SensorEntity):
    """One PC reading HUD sends: CPU temperature, GPU load, a fan, a drive…"""

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        key: str,
        row: dict[str, Any],
    ) -> None:
        self._key = key
        kind = str(row.get("kind") or "value")
        unit = str(row.get("unit") or "").strip()
        self._kind = kind
        self._attr_name = _hud_sensor_name(key, row)
        role = HUD_SENSOR_ROLES.get(key)
        self._attr_entity_registry_enabled_default = bool(role and role[1])
        if kind == "timestamp":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        else:
            self._attr_state_class = SensorStateClass.MEASUREMENT
            device_class, units = _DEVICE_CLASS_UNITS.get(kind, (None, {}))
            if unit in units:
                self._attr_device_class = device_class
                self._attr_native_unit_of_measurement = units[unit]
            else:
                self._attr_native_unit_of_measurement = _PLAIN_UNITS.get(unit, unit or None)
            if kind in _PRECISION:
                self._attr_suggested_display_precision = _PRECISION[kind]
            if kind in _ICONS:
                self._attr_icon = _ICONS[kind]
        super().__init__(coordinator, entry, f"hud_sensor_{key}")

    @property
    def available(self) -> bool:
        return super().available and self._key in self.coordinator.hud_sensors

    def _update_from_coordinator(self) -> None:
        row = self.coordinator.hud_sensors.get(self._key) or {}
        value = row.get("value")
        if self._kind == "timestamp":
            self._attr_native_value = (
                dt_util.parse_datetime(value) if isinstance(value, str) else None
            )
            return
        self._attr_native_value = (
            value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
        )
