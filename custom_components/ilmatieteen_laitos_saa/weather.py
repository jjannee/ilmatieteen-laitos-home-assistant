"""Sääentiteetti."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION
from .coordinator import FmiConfigEntry, ForecastCoordinator
from .entity import device_info, object_id
from .forecast import HourlyForecast, condition_for

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FmiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Luo sääentiteetti."""
    async_add_entities([FmiWeather(entry.runtime_data.forecast, entry)])


class FmiWeather(SingleCoordinatorWeatherEntity[ForecastCoordinator]):
    """Ilmatieteen laitoksen meteorologin muokkaama ennuste."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = ATTRIBUTION
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_HOURLY | WeatherEntityFeature.FORECAST_DAILY
    )

    def __init__(self, coordinator: ForecastCoordinator, entry: FmiConfigEntry) -> None:
        """Alusta."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_device_info = device_info(entry)
        self.entity_id = f"weather.{object_id(entry, None)}"

    @property
    def _hf(self) -> HourlyForecast:
        return self.coordinator.data

    @property
    def _now_row(self) -> dict[str, Any] | None:
        return self._hf.data.row_at(dt_util.utcnow())

    def _value(self, key: str) -> Any:
        row = self._now_row
        return None if row is None else row.get(key)

    @property
    def condition(self) -> str | None:
        """Sääolosuhde käynnissä olevalle tunnille (kuten sade-sensorit)."""
        hour = self._hf.hour_at(dt_util.utcnow())
        return condition_for(hour["period"]) if hour else None

    @property
    def native_temperature(self) -> float | None:
        """Lämpötila."""
        return self._value("Temperature")

    @property
    def native_apparent_temperature(self) -> float | None:
        """Tuntuu kuin."""
        value = self._value("FeelsLike")
        return None if value is None else round(value, 1)

    @property
    def native_dew_point(self) -> float | None:
        """Kastepiste."""
        return self._value("DewPoint")

    @property
    def humidity(self) -> float | None:
        """Suhteellinen kosteus."""
        return self._value("Humidity")

    @property
    def native_pressure(self) -> float | None:
        """Ilmanpaine."""
        return self._value("Pressure")

    @property
    def wind_bearing(self) -> float | None:
        """Tuulen suunta."""
        return self._value("WindDirection")

    @property
    def native_wind_speed(self) -> float | None:
        """Tuulen nopeus."""
        return self._value("WindSpeedMS")

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Puuskat."""
        return self._value("HourlyMaximumGust")

    @property
    def cloud_coverage(self) -> float | None:
        """Pilvisyys."""
        return self._value("TotalCloudCover")

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Tuntiennuste."""
        return self._hf.ha_hourly(dt_util.utcnow())  # type: ignore[return-value]

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Päiväennuste."""
        return self._hf.ha_daily(  # type: ignore[return-value]
            dt_util.utcnow(), dt_util.get_default_time_zone()
        )
