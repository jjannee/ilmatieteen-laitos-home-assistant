"""Tarkistus Ilmatieteen laitoksen oikeaa rajapintaa vastaan.

Ajetaan GitHub Actionsissa viikoittain. Käyttää Helsingin keskustaa, jotta
tarkistus ei paljasta kenenkään sijaintia. Palauttaa virhekoodin, jos jokin
kysely ei toimi tai vastauksen muoto on muuttunut.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import timedelta
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.ilmatieteen_laitos_saa.api import FmiClient  # noqa: E402
from custom_components.ilmatieteen_laitos_saa.const import (  # noqa: E402
    FORECAST_PARAMETERS,
)
from custom_components.ilmatieteen_laitos_saa.forecast import (  # noqa: E402
    HourlyForecast,
    condition_for,
)

LAT, LON = 60.1699, 24.9384  # Helsinki
# Parametrit, joilla on arvo aina. Halla on tyhjä talvella ja toteutuva
# olomuoto silloin, kun ei sada.
OPTIONAL = ("FrostProbability", "SevereFrostProbability", "PrecipitationForm")
REQUIRED = [p for p in FORECAST_PARAMETERS if p not in OPTIONAL]


async def main() -> int:
    errors: list[str] = []

    def check(ok: bool, message: str) -> None:
        print(("OK   " if ok else "VIRHE ") + message)
        if not ok:
            errors.append(message)

    async with aiohttp.ClientSession() as session:
        client = FmiClient(session)

        forecast = await client.async_get_forecast(LAT, LON, 10)
        check(len(forecast.rows) >= 120, f"ennusteessa {len(forecast.rows)} tuntia (>= 120)")
        check(forecast.analysis_time is not None, "ennusteen analyysiaika löytyy")
        check(bool(forecast.location_name), f"paikannimi: {forecast.location_name}")
        first = forecast.rows[0]
        for param in REQUIRED:
            check(first.get(param) is not None, f"ennusteparametri {param} = {first.get(param)}")
        hf = HourlyForecast(forecast)
        check(condition_for(hf.hours[0]["period"]) is not None, "sääolosuhde päätellään")

        stations = await client.async_find_stations(LAT, LON)
        check(len(stations) > 0, f"havaintoasemia löytyi {len(stations)}")
        if stations:
            obs = await client.async_get_observations(stations[0], LAT, LON)
            check("t2m" in obs.values, f"havainnot asemalta {stations[0].name}: {obs.values}")

        lightning = await client.async_get_lightning(LAT, LON, 300, timedelta(hours=24))
        check(lightning.count >= 0, f"salamakysely toimii ({lightning.count} salamaa)")

        sea = await client.async_get_sea_level(LAT, LON, 24)
        check(len(sea.rows) > 0, f"merivedenkorkeuden ennusteessa {len(sea.rows)} riviä")
        if sea.rows:
            check(sea.rows[0].get("SeaLevel") is not None, "SeaLevel-arvo löytyy")

    print(f"\n{len(errors)} virhettä")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
