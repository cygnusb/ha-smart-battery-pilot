"""Sensors exposing the charge plan and forecasts."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SBPConfigEntry
from .const import (
    ACTION_AUTO,
    ATTR_SLOTS,
    CONF_BATTERY_CHARGE_ENERGY_ENTITY,
    CONF_CAPACITY_KWH,
    CONF_DISCHARGE_MODE,
    CONF_EFFICIENCY,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_EXTERNAL_CONTROL_ENTITY,
    CONF_FEED_IN_TARIFF,
    CONF_MAX_SOC,
    CONF_MIN_SOC,
    CONF_PRICE_OFFSET,
    CONF_SPREAD_THRESHOLD,
    CONF_TRAINING_DAYS,
    DEFAULT_DISCHARGE_MODE,
    DEFAULT_EFFICIENCY,
    DEFAULT_FEED_IN_TARIFF,
    DEFAULT_MAX_SOC,
    DEFAULT_MIN_SOC,
    DEFAULT_PRICE_OFFSET,
    DEFAULT_SPREAD_THRESHOLD,
    DEFAULT_TRAINING_DAYS,
)
from .coordinator import SBPCoordinator
from .entity import SBPEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SBPConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            CurrentActionSensor(coordinator),
            NextActionSensor(coordinator),
            CurrentPriceSensor(coordinator),
            ChargePlanSensor(coordinator),
            PlanStatusSensor(coordinator),
            SavingsSensor(coordinator),
            ActualSavingsEurSensor(coordinator),
            ActualSavingsKwhSensor(coordinator),
            BatteryGrossSensor(coordinator),
            PilotSavingsSensor(coordinator),
            ConsumptionForecastSensor(coordinator),
            ConfigSensor(coordinator),
        ]
    )


def _find_current_slot(coordinator: SBPCoordinator):
    data = coordinator.data
    if not data or not data.valid:
        return None
    now = dt_util.now()
    return next((slot for slot in data.plan.slots if slot.covers(now)), None)


class CurrentActionSensor(SBPEntity, SensorEntity):
    """The action the plan prescribes right now."""

    _attr_device_class = SensorDeviceClass.ENUM
    # "unknown" is a state Home Assistant reserves for itself: as an option it
    # is indistinguishable from a genuinely unknown state and its translation
    # is never shown. "no_plan" says the same thing and survives the round trip.
    _attr_options = ["charge", "auto", "idle", "export", "no_plan"]

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "current_action")

    @property
    def native_value(self) -> str:
        slot = _find_current_slot(self.coordinator)
        return slot.action if slot else "no_plan"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        slot = _find_current_slot(self.coordinator)
        if not slot:
            return {}
        return {
            "slot_start": slot.start.isoformat(),
            "slot_end": slot.end.isoformat(),
            "price": slot.price,
            "power_w": slot.power_w,
            # Deprecated alias, kept so existing templates and older
            # cards keep working; identical value.
            "charge_power_w": slot.power_w,
            "enabled": self.coordinator.enabled,
            "dry_run": self.coordinator.dry_run,
            # The plan says what the pilot wants; while another controller
            # has the battery, the inverter does what that one wants.
            "external_control_active": self.coordinator.external_control_active(),
        }


class NextActionSensor(SBPEntity, SensorEntity):
    """The next action that differs from the current one."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["charge", "auto", "idle", "export", "no_change"]

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "next_action")

    def _next_change(self):
        data = self.coordinator.data
        if not data or not data.valid:
            return None
        current = _find_current_slot(self.coordinator)
        current_action = current.action if current else ACTION_AUTO
        now = dt_util.now()
        return next(
            (
                slot
                for slot in data.plan.slots
                if slot.starts_after(now) and slot.action != current_action
            ),
            None,
        )

    @property
    def native_value(self) -> str:
        slot = self._next_change()
        return slot.action if slot else "no_change"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        slot = self._next_change()
        if not slot:
            return {}
        # Same tzinfo on both sides makes plain subtraction ignore the
        # timezone, which is an hour off across a DST change.
        delta = slot.start.astimezone(dt_util.UTC) - dt_util.utcnow()
        minutes = int(delta.total_seconds() / 60)
        return {
            "start": slot.start.isoformat(),
            "in_minutes": minutes,
            "price": slot.price,
            "power_w": slot.power_w,
            # Deprecated alias, kept so existing templates and older
            # cards keep working; identical value.
            "charge_power_w": slot.power_w,
        }


