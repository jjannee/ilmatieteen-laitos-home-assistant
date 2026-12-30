"""Päivityskoordinaattorit."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    FmiClient,
    FmiError,
    ForecastData,
    LightningData,
    ObservationData,
    SeaLevelData,
    Station,
)
from .const import (
    CONF_LIGHTNING_RADIUS,
    CONF_STATION_ID,
    CONF_STATION_NAME,
    DEFAULT_LIGHTNING_RADIUS,
    DOMAIN,
    FORECAST_DAYS,
    FORECAST_GRACE,
    FORECAST_INTERVAL,
    LIGHTNING_GRACE,
    LIGHTNING_INTERVAL,
    LIGHTNING_WINDOW,
    OBSERVATION_GRACE,
    OBSERVATION_INTERVAL,
    SEA_LEVEL_ATTRIBUTE_HOURS,
    SEA_LEVEL_GRACE,
    SEA_LEVEL_INTERVAL,
)
from .forecast import HourlyForecast

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass
class FmiRuntimeData:
    """Config entryn ajonaikaiset tiedot."""

    client: FmiClient
    forecast: ForecastCoordinator
    observation: ObservationCoordinator | None
    lightning: LightningCoordinator
    sea_level: SeaLevelCoordinator | None


type FmiConfigEntry = ConfigEntry[FmiRuntimeData]


def _option(entry: ConfigEntry, key: str, default=None):
    return entry.options.get(key, entry.data.get(key, default))


class _BaseCoordinator[T](DataUpdateCoordinator[T]):
    """Yhteinen pohja.

    Jos haku epäonnistuu, viimeisin onnistunut tulos pidetään voimassa
    ``grace``-ajan verran. Lyhyt verkkokatko tai rajapinnan häiriö ei siis tee
    entiteeteistä heti tilaa unavailable.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: FmiClient,
        name: str,
        interval: timedelta,
        grace: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {name}",
            update_interval=interval,
        )
        self.client = client
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self.grace = grace
        self.last_success = None
        self._using_cached = False

    async def _async_update_data(self) -> T:
        try:
            data = await self._async_fetch()
        except UpdateFailed as err:
            now = dt_util.utcnow()
            if (
                self.data is not None
                and self.last_success is not None
                and now - self.last_success < self.grace
            ):
                if not self._using_cached:
                    _LOGGER.warning(
                        "%s: haku epäonnistui (%s), käytetään edellistä tietoa "
                        "enintään %s ajan",
                        self.name,
                        err,
                        self.grace,
                    )
                    self._using_cached = True
                return self.data
            raise
        if self._using_cached:
            _LOGGER.info("%s: haku onnistui taas", self.name)
            self._using_cached = False
        self.last_success = dt_util.utcnow()
        return data

    async def _async_fetch(self) -> T:
        raise NotImplementedError


class ForecastCoordinator(_BaseCoordinator[HourlyForecast]):
    """Meteorologin muokkaama ennuste."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: FmiClient) -> None:
        super().__init__(hass, entry, client, "ennuste", FORECAST_INTERVAL, FORECAST_GRACE)

    async def _async_fetch(self) -> HourlyForecast:
        try:
            data: ForecastData = await self.client.async_get_forecast(
                self.latitude, self.longitude, FORECAST_DAYS
            )
        except FmiError as err:
            raise UpdateFailed(str(err)) from err
        return HourlyForecast(data)


class ObservationCoordinator(_BaseCoordinator[ObservationData]):
    """Lähimmän havaintoaseman havainnot."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: FmiClient) -> None:
        super().__init__(hass, entry, client, "havainnot", OBSERVATION_INTERVAL, OBSERVATION_GRACE)
        self.station = Station(
            fmisid=int(_option(entry, CONF_STATION_ID)),
            name=_option(entry, CONF_STATION_NAME, "") or str(_option(entry, CONF_STATION_ID)),
            latitude=0.0,
            longitude=0.0,
        )

    async def _async_fetch(self) -> ObservationData:
        try:
            data = await self.client.async_get_observations(
                self.station, self.latitude, self.longitude
            )
        except FmiError as err:
            raise UpdateFailed(str(err)) from err
        if not data.values:
            raise UpdateFailed(f"Asemalta {self.station.name} ei saatu havaintoja")
        if data.station is not None:
            self.station = data.station
        return data


class LightningCoordinator(_BaseCoordinator[LightningData]):
    """Salamahavainnot säteen sisällä."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: FmiClient) -> None:
        super().__init__(hass, entry, client, "salamat", LIGHTNING_INTERVAL, LIGHTNING_GRACE)
        self.radius = float(_option(entry, CONF_LIGHTNING_RADIUS, DEFAULT_LIGHTNING_RADIUS))

    async def _async_fetch(self) -> LightningData:
        try:
            return await self.client.async_get_lightning(
                self.latitude, self.longitude, self.radius, LIGHTNING_WINDOW
            )
        except FmiError as err:
            raise UpdateFailed(str(err)) from err


class SeaLevelCoordinator(_BaseCoordinator[SeaLevelData]):
    """Merivedenkorkeuden ennuste."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: FmiClient) -> None:
        super().__init__(hass, entry, client, "merivesi", SEA_LEVEL_INTERVAL, SEA_LEVEL_GRACE)

    async def _async_fetch(self) -> SeaLevelData:
        try:
            data = await self.client.async_get_sea_level(
                self.latitude, self.longitude, SEA_LEVEL_ATTRIBUTE_HOURS + 1
            )
        except FmiError as err:
            raise UpdateFailed(str(err)) from err
        if not data.rows:
            raise UpdateFailed("Merivedenkorkeuden ennustetta ei ole tälle sijainnille")
        return data
