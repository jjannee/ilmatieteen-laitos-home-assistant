"""Sensorit: ennuste, havainnot, salamat ja merivedenkorkeus."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfVolumetricFlux,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .api import LightningData, ObservationData, SeaLevelData
from .const import (
    ATTRIBUTE_FORECAST_HOURS,
    PRECIPITATION_FORMS,
    SEA_LEVEL_ATTRIBUTE_HOURS,
    SMART_SYMBOLS,
    WAWA_DESCRIPTIONS,
)
from .coordinator import FmiConfigEntry
from .entity import FmiEntity, object_id
from .forecast import HourlyForecast, smart_symbol

PARALLEL_UPDATES = 0

SYMBOL_OPTIONS = [f"symbol_{code}" for code in SMART_SYMBOLS]
FORM_OPTIONS = list(PRECIPITATION_FORMS.values())


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


# ---------------------------------------------------------------------------
# Ennuste
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ForecastSensorDescription(SensorEntityDescription):
    """Ennustesensorin kuvaus."""

    value_fn: Callable[[HourlyForecast, datetime], Any]
    forecast_key: str | None = None
    forecast_with_form: bool = False
    # None = koko ennuste
    forecast_hours: int | None = ATTRIBUTE_FORECAST_HOURS


def _instant(param: str, digits: int = 1) -> Callable[[HourlyForecast, datetime], Any]:
    def fn(hf: HourlyForecast, now: datetime) -> Any:
        row = hf.data.row_at(now)
        return _round(row.get(param), digits) if row else None

    return fn


def _hourly(key: str, digits: int = 2) -> Callable[[HourlyForecast, datetime], Any]:
    def fn(hf: HourlyForecast, now: datetime) -> Any:
        hour = hf.hour_at(now)
        return _round(hour.get(key), digits) if hour else None

    return fn


def _form(hf: HourlyForecast, now: datetime) -> str | None:
    hour = hf.hour_at(now)
    if hour is None:
        return None
    form = hour.get("form")
    if form is None:
        row = hf.data.row_at(now)
        if row is not None and row.get("PotentialPrecipitationForm") is not None:
            form = int(row["PotentialPrecipitationForm"])
    return PRECIPITATION_FORMS.get(form) if form is not None else None


def _symbol(hf: HourlyForecast, now: datetime) -> str | None:
    hour = hf.hour_at(now)
    sym = smart_symbol(hour["period"]) if hour else None
    return f"symbol_{sym[0]}" if sym else None


def _sum(hours: int) -> Callable[[HourlyForecast, datetime], Any]:
    return lambda hf, now: hf.precipitation_sum(now, hours)


TEMP = {
    "device_class": SensorDeviceClass.TEMPERATURE,
    "native_unit_of_measurement": UnitOfTemperature.CELSIUS,
    "state_class": SensorStateClass.MEASUREMENT,
}
PCT = {"native_unit_of_measurement": PERCENTAGE, "state_class": SensorStateClass.MEASUREMENT}
INTENSITY = {
    "device_class": SensorDeviceClass.PRECIPITATION_INTENSITY,
    "native_unit_of_measurement": UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
    "state_class": SensorStateClass.MEASUREMENT,
}
AMOUNT = {
    "device_class": SensorDeviceClass.PRECIPITATION,
    "native_unit_of_measurement": UnitOfPrecipitationDepth.MILLIMETERS,
    "state_class": SensorStateClass.MEASUREMENT,
}
WIND = {
    "device_class": SensorDeviceClass.WIND_SPEED,
    "native_unit_of_measurement": UnitOfSpeed.METERS_PER_SECOND,
    "suggested_unit_of_measurement": UnitOfSpeed.METERS_PER_SECOND,
    "state_class": SensorStateClass.MEASUREMENT,
}
DIRECTION = {
    "device_class": SensorDeviceClass.WIND_DIRECTION,
    "native_unit_of_measurement": DEGREE,
    "state_class": SensorStateClass.MEASUREMENT_ANGLE,
}
PRESSURE = {
    "device_class": SensorDeviceClass.ATMOSPHERIC_PRESSURE,
    "native_unit_of_measurement": UnitOfPressure.HPA,
    "state_class": SensorStateClass.MEASUREMENT,
}
HUMIDITY = {
    "device_class": SensorDeviceClass.HUMIDITY,
    "native_unit_of_measurement": PERCENTAGE,
    "state_class": SensorStateClass.MEASUREMENT,
}

FORECAST_SENSORS: tuple[ForecastSensorDescription, ...] = (
    ForecastSensorDescription(
        key="temperature",
        translation_key="temperature",
        value_fn=_instant("Temperature"),
        forecast_key="Temperature",
        forecast_hours=None,
        **TEMP,
    ),
    ForecastSensorDescription(
        key="feels_like",
        translation_key="feels_like",
        value_fn=_instant("FeelsLike"),
        **TEMP,
    ),
    ForecastSensorDescription(
        key="dew_point", translation_key="dew_point", value_fn=_instant("DewPoint"), **TEMP
    ),
    ForecastSensorDescription(
        key="humidity",
        translation_key="humidity",
        value_fn=_instant("Humidity", 0),
        forecast_key="Humidity",
        **HUMIDITY,
    ),
    ForecastSensorDescription(
        key="pressure", translation_key="pressure", value_fn=_instant("Pressure"), **PRESSURE
    ),
    ForecastSensorDescription(
        key="wind_speed", translation_key="wind_speed", value_fn=_instant("WindSpeedMS"), **WIND
    ),
    ForecastSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        value_fn=_instant("HourlyMaximumGust"),
        **WIND,
    ),
    ForecastSensorDescription(
        key="wind_direction",
        translation_key="wind_direction",
        value_fn=_instant("WindDirection", 0),
        **DIRECTION,
    ),
    ForecastSensorDescription(
        key="cloud_coverage",
        translation_key="cloud_coverage",
        value_fn=_instant("TotalCloudCover", 0),
        **PCT,
    ),
    ForecastSensorDescription(
        key="precipitation",
        translation_key="precipitation",
        value_fn=_hourly("precipitation"),
        forecast_key="precipitation",
        forecast_with_form=True,
        **INTENSITY,
    ),
    ForecastSensorDescription(
        key="rain",
        translation_key="rain",
        value_fn=_hourly("rain"),
        forecast_key="rain",
        forecast_with_form=True,
        **INTENSITY,
    ),
    ForecastSensorDescription(
        key="sleet",
        translation_key="sleet",
        value_fn=_hourly("sleet"),
        forecast_key="sleet",
        forecast_with_form=True,
        **INTENSITY,
    ),
    ForecastSensorDescription(
        key="snow",
        translation_key="snow",
        value_fn=_hourly("snow"),
        forecast_key="snow",
        forecast_with_form=True,
        **INTENSITY,
    ),
    ForecastSensorDescription(
        key="precipitation_form",
        translation_key="precipitation_form",
        device_class=SensorDeviceClass.ENUM,
        options=FORM_OPTIONS,
        value_fn=_form,
    ),
    ForecastSensorDescription(
        key="precipitation_probability",
        translation_key="precipitation_probability",
        value_fn=_instant("PoP", 0),
        forecast_key="PoP",
        **PCT,
    ),
    ForecastSensorDescription(
        key="thunder_probability",
        translation_key="thunder_probability",
        value_fn=_instant("ProbabilityThunderstorm", 0),
        **PCT,
    ),
    ForecastSensorDescription(
        key="frost_probability",
        translation_key="frost_probability",
        value_fn=_instant("FrostProbability", 0),
        **PCT,
    ),
    ForecastSensorDescription(
        key="severe_frost_probability",
        translation_key="severe_frost_probability",
        value_fn=_instant("SevereFrostProbability", 0),
        **PCT,
    ),
    ForecastSensorDescription(
        key="weather_description",
        translation_key="weather_description",
        device_class=SensorDeviceClass.ENUM,
        options=SYMBOL_OPTIONS,
        value_fn=_symbol,
    ),
    ForecastSensorDescription(
        key="precipitation_3h", translation_key="precipitation_3h", value_fn=_sum(3), **AMOUNT
    ),
    ForecastSensorDescription(
        key="precipitation_6h", translation_key="precipitation_6h", value_fn=_sum(6), **AMOUNT
    ),
    ForecastSensorDescription(
        key="precipitation_12h", translation_key="precipitation_12h", value_fn=_sum(12), **AMOUNT
    ),
    ForecastSensorDescription(
        key="precipitation_24h", translation_key="precipitation_24h", value_fn=_sum(24), **AMOUNT
    ),
)


# ---------------------------------------------------------------------------
# Havainnot
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ObservationSensorDescription(SensorEntityDescription):
    """Havaintosensorin kuvaus."""

    param: str
    convert: Callable[[float], Any] = lambda v: v


def _snow_depth(value: float) -> float:
    return max(value, 0.0)


def _oktas(value: float) -> int | None:
    return None if value > 8 else round(value / 8 * 100)


def _wawa(value: float) -> str:
    code = int(value)
    return WAWA_DESCRIPTIONS.get(code, f"Koodi {code}")


OBSERVATION_SENSORS: tuple[ObservationSensorDescription, ...] = (
    ObservationSensorDescription(
        key="obs_temperature", translation_key="obs_temperature", param="t2m", **TEMP
    ),
    ObservationSensorDescription(
        key="obs_humidity", translation_key="obs_humidity", param="rh", **HUMIDITY
    ),
    ObservationSensorDescription(
        key="obs_dew_point", translation_key="obs_dew_point", param="td", **TEMP
    ),
    ObservationSensorDescription(
        key="obs_pressure", translation_key="obs_pressure", param="p_sea", **PRESSURE
    ),
    ObservationSensorDescription(
        key="obs_wind_speed", translation_key="obs_wind_speed", param="ws_10min", **WIND
    ),
    ObservationSensorDescription(
        key="obs_wind_gust", translation_key="obs_wind_gust", param="wg_10min", **WIND
    ),
    ObservationSensorDescription(
        key="obs_wind_direction",
        translation_key="obs_wind_direction",
        param="wd_10min",
        **DIRECTION,
    ),
    ObservationSensorDescription(
        key="obs_precipitation_intensity",
        translation_key="obs_precipitation_intensity",
        param="ri_10min",
        **INTENSITY,
    ),
    ObservationSensorDescription(
        key="obs_precipitation_1h",
        translation_key="obs_precipitation_1h",
        param="r_1h",
        **AMOUNT,
    ),
    ObservationSensorDescription(
        key="obs_snow_depth",
        translation_key="obs_snow_depth",
        param="snow_aws",
        convert=_snow_depth,
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ObservationSensorDescription(
        key="obs_visibility",
        translation_key="obs_visibility",
        param="vis",
        convert=lambda v: round(v / 1000, 1),
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ObservationSensorDescription(
        key="obs_cloud_coverage",
        translation_key="obs_cloud_coverage",
        param="n_man",
        convert=_oktas,
        **PCT,
    ),
    ObservationSensorDescription(
        key="obs_weather",
        translation_key="obs_weather",
        param="wawa",
        convert=_wawa,
    ),
)


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FmiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Luo sensorit."""
    data = entry.runtime_data
    entities: list[SensorEntity] = [
        FmiForecastSensor(data.forecast, entry, description) for description in FORECAST_SENSORS
    ]
    if data.observation is not None:
        entities.extend(
            FmiObservationSensor(data.observation, entry, description)
            for description in OBSERVATION_SENSORS
        )
    entities.extend(
        [
            FmiLightningCountSensor(data.lightning, entry),
            FmiLightningDistanceSensor(data.lightning, entry),
            FmiLightningLatestSensor(data.lightning, entry),
        ]
    )
    if data.sea_level is not None:
        entities.extend(
            [
                FmiSeaLevelSensor(data.sea_level, entry, "sea_level", "SeaLevel"),
                FmiSeaLevelSensor(data.sea_level, entry, "sea_level_n2000", "SeaLevelN2000"),
            ]
        )
    async_add_entities(entities)