class CurrentPriceSensor(SBPEntity, SensorEntity):
    """Current electricity price from the active plan slot."""

    _attr_suggested_display_precision = 4
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "current_price")
        self._attr_native_unit_of_measurement = f"{coordinator.currency}/kWh"

    @property
    def native_value(self) -> float | None:
        slot = _find_current_slot(self.coordinator)
        return round(slot.price, 4) if slot else None


class ChargePlanSensor(SBPEntity, SensorEntity):
    """Full plan as attributes; state is the number of actively planned (non-auto) slots."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    # Up to ~190 slot dicts, rewritten twice an hour. Useful live, pure
    # ballast in the recorder database.
    _unrecorded_attributes = frozenset({ATTR_SLOTS, "ev_sessions", "ev_loadpoints"})

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "charge_plan")

    @property
    def native_value(self) -> int:
        data = self.coordinator.data
        if not data or not data.valid:
            return 0
        return sum(1 for s in data.plan.slots if s.action != ACTION_AUTO)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        slots = []
        sources = data.ev_slot_sources or []
        for index, s in enumerate(data.plan.slots):
            slot = {
                "start": s.start.isoformat(),
                "end": s.end.isoformat(),
                "action": s.action,
                "price": round(s.price, 4),
                "net_demand_kwh": round(s.net_demand_kwh, 3),
                "pv_kwh": round(s.pv_kwh, 3),
                "power_w": s.power_w,
                "charge_power_w": s.power_w,
                "discharge_kwh": s.discharge_kwh,
                "soc_forecast": s.soc_forecast,
            }
            # EV keys only exist with an EV source, so a plan without one
            # looks exactly as it always did.
            if data.ev_source:
                slot["ev_kwh"] = s.ev_kwh
                slot["ev_source"] = sources[index] if index < len(sources) else None
                slot["battery_blocked"] = s.battery_blocked
            slots.append(slot)
        ev = (
            {
                "ev_source": data.ev_source,
                "ev_kwh_total": data.ev_kwh_total,
                "ev_sessions": data.ev_sessions or [],
                "ev_price_limit": data.ev_price_limit,
                "ev_price_limit_evcc": data.ev_price_limit_evcc,
                "ev_status": data.ev_status,
                "ev_loadpoints": data.ev_loadpoints or [],
            }
            if data.ev_source
            else {}
        )
        return {
            ATTR_SLOTS: slots,
            **ev,
            "total_slots": len(data.plan.slots),
            "grid_charge_kwh": round(data.plan.grid_charge_kwh, 2),
            "battery_discharge_kwh": round(data.plan.battery_discharge_kwh, 2),
            # The operating window the SOC forecast lives in. The card draws
            # its SOC track against these instead of 0-100 %, so the part of
            # the scale the battery can never reach does not eat the height
            # that the discharge depth needs.
            "min_soc": self.coordinator.conf(CONF_MIN_SOC, DEFAULT_MIN_SOC),
            "max_soc": self.coordinator.conf(CONF_MAX_SOC, DEFAULT_MAX_SOC),
            "price_adapter": data.adapter_name,
            # The card labels prices with it; every money figure here is in it.
            "currency": self.coordinator.currency,
            "updated_at": data.updated_at.isoformat() if data.updated_at else None,
            "error": data.error,
            "warnings": list(data.plan.warnings),
            "reserve_refill_kwh": data.plan.reserve_refill_kwh,
            "reserve_refill_cost_eur": data.plan.reserve_refill_cost_eur,
            "pv_power_entity": data.pv_power_entity,
            "pv_power_w": data.pv_power_w,
        }


class PlanStatusSensor(SBPEntity, SensorEntity):
    """Plan validity status — diagnostic, not recorded."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        "ok",
        "no_price_data",
        "no_soc",
        "no_price_adapter",
        "implausible_prices",
        "error",
    ]
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "plan_status")

    @property
    def native_value(self) -> str:
        data = self.coordinator.data
        if not data:
            return "error"
        if not data.valid:
            error_map = {
                "no_price_data": "no_price_data",
                "price_unavailable": "no_price_data",
                "soc_unavailable": "no_soc",
                "no_price_adapter": "no_price_adapter",
                "implausible_prices": "implausible_prices",
            }
            return error_map.get(data.error or "", "error")
        return "ok"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        return {
            "error_detail": data.error,
            "adapter": data.adapter_name,
            "updated_at": data.updated_at.isoformat() if data.updated_at else None,
            "model_type": data.model_type,
            "model_holdout_mae": data.model_holdout_mae,
            "training_samples": data.training_samples,
        }


