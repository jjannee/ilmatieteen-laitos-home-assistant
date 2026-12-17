"""Jäsentimien testit oikeilla FMI-vastauksilla."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from custom_components.ilmatieteen_laitos_saa.api import (
    FmiApiError,
    Station,
    parse_forecast,
    parse_lightning,
    parse_observations,
    parse_sea_level,
    parse_stations,
)

from .conftest import load

HOME = (60.1699, 24.9384)


def test_parse_forecast() -> None:
    data = parse_forecast(load("forecast.xml"))
    assert data.location_name == "Helsinki"
    assert data.analysis_time == datetime(2026, 12, 17, 7, 40, tzinfo=UTC)
    assert len(data.rows) == 4
    first = data.rows[0]
    assert first["time"] == datetime(2026, 12, 17, 8, 0, tzinfo=UTC)
    assert first["Temperature"] == 2.42
    assert first["Precipitation1h"] == 0.147
    assert first["PrecipitationForm"] == 1.0
    assert data.rows[1]["PrecipitationForm"] is None  # NaN
    assert first["FrostProbability"] is None
    assert first["SmartSymbol"] == 37


def test_parse_stations_nearest_first() -> None:
    stations = parse_stations(load("stations.xml"), *HOME)
    assert [s.fmisid for s in stations][0] == 100971
    assert stations[0].name == "Helsinki Kaisaniemi"
    assert stations[0].distance_km < 2
    assert len(stations) == 4


def test_parse_observations_latest_values() -> None:
    station = Station(100971, "x", 0, 0)
    data = parse_observations(load("observations.xml"), station, *HOME)
    assert data.station.name == "Helsinki Kaisaniemi"
    assert data.station.distance_km is not None
    assert data.values["t2m"] == 2.1
    assert data.values["wawa"] == 21.0  # viimeisin rivi
    assert data.values["r_1h"] == 0.1  # NaN-arvot ohitetaan
    assert data.values["snow_aws"] == 4.0


def test_parse_lightning_radius() -> None:
    data = parse_lightning(load("lightning.xml"), *HOME, 50, 60)
    assert data.count == 2
    assert data.nearest.distance_km < 5
    assert data.latest.time == datetime(2026, 12, 17, 8, 20, tzinfo=UTC)


def test_parse_sea_level() -> None:
    data = parse_sea_level(load("sea_level.xml"))
    assert len(data.rows) == 2
    assert data.rows[0]["SeaLevel"] == 22.0
    assert data.rows[0]["SeaLevelN2000"] == 36.2


def test_exception_report() -> None:
    with pytest.raises(FmiApiError, match="latlon"):
        parse_forecast(load("exception.xml"))