class FmiSensor(FmiEntity, SensorEntity):
    """Pohja sensoreille."""

    def __init__(self, coordinator, entry: FmiConfigEntry, key: str) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, key)
        self.entity_id = f"sensor.{object_id(entry, key)}"


class FmiForecastSensor(FmiSensor):
    """Ennusteen nykyhetken arvo, valinnaisesti 48 h ennuste attribuutissa."""

    entity_description: ForecastSensorDescription
    _unrecorded_attributes = frozenset({"forecast", "analysis_time"})

    def __init__(self, coordinator, entry, description: ForecastSensorDescription) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Arvo."""
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Ennuste attribuuttina."""
        hf: HourlyForecast = self.coordinator.data
        attrs: dict[str, Any] = {}
        if hf.data.analysis_time is not None:
            attrs["analysis_time"] = hf.data.analysis_time.isoformat()
        if self.entity_description.forecast_key:
            attrs["forecast"] = hf.attribute_forecast(
                dt_util.utcnow(),
                self.entity_description.forecast_hours,
                self.entity_description.forecast_key,
                with_form=self.entity_description.forecast_with_form,
            )
        return attrs or None


class FmiObservationSensor(FmiSensor):
    """Havaintoaseman arvo."""

    entity_description: ObservationSensorDescription

    def __init__(self, coordinator, entry, description: ObservationSensorDescription) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Arvo."""
        data: ObservationData = self.coordinator.data
        if data is None:
            return None
        value = data.values.get(self.entity_description.param)
        return None if value is None else self.entity_description.convert(value)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Aseman tiedot."""
        data: ObservationData = self.coordinator.data
        if data is None or data.station is None:
            return None
        attrs: dict[str, Any] = {
            "station": data.station.name,
            "fmisid": data.station.fmisid,
            "distance_km": data.station.distance_km,
        }
        when = data.times.get(self.entity_description.param)
        if when is not None:
            attrs["observation_time"] = when.isoformat()
        if self.entity_description.param == "wawa":
            attrs["code"] = int(data.values["wawa"]) if "wawa" in data.values else None
        return attrs


