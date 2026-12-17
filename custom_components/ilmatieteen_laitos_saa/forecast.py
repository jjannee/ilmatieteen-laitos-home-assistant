"""Ennusteen jalostus: sade/lumi-jako, tunti- ja päiväennusteet."""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .api import ForecastData
from .const import (
    PRECIPITATION_FORMS,
    RAIN_FORMS,
    SLEET_FORMS,
    SNOW_FORMS,
    SYMBOL_SEVERITY,
    SYMBOL_TO_CONDITION,
)

HOUR = timedelta(hours=1)


def _int(value: Any) -> int | None:
    return None if value is None else int(round(value))


def precipitation_form(row: dict[str, Any] | None) -> int | None:
    """Sateen olomuoto: toteutuva, muuten potentiaalinen."""
    if row is None:
        return None
    form = _int(row.get("PrecipitationForm"))
    if form is None:
        form = _int(row.get("PotentialPrecipitationForm"))
    return form


def precipitation_form_key(row: dict[str, Any] | None) -> str | None:
    """Olomuodon avain (rain, snow, sleet, ...)."""
    form = precipitation_form(row)
    return PRECIPITATION_FORMS.get(form) if form is not None else None


def split_precipitation(
    amount: float | None, form: int | None, temperature: float | None
) -> tuple[float, float]:
    """Jaa sademäärä vesi- ja lumisateeseen (mm).

    Räntä jaetaan puoliksi. Jos olomuotoa ei tiedetä, päätellään lämpötilasta.
    """
    if not amount:
        return 0.0, 0.0
    if form in RAIN_FORMS:
        return amount, 0.0
    if form in SNOW_FORMS:
        return 0.0, amount
    if form in SLEET_FORMS:
        return amount / 2, amount / 2
    if temperature is not None:
        if temperature >= 1.0:
            return amount, 0.0
        if temperature <= -1.0:
            return 0.0, amount
    return amount / 2, amount / 2


def condition_for(row: dict[str, Any] | None) -> str | None:
    """Home Assistantin sääolosuhde ennusterivistä."""
    if row is None:
        return None
    symbol = _int(row.get("WeatherSymbol3"))
    if symbol is None:
        return None
    condition = SYMBOL_TO_CONDITION.get(symbol)
    if condition == "sunny":
        smart = _int(row.get("SmartSymbol"))
        if smart is not None and smart > 100:  # SmartSymbol + 100 = yö
            return "clear-night"
    return condition


