"""Diagnostics dump for a config entry.

Everything an issue report needs: which price adapter matched, what the
forecast model is, what the planner was fed, the head of the current plan and
the executor's recent decisions - so a report explains itself even when debug
logging was not switched on. Entity ids are kept -
they are the whole point of a support dump and hold nothing private.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import SBPConfigEntry
from .const import CONF_EVCC_URL
from .forecast.away import periods_to_list

# The plan can hold ~190 slots; the first day is enough to judge a plan.
MAX_DIAGNOSTIC_SLOTS = 96

# A URL can carry credentials (http://user:pw@host), and nobody needs it to
# debug a plan.
REDACTED_KEYS = (CONF_EVCC_URL,)


def _redact(values: dict[str, Any]) -> dict[str, Any]:
    return {k: ("**REDACTED**" if k in REDACTED_KEYS and v else v) for k, v in values.items()}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SBPConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    executor = entry.runtime_data.executor
    data = coordinator.data

    diagnostics: dict[str, Any] = {
        "entry": {
            "data": _redact(dict(entry.data)),
            "options": _redact(dict(entry.options)),
        },
        "runtime": {
            "enabled": coordinator.enabled,
            "dry_run": coordinator.dry_run,
            "currency": coordinator.currency,
            "last_applied": coordinator.last_applied,
            "last_update_success": coordinator.last_update_success,
            "charge_rate_bands": coordinator.charge_model.bands(),
            "pilot_ledger": coordinator.pilot_ledger.to_dict(),
            "health": coordinator.health.to_dict(),
            "away": {
                "on": coordinator.away,
                "periods": periods_to_list(coordinator.away_periods),
                "model": coordinator.forecaster.away_model,
                "base_load_kwh": coordinator.forecaster.base_load_kwh,
                "profile": coordinator.forecaster.away_profile,
            },
        },
        "decisions": list(executor.decisions),
    }

    if data is None:
        diagnostics["state"] = "no data yet"
        return diagnostics

    current = executor.current_slot()
    diagnostics["state"] = {
        "valid": data.valid,
        "error": data.error,
        "price_adapter": data.adapter_name,
        "model_type": data.model_type,
        "model_holdout_mae": data.model_holdout_mae,
        "training_samples": data.training_samples,
        "soc": data.soc,
        "updated_at": data.updated_at.isoformat() if data.updated_at else None,
        "consumption_forecast_24h_kwh": data.consumption_forecast_24h_kwh,
        "pv_forecast_24h_kwh": data.pv_forecast_24h_kwh,
        "current_action": current.action if current else None,
        "inputs": data.inputs,
    }
    diagnostics["plan"] = {
        "total_slots": len(data.plan.slots),
        "grid_charge_kwh": round(data.plan.grid_charge_kwh, 3),
        "battery_discharge_kwh": round(data.plan.battery_discharge_kwh, 3),
        "estimated_savings_eur": data.plan.estimated_savings_eur,
        "warnings": list(data.plan.warnings),
        "ev_sessions": data.ev_sessions,
        "ev_price_limit": data.ev_price_limit,
        "ev_price_limit_evcc": data.ev_price_limit_evcc,
        "grid_limited_slots": data.plan.grid_limited_slots,
        "slots": [
            {
                "start": slot.start.isoformat(),
                "end": slot.end.isoformat(),
                "action": slot.action,
                "price": round(slot.price, 4),
                "export_price": (
                    None if slot.export_price is None else round(slot.export_price, 4)
                ),
                "net_demand_kwh": round(slot.net_demand_kwh, 3),
                "pv_kwh": round(slot.pv_kwh, 3),
                "power_w": slot.power_w,
                "charge_power_w": slot.power_w,
                "discharge_kwh": slot.discharge_kwh,
                "soc_forecast": slot.soc_forecast,
                "ev_kwh": slot.ev_kwh,
                "battery_blocked": slot.battery_blocked,
            }
            for slot in data.plan.slots[:MAX_DIAGNOSTIC_SLOTS]
        ],
    }
    return diagnostics
