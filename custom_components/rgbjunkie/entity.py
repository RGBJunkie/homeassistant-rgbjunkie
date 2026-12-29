"""Shared base classes for HUD entities."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RgbjunkieConfigEntry
from .api import RgbjunkieApiError
from .const import DOMAIN
from .coordinator import RgbjunkieCoordinator
from .hud_api import HudApi


class HudEntity(CoordinatorEntity[RgbjunkieCoordinator]):
    """An entity on the HUD device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: RgbjunkieCoordinator, entry: RgbjunkieConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._refresh()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.hud_available

    @property
    def _api(self) -> HudApi:
        api = self.coordinator.hud_api
        if api is None:
            raise HomeAssistantError("HUD is not set up. Reconfigure and add its token.")
        return api

    @callback
    def _handle_coordinator_update(self) -> None:
        self._refresh()
        super()._handle_coordinator_update()

    def _refresh(self) -> None:
        self._attr_device_info = self._device_info()
        self._update_from_coordinator()

    def _device_info(self) -> DeviceInfo:
        info = DeviceInfo(
            identifiers={(DOMAIN, f"{self._entry.entry_id}:hud")},
            name=self.coordinator.hud_name,
            manufacturer="RGBJunkie",
            model="HUD",
        )
        if self.coordinator.desk_present:
            info["via_device"] = (DOMAIN, self._entry.entry_id)
        return info

    def _update_from_coordinator(self) -> None:
        """Copy coordinator state onto the entity."""

    async def _send(self, *calls: Awaitable[Any]) -> None:
        """Run bridge calls in order, show HUD's own error text, then refresh."""
        pending = list(calls)
        try:
            while pending:
                await pending.pop(0)
        except RgbjunkieApiError as err:
            raise HomeAssistantError(f"HUD: {err}") from err
        finally:
            for call in pending:
                call.close()  # type: ignore[attr-defined]
        await self.coordinator.async_request_refresh()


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
            via_device=(DOMAIN, f"{self._entry.entry_id}:hud"),
        )
