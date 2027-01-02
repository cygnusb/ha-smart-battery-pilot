"""Config flow for Smart Battery Pilot."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_BACKUP_RESERVE,
    CONF_BACKUP_RESERVE_ENTITY,
    CONF_BATTERY_CHARGE_ENERGY_ENTITY,
    CONF_BATTERY_DISCHARGE_ENERGY_ENTITY,
    CONF_BATTERY_TEMPERATURE_ENTITY,
    CONF_CAPACITY_KWH,
    CONF_CHARGE_DERATING,
    CONF_CONSUMPTION_ENTITY,
    CONF_DERATING_ACTION,
    CONF_DERATING_USE_LEARNED,
    CONF_DISCHARGE_MODE,
    CONF_DRY_RUN,
    CONF_EFFICIENCY,
    CONF_EV_BATTERY_POLICY,
    CONF_EV_POWER_ENTITIES,
    CONF_EV_SOURCE,
    CONF_EV_THRESHOLD_W,
    CONF_EVCC_URL,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_EXTERNAL_CONTROL_ENTITY,
    CONF_FEED_IN_TARIFF,
    CONF_GRID_IMPORT_LIMIT_W,
    CONF_HAS_HEAT_PUMP,
    CONF_MAX_CHARGE_POWER_W,
    CONF_MAX_DISCHARGE_POWER_W,
    CONF_MAX_SOC,
    CONF_MIN_SOC,
    CONF_PRICE_ENTITY,
    CONF_PRICE_OFFSET,
    CONF_PV_FORECAST_ENTRIES,
    CONF_PV_FORECAST_TODAY,
    CONF_PV_FORECAST_TOMORROW,
    CONF_PV_POWER_ENTITY,
    CONF_RESERVE_BLOCK_DISCHARGE,
    CONF_RESERVE_REFILL_HOURS,
    CONF_SCRIPT_AUTO,
    CONF_SCRIPT_CHARGE,
    CONF_SCRIPT_EXPORT,
    CONF_SCRIPT_IDLE,
    CONF_SOC_ENTITY,
    CONF_SPREAD_THRESHOLD,
    CONF_TEMPERATURE_ENTITY,
    CONF_TRAINING_DAYS,
    DEFAULT_BACKUP_RESERVE,
    DEFAULT_CHARGE_DERATING,
    DEFAULT_DERATING_CURVE,
    DEFAULT_DERATING_USE_LEARNED,
    DEFAULT_DISCHARGE_MODE,
    DEFAULT_DRY_RUN,
    DEFAULT_EFFICIENCY,
    DEFAULT_EV_BATTERY_POLICY,
    DEFAULT_EV_SOURCE,
    DEFAULT_EV_THRESHOLD_W,
    DEFAULT_FEED_IN_TARIFF,
    DEFAULT_MAX_SOC,
    DEFAULT_MIN_SOC,
    DEFAULT_PRICE_OFFSET,
    DEFAULT_RESERVE_BLOCK_DISCHARGE,
    DEFAULT_RESERVE_REFILL_HOURS,
    DEFAULT_SPREAD_THRESHOLD,
    DEFAULT_TRAINING_DAYS,
    DERATING_ACTION_ADOPT,
    DERATING_ACTION_KEEP,
    DERATING_ACTION_RESET,
    DERATING_CURVE_KEYS,
    DISCHARGE_MODE_EXPORT,
    DISCHARGE_MODE_SELF_CONSUMPTION,
    DOMAIN,
    EV_POLICY_ALLOW,
    EV_POLICY_BLOCK,
    EV_POLICY_EXTERNAL,
    EV_SOURCE_EVCC,
    EV_SOURCE_NONE,
)
from .currency import (
    DEFAULT_CURRENCY,
    currency_from_attrs,
    hass_currency,
    price_field_max,
    scaled,
)
from .evcc import EvccError, async_fetch_state, normalize_url
from .forecast.charge_chart import derating_image_markdown
from .forecast.charge_rate import ChargeRateModel, curve_from_percentages, is_non_decreasing
from .price_adapters import detect_adapter
from .pv_sources import async_energy_dashboard_forecast_entries, async_solar_forecast_entries

_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "input_number", "number"])
)
_SCRIPT = selector.EntitySelector(selector.EntitySelectorConfig(domain="script"))
# No device-class filter: Modbus and template battery sensors often carry
# none, and the filter would hide exactly them. The unit is read at runtime.
_BATTERY_TEMPERATURE = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
# Same reasoning: wallbox power sensors from Modbus, MQTT or templates often
# carry no device class. W or kW is read from the unit at runtime.
_EV_POWER = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", multiple=True))
# Whatever tells that another controller has the battery right now: a binary
# sensor, a helper, a switch - or evcc's battery mode code sensor, which reads
# hold or charge while evcc steers the battery.
_EXTERNAL_CONTROL = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean", "switch", "sensor"])
)

# evcc's Home Assistant integration names its entities like this; they only
# pre-fill the EV step, nothing depends on evcc being installed. The mode
# sensor is the "[CODE]" one (disabled by default): its sibling
# sensor.evcc_battery_mode_value is translated and cannot be matched.
EVCC_BATTERY_MODE_ENTITY = "sensor.evcc_battery_mode"
EVCC_DOMAIN = "evcc_intg"
EVCC_CHARGE_POWER_SUFFIX = "_charge_power"


def _percent_slider() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0, max=100, step=5, unit_of_measurement="%", mode="slider"
        )
    )


def _price_number(currency: str, *, signed: bool = False) -> selector.NumberSelector:
    """A per-kWh field in `currency`, sized to it: 1 EUR is about 11 SEK."""
    limit = price_field_max(currency)
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=-limit if signed else 0,
            max=limit,
            step=0.001,
            unit_of_measurement=f"{currency}/kWh",
            mode="box",
        )
    )


def _sugg(value: Any) -> dict[str, Any]:
    return {"suggested_value": value}


# --- step schemas (shared between config flow and options flow) -------------


def schema_prices(d: dict[str, Any], currency: str = DEFAULT_CURRENCY) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PRICE_ENTITY, description=_sugg(d.get(CONF_PRICE_ENTITY))): _ENTITY,
            vol.Required(
                CONF_PRICE_OFFSET,
                default=d.get(CONF_PRICE_OFFSET, scaled(DEFAULT_PRICE_OFFSET, currency)),
            ): _price_number(currency, signed=True),
            vol.Required(
                CONF_FEED_IN_TARIFF,
                default=d.get(CONF_FEED_IN_TARIFF, scaled(DEFAULT_FEED_IN_TARIFF, currency)),
            ): _price_number(currency),
            vol.Optional(
                CONF_EXPORT_PRICE_ENTITY, description=_sugg(d.get(CONF_EXPORT_PRICE_ENTITY))
            ): _ENTITY,
        }
    )


def schema_battery(d: dict[str, Any]) -> vol.Schema:
    def num(minimum, maximum, step, unit=None):
        return selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=minimum, max=maximum, step=step, unit_of_measurement=unit, mode="box"
            )
        )

    return vol.Schema(
        {
            vol.Required(CONF_SOC_ENTITY, description=_sugg(d.get(CONF_SOC_ENTITY))): _ENTITY,
            vol.Required(CONF_CAPACITY_KWH, default=d.get(CONF_CAPACITY_KWH, 10.0)): num(
                1, 200, 0.1, "kWh"
            ),
            vol.Required(
                CONF_MAX_CHARGE_POWER_W, default=d.get(CONF_MAX_CHARGE_POWER_W, 5000)
            ): num(100, 50000, 100, "W"),
            vol.Required(
                CONF_MAX_DISCHARGE_POWER_W,
                default=d.get(CONF_MAX_DISCHARGE_POWER_W, 5000),
            ): num(100, 50000, 100, "W"),
            vol.Required(CONF_MIN_SOC, default=d.get(CONF_MIN_SOC, DEFAULT_MIN_SOC)): num(
                0, 100, 1, "%"
            ),
            vol.Required(CONF_MAX_SOC, default=d.get(CONF_MAX_SOC, DEFAULT_MAX_SOC)): num(
                0, 100, 1, "%"
            ),
            vol.Required(CONF_EFFICIENCY, default=d.get(CONF_EFFICIENCY, DEFAULT_EFFICIENCY)): num(
                50, 100, 1, "%"
            ),
            vol.Optional(
                CONF_BATTERY_CHARGE_ENERGY_ENTITY,
                description=_sugg(d.get(CONF_BATTERY_CHARGE_ENERGY_ENTITY)),
            ): _ENTITY,
            vol.Optional(
                CONF_BATTERY_DISCHARGE_ENERGY_ENTITY,
                description=_sugg(d.get(CONF_BATTERY_DISCHARGE_ENERGY_ENTITY)),
            ): _ENTITY,
        }
    )


def schema_control(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_SCRIPT_CHARGE, description=_sugg(d.get(CONF_SCRIPT_CHARGE))): _SCRIPT,
            vol.Required(CONF_SCRIPT_IDLE, description=_sugg(d.get(CONF_SCRIPT_IDLE))): _SCRIPT,
            vol.Required(CONF_SCRIPT_AUTO, description=_sugg(d.get(CONF_SCRIPT_AUTO))): _SCRIPT,
            vol.Optional(CONF_SCRIPT_EXPORT, description=_sugg(d.get(CONF_SCRIPT_EXPORT))): _SCRIPT,
        }
    )


def schema_consumption(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_CONSUMPTION_ENTITY, description=_sugg(d.get(CONF_CONSUMPTION_ENTITY))
            ): _ENTITY,
            vol.Optional(
                CONF_TEMPERATURE_ENTITY, description=_sugg(d.get(CONF_TEMPERATURE_ENTITY))
            ): _ENTITY,
            vol.Required(
                CONF_HAS_HEAT_PUMP, default=d.get(CONF_HAS_HEAT_PUMP, False)
            ): selector.BooleanSelector(),
        }
    )


def schema_pv(d: dict[str, Any], forecast_entries: dict[str, str] | None = None) -> vol.Schema:
    """The PV step; `forecast_entries` are the hourly-capable entries (id -> label).

    The hourly field only shows when there is something to pick, so an
    installation without a forecast integration sees the step it always saw.
    An entry that was picked once stays selectable after it disappeared -
    otherwise the stored value would fail validation and block the step.
    """
    choices = dict(forecast_entries or {})
    for entry_id in d.get(CONF_PV_FORECAST_ENTRIES) or []:
        choices.setdefault(entry_id, entry_id)
    hourly: dict[Any, Any] = {}
    if choices:
        hourly[
            vol.Optional(
                CONF_PV_FORECAST_ENTRIES, description=_sugg(d.get(CONF_PV_FORECAST_ENTRIES))
            )
        ] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[{"value": k, "label": v} for k, v in choices.items()],
                multiple=True,
                mode="dropdown",
            )
        )
    return vol.Schema(
        {
            **hourly,
            vol.Optional(
                CONF_PV_FORECAST_TODAY, description=_sugg(d.get(CONF_PV_FORECAST_TODAY))
            ): _ENTITY,
            vol.Optional(
                CONF_PV_FORECAST_TOMORROW,
                description=_sugg(d.get(CONF_PV_FORECAST_TOMORROW)),
            ): _ENTITY,
            vol.Optional(
                CONF_PV_POWER_ENTITY, description=_sugg(d.get(CONF_PV_POWER_ENTITY))
            ): _ENTITY,
        }
    )


def schema_tuning(d: dict[str, Any], currency: str = DEFAULT_CURRENCY) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_SPREAD_THRESHOLD,
                default=d.get(CONF_SPREAD_THRESHOLD, scaled(DEFAULT_SPREAD_THRESHOLD, currency)),
            ): _price_number(currency),
            vol.Required(
                CONF_DISCHARGE_MODE,
                default=d.get(CONF_DISCHARGE_MODE, DEFAULT_DISCHARGE_MODE),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[DISCHARGE_MODE_SELF_CONSUMPTION, DISCHARGE_MODE_EXPORT],
                    translation_key="discharge_mode",
                )
            ),
            vol.Required(
                CONF_TRAINING_DAYS,
                default=d.get(CONF_TRAINING_DAYS, DEFAULT_TRAINING_DAYS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=7, max=180, step=1, mode="box")
            ),
        }
    )


# The five sliders sit in one collapsible block of the cold-weather form.
SECTION_DERATING_CURVE = "derating_curve"


def schema_derating(d: dict[str, Any], *, sliders_open: bool | None = None) -> vol.Schema:
    """The cold-weather form.

    The sliders are a section of their own, because five of them fill a
    screen. It opens expanded while the option is still off - that is when
    they are set up - and collapsed afterwards, when the chart above shows
    them anyway. `sliders_open` overrides that, for the form shown right
    after an adoption changed them.
    """
    if sliders_open is None:
        sliders_open = not d.get(CONF_CHARGE_DERATING, DEFAULT_CHARGE_DERATING)
    fields: dict[Any, Any] = {
        vol.Required(
            CONF_CHARGE_DERATING, default=d.get(CONF_CHARGE_DERATING, DEFAULT_CHARGE_DERATING)
        ): selector.BooleanSelector(),
        vol.Optional(
            CONF_BATTERY_TEMPERATURE_ENTITY,
            description=_sugg(d.get(CONF_BATTERY_TEMPERATURE_ENTITY)),
        ): _BATTERY_TEMPERATURE,
    }
    fields[vol.Required(SECTION_DERATING_CURVE)] = section(
        vol.Schema(
            {
                vol.Required(key, default=d.get(key, default)): _percent_slider()
                for key, default in zip(DERATING_CURVE_KEYS, DEFAULT_DERATING_CURVE, strict=True)
            }
        ),
        {"collapsed": not sliders_open},
    )
    fields[
        vol.Required(
            CONF_DERATING_USE_LEARNED,
            default=d.get(CONF_DERATING_USE_LEARNED, DEFAULT_DERATING_USE_LEARNED),
        )
    ] = selector.BooleanSelector()
    # Always opens on "keep": an action is chosen once, never remembered.
    fields[vol.Required(CONF_DERATING_ACTION, default=DERATING_ACTION_KEEP)] = (
        selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[DERATING_ACTION_KEEP, DERATING_ACTION_ADOPT, DERATING_ACTION_RESET],
                translation_key="derating_action",
            )
        )
    )
    return vol.Schema(fields)


def derating_placeholders(
    model: ChargeRateModel | None, merged: dict[str, Any], temperature: float | None = None
) -> dict[str, str]:
    """What the cold-weather step shows besides its fields.

    `chart`: sliders, learned curve and observations as an inline image.
    `bands`: one Markdown line per learned temperature range, a dash while
    nothing is learned. `measured` / `limited`: how many charge slots were
    observed and in how many the battery took less than requested.
    `conflicts`: limited slots a colder slot contradicts; `flag` marks the
    sentence about them once the temperature no longer explains the limit.

    The sliders are the ones the dialog currently holds, saved or not, so the
    picture follows an adoption or an edit made a moment ago.
    """
    curve = curve_from_percentages(
        [
            float(merged.get(key, default))
            for key, default in zip(DERATING_CURVE_KEYS, DEFAULT_DERATING_CURVE, strict=True)
        ]
    )
    shown = ChargeRateModel.from_dict(model.to_dict() if model is not None else {}, curve)
    lines = [
        f"- {r.low:g}{'' if r.high == r.low else f'..{r.high:g}'} °C:"
        f" **{r.factor * 100:.0f} %** ({r.samples})"
        for r in shown.ranges()
    ]
    measured, limited = shown.counts()
    return {
        "chart": derating_image_markdown(shown, temperature),
        # Escaped: a bare hyphen is an empty Markdown list item.
        "bands": "\n".join(lines) or "\\-",
        "measured": str(measured),
        "limited": str(limited),
        "conflicts": str(shown.conflicts()),
        "flag": "" if shown.explained else "⚠️ ",
    }


def schema_reserve(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_BACKUP_RESERVE, default=d.get(CONF_BACKUP_RESERVE, DEFAULT_BACKUP_RESERVE)
            ): _percent_slider(),
            vol.Optional(
                CONF_BACKUP_RESERVE_ENTITY,
                description=_sugg(d.get(CONF_BACKUP_RESERVE_ENTITY)),
            ): _ENTITY,
            vol.Required(
                CONF_RESERVE_REFILL_HOURS,
                default=d.get(CONF_RESERVE_REFILL_HOURS, DEFAULT_RESERVE_REFILL_HOURS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=48, step=1, unit_of_measurement="h", mode="box"
                )
            ),
            vol.Required(
                CONF_RESERVE_BLOCK_DISCHARGE,
                default=d.get(CONF_RESERVE_BLOCK_DISCHARGE, DEFAULT_RESERVE_BLOCK_DISCHARGE),
            ): selector.BooleanSelector(),
        }
    )


def schema_ev(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_EV_POWER_ENTITIES, description=_sugg(d.get(CONF_EV_POWER_ENTITIES))
            ): _EV_POWER,
            vol.Required(
                CONF_EV_BATTERY_POLICY,
                default=d.get(CONF_EV_BATTERY_POLICY) or DEFAULT_EV_BATTERY_POLICY,
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[EV_POLICY_ALLOW, EV_POLICY_BLOCK, EV_POLICY_EXTERNAL],
                    translation_key="ev_battery_policy",
                )
            ),
            vol.Required(
                CONF_EV_THRESHOLD_W,
                default=d.get(CONF_EV_THRESHOLD_W) or DEFAULT_EV_THRESHOLD_W,
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=100, max=50000, step=100, unit_of_measurement="W", mode="box"
                )
            ),
            vol.Optional(
                CONF_EXTERNAL_CONTROL_ENTITY,
                description=_sugg(d.get(CONF_EXTERNAL_CONTROL_ENTITY)),
            ): _EXTERNAL_CONTROL,
            vol.Required(
                CONF_EV_SOURCE, default=d.get(CONF_EV_SOURCE) or DEFAULT_EV_SOURCE
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[EV_SOURCE_NONE, EV_SOURCE_EVCC], translation_key="ev_source"
                )
            ),
            vol.Optional(CONF_EVCC_URL, description=_sugg(d.get(CONF_EVCC_URL))): (
                selector.TextSelector(selector.TextSelectorConfig(type="url"))
            ),
            vol.Optional(
                CONF_GRID_IMPORT_LIMIT_W, description=_sugg(d.get(CONF_GRID_IMPORT_LIMIT_W))
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1000, max=100000, step=100, unit_of_measurement="W", mode="box"
                )
            ),
        }
    )


STEP_FIELDS: dict[str, list[str]] = {
    "prices": [
        CONF_PRICE_ENTITY,
        CONF_PRICE_OFFSET,
        CONF_FEED_IN_TARIFF,
        CONF_EXPORT_PRICE_ENTITY,
    ],
    "battery": [
        CONF_SOC_ENTITY,
        CONF_CAPACITY_KWH,
        CONF_MAX_CHARGE_POWER_W,
        CONF_MAX_DISCHARGE_POWER_W,
        CONF_MIN_SOC,
        CONF_MAX_SOC,
        CONF_EFFICIENCY,
        CONF_BATTERY_CHARGE_ENERGY_ENTITY,
        CONF_BATTERY_DISCHARGE_ENERGY_ENTITY,
    ],
    "control": [CONF_SCRIPT_CHARGE, CONF_SCRIPT_IDLE, CONF_SCRIPT_AUTO, CONF_SCRIPT_EXPORT],
    "consumption": [CONF_CONSUMPTION_ENTITY, CONF_TEMPERATURE_ENTITY, CONF_HAS_HEAT_PUMP],
    "pv": [
        CONF_PV_FORECAST_ENTRIES,
        CONF_PV_FORECAST_TODAY,
        CONF_PV_FORECAST_TOMORROW,
        CONF_PV_POWER_ENTITY,
    ],
    "tuning": [CONF_SPREAD_THRESHOLD, CONF_DISCHARGE_MODE, CONF_TRAINING_DAYS],
    "derating": [
        CONF_CHARGE_DERATING,
        CONF_BATTERY_TEMPERATURE_ENTITY,
        *DERATING_CURVE_KEYS,
        CONF_DERATING_USE_LEARNED,
    ],
    "reserve": [
        CONF_BACKUP_RESERVE,
        CONF_BACKUP_RESERVE_ENTITY,
        CONF_RESERVE_REFILL_HOURS,
        CONF_RESERVE_BLOCK_DISCHARGE,
    ],
    "ev": [
        CONF_EV_POWER_ENTITIES,
        CONF_EV_BATTERY_POLICY,
        CONF_EV_THRESHOLD_W,
        CONF_EXTERNAL_CONTROL_ENTITY,
        CONF_EV_SOURCE,
        CONF_EVCC_URL,
        CONF_GRID_IMPORT_LIMIT_W,
    ],
}


def _export_mode_is_reachable(merged: dict[str, Any]) -> bool:
    """False when export mode is selected but no slot could ever qualify.

    The optimizer only exports when the sell price beats the spread. With a
    fixed feed-in tariff the sell price is that tariff, so a tariff at or below
    the spread makes export mathematically impossible - and the setting looks
    active while doing nothing. A tariff of 0 means "sell at market price",
    which varies, so that case cannot be judged here. Neither can an export
    price entity, which replaces the tariff.
    """
    if merged.get(CONF_DISCHARGE_MODE) != DISCHARGE_MODE_EXPORT:
        return True
    if merged.get(CONF_EXPORT_PRICE_ENTITY):
        return True
    feed_in = float(merged.get(CONF_FEED_IN_TARIFF, DEFAULT_FEED_IN_TARIFF) or 0.0)
    if feed_in <= 0:
        return True
    spread = float(merged.get(CONF_SPREAD_THRESHOLD, DEFAULT_SPREAD_THRESHOLD) or 0.0)
    return feed_in > spread


def _export_script_is_configured(merged: dict[str, Any]) -> bool:
    """False when export mode is selected but no export script carries it.

    Every other action's script is required, this one is optional - it is only
    ever called in export mode. Without it the planner still schedules export
    slots, `_call_script` refuses them and the executor falls back to auto at
    every slot boundary, so the setting looks active while doing nothing.
    """
    if merged.get(CONF_DISCHARGE_MODE) != DISCHARGE_MODE_EXPORT:
        return True
    return bool(merged.get(CONF_SCRIPT_EXPORT))


def _derating_error(merged: dict[str, Any]) -> str | None:
    """Error key for the cold-weather section, or None."""
    values = [
        float(merged.get(key, default))
        for key, default in zip(DERATING_CURVE_KEYS, DEFAULT_DERATING_CURVE, strict=True)
    ]
    if not is_non_decreasing(values):
        return "derating_not_monotonic"
    if merged.get(CONF_CHARGE_DERATING) and not merged.get(CONF_BATTERY_TEMPERATURE_ENTITY):
        return "derating_needs_temperature"
    return None


def _ev_error(merged: dict[str, Any]) -> str | None:
    """Error key for the EV section, or None.

    Each policy names what it acts on; without it the setting would look
    active while doing nothing.
    """
    policy = merged.get(CONF_EV_BATTERY_POLICY) or DEFAULT_EV_BATTERY_POLICY
    if policy == EV_POLICY_BLOCK and not merged.get(CONF_EV_POWER_ENTITIES):
        return "ev_block_needs_power"
    if policy == EV_POLICY_EXTERNAL and not merged.get(CONF_EXTERNAL_CONTROL_ENTITY):
        return "ev_external_needs_entity"
    return None


def _evcc_suggestions(hass, current: dict[str, Any]) -> dict[str, Any]:
    """Pre-fill the EV step from evcc's entities while it is still empty.

    Only suggestions: an EV section the user has filled in once is left alone,
    and nothing breaks without evcc.
    """
    suggested = dict(current)
    # The URL on its own: a section filled in before planned sessions existed
    # still gets it offered.
    if not current.get(CONF_EVCC_URL):
        evcc_entries = hass.config_entries.async_entries(EVCC_DOMAIN)
        host = evcc_entries[0].data.get("host") if evcc_entries else None
        if host:
            suggested[CONF_EVCC_URL] = normalize_url(str(host))
    if any(
        current.get(key)
        for key in (CONF_EV_POWER_ENTITIES, CONF_EXTERNAL_CONTROL_ENTITY, CONF_EV_SOURCE)
    ):
        return suggested
    if suggested.get(CONF_EVCC_URL):
        suggested[CONF_EV_SOURCE] = EV_SOURCE_EVCC
    power = sorted(
        entity_id
        for entity_id in hass.states.async_entity_ids("sensor")
        if entity_id.startswith("sensor.evcc_") and entity_id.endswith(EVCC_CHARGE_POWER_SUFFIX)
    )
    if power:
        suggested[CONF_EV_POWER_ENTITIES] = power
    if hass.states.get(EVCC_BATTERY_MODE_ENTITY) is not None:
        suggested[CONF_EXTERNAL_CONTROL_ENTITY] = EVCC_BATTERY_MODE_ENTITY
        suggested[CONF_EV_BATTERY_POLICY] = EV_POLICY_EXTERNAL
    return suggested


def _currency_mismatch(hass, entity_id: str) -> dict[str, str] | None:
    """Placeholders for the currency warning, or None when nothing disagrees.

    Raised as a form error once per entity: submitting the same entity again
    goes on. A sensor can declare its currency wrongly, and that must not
    lock anyone out of the setup.
    """
    state = hass.states.get(entity_id)
    declared = currency_from_attrs(dict(state.attributes)) if state else None
    currency = hass_currency(hass)
    if declared is None or declared == currency:
        return None
    return {"sensor_currency": declared, "ha_currency": currency}


def _validate_price_entity(hass, entity_id: str) -> str | None:
    """Return an error key or None."""
    state = hass.states.get(entity_id)
    if state is None:
        return "entity_not_found"
    adapter = detect_adapter(dict(state.attributes))
    if adapter is None:
        return "unsupported_price_format"
    if not adapter.parse(dict(state.attributes), dt_util.now()):
        return "no_future_prices"
    return None


def _price_entity_errors(hass, user_input: dict[str, Any]) -> dict[str, str]:
    """Form errors for the price step's entities, each on its own field."""
    errors: dict[str, str] = {}
    for key in (CONF_PRICE_ENTITY, CONF_EXPORT_PRICE_ENTITY):
        entity_id = user_input.get(key)
        if entity_id and (error := _validate_price_entity(hass, entity_id)):
            errors[key] = error
    return errors


