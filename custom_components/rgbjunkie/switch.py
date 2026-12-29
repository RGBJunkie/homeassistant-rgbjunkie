"""Paused switch for the desk blob."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RgbjunkieConfigEntry
from .const import DOMAIN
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
        entities: list[SwitchEntity] = []
        if coordinator.lights_available and "paused" not in known:
            known.add("paused")
            entities.append(PausedSwitch(coordinator, entry))
        if coordinator.hud_available and "hud_monitoring" not in known:
            known.add("hud_monitoring")
            entities.append(HudMonitoringSwitch(coordinator, entry, "hud_monitoring"))
        async_add_grouped(entry, async_add_entities, entities)

    _sync()
    entry.async_on_unload(coordinator.async_add_listener(_sync))


class PausedSwitch(CoordinatorEntity[RgbjunkieCoordinator], SwitchEntity):
    _attr_has_entity_name = True
    _attr_name = "Paused"
    _attr_translation_key = "paused"

    def __init__(
        self, coordinator: RgbjunkieCoordinator, entry: RgbjunkieConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_paused"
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
        self._attr_is_on = bool((self.coordinator.data or {}).get("paused"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_paused(True)
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.api.set_paused(False)
        await self.coordinator.async_request_refresh()


class HudMonitoringSwitch(HudEntity, SwitchEntity):
    """Start or stop every HUD panel."""

    _attr_name = "Monitoring"
    _attr_translation_key = "hud_monitoring"

    def _update_from_coordinator(self) -> None:
        self._attr_is_on = bool(self.coordinator.hud_status.get("monitoring"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send(self._api.set_lights(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(self._api.set_lights(False))