class FmiLightningCountSensor(FmiSensor):
    """Salamoiden määrä säteen sisällä viimeisen tunnin aikana."""

    _attr_translation_key = "lightning_strikes"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "kpl"

    def __init__(self, coordinator, entry) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, "lightning_strikes")

    @property
    def native_value(self) -> int | None:
        """Määrä."""
        data: LightningData = self.coordinator.data
        return None if data is None else data.count

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Säde ja aikaikkuna."""
        data: LightningData = self.coordinator.data
        if data is None:
            return None
        return {"radius_km": data.radius_km, "window_minutes": data.window_minutes}


class FmiLightningDistanceSensor(FmiSensor):
    """Lähimmän salaman etäisyys."""

    _attr_translation_key = "lightning_distance"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, "lightning_distance")

    @property
    def native_value(self) -> float | None:
        """Etäisyys."""
        data: LightningData = self.coordinator.data
        nearest = data.nearest if data is not None else None
        return None if nearest is None else nearest.distance_km

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Lähimmän salaman aika ja sijainti."""
        data: LightningData = self.coordinator.data
        nearest = data.nearest if data is not None else None
        if nearest is None:
            return None
        return {
            "time": nearest.time.isoformat(),
            "latitude": nearest.latitude,
            "longitude": nearest.longitude,
        }