class SavingsSensor(SBPEntity, SensorEntity):
    """Estimated savings of the current plan horizon, against doing nothing."""

    # No MONETARY device class on purpose: HA only accepts it together with
    # state class TOTAL, and this is a horizon re-estimate that jumps at every
    # replan, not a running total. Unit plus MEASUREMENT says exactly that.
    _attr_suggested_display_precision = 2
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "estimated_savings")
        self._attr_native_unit_of_measurement = coordinator.currency

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.plan.estimated_savings_eur if data and data.valid else None


class ConsumptionForecastSensor(SBPEntity, SensorEntity):
    """Forecasted household consumption for the next 24h."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "consumption_forecast")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.consumption_forecast_24h_kwh if data and data.valid else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        return {
            "model_type": data.model_type,
            "training_samples": data.training_samples,
            "pv_forecast_24h_kwh": data.pv_forecast_24h_kwh,
        }


class ConfigSensor(SBPEntity, SensorEntity):
    """Active integration configuration — diagnostic, not intended for automations."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["active", "inactive"]

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "configuration")

    @property
    def native_value(self) -> str:
        return "active" if self.coordinator.enabled else "inactive"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator.conf
        return {
            "capacity_kwh": c(CONF_CAPACITY_KWH, 10.0),
            "min_soc_percent": c(CONF_MIN_SOC, DEFAULT_MIN_SOC),
            "max_soc_percent": c(CONF_MAX_SOC, DEFAULT_MAX_SOC),
            "efficiency_percent": c(CONF_EFFICIENCY, DEFAULT_EFFICIENCY),
            "min_price_spread_eur_kwh": c(CONF_SPREAD_THRESHOLD, DEFAULT_SPREAD_THRESHOLD),
            "discharge_mode": c(CONF_DISCHARGE_MODE, DEFAULT_DISCHARGE_MODE),
            "price_offset_eur_kwh": c(CONF_PRICE_OFFSET, DEFAULT_PRICE_OFFSET),
            "feed_in_tariff_eur_kwh": c(CONF_FEED_IN_TARIFF, DEFAULT_FEED_IN_TARIFF),
            # Replaces the tariff while it is set.
            "export_price_entity": c(CONF_EXPORT_PRICE_ENTITY),
            # The *_eur keys above predate other currencies and stay for
            # templates that read them; their values are in this currency.
            "currency": self.coordinator.currency,
            "training_days": c(CONF_TRAINING_DAYS, DEFAULT_TRAINING_DAYS),
            "charge_derating": self.coordinator.derating_enabled(),
            "charge_factor": self._derating().get("factor"),
            "charge_factor_source": self._derating().get("source"),
            "charge_rate_learning": self._learning_state(),
            "learned_bands": self.coordinator.charge_model.learned_band_count,
            "charge_rate_conflicts": self.coordinator.charge_model.conflicts(),
            "use_learned_charge_rate": self.coordinator.charge_model.use_learned,
            "charge_rate_bands": self.coordinator.charge_model.bands(),
            "reserve_soc": self._reserve().get("soc"),
            "reserve_source": self._reserve().get("source", "off"),
            "reserve_block_discharge": self.coordinator.reserve_block_enabled(),
            "ev_policy": self.coordinator.ev_policy(),
            "ev_power_entities": self.coordinator.ev_power_entities(),
            "external_control_entity": c(CONF_EXTERNAL_CONTROL_ENTITY),
            "ev_source": self.coordinator.ev_source(),
            "dry_run": self.coordinator.dry_run,
        }

    def _learning_state(self) -> str:
        """off | active | temperature_mismatch | no_charge_meter.

        temperature_mismatch: slots are measured, but the temperature does
        not explain them, so the sliders plan. no_charge_meter: nothing can
        be measured, the sliders stay for good.
        """
        if not self.coordinator.derating_enabled():
            return "off"
        if self.coordinator.conf(CONF_BATTERY_CHARGE_ENERGY_ENTITY):
            if not self.coordinator.charge_model.explained:
                return "temperature_mismatch"
            return "active"
        return "no_charge_meter"

    def _reserve(self) -> dict[str, Any]:
        data = self.coordinator.data
        if data is None or not data.inputs:
            return {}
        return data.inputs.get("reserve", {})

    def _derating(self) -> dict[str, Any]:
        data = self.coordinator.data
        if data is None or not data.inputs:
            return {}
        return data.inputs.get("charge_derating", {})


