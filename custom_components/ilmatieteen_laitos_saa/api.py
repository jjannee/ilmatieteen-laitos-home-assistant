"""Ilmatieteen laitoksen avoimen datan (WFS) asiakas ja jäsentimet."""

from __future__ import annotations

import logging
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp

from .const import (
    FORECAST_PARAMETERS,
    FORECAST_QUERY,
    LIGHTNING_QUERY,
    OBSERVATION_PARAMETERS,
    OBSERVATION_QUERY,
    SEA_LEVEL_QUERY,
    WFS_URL,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


class FmiError(Exception):
    """Yleinen virhe Ilmatieteen laitoksen rajapinnassa."""


class FmiConnectionError(FmiError):
    """Yhteys rajapintaan epäonnistui."""


class FmiApiError(FmiError):
    """Rajapinta palautti virheen (ExceptionReport)."""


# ---------------------------------------------------------------------------
# Tietomallit
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ForecastData:
    """Meteorologin muokkaama pisteennuste."""

    location_name: str | None
    analysis_time: datetime | None
    rows: list[dict[str, Any]]  # jokaisessa "time" (datetime UTC) ja parametrit

    def row_at(self, when: datetime) -> dict[str, Any] | None:
        """Palauta ajallisesti lähin rivi (hetkelliset suureet)."""
        if not self.rows:
            return None
        return min(self.rows, key=lambda r: abs((r["time"] - when).total_seconds()))

    def row_ending_after(self, when: datetime) -> dict[str, Any] | None:
        """Palauta ensimmäinen rivi, jonka aika on hetken jälkeen.

        Precipitation1h on edeltävän tunnin kertymä, joten käynnissä olevan
        tunnin sademäärä löytyy seuraavan tasatunnin riviltä.
        """
        for row in self.rows:
            if row["time"] > when:
                return row
        return None


@dataclass(slots=True)
class Station:
    """Havaintoasema."""

    fmisid: int
    name: str
    latitude: float
    longitude: float
    distance_km: float | None = None


@dataclass(slots=True)
class ObservationData:
    """Havaintoaseman viimeisimmät arvot."""

    station: Station | None
    values: dict[str, float] = field(default_factory=dict)
    times: dict[str, datetime] = field(default_factory=dict)

    @property
    def latest_time(self) -> datetime | None:
        """Uusin havaintoaika."""
        return max(self.times.values()) if self.times else None


@dataclass(slots=True)
class LightningStrike:
    """Yksittäinen salamahavainto."""

    time: datetime
    latitude: float
    longitude: float
    distance_km: float


@dataclass(slots=True)
class LightningData:
    """Salamahavainnot säteen sisällä."""

    radius_km: float
    window_minutes: int
    strikes: list[LightningStrike]

    @property
    def count(self) -> int:
        """Salamoiden määrä."""
        return len(self.strikes)

    @property
    def nearest(self) -> LightningStrike | None:
        """Lähin salama."""
        return min(self.strikes, key=lambda s: s.distance_km, default=None)

    @property
    def latest(self) -> LightningStrike | None:
        """Viimeisin salama."""
        return max(self.strikes, key=lambda s: s.time, default=None)


@dataclass(slots=True)
class SeaLevelData:
    """Merivedenkorkeuden ennuste."""

    rows: list[dict[str, Any]]  # time, SeaLevel, SeaLevelN2000

    def row_at(self, when: datetime) -> dict[str, Any] | None:
        """Palauta ajallisesti lähin rivi."""
        if not self.rows:
            return None
        return min(self.rows, key=lambda r: abs((r["time"] - when).total_seconds()))


# ---------------------------------------------------------------------------
# Apufunktiot
# ---------------------------------------------------------------------------


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Kahden pisteen etäisyys kilometreinä."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bbox_around(lat: float, lon: float, radius_km: float) -> str:
    """Neliö (lon_min,lat_min,lon_max,lat_max) pisteen ympärillä."""
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    return f"{lon - dlon:.4f},{lat - dlat:.4f},{lon + dlon:.4f},{lat + dlat:.4f}"


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return None if math.isnan(value) else value


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _iter_local(root: ET.Element, name: str):
    for elem in root.iter():
        if _local(elem.tag) == name:
            yield elem


def _first_local(root: ET.Element, name: str) -> ET.Element | None:
    return next(_iter_local(root, name), None)


def _parse_root(text: str) -> ET.Element:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as err:
        raise FmiApiError(f"Virheellinen XML-vastaus: {err}") from err
    if _local(root.tag) == "ExceptionReport":
        messages = [(e.text or "").strip() for e in _iter_local(root, "ExceptionText") if e.text]
        raise FmiApiError("; ".join(messages) or "Tuntematon virhe")
    return root


# ---------------------------------------------------------------------------
# Jäsentimet
# ---------------------------------------------------------------------------


def parse_multipointcoverage(
    text: str,
) -> list[tuple[float, float, datetime, dict[str, float | None]]]:
    """Jäsennä multipointcoverage-vastaus.

    Palauttaa listan (lat, lon, aika, {parametri: arvo}).
    """
    root = _parse_root(text)
    result: list[tuple[float, float, datetime, dict[str, float | None]]] = []
    for coverage in _iter_local(root, "MultiPointCoverage"):
        fields = [f.get("name", "") for f in _iter_local(coverage, "field") if f.get("name")]
        positions_el = _first_local(coverage, "positions")
        values_el = _first_local(coverage, "doubleOrNilReasonTupleList")
        if positions_el is None or values_el is None or not positions_el.text:
            continue
        positions = [
            line.split() for line in positions_el.text.strip().splitlines() if line.strip()
        ]
        values = [
            line.split() for line in (values_el.text or "").strip().splitlines() if line.strip()
        ]
        for pos, vals in zip(positions, values, strict=False):
            lat, lon, epoch = float(pos[0]), float(pos[1]), int(float(pos[2]))
            when = datetime.fromtimestamp(epoch, tz=UTC)
            result.append(
                (lat, lon, when, {name: _num(v) for name, v in zip(fields, vals, strict=False)})
            )
    return result


def parse_forecast(text: str) -> ForecastData:
    """Jäsennä pisteennuste."""
    root = _parse_root(text)
    location_name = None
    for name_el in _iter_local(root, "name"):
        if name_el.get("codeSpace", "").endswith("locationcode/name") and name_el.text:
            location_name = name_el.text.strip()
            break
    analysis_time = None
    analysis_el = next(
        (
            e
            for e in _iter_local(root, "TimeInstant")
            if (e.get("{http://www.opengis.net/gml/3.2}id") or "").startswith("analysis-time")
        ),
        None,
    )
    if analysis_el is not None:
        pos = _first_local(analysis_el, "timePosition")
        if pos is not None and pos.text:
            analysis_time = datetime.fromisoformat(pos.text.strip().replace("Z", "+00:00"))

    rows: list[dict[str, Any]] = []
    for _lat, _lon, when, values in parse_multipointcoverage(text):
        if values.get("Temperature") is None:
            # Ennusteen loppupään tyhjät rivit
            continue
        rows.append({"time": when, **values})
    rows.sort(key=lambda r: r["time"])
    return ForecastData(location_name=location_name, analysis_time=analysis_time, rows=rows)


def parse_stations(text: str, lat: float, lon: float) -> list[Station]:
    """Jäsennä havaintoasemat bbox-havaintokyselystä, lähin ensin."""
    root = _parse_root(text)
    points: dict[str, tuple[float, float]] = {}
    gml_id = "{http://www.opengis.net/gml/3.2}id"
    for point in _iter_local(root, "Point"):
        pid = point.get(gml_id) or ""
        pos = _first_local(point, "pos")
        if pid.startswith("point-") and pos is not None and pos.text:
            parts = pos.text.split()
            points[pid.removeprefix("point-")] = (float(parts[0]), float(parts[1]))

    stations: dict[int, Station] = {}
    for location in _iter_local(root, "Location"):
        ident = _first_local(location, "identifier")
        if ident is None or not ident.text or not ident.get("codeSpace", "").endswith("fmisid"):
            continue
        fmisid = ident.text.strip()
        name = next(
            (
                n.text.strip()
                for n in _iter_local(location, "name")
                if n.get("codeSpace", "").endswith("locationcode/name") and n.text
            ),
            fmisid,
        )
        if fmisid not in points:
            continue
        slat, slon = points[fmisid]
        stations[int(fmisid)] = Station(
            fmisid=int(fmisid),
            name=name,
            latitude=slat,
            longitude=slon,
            distance_km=round(haversine_km(lat, lon, slat, slon), 1),
        )
    return sorted(stations.values(), key=lambda s: s.distance_km or 0)


def parse_observations(
    text: str, station: Station | None, lat: float, lon: float
) -> ObservationData:
    """Jäsennä havainnot ja poimi kunkin suureen viimeisin arvo."""
    found = parse_stations(text, lat, lon)
    if station is None:
        station = found[0] if found else None
    else:
        match = next((s for s in found if s.fmisid == station.fmisid), None)
        if match is not None:
            station = match
    data = ObservationData(station=station)
    for _lat, _lon, when, values in sorted(parse_multipointcoverage(text), key=lambda r: r[2]):
        for key, value in values.items():
            if value is not None:
                data.values[key] = value
                data.times[key] = when
    return data


def parse_simple(text: str) -> list[tuple[float, float, datetime, str, float | None]]:
    """Jäsennä simple-muotoinen vastaus: (lat, lon, aika, parametri, arvo)."""
    root = _parse_root(text)
    result = []
    for element in _iter_local(root, "BsWfsElement"):
        pos = _first_local(element, "pos")
        time_el = _first_local(element, "Time")
        name_el = _first_local(element, "ParameterName")
        value_el = _first_local(element, "ParameterValue")
        if pos is None or time_el is None or name_el is None or not pos.text:
            continue
        lat_s, lon_s = pos.text.split()[:2]
        when = datetime.fromisoformat((time_el.text or "").strip().replace("Z", "+00:00"))
        result.append(
            (
                float(lat_s),
                float(lon_s),
                when,
                (name_el.text or "").strip(),
                _num(value_el.text if value_el is not None else None),
            )
        )
    return result


def parse_lightning(
    text: str, lat: float, lon: float, radius_km: float, window_minutes: int
) -> LightningData:
    """Jäsennä salamahavainnot ja suodata säteen mukaan."""
    seen: set[tuple[float, float, datetime]] = set()
    strikes: list[LightningStrike] = []
    for slat, slon, when, _name, _value in parse_simple(text):
        key = (slat, slon, when)
        if key in seen:
            continue
        seen.add(key)
        distance = haversine_km(lat, lon, slat, slon)
        if distance <= radius_km:
            strikes.append(LightningStrike(when, slat, slon, round(distance, 1)))
    strikes.sort(key=lambda s: s.time)
    return LightningData(radius_km=radius_km, window_minutes=window_minutes, strikes=strikes)


def parse_sea_level(text: str) -> SeaLevelData:
    """Jäsennä merivedenkorkeuden ennuste."""
    rows: dict[datetime, dict[str, Any]] = {}
    for _lat, _lon, when, name, value in parse_simple(text):
        rows.setdefault(when, {"time": when})[name] = value
    return SeaLevelData(rows=[rows[k] for k in sorted(rows)])


# ---------------------------------------------------------------------------
# Asiakas
# ---------------------------------------------------------------------------


class FmiClient:
    """Asynkroninen asiakas Ilmatieteen laitoksen WFS-palveluun."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Alusta asiakas."""
        self._session = session

    async def _get(self, query: str, **params: Any) -> str:
        request_params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "getFeature",
            "storedquery_id": query,
            **{k: v for k, v in params.items() if v is not None},
        }
        try:
            async with self._session.get(
                WFS_URL, params=request_params, timeout=REQUEST_TIMEOUT
            ) as response:
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FmiConnectionError(f"Yhteys Ilmatieteen laitokseen epäonnistui: {err}") from err
        if response.status >= 500:
            raise FmiConnectionError(f"Palvelinvirhe {response.status}")
        if response.status >= 400 and "ExceptionReport" not in text:
            raise FmiApiError(f"HTTP {response.status}")
        return text

    async def async_get_forecast(
        self, lat: float, lon: float, days: int, now: datetime | None = None
    ) -> ForecastData:
        """Hae meteorologin muokkaama tuntiennuste."""
        now = now or datetime.now(UTC)
        start = now.replace(minute=0, second=0, microsecond=0)
        text = await self._get(
            FORECAST_QUERY,
            latlon=f"{lat:.4f},{lon:.4f}",
            timestep=60,
            starttime=_iso(start),
            endtime=_iso(start + timedelta(days=days)),
            parameters=",".join(FORECAST_PARAMETERS),
        )
        data = parse_forecast(text)
        if not data.rows:
            raise FmiApiError("Ennuste on tyhjä")
        return data

    async def async_find_stations(
        self, lat: float, lon: float, radius_km: float = 40, now: datetime | None = None
    ) -> list[Station]:
        """Hae lähimmät havaintoasemat, joilta on tuoreita lämpötilahavaintoja."""
        now = now or datetime.now(UTC)
        text = await self._get(
            OBSERVATION_QUERY,
            bbox=bbox_around(lat, lon, radius_km),
            starttime=_iso(now - timedelta(minutes=60)),
            parameters="t2m",
        )
        return parse_stations(text, lat, lon)

    async def async_get_observations(
        self, station: Station, lat: float, lon: float, now: datetime | None = None
    ) -> ObservationData:
        """Hae aseman viimeisimmät havainnot."""
        now = now or datetime.now(UTC)
        text = await self._get(
            OBSERVATION_QUERY,
            fmisid=station.fmisid,
            starttime=_iso(now - timedelta(minutes=90)),
            parameters=",".join(OBSERVATION_PARAMETERS),
        )
        return parse_observations(text, station, lat, lon)

    async def async_get_lightning(
        self,
        lat: float,
        lon: float,
        radius_km: float,
        window: timedelta,
        now: datetime | None = None,
    ) -> LightningData:
        """Hae salamahavainnot säteen sisältä."""
        now = now or datetime.now(UTC)
        text = await self._get(
            LIGHTNING_QUERY,
            bbox=bbox_around(lat, lon, radius_km),
            starttime=_iso(now - window),
            endtime=_iso(now),
            parameters="multiplicity",
        )
        return parse_lightning(text, lat, lon, radius_km, int(window.total_seconds() // 60))

    async def async_get_sea_level(
        self, lat: float, lon: float, hours: int, now: datetime | None = None
    ) -> SeaLevelData:
        """Hae merivedenkorkeuden ennuste."""
        now = now or datetime.now(UTC)
        start = now.replace(minute=0, second=0, microsecond=0)
        text = await self._get(
            SEA_LEVEL_QUERY,
            latlon=f"{lat:.4f},{lon:.4f}",
            timestep=30,
            starttime=_iso(start),
            endtime=_iso(start + timedelta(hours=hours)),
        )
        return parse_sea_level(text)
