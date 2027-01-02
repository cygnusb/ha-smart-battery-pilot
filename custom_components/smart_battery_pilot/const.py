"""Constants for the Smart Battery Pilot integration."""

from __future__ import annotations

DOMAIN = "smart_battery_pilot"

# --- Config entry keys (data) ---
# Step: prices
CONF_PRICE_ENTITY = "price_entity"
CONF_PRICE_OFFSET = "price_offset"  # EUR/kWh added on top of market price
CONF_FEED_IN_TARIFF = "feed_in_tariff"  # EUR/kWh earned when exporting
CONF_EXPORT_PRICE_ENTITY = "export_price_entity"  # replaces the tariff when set

# Step: battery
CONF_SOC_ENTITY = "soc_entity"
CONF_BATTERY_CHARGE_ENERGY_ENTITY = "battery_charge_energy_entity"
CONF_BATTERY_DISCHARGE_ENERGY_ENTITY = "battery_discharge_energy_entity"
CONF_CAPACITY_KWH = "capacity_kwh"
CONF_MAX_CHARGE_POWER_W = "max_charge_power_w"
CONF_MAX_DISCHARGE_POWER_W = "max_discharge_power_w"
CONF_MIN_SOC = "min_soc"
CONF_MAX_SOC = "max_soc"
CONF_EFFICIENCY = "efficiency"  # roundtrip efficiency in percent

# Step: control scripts
CONF_SCRIPT_CHARGE = "script_charge"
CONF_SCRIPT_IDLE = "script_idle"
CONF_SCRIPT_AUTO = "script_auto"
CONF_SCRIPT_EXPORT = "script_export"

# Step: consumption
CONF_CONSUMPTION_ENTITY = "consumption_entity"
CONF_TEMPERATURE_ENTITY = "temperature_entity"
CONF_HAS_HEAT_PUMP = "has_heat_pump"

# Step: PV (optional)
CONF_PV_FORECAST_TODAY = "pv_forecast_today"
CONF_PV_FORECAST_TOMORROW = "pv_forecast_tomorrow"
# Config entries whose hourly Energy-dashboard forecast replaces the daily sine.
CONF_PV_FORECAST_ENTRIES = "pv_forecast_entries"
CONF_PV_POWER_ENTITY = "pv_power_entity"

# Options section: cold-weather charging (not part of the initial setup)
CONF_CHARGE_DERATING = "charge_derating"
CONF_BATTERY_TEMPERATURE_ENTITY = "battery_temperature_entity"
# Percent of max charge power at 0, 5, 10, 15 and 20 °C - the support points
# of forecast.charge_rate.CURVE_TEMPERATURES, in that order.
CONF_DERATING_USE_LEARNED = "derating_use_learned"
# Not an option: a one-off choice in the options dialog, never stored.
CONF_DERATING_ACTION = "derating_action"
DERATING_ACTION_KEEP = "keep"
DERATING_ACTION_ADOPT = "adopt"
DERATING_ACTION_RESET = "reset"
CONF_DERATING_0C = "derating_0c"
CONF_DERATING_5C = "derating_5c"
CONF_DERATING_10C = "derating_10c"
CONF_DERATING_15C = "derating_15c"
CONF_DERATING_20C = "derating_20c"
DERATING_CURVE_KEYS = (
    CONF_DERATING_0C,
    CONF_DERATING_5C,
    CONF_DERATING_10C,
    CONF_DERATING_15C,
    CONF_DERATING_20C,
)

# Options section: backup reserve (not part of the initial setup)
CONF_BACKUP_RESERVE = "backup_reserve"
CONF_BACKUP_RESERVE_ENTITY = "backup_reserve_entity"
CONF_RESERVE_REFILL_HOURS = "reserve_refill_hours"
CONF_RESERVE_BLOCK_DISCHARGE = "reserve_block_discharge"

