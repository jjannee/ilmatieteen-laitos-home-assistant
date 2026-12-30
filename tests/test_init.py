"""Integraation kokonaistestit."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ilmatieteen_laitos_saa.const import (
    CONF_LIGHTNING_RADIUS,
    CONF_SEA_LEVEL,
    CONF_STATION_ID,
    CONF_STATION_NAME,
    DOMAIN,
)

NOW = "2026-12-17T08:40:00+00:00"


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Helsinki",
        unique_id="60.1699,24.9384",
        data={
            CONF_LATITUDE: 60.1699,
            CONF_LONGITUDE: 24.9384,
            CONF_STATION_ID: 100971,
            CONF_STATION_NAME: "Helsinki Kaisaniemi",
            CONF_LIGHTNING_RADIUS: 50,
            CONF_SEA_LEVEL: True,
        },
    )


@pytest.mark.freeze_time(NOW)
async def test_setup_and_states(hass: HomeAssistant, mock_fmi) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    weather = hass.states.get("weather.fmi")
    assert weather is not None
    assert weather.state == "cloudy"  # lähin rivi 09Z
    assert weather.attributes["temperature"] == 2.2

    resp = await hass.services.async_call(
        "weather",
        "get_forecasts",
        {"entity_id": "weather.fmi", "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    assert len(resp["weather.fmi"]["forecast"]) == 4
    resp = await hass.services.async_call(
        "weather",
        "get_forecasts",
        {"entity_id": "weather.fmi", "type": "daily"},
        blocking=True,
        return_response=True,
    )
    assert len(resp["weather.fmi"]["forecast"]) == 1

    rain = hass.states.get("sensor.fmi_rain")
    assert rain.state == "0.0"
    assert rain.attributes["unit_of_measurement"] == "mm/h"
    assert rain.attributes["forecast"][0]["form"] == "rain"
    assert rain.attributes["friendly_name"] == "Helsinki Rain intensity"
    assert hass.states.get("sensor.fmi_wind_gust").attributes["unit_of_measurement"] == "m/s"
    assert hass.states.get("sensor.fmi_snow").state == "0.0"
    sleet = hass.states.get("sensor.fmi_sleet")
    assert sleet.state == "0.0"
    assert sleet.attributes["unit_of_measurement"] == "mm/h"
    assert sleet.attributes["forecast"]
    assert hass.states.get("sensor.fmi_precipitation_form").state == "rain"
    assert hass.states.get("sensor.fmi_weather_description").state == "symbol_7"
    assert hass.states.get("sensor.fmi_temperature").attributes["forecast"]
    assert hass.states.get("sensor.fmi_humidity").attributes["forecast"]
    assert hass.states.get("sensor.fmi_obs_temperature").state == "2.1"
    obs = hass.states.get("sensor.fmi_obs_weather")
    assert obs.state == "Sadetta edellisen tunnin aikana"
    assert obs.attributes["station"] == "Helsinki Kaisaniemi"
    assert hass.states.get("sensor.fmi_obs_snow_depth").state == "4.0"
    assert hass.states.get("sensor.fmi_lightning_strikes").state == "2"
    assert hass.states.get("sensor.fmi_sea_level").state == "22.0"
    assert hass.states.get("sensor.fmi_frost_probability").state == "unknown"

    import json

    from custom_components.ilmatieteen_laitos_saa.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    diag = await async_get_config_entry_diagnostics(hass, entry)
    json.dumps(diag, default=str)
    assert "period" not in diag["forecast"]["current_hour"]

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.freeze_time(NOW)
async def test_config_flow(hass: HomeAssistant, mock_fmi) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "", CONF_LATITUDE: 60.1699, CONF_LONGITUDE: 24.9384},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Helsinki"
    assert result["data"][CONF_STATION_ID] == 100971
    assert result["data"][CONF_STATION_NAME] == "Helsinki Kaisaniemi"
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_STATION_ID: "100968", CONF_LIGHTNING_RADIUS: 30, CONF_SEA_LEVEL: False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STATION_NAME] == "Helsinki-Vantaa lentoasema"
    await hass.async_block_till_done()
    assert hass.states.get("sensor.fmi_sea_level") is None or (
        hass.states.get("sensor.fmi_sea_level").state == "unavailable"
    )


@pytest.mark.freeze_time(NOW)
async def test_failed_fetch_keeps_previous_data(hass: HomeAssistant, mock_fmi) -> None:
    """Lyhyt katko ei tee entiteeteistä tilaa unavailable, pitkä tekee."""
    from datetime import timedelta
    from unittest.mock import patch

    from custom_components.ilmatieteen_laitos_saa.api import FmiError

    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.forecast

    async def failing_get(self, query, **params):
        raise FmiError("Yhteys Ilmatieteen laitokseen epäonnistui")

    with patch(
        "custom_components.ilmatieteen_laitos_saa.api.FmiClient._get", new=failing_get
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.last_update_success
        assert hass.states.get("weather.fmi").state == "cloudy"
        assert hass.states.get("sensor.fmi_temperature").state != "unavailable"

        coordinator.last_success -= coordinator.grace + timedelta(minutes=1)
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert not coordinator.last_update_success
        assert hass.states.get("weather.fmi").state == "unavailable"

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("weather.fmi").state == "cloudy"

    assert await hass.config_entries.async_unload(entry.entry_id)