class FmiLightningLatestSensor(FmiSensor, RestoreEntity):
    """Viimeisimmän salaman aika."""

    _attr_translation_key = "lightning_latest"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, "lightning_latest")
        self._last: datetime | None = None

    @property
    def native_value(self) -> datetime | None:
        """Aika (säilyy, vaikka salama putoaa aikaikkunan ulkopuolelle)."""
        data: LightningData = self.coordinator.data
        latest = data.latest if data is not None else None
        if latest is not None and (self._last is None or latest.time > self._last):
            self._last = latest.time
        return self._last

    async def async_added_to_hass(self) -> None:
        """Palauta edellinen arvo uudelleenkäynnistyksen jälkeen."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None and state.state not in (
            "unknown",
            "unavailable",
        ):
            self._last = dt_util.parse_datetime(state.state)


class FmiSeaLevelSensor(FmiSensor):
    """Merivedenkorkeus."""

    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.CENTIMETERS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(self, coordinator, entry, key: str, param: str) -> None:
        """Alusta."""
        super().__init__(coordinator, entry, key)
        self._attr_translation_key = key
        self._param = param

    @property
    def native_value(self) -> float | None:
        """Arvo nyt."""
        data: SeaLevelData = self.coordinator.data
        row = data.row_at(dt_util.utcnow()) if data is not None else None
        return None if row is None else row.get(self._param)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Ennuste."""
        data: SeaLevelData = self.coordinator.data
        if data is None:
            return None
        now = dt_util.utcnow()
        return {
            "forecast": [
                {"datetime": row["time"].isoformat(), "value": row.get(self._param)}
                for row in data.rows
                if row["time"] >= now.replace(minute=0, second=0, microsecond=0)
            ][: SEA_LEVEL_ATTRIBUTE_HOURS * 2]
        }