class ActualSavingsEurSensor(SBPEntity, SensorEntity):
    """Battery benefit (net): what the battery is worth, pilot or not.

    Discharge at the import price (export value in export slots) minus charge
    at what it cost (grid: import price, PV: the feed-in it displaced). The
    unique id predates the rename and stays, so history and statistics carry
    on. Only available when both battery energy meters are configured.
    """

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "actual_savings_eur")
        self._attr_native_unit_of_measurement = coordinator.currency

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.actual_savings_eur if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        return {
            "charge_kwh_total": data.actual_charge_kwh,
            "discharge_kwh_total": data.actual_discharge_kwh,
        }


class BatteryGrossSensor(SBPEntity, SensorEntity):
    """Battery benefit (gross): discharge at the grid price, no PV cost deducted."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "battery_gross_eur")
        self._attr_native_unit_of_measurement = coordinator.currency

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.battery_gross_eur if data else None


class PilotSavingsSensor(SBPEntity, SensorEntity):
    """What the pilot itself saved: energy it charged or held back, and what
    that energy was worth when it was used. Can go down after a bad trade."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "pilot_savings_eur")
        self._attr_native_unit_of_measurement = coordinator.currency

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return data.pilot_savings_eur if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ledger = self.coordinator.pilot_ledger
        return {"pending_kwh": round(ledger.total_kwh, 3), "pending_lots": len(ledger.lots)}


class ActualSavingsKwhSensor(SBPEntity, SensorEntity):
    """Net kWh benefit: battery discharge minus grid charge since integration start.

    Only available when battery charge/discharge energy entities are configured.
    Positive = net energy benefit from arbitrage, negative = net loss.
    """

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 2
    # TOTAL, not TOTAL_INCREASING: the net value drops while charging, and the
    # recorder would read every such decrease as a meter reset.
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "actual_savings_kwh")

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        if data is None or data.actual_discharge_kwh is None or data.actual_charge_kwh is None:
            return None
        return round(data.actual_discharge_kwh - data.actual_charge_kwh, 2)
