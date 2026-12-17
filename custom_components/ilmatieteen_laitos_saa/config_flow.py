"""Asetusvirta (config flow)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FmiClient, FmiConnectionError, FmiError
from .const import (
    CONF_LIGHTNING_RADIUS,
    CONF_SEA_LEVEL,
    CONF_STATION_ID,
    CONF_STATION_NAME,
    DEFAULT_LIGHTNING_RADIUS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

NO_STATION = "0"


class FmiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ilmatieteen laitos sää -asetusvirta."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Sijainnin valinta."""
        errors: dict[str, str] = {}
        if user_input is not None:
            lat = round(float(user_input[CONF_LATITUDE]), 4)
            lon = round(float(user_input[CONF_LONGITUDE]), 4)
            await self.async_set_unique_id(f"{lat:.4f},{lon:.4f}")
            self._abort_if_unique_id_configured()

            client = FmiClient(async_get_clientsession(self.hass))
            try:
                forecast = await client.async_get_forecast(lat, lon, 1)
            except FmiConnectionError:
                errors["base"] = "cannot_connect"
            except FmiError:
                errors["base"] = "no_forecast"
            else:
                station_id = None
                station_name = None
                try:
                    stations = await client.async_find_stations(lat, lon)
                except FmiError:
                    stations = []
                if stations:
                    station_id = stations[0].fmisid
                    station_name = stations[0].name
                title = (user_input.get(CONF_NAME) or "").strip() or (
                    forecast.location_name or self.hass.config.location_name
                )
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_LATITUDE: lat,
                        CONF_LONGITUDE: lon,
                        CONF_STATION_ID: station_id,
                        CONF_STATION_NAME: station_name,
                        CONF_LIGHTNING_RADIUS: DEFAULT_LIGHTNING_RADIUS,
                        CONF_SEA_LEVEL: True,
                    },
                )

        schema = vol.Schema(
            {
                vol.Optional(CONF_NAME, default=""): str,
                vol.Required(CONF_LATITUDE, default=self.hass.config.latitude): vol.Coerce(float),
                vol.Required(CONF_LONGITUDE, default=self.hass.config.longitude): vol.Coerce(float),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Asetukset."""
        return FmiOptionsFlow()


class FmiOptionsFlow(OptionsFlow):
    """Havaintoaseman, salamasäteen ja merivesisensorin asetukset."""

    def __init__(self) -> None:
        """Alusta."""
        self._stations: dict[str, str] = {}

    def _get(self, key: str, default: Any = None) -> Any:
        return self.config_entry.options.get(key, self.config_entry.data.get(key, default))

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Asetuslomake."""
        if user_input is not None:
            station = user_input[CONF_STATION_ID]
            return self.async_create_entry(
                data={
                    CONF_STATION_ID: None if station == NO_STATION else int(station),
                    CONF_STATION_NAME: self._stations.get(station),
                    CONF_LIGHTNING_RADIUS: int(user_input[CONF_LIGHTNING_RADIUS]),
                    CONF_SEA_LEVEL: user_input[CONF_SEA_LEVEL],
                }
            )

        client = FmiClient(async_get_clientsession(self.hass))
        try:
            stations = await client.async_find_stations(
                self.config_entry.data[CONF_LATITUDE],
                self.config_entry.data[CONF_LONGITUDE],
                radius_km=60,
            )
        except FmiError:
            stations = []
        self._stations = {str(s.fmisid): s.name for s in stations[:15]}
        current = self._get(CONF_STATION_ID)
        if current and str(current) not in self._stations:
            self._stations[str(current)] = self._get(CONF_STATION_NAME) or str(current)

        options = [
            selector.SelectOptionDict(value=str(s.fmisid), label=f"{s.name} ({s.distance_km} km)")
            for s in stations[:15]
        ]
        if current and str(current) not in {o["value"] for o in options}:
            options.insert(
                0,
                selector.SelectOptionDict(value=str(current), label=self._stations[str(current)]),
            )
        options.append(selector.SelectOptionDict(value=NO_STATION, label="Ei havaintoja"))

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_STATION_ID, default=str(current) if current else NO_STATION
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options, mode=selector.SelectSelectorMode.DROPDOWN
                    )
                ),
                vol.Required(
                    CONF_LIGHTNING_RADIUS,
                    default=self._get(CONF_LIGHTNING_RADIUS, DEFAULT_LIGHTNING_RADIUS),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=5,
                        max=300,
                        step=5,
                        unit_of_measurement="km",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_SEA_LEVEL, default=self._get(CONF_SEA_LEVEL, True)): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
