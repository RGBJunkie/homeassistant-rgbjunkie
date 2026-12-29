"""Shared base classes for entities."""

from __future__ import annotations

from collections.abc import Awaitable, Iterable
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RgbjunkieConfigEntry
from .api import RgbjunkieApi, RgbjunkieApiError
from .const import DOMAIN, GROUP_HUD, GROUP_LIGHTS
from .coordinator import RgbjunkieCoordinator
from .groups import async_link_device, group_id
from .hud_api import HudApi


@callback
def async_add_grouped(
    entry: RgbjunkieConfigEntry,
    async_add_entities: AddEntitiesCallback,
    entities: Iterable[Entity],
) -> None:
    """Add entities to the Lights3D or HUD group they belong to."""
    grouped: dict[str, list[Entity]] = {GROUP_LIGHTS: [], GROUP_HUD: []}
    for entity in entities:
        group = GROUP_HUD if isinstance(entity, HudEntity) else GROUP_LIGHTS
        grouped[group].append(entity)
    for group, members in grouped.items():
        if not members:
            continue
        if subentry_id := group_id(entry, group):
            async_add_entities(members, config_subentry_id=subentry_id)
        else:
            async_add_entities(members)


class BridgeEntity(CoordinatorEntity[RgbjunkieCoordinator]):
    """An entity that follows Lights3D or HUD."""

    _attr_has_entity_name = True
    _app: str

    def __init__(
        self, coordinator: RgbjunkieCoordinator, entry: RgbjunkieConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._refresh()
        super()._handle_coordinator_update()

    def _refresh(self) -> None:
        self._attr_device_info = self._device_info()
        self._update_from_coordinator()

    def _device_info(self) -> DeviceInfo:
        raise NotImplementedError

    def _update_from_coordinator(self) -> None:
        """Copy coordinator state onto the entity."""

    async def _send(self, *calls: Awaitable[Any]) -> None:
        """Run bridge calls in order, show the app's own error text, then refresh."""
        pending = list(calls)
        try:
            while pending:
                await pending.pop(0)
        except RgbjunkieApiError as err:
            raise HomeAssistantError(f"{self._app}: {err}") from err
        finally:
            for call in pending:
                call.close()  # type: ignore[attr-defined]
        await self.coordinator.async_request_refresh()


class DeskEntity(BridgeEntity):
    """An entity on the Lights3D desk device."""

    _app = "Lights3D"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.lights_available

    @property
    def _api(self) -> RgbjunkieApi:
        api = self.coordinator.api
        if api is None:
            raise HomeAssistantError(
                "Lights3D is not set up. Reconfigure and add its token."
            )
        return api

    def _device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            name=self.coordinator.pc_name,
            manufacturer="RGBJunkie",
            model="Lights3D Desk",
        )


class LightsDeviceEntity(DeskEntity):
    """An entity on one Lights3D controller."""

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        device_id: str,
        key: str,
    ) -> None:
        self._device_id = device_id
        self._device_name = device_id
        super().__init__(coordinator, entry, key)

    @property
    def _row(self) -> dict[str, Any]:
        for row in self.coordinator.devices:
            if str(row.get("id") or "") == self._device_id:
                return row
        return {}

    def _device_info(self) -> DeviceInfo:
        # Keep the last known name while the controller is unplugged.
        self._device_name = str(self._row.get("name") or self._device_name)
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}:{self._device_id}")},
            name=self._device_name,
            manufacturer="RGBJunkie",
            model="Lights3D Device",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        async_link_device(
            self.hass, self._entry, self.device_entry, self._entry.entry_id
        )


class HudEntity(BridgeEntity):
    """An entity on the HUD device."""

    _app = "HUD"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    @property
    def _api(self) -> HudApi:
        api = self.coordinator.hud_api
        if api is None:
            raise HomeAssistantError("HUD is not set up. Reconfigure and add its token.")
        return api

    def _device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}:hud")},
            name=self.coordinator.hud_name,
            manufacturer="RGBJunkie",
            model="HUD",
        )


class HudPanelEntity(HudEntity):
    """An entity on one HUD panel."""

    def __init__(
        self,
        coordinator: RgbjunkieCoordinator,
        entry: RgbjunkieConfigEntry,
        device_id: str,
        key: str,
    ) -> None:
        self._device_id = device_id
        self._panel_name = device_id
        super().__init__(coordinator, entry, key)

    @property
    def _row(self) -> dict[str, Any]:
        for row in self.coordinator.hud_devices:
            if str(row.get("id") or "") == self._device_id:
                return row
        return {}

    @property
    def available(self) -> bool:
        return super().available and bool(self._row)

    def _device_info(self) -> DeviceInfo:
        # Keep the last known name while the panel is unplugged.
        self._panel_name = str(self._row.get("name") or self._panel_name)
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}:hud:{self._device_id}")},
            name=self._panel_name,
            manufacturer="RGBJunkie",
            model="HUD Panel",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        async_link_device(
            self.hass, self._entry, self.device_entry, f"{self._entry.entry_id}:hud"
        )