# Options section: EV charging and other controllers (not part of the initial setup)
CONF_EV_POWER_ENTITIES = "ev_power_entities"
CONF_EV_BATTERY_POLICY = "ev_battery_policy"
CONF_EV_THRESHOLD_W = "ev_threshold_w"
CONF_EXTERNAL_CONTROL_ENTITY = "external_control_entity"
CONF_EV_SOURCE = "ev_source"
CONF_EVCC_URL = "evcc_url"
CONF_GRID_IMPORT_LIMIT_W = "grid_import_limit_w"

# Where planned EV sessions come from.
EV_SOURCE_NONE = "none"
EV_SOURCE_EVCC = "evcc"

# What the house battery does while an EV charges.
EV_POLICY_ALLOW = "allow"  # nothing special - the inverter may discharge into the car
EV_POLICY_BLOCK = "block"  # the pilot blocks discharging while the wallbox draws
EV_POLICY_EXTERNAL = "external"  # another controller (e.g. evcc) owns the battery then

# Options
CONF_SPREAD_THRESHOLD = "spread_threshold"  # EUR/kWh min price spread
CONF_DISCHARGE_MODE = "discharge_mode"
CONF_DRY_RUN = "dry_run"
CONF_TRAINING_DAYS = "training_days"

DISCHARGE_MODE_SELF_CONSUMPTION = "self_consumption"
DISCHARGE_MODE_EXPORT = "export"

# --- Defaults ---
DEFAULT_PRICE_OFFSET = 0.0
DEFAULT_FEED_IN_TARIFF = 0.08  # typical German residential feed-in tariff
DEFAULT_MIN_SOC = 10
DEFAULT_MAX_SOC = 95
DEFAULT_EFFICIENCY = 90
DEFAULT_SPREAD_THRESHOLD = 0.20
DEFAULT_DISCHARGE_MODE = DISCHARGE_MODE_SELF_CONSUMPTION
DEFAULT_DRY_RUN = True
DEFAULT_TRAINING_DAYS = 60
DEFAULT_CHARGE_DERATING = False
DEFAULT_DERATING_USE_LEARNED = True
# Conservative generic LFP: many BMS still allow a trickle charge at 0 °C.
DEFAULT_DERATING_CURVE = (10, 20, 50, 80, 100)
DEFAULT_BACKUP_RESERVE = 0  # at or below min_soc: inactive
DEFAULT_RESERVE_REFILL_HOURS = 12
DEFAULT_RESERVE_BLOCK_DISCHARGE = False
DEFAULT_EV_BATTERY_POLICY = EV_POLICY_ALLOW
DEFAULT_EV_THRESHOLD_W = 1000
DEFAULT_EV_SOURCE = EV_SOURCE_NONE

# --- Plan actions ---
ACTION_CHARGE = "charge"
ACTION_AUTO = "auto"
ACTION_IDLE = "idle"
ACTION_EXPORT = "export"

# --- Misc ---
ATTR_SLOTS = "slots"
SERVICE_REPLAN = "replan"
UPDATE_INTERVAL_MINUTES = 30
STORAGE_KEY = f"{DOMAIN}.model"
STORAGE_VERSION = 1
STORE_SAVE_DELAY_SECONDS = 60
# Control scripts are awaited (blocking=True) while the executor holds its
# lock, and entry unload waits for that same lock. A script that never returns
# - the vendor examples recommend wrapping Modbus writes in a retry loop -
# would otherwise hang reloads and Home Assistant's shutdown for good.
SCRIPT_CALL_TIMEOUT_SECONDS = 120

FRONTEND_SCRIPT_URL = f"/{DOMAIN}/smart-battery-pilot-card.js"
CURRENCY_DOCS_URL = "https://cygnusb.github.io/ha-smart-battery-pilot/docs/configuration/#currency"
HEALTH_DOCS_URL = (
    "https://cygnusb.github.io/ha-smart-battery-pilot/docs/configuration/#consistency-checks"
)
