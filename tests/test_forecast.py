"""Ennusteen jalostuksen testit."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from custom_components.ilmatieteen_laitos_saa.api import parse_forecast
from custom_components.ilmatieteen_laitos_saa.forecast import (
    HourlyForecast,
    condition_for,
    split_precipitation,
)

from .conftest import load

NOW = datetime(2026, 12, 17, 8, 40, tzinfo=UTC)


def test_split_precipitation() -> None:
    assert split_precipitation(1.0, 1, 2) == (1.0, 0.0, 0.0)
    assert split_precipitation(1.0, 3, 2) == (0.0, 0.0, 1.0)
    assert split_precipitation(1.0, 2, 0) == (0.0, 1.0, 0.0)
    assert split_precipitation(1.0, None, 5) == (1.0, 0.0, 0.0)
    assert split_precipitation(1.0, None, -5) == (0.0, 0.0, 1.0)
    assert split_precipitation(1.0, None, 0) == (0.0, 1.0, 0.0)
    assert split_precipitation(0.0, 3, -5) == (0.0, 0.0, 0.0)
    assert split_precipitation(None, 3, -5) == (0.0, 0.0, 0.0)


def test_precipitation_shifted_to_hour_start() -> None:
    hf = HourlyForecast(parse_forecast(load("forecast.xml")))
    hours = {h["time"].hour: h for h in hf.hours}
    # Rivi 08Z kertoo tunnin 07–08Z sateen, joten tunnille 08Z käytetään rivin 09Z arvoa
    assert hours[8]["precipitation"] == 0.0
    assert hours[11]["precipitation"] is None  # ei seuraavaa riviä
    assert hf.hour_at(NOW)["time"].hour == 8


def test_condition() -> None:
    assert condition_for({"WeatherSymbol3": 31, "SmartSymbol": 37}) == "rainy"
    assert condition_for({"WeatherSymbol3": 1, "SmartSymbol": 101}) == "clear-night"
    assert condition_for({"WeatherSymbol3": 1, "SmartSymbol": 1}) == "sunny"
    # SmartSymbol näyttää tihkun, vaikka WeatherSymbol3 sanoo pilvistä
    assert condition_for({"WeatherSymbol3": 3, "SmartSymbol": 111}) == "rainy"
    assert condition_for({"WeatherSymbol3": 3, "SmartSymbol": 157}) == "snowy"
    assert condition_for({"WeatherSymbol3": 81, "SmartSymbol": 47}) == "snowy-rainy"
    # Varalla WeatherSymbol3
    assert condition_for({"WeatherSymbol3": 81}) == "snowy-rainy"


def test_ha_forecasts() -> None:
    hf = HourlyForecast(parse_forecast(load("forecast.xml")))
    hourly = hf.ha_hourly(NOW)
    assert len(hourly) == 4
    assert hourly[0]["datetime"] == "2026-12-17T08:00:00+00:00"
    # Tunti 08Z: säämerkki ja sade riviltä 09Z (sama tunti, SmartSymbol 7)
    assert hourly[0]["condition"] == "cloudy"
    assert hourly[0]["precipitation_probability"] == 93
    assert hourly[0]["native_wind_gust_speed"] == 2.8
    daily = hf.ha_daily(NOW, ZoneInfo("Europe/Helsinki"))
    assert len(daily) == 1
    assert daily[0]["native_temperature"] == 2.51
    assert daily[0]["native_templow"] == 2.24
    attr = hf.attribute_forecast(NOW, 48, "rain", with_form=True)
    assert attr[0] == {"datetime": "2026-12-17T08:00:00+00:00", "value": 0.0, "form": "rain"}


def test_attribute_forecast_limit() -> None:
    hf = HourlyForecast(parse_forecast(load("forecast.xml")))
    full = hf.attribute_forecast(NOW, None, "Temperature")
    assert len(full) == len(hf.from_now(NOW))
    assert len(hf.attribute_forecast(NOW, 1, "Temperature")) == 1