def _new_currency_mismatch(
    hass, user_input: dict[str, Any], confirmed: set[str]
) -> tuple[dict[str, str], dict[str, str]]:
    """Form errors and placeholders for a mismatch not shown yet, else empty.

    One entity at a time, because both messages would share the placeholders.
    What is returned counts as shown and is added to `confirmed`.
    """
    for key, field in (
        (CONF_PRICE_ENTITY, "base"),
        (CONF_EXPORT_PRICE_ENTITY, CONF_EXPORT_PRICE_ENTITY),
    ):
        entity_id = user_input.get(key)
        if not entity_id or entity_id in confirmed:
            continue
        if mismatch := _currency_mismatch(hass, entity_id):
            confirmed.add(entity_id)
            return {field: "currency_mismatch"}, mismatch
    return {}, {}


class SBPConfigFlow(ConfigFlow, domain=DOMAIN):
    """Multi-step setup: prices -> battery -> control -> consumption -> pv."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        # Price entities whose currency mismatch was shown once already.
        self._currency_confirmed: set[str] = set()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: price source."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            errors = _price_entity_errors(self.hass, user_input)
            if not errors:
                errors, placeholders = _new_currency_mismatch(
                    self.hass, user_input, self._currency_confirmed
                )
            if not errors:
                self._data.update(user_input)
                return await self.async_step_battery()
        return self.async_show_form(
            step_id="user",
            data_schema=schema_prices(
                {**self._data, **(user_input or {})}, hass_currency(self.hass)
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_MIN_SOC] >= user_input[CONF_MAX_SOC]:
                errors["base"] = "soc_range_invalid"
            else:
                # One battery, one plan: two entries steering the same
                # inverter would fight each other slot by slot.
                await self.async_set_unique_id(user_input[CONF_SOC_ENTITY])
                self._abort_if_unique_id_configured()
                self._data.update(user_input)
                return await self.async_step_control()
        return self.async_show_form(
            step_id="battery", data_schema=schema_battery(self._data), errors=errors
        )

    async def async_step_control(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_consumption()
        return self.async_show_form(step_id="control", data_schema=schema_control(self._data))

    async def async_step_consumption(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_pv()
        return self.async_show_form(
            step_id="consumption", data_schema=schema_consumption(self._data)
        )

    async def async_step_pv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(
                title="Smart Battery Pilot",
                data=self._data,
                options={
                    CONF_SPREAD_THRESHOLD: scaled(
                        DEFAULT_SPREAD_THRESHOLD, hass_currency(self.hass)
                    ),
                    CONF_DISCHARGE_MODE: DEFAULT_DISCHARGE_MODE,
                    CONF_DRY_RUN: DEFAULT_DRY_RUN,
                    CONF_TRAINING_DAYS: DEFAULT_TRAINING_DAYS,
                },
            )
        entries = await async_solar_forecast_entries(self.hass)
        # A new setup starts from what the Energy dashboard already uses; the
        # user sees the selection and can clear it. Never done for existing
        # entries: their planning must not change behind their back.
        suggested = {
            **self._data,
            CONF_PV_FORECAST_ENTRIES: [
                e for e in await async_energy_dashboard_forecast_entries(self.hass) if e in entries
            ]
            or None,
        }
        return self.async_show_form(step_id="pv", data_schema=schema_pv(suggested, entries))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SBPOptionsFlow:
        return SBPOptionsFlow(config_entry)


class SBPOptionsFlow(OptionsFlow):
    """Reconfigure every input (entities, scripts, tuning) after setup.

    Section steps return to the main menu and collect changes in _pending;
    only the 'apply' menu entry persists them (create_entry reloads the
    integration once, not per section).
    """

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._pending: dict[str, Any] = {}
        # "Discard what was learned" was chosen; carried out on apply, like
        # every other change in this dialog.
        self._reset_charge_rate = False
        # Price entities whose currency mismatch was shown once already.
        self._currency_confirmed: set[str] = set()
        # Our own name on purpose. Home Assistant 2024.11 never sets
        # `config_entry` on an options flow, and current cores refuse any
        # assignment to it - so the entry travels in through the constructor.
        self._entry = config_entry

    @property
    def _merged(self) -> dict[str, Any]:
        return {**self._entry.data, **self._entry.options, **self._pending}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "tuning",
                "prices",
                "battery",
                "control",
                "consumption",
                "pv",
                "derating",
                "reserve",
                "ev",
                "apply",
            ],
        )

    def _would_be(self, step: str, user_input: dict[str, Any]) -> dict[str, Any]:
        """The whole configuration as this step would leave it.

        Cross-step checks have to see an optional field the user just cleared
        as cleared, not as whatever the entry still holds - so the step's
        fields are mapped the same way `_save_step` stores them.
        """
        return {**self._merged, **self._step_values(step, user_input)}

    @staticmethod
    def _step_values(step: str, user_input: dict[str, Any]) -> dict[str, Any]:
        """The step's fields, absent optional ones as None ("removed")."""
        return {key: user_input.get(key) for key in STEP_FIELDS[step]}

    async def _save_step(self, step: str, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Stash the step's fields (absent optional fields -> None), back to menu."""
        self._pending.update(self._step_values(step, user_input))
        return await self.async_step_init()

    def _coordinator(self) -> Any | None:
        """The running coordinator, or None while the entry is not loaded."""
        runtime = getattr(self._entry, "runtime_data", None)
        return getattr(runtime, "coordinator", None)

    async def async_step_apply(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        coordinator = self._coordinator()
        if self._reset_charge_rate and coordinator is not None:
            # Before the entry is created: that reloads the integration, and
            # the new coordinator reads its observations back from the store.
            await coordinator.async_reset_charge_observations()
        return self.async_create_entry(data={**self._entry.options, **self._pending})

    async def async_step_prices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        shown = self._merged
        if user_input is not None:
            shown = self._would_be("prices", user_input)
            errors = _price_entity_errors(self.hass, user_input)
            if not errors and not _export_mode_is_reachable(shown):
                errors["base"] = "export_spread_unreachable"
            if not errors:
                errors, placeholders = _new_currency_mismatch(
                    self.hass, user_input, self._currency_confirmed
                )
            if not errors:
                return await self._save_step("prices", user_input)
        return self.async_show_form(
            step_id="prices",
            # As submitted: a cleared export price entity stays cleared.
            data_schema=schema_prices(shown, hass_currency(self.hass)),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_MIN_SOC] >= user_input[CONF_MAX_SOC]:
                errors["base"] = "soc_range_invalid"
            else:
                return await self._save_step("battery", user_input)
        return self.async_show_form(
            step_id="battery", data_schema=schema_battery(self._merged), errors=errors
        )

    async def async_step_control(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _export_script_is_configured(self._would_be("control", user_input)):
                errors["base"] = "export_script_missing"
            else:
                return await self._save_step("control", user_input)
        return self.async_show_form(
            step_id="control", data_schema=schema_control(self._merged), errors=errors
        )

    async def async_step_consumption(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self._save_step("consumption", user_input)
        return self.async_show_form(
            step_id="consumption", data_schema=schema_consumption(self._merged)
        )

    async def async_step_pv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._save_step("pv", user_input)
        entries = await async_solar_forecast_entries(self.hass)
        return self.async_show_form(step_id="pv", data_schema=schema_pv(self._merged, entries))

    async def async_step_derating(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        coordinator = self._coordinator()
        model: ChargeRateModel | None = getattr(coordinator, "charge_model", None)
        adopted = None
        if user_input is not None:
            # The sliders arrive nested in their section; everything below,
            # and the stored options, know them as plain fields.
            user_input = {
                **{k: v for k, v in user_input.items() if k != SECTION_DERATING_CURVE},
                **user_input.get(SECTION_DERATING_CURVE, {}),
            }
            action = user_input.get(CONF_DERATING_ACTION, DERATING_ACTION_KEEP)
            if action == DERATING_ACTION_ADOPT:
                adopted = model.adopted_percentages() if model is not None else None
                if adopted is None:
                    errors["base"] = "derating_nothing_learned"
                else:
                    user_input = {
                        **user_input,
                        **dict(zip(DERATING_CURVE_KEYS, adopted, strict=True)),
                    }
            error = errors.get("base") or _derating_error(self._would_be("derating", user_input))
            if error:
                errors["base"] = error
            elif adopted is not None:
                # Back to the form rather than the menu: the sliders now show
                # what was adopted, and can still be adjusted before saving.
                self._pending.update(self._step_values("derating", user_input))
            else:
                self._reset_charge_rate = action == DERATING_ACTION_RESET
                return await self._save_step("derating", user_input)
        return self.async_show_form(
            step_id="derating",
            # After an adoption (or a refused one) the sliders are what the
            # user came back to look at.
            data_schema=schema_derating(
                self._merged,
                sliders_open=True if adopted is not None or errors else None,
            ),
            errors=errors,
            description_placeholders=derating_placeholders(
                model, self._merged, coordinator.charge_factor()[2] if coordinator else None
            ),
        )

    async def async_step_reserve(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self._save_step("reserve", user_input)
        return self.async_show_form(step_id="reserve", data_schema=schema_reserve(self._merged))

    async def async_step_tuning(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            merged = self._would_be("tuning", user_input)
            if not _export_mode_is_reachable(merged):
                errors["base"] = "export_spread_unreachable"
            elif not _export_script_is_configured(merged):
                errors["base"] = "export_script_missing"
            else:
                return await self._save_step("tuning", user_input)
        return self.async_show_form(
            step_id="tuning",
            data_schema=schema_tuning(self._merged, hass_currency(self.hass)),
            errors=errors,
        )

    async def async_step_ev(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = _ev_error(self._would_be("ev", user_input))
            if error is None and user_input.get(CONF_EV_SOURCE) == EV_SOURCE_EVCC:
                error = await self._evcc_error(user_input.get(CONF_EVCC_URL))
            if error:
                errors["base"] = error
            else:
                if user_input.get(CONF_EVCC_URL):
                    user_input = {
                        **user_input,
                        CONF_EVCC_URL: normalize_url(user_input[CONF_EVCC_URL]),
                    }
                return await self._save_step("ev", user_input)
        return self.async_show_form(
            step_id="ev",
            data_schema=schema_ev(_evcc_suggestions(self.hass, self._merged)),
            errors=errors,
        )

    async def _evcc_error(self, url: str | None) -> str | None:
        """Error key when evcc cannot be read at `url`, or None."""
        if not url:
            return "evcc_url_required"
        try:
            await async_fetch_state(self.hass, normalize_url(url))
        except EvccError:
            return "evcc_unreachable"
        return None
