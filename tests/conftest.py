"""Testien yhteiset fixturet."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from custom_components.ilmatieteen_laitos_saa.const import (
    FORECAST_QUERY,
    LIGHTNING_QUERY,
    OBSERVATION_QUERY,
    SEA_LEVEL_QUERY,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    """Lue fixture."""
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Salli custom-integraatiot."""
    return


@pytest.fixture
def mock_fmi():
    """Korvaa HTTP-kutsut fixtureilla."""
    calls: list[tuple[str, dict]] = []

    async def fake_get(self, query, **params):
        calls.append((query, params))
        if query == FORECAST_QUERY:
            return load("forecast.xml")
        if query == OBSERVATION_QUERY:
            return load("stations.xml") if "bbox" in params else load("observations.xml")
        if query == LIGHTNING_QUERY:
            return load("lightning.xml")
        if query == SEA_LEVEL_QUERY:
            return load("sea_level.xml")
        raise AssertionError(query)

    with patch("custom_components.ilmatieteen_laitos_saa.api.FmiClient._get", new=fake_get):
        yield calls
