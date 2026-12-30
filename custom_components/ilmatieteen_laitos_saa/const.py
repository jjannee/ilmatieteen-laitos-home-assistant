"""Vakiot Ilmatieteen laitos sää -integraatiolle."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ilmatieteen_laitos_saa"
ATTRIBUTION: Final = "Lähde: Ilmatieteen laitos, avoin data (CC BY 4.0)"
MANUFACTURER: Final = "Ilmatieteen laitos"

WFS_URL: Final = "https://opendata.fmi.fi/wfs"

# Konfiguraatioavaimet
CONF_STATION_ID: Final = "station_id"
CONF_STATION_NAME: Final = "station_name"
CONF_LIGHTNING_RADIUS: Final = "lightning_radius"
CONF_SEA_LEVEL: Final = "sea_level"

DEFAULT_LIGHTNING_RADIUS: Final = 50  # km
LIGHTNING_WINDOW: Final = timedelta(minutes=60)

# Päivitysvälit
FORECAST_INTERVAL: Final = timedelta(minutes=15)
OBSERVATION_INTERVAL: Final = timedelta(minutes=10)
LIGHTNING_INTERVAL: Final = timedelta(minutes=5)
SEA_LEVEL_INTERVAL: Final = timedelta(minutes=30)

# Kuinka kauan viimeisin onnistunut haku pidetään voimassa, jos haku epäonnistuu
# (lyhyt verkkokatko tai rajapinnan häiriö). Tämän jälkeen entiteetit muuttuvat
# tilaan unavailable.
FORECAST_GRACE: Final = timedelta(hours=2)
OBSERVATION_GRACE: Final = timedelta(hours=1)
LIGHTNING_GRACE: Final = timedelta(minutes=15)
SEA_LEVEL_GRACE: Final = timedelta(hours=2)

# Ennusteen pituus (meteorologin muokkaama ennuste ulottuu noin 10 vrk:n päähän)
FORECAST_DAYS: Final = 10
# Sensoreiden forecast-attribuutin pituus (tuntia)
ATTRIBUTE_FORECAST_HOURS: Final = 48
SEA_LEVEL_ATTRIBUTE_HOURS: Final = 48

FORECAST_QUERY: Final = "fmi::forecast::edited::weather::scandinavia::point::multipointcoverage"
FORECAST_PARAMETERS: Final = (
    "Temperature",
    "DewPoint",
    "Humidity",
    "Pressure",
    "WindDirection",
    "WindSpeedMS",
    "HourlyMaximumGust",
    "TotalCloudCover",
    "Precipitation1h",
    "PoP",
    "ProbabilityThunderstorm",
    "PrecipitationForm",
    "PotentialPrecipitationForm",
    "WeatherSymbol3",
    "SmartSymbol",
    "FeelsLike",
    "FrostProbability",
    "SevereFrostProbability",
)

OBSERVATION_QUERY: Final = "fmi::observations::weather::multipointcoverage"
OBSERVATION_PARAMETERS: Final = (
    "t2m",
    "ws_10min",
    "wg_10min",
    "wd_10min",
    "rh",
    "td",
    "r_1h",
    "ri_10min",
    "snow_aws",
    "p_sea",
    "vis",
    "n_man",
    "wawa",
)

LIGHTNING_QUERY: Final = "fmi::observations::lightning::simple"
SEA_LEVEL_QUERY: Final = "fmi::forecast::sealevel::point::simple"

# PrecipitationForm / PotentialPrecipitationForm -koodit
PRECIPITATION_FORMS: Final[dict[int, str]] = {
    0: "drizzle",
    1: "rain",
    2: "sleet",
    3: "snow",
    4: "freezing_drizzle",
    5: "freezing_rain",
    6: "hail",
    7: "snow_grains",
    8: "ice_pellets",
}
RAIN_FORMS: Final = frozenset({0, 1, 4, 5, 6})
SNOW_FORMS: Final = frozenset({3, 7, 8})
SLEET_FORMS: Final = frozenset({2})

# WeatherSymbol3 -> Home Assistantin sääolosuhde
SYMBOL_TO_CONDITION: Final[dict[int, str]] = {
    1: "sunny",
    2: "partlycloudy",
    3: "cloudy",
    21: "rainy",
    22: "rainy",
    23: "pouring",
    31: "rainy",
    32: "rainy",
    33: "pouring",
    41: "snowy",
    42: "snowy",
    43: "snowy",
    51: "snowy",
    52: "snowy",
    53: "snowy",
    61: "lightning-rainy",
    62: "lightning-rainy",
    63: "lightning-rainy",
    64: "lightning-rainy",
    71: "snowy-rainy",
    72: "snowy-rainy",
    73: "snowy-rainy",
    81: "snowy-rainy",
    82: "snowy-rainy",
    83: "snowy-rainy",
    91: "fog",
    92: "fog",
}

# Sääsymbolin "vakavuus" päiväennusteen olosuhteen valintaan
SYMBOL_SEVERITY: Final[dict[int, int]] = {
    1: 0,
    2: 1,
    3: 2,
    91: 3,
    92: 3,
    21: 4,
    31: 4,
    41: 4,
    51: 4,
    71: 4,
    81: 4,
    22: 5,
    32: 5,
    42: 5,
    52: 5,
    72: 5,
    82: 5,
    23: 6,
    33: 6,
    43: 6,
    53: 6,
    73: 6,
    83: 6,
    61: 7,
    62: 8,
    63: 7,
    64: 8,
}

# WMO 4680 -koodit (havaintoaseman automaattinen sääkoodi, wawa) suomeksi
WAWA_DESCRIPTIONS: Final[dict[int, str]] = {
    0: "Ei merkittäviä sääilmiöitä",
    4: "Auer tai savu",
    5: "Auer tai savu",
    10: "Utua",
    11: "Jääneulasia",
    12: "Salamointia etäällä",
    18: "Puuskia",
    20: "Sumua edellisen tunnin aikana",
    21: "Sadetta edellisen tunnin aikana",
    22: "Tihkua edellisen tunnin aikana",
    23: "Vesisadetta edellisen tunnin aikana",
    24: "Lumisadetta edellisen tunnin aikana",
    25: "Jäätävää sadetta edellisen tunnin aikana",
    26: "Ukkosta edellisen tunnin aikana",
    30: "Sumua",
    31: "Sumua paikoin",
    32: "Sumua, ohenemassa",
    33: "Sumua",
    34: "Sumua, sakenemassa",
    35: "Jäätävää sumua",
    40: "Sadetta",
    41: "Heikkoa tai kohtalaista sadetta",
    42: "Voimakasta sadetta",
    50: "Tihkua",
    51: "Heikkoa tihkua",
    52: "Kohtalaista tihkua",
    53: "Voimakasta tihkua",
    54: "Heikkoa jäätävää tihkua",
    55: "Kohtalaista jäätävää tihkua",
    56: "Voimakasta jäätävää tihkua",
    57: "Heikkoa tihkua ja vesisadetta",
    58: "Kohtalaista tai voimakasta tihkua ja vesisadetta",
    60: "Vesisadetta",
    61: "Heikkoa vesisadetta",
    62: "Kohtalaista vesisadetta",
    63: "Voimakasta vesisadetta",
    64: "Heikkoa jäätävää sadetta",
    65: "Kohtalaista jäätävää sadetta",
    66: "Voimakasta jäätävää sadetta",
    67: "Heikkoa räntäsadetta",
    68: "Kohtalaista tai voimakasta räntäsadetta",
    70: "Lumisadetta",
    71: "Heikkoa lumisadetta",
    72: "Kohtalaista lumisadetta",
    73: "Voimakasta lumisadetta",
    74: "Heikkoa jääjyvässadetta",
    75: "Kohtalaista jääjyvässadetta",
    76: "Voimakasta jääjyvässadetta",
    77: "Lumijyväsiä",
    78: "Jääkiteitä",
    80: "Sadekuuroja",
    81: "Heikkoja vesikuuroja",
    82: "Kohtalaisia vesikuuroja",
    83: "Voimakkaita vesikuuroja",
    84: "Erittäin voimakkaita vesikuuroja",
    85: "Heikkoja lumikuuroja",
    86: "Kohtalaisia lumikuuroja",
    87: "Voimakkaita lumikuuroja",
    89: "Raekuuroja",
    90: "Ukkosta",
    91: "Heikkoa tai kohtalaista ukkosta",
    92: "Heikkoa tai kohtalaista ukkosta ja sadekuuroja",
    93: "Heikkoa tai kohtalaista ukkosta ja raekuuroja",
    94: "Voimakasta ukkosta",
    95: "Voimakasta ukkosta ja sadekuuroja",
    96: "Voimakasta ukkosta ja raekuuroja",
}


# SmartSymbol (FMI:n paikallissään säämerkit). Yöllä koodiin lisätään 100.
# Kuvaukset: https://www.ilmatieteenlaitos.fi/saamerkkien-selitykset
# koodi: (Home Assistantin olosuhde, vakavuus päiväennusteeseen)
SMART_SYMBOLS: Final[dict[int, tuple[str, int]]] = {
    1: ("sunny", 0),
    2: ("sunny", 1),
    4: ("partlycloudy", 2),
    6: ("cloudy", 3),
    7: ("cloudy", 4),
    9: ("fog", 5),
    11: ("rainy", 6),
    14: ("rainy", 9),
    17: ("rainy", 10),
    21: ("rainy", 6),
    24: ("rainy", 7),
    27: ("rainy", 8),
    31: ("rainy", 6),
    32: ("rainy", 7),
    33: ("pouring", 9),
    34: ("rainy", 6),
    35: ("rainy", 7),
    36: ("pouring", 9),
    37: ("rainy", 7),
    38: ("rainy", 8),
    39: ("pouring", 10),
    41: ("snowy-rainy", 6),
    42: ("snowy-rainy", 7),
    43: ("snowy-rainy", 9),
    44: ("snowy-rainy", 6),
    45: ("snowy-rainy", 7),
    46: ("snowy-rainy", 9),
    47: ("snowy-rainy", 7),
    48: ("snowy-rainy", 8),
    49: ("snowy-rainy", 10),
    51: ("snowy", 6),
    52: ("snowy", 7),
    53: ("snowy", 9),
    54: ("snowy", 6),
    55: ("snowy", 7),
    56: ("snowy", 9),
    57: ("snowy", 7),
    58: ("snowy", 8),
    59: ("snowy", 10),
    61: ("hail", 8),
    64: ("hail", 9),
    67: ("hail", 10),
    71: ("lightning-rainy", 9),
    74: ("lightning-rainy", 10),
    77: ("lightning-rainy", 11),
}
