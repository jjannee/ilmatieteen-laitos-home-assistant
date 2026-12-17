"""Ilmatieteen laitos sää -integraatio Home Assistantiin."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FmiClient
from .const import CONF_SEA_LEVEL, CONF_STATION_ID
from .coordinator import (
    FmiConfigEntry,
    FmiRuntimeData,
    ForecastCoordinator,
    LightningCoordinator,
    ObservationCoordinator,
    SeaLevelCoordinator,
)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.WEATHER]


async def async_setup_entry(hass: HomeAssistant, entry: FmiConfigEntry) -> bool:
    """Ota integraatio käyttöön."""
    client = FmiClient(async_get_clientsession(hass))

    forecast = ForecastCoordinator(hass, entry, client)
    await forecast.async_config_entry_first_refresh()

    observation = None
    if entry.options.get(CONF_STATION_ID, entry.data.get(CONF_STATION_ID)):
        observation = ObservationCoordinator(hass, entry, client)
        await observation.async_refresh()

    lightning = LightningCoordinator(hass, entry, client)
    await lightning.async_refresh()

    sea_level = None
    if entry.options.get(CONF_SEA_LEVEL, entry.data.get(CONF_SEA_LEVEL, True)):
        sea_level = SeaLevelCoordinator(hass, entry, client)
        await sea_level.async_refresh()

    entry.runtime_data = FmiRuntimeData(
        client=client,
        forecast=forecast,
        observation=observation,
        lightning=lightning,
        sea_level=sea_level,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FmiConfigEntry) -> bool:
    """Poista integraatio käytöstä."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: FmiConfigEntry) -> None:
    """Lataa uudelleen, kun asetukset muuttuvat."""
    await hass.config_entries.async_reload(entry.entry_id)
