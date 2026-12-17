"""Diagnostiikka."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import FmiConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FmiConfigEntry
) -> dict[str, Any]:
    """Diagnostiikkatiedot."""
    data = entry.runtime_data
    hf = data.forecast.data
    now = dt_util.utcnow()
    result: dict[str, Any] = {
        "entry": {"title": entry.title, "data": dict(entry.data), "options": dict(entry.options)},
        "forecast": {
            "last_update_success": data.forecast.last_update_success,
            "location_name": hf.data.location_name if hf else None,
            "analysis_time": hf.data.analysis_time.isoformat()
            if hf and hf.data.analysis_time
            else None,
            "hours": len(hf.hours) if hf else 0,
            "first": hf.hours[0]["time"].isoformat() if hf and hf.hours else None,
            "last": hf.hours[-1]["time"].isoformat() if hf and hf.hours else None,
            "current_hour": {
                k: (v.isoformat() if hasattr(v, "isoformat") else v)
                for k, v in (hf.hour_at(now) or {}).items()
                if k != "period"
            }
            if hf
            else None,
        },
    }
    if data.observation is not None:
        obs = data.observation.data
        result["observation"] = {
            "last_update_success": data.observation.last_update_success,
            "station": asdict(obs.station) if obs and obs.station else None,
            "values": obs.values if obs else None,
        }
    lightning = data.lightning.data
    result["lightning"] = {
        "last_update_success": data.lightning.last_update_success,
        "radius_km": data.lightning.radius,
        "count": lightning.count if lightning else None,
    }
    if data.sea_level is not None:
        sea = data.sea_level.data
        result["sea_level"] = {
            "last_update_success": data.sea_level.last_update_success,
            "rows": len(sea.rows) if sea else 0,
        }
    return result