class HourlyForecast:
    """Tuntiennuste, jossa sademäärät kohdistettu tunnin alkuun.

    Precipitation1h kuvaa edeltävän tunnin kertymää. Kullekin tunnille T
    käytetään siksi rivin T+1h sademäärää ja olomuotoa, jolloin tunnin T
    sade tarkoittaa aikaväliä T..T+1h (kuten Home Assistantin ennusteissa).
    """

    def __init__(self, data: ForecastData) -> None:
        """Alusta ennuste."""
        self.data = data
        self._by_time = {row["time"]: row for row in data.rows}
        self.hours: list[dict[str, Any]] = []
        for row in data.rows:
            nxt = self._by_time.get(row["time"] + HOUR)
            precip = nxt.get("Precipitation1h") if nxt else None
            form = precipitation_form(nxt) if nxt else None
            temp = nxt.get("Temperature") if nxt else row.get("Temperature")
            rain, snow = split_precipitation(precip, form, temp)
            self.hours.append(
                {
                    **row,
                    "precipitation": precip,
                    "rain": rain if precip is not None else None,
                    "snow": snow if precip is not None else None,
                    "form": form,
                }
            )

    def hour_at(self, when: datetime) -> dict[str, Any] | None:
        """Palauta tunti, jonka sisällä hetki on."""
        current = None
        for hour in self.hours:
            if hour["time"] <= when:
                current = hour
            else:
                break
        return current if current is not None else (self.hours[0] if self.hours else None)

    def from_now(self, when: datetime, hours: int | None = None) -> list[dict[str, Any]]:
        """Tunnit nykyisestä alkaen."""
        start = when.replace(minute=0, second=0, microsecond=0)
        result = [h for h in self.hours if h["time"] >= start]
        return result[:hours] if hours is not None else result

    def precipitation_sum(self, when: datetime, hours: int) -> float | None:
        """Sademäärä seuraavien tuntien aikana (käynnissä oleva tunti mukaan)."""
        selected = self.from_now(when, hours)
        values = [h["precipitation"] for h in selected if h["precipitation"] is not None]
        if not values:
            return None
        return round(sum(values), 2)

    # ------------------------------------------------------------------
    # Home Assistantin ennustemuodot
    # ------------------------------------------------------------------

    def ha_hourly(self, when: datetime) -> list[dict[str, Any]]:
        """Tuntiennuste Home Assistantin Forecast-muodossa."""
        return [self._ha_hour(h) for h in self.from_now(when)]

    @staticmethod
    def _ha_hour(hour: dict[str, Any]) -> dict[str, Any]:
        return {
            "datetime": hour["time"].isoformat(),
            "condition": condition_for(hour),
            "native_temperature": hour.get("Temperature"),
            "native_apparent_temperature": _round(hour.get("FeelsLike"), 1),
            "native_dew_point": hour.get("DewPoint"),
            "humidity": hour.get("Humidity"),
            "native_pressure": hour.get("Pressure"),
            "wind_bearing": hour.get("WindDirection"),
            "native_wind_speed": hour.get("WindSpeedMS"),
            "native_wind_gust_speed": hour.get("HourlyMaximumGust"),
            "cloud_coverage": _int(hour.get("TotalCloudCover")),
            "native_precipitation": _round(hour.get("precipitation"), 2),
            "precipitation_probability": _int(hour.get("PoP")),
        }

    def ha_daily(self, when: datetime, tz: tzinfo) -> list[dict[str, Any]]:
        """Päiväennuste paikallisen ajan vuorokausittain."""
        days: dict[date, list[dict[str, Any]]] = {}
        for hour in self.from_now(when):
            days.setdefault(hour["time"].astimezone(tz).date(), []).append(hour)

        result = []
        for day, hours in days.items():
            if len(hours) < 3:
                continue
            temps = [h["Temperature"] for h in hours if h.get("Temperature") is not None]
            precs = [h["precipitation"] for h in hours if h.get("precipitation") is not None]
            pops = [h["PoP"] for h in hours if h.get("PoP") is not None]
            winds = [h["WindSpeedMS"] for h in hours if h.get("WindSpeedMS") is not None]
            gusts = [
                h["HourlyMaximumGust"] for h in hours if h.get("HourlyMaximumGust") is not None
            ]
            hums = [h["Humidity"] for h in hours if h.get("Humidity") is not None]
            clouds = [h["TotalCloudCover"] for h in hours if h.get("TotalCloudCover") is not None]
            representative = _representative_hour(hours, tz)
            start = datetime.combine(day, datetime.min.time(), tzinfo=tz)
            result.append(
                {
                    "datetime": start.isoformat(),
                    "condition": _daily_condition(hours, representative, tz),
                    "native_temperature": max(temps) if temps else None,
                    "native_templow": min(temps) if temps else None,
                    "native_precipitation": round(sum(precs), 1) if precs else None,
                    "precipitation_probability": _int(max(pops)) if pops else None,
                    "native_wind_speed": max(winds) if winds else None,
                    "native_wind_gust_speed": max(gusts) if gusts else None,
                    "wind_bearing": representative.get("WindDirection"),
                    "humidity": round(sum(hums) / len(hums)) if hums else None,
                    "cloud_coverage": _int(sum(clouds) / len(clouds)) if clouds else None,
                }
            )
        return result

    def attribute_forecast(
        self, when: datetime, hours: int, key: str, *, with_form: bool = False
    ) -> list[dict[str, Any]]:
        """Kevyt ennustelista sensorin attribuutiksi (apexcharts-card)."""
        items = []
        for hour in self.from_now(when, hours):
            value = hour.get(key)
            item: dict[str, Any] = {
                "datetime": hour["time"].isoformat(),
                "value": _round(value, 2),
            }
            if with_form:
                item["form"] = (
                    PRECIPITATION_FORMS.get(hour["form"]) if hour.get("form") is not None else None
                )
            items.append(item)
        return items


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _representative_hour(hours: list[dict[str, Any]], tz: tzinfo) -> dict[str, Any]:
    """Päivän edustava tunti: lähimpänä klo 14 paikallista aikaa."""

    def distance(hour: dict[str, Any]) -> float:
        local = hour["time"].astimezone(tz)
        return abs(local.hour + local.minute / 60 - 14)

    return min(hours, key=distance)


def _daily_condition(
    hours: list[dict[str, Any]], representative: dict[str, Any], tz: tzinfo
) -> str | None:
    """Päivän olosuhde.

    Lähtökohtana klo 14 tilanne. Jos päiväsaikaan (klo 8–20) sataa vähintään
    1 mm tai on ukkosta, käytetään päivän vakavinta sääsymbolia.
    """
    daytime = [h for h in hours if 8 <= h["time"].astimezone(tz).hour <= 20] or hours
    day_precip = sum(h["precipitation"] or 0 for h in daytime)
    symbols = [_int(h.get("WeatherSymbol3")) for h in daytime]
    symbols = [s for s in symbols if s is not None]
    worst = max(symbols, key=lambda s: SYMBOL_SEVERITY.get(s, 0), default=None)
    rep_symbol = _int(representative.get("WeatherSymbol3"))
    if (
        worst is not None
        and (day_precip >= 1.0 or SYMBOL_TO_CONDITION.get(worst) == "lightning-rainy")
        and SYMBOL_SEVERITY.get(worst, 0) > SYMBOL_SEVERITY.get(rep_symbol or 0, 0)
    ):
        return SYMBOL_TO_CONDITION.get(worst)
    condition = SYMBOL_TO_CONDITION.get(rep_symbol) if rep_symbol is not None else None
    return condition
