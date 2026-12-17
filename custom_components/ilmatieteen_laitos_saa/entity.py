"""Yhteinen entiteettipohja."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from homeassistant.util import slugify

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import FmiConfigEntry


def device_info(entry: FmiConfigEntry) -> DeviceInfo:
    """Integraation laite."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model="Avoin data",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://www.ilmatieteenlaitos.fi/avoin-data",
    )


def object_id(entry: FmiConfigEntry, key: str | None) -> str:
    """Ennustettava entity_id:n loppuosa, esim. helsinki_rain."""
    base = slugify(entry.title) or "ilmatieteen_laitos"
    return f"{base}_{key}" if key else base


class FmiEntity[T: DataUpdateCoordinator](CoordinatorEntity[T]):
    """Ilmatieteen laitos -entiteetti."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: T, entry: FmiConfigEntry, key: str) -> None:
        """Alusta."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
