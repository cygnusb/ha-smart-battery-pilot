"""Config and options flow: the whole user-facing setup path.

The options flow writes *every* field of a section - including keys the config
flow put in `entry.data` - into `entry.options`, which is why the integration
carries a unique-id repair on startup. That coupling is the part worth
pinning down.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

from homeassistant.config_entries import AbortFlow, ConfigEntry
import pytest

from smart_battery_pilot import config_flow as cf
from smart_battery_pilot.const import (
    CONF_BACKUP_RESERVE,
    CONF_BACKUP_RESERVE_ENTITY,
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
    DEFAULT_DERATING_CURVE,
    DEFAULT_TRAINING_DAYS,
    DERATING_ACTION_ADOPT,
    DERATING_ACTION_KEEP,
    DERATING_ACTION_RESET,
    DERATING_CURVE_KEYS,
    DISCHARGE_MODE_EXPORT,
    DISCHARGE_MODE_SELF_CONSUMPTION,
    EV_POLICY_ALLOW,
    EV_POLICY_BLOCK,
    EV_POLICY_EXTERNAL,
    EV_SOURCE_EVCC,
    EV_SOURCE_NONE,
)

TZ = timezone(timedelta(hours=1))


class _States:
    def __init__(self) -> None:
        self._data: dict = {}

    def get(self, entity_id):
        return self._data.get(entity_id)

    def set(self, entity_id, attributes, state="0.30"):
        self._data[entity_id] = SimpleNamespace(state=state, attributes=attributes)

    def async_entity_ids(self, domain=None):
        return [e for e in self._data if domain is None or e.startswith(f"{domain}.")]


class _ConfigEntries:
    def __init__(self, entries=None) -> None:
        self._entries = list(entries or [])

    def async_entries(self, domain=None):
        return list(self._entries)


class _FakeHass:
    def __init__(self, entries=None, currency="EUR") -> None:
        self.states = _States()
        self.config_entries = _ConfigEntries(entries)
        self.config = SimpleNamespace(currency=currency)


def _hourly_price_attrs() -> dict:
    """A price curve that is always in the future, whenever the test runs."""
    now = datetime.now(TZ)
    return {
        "prices": [
            {
                "start_time": (now + timedelta(hours=i)).isoformat(),
                "end_time": (now + timedelta(hours=i + 1)).isoformat(),
                "marketprice": 100.0 + i,
            }
            for i in range(24)
        ]
    }


def _flow(hass) -> cf.SBPConfigFlow:
    flow = cf.SBPConfigFlow()
    flow.hass = hass
    return flow


def _run(coro):
    return asyncio.run(coro)


BATTERY_INPUT = {
    CONF_SOC_ENTITY: "sensor.soc",
    CONF_CAPACITY_KWH: 12.8,
    CONF_MAX_CHARGE_POWER_W: 5000,
    CONF_MAX_DISCHARGE_POWER_W: 5000,
    CONF_MIN_SOC: 10,
    CONF_MAX_SOC: 95,
    CONF_EFFICIENCY: 90,
}
CONTROL_INPUT = {
    CONF_SCRIPT_CHARGE: "script.charge",
    CONF_SCRIPT_IDLE: "script.idle",
    CONF_SCRIPT_AUTO: "script.auto",
}


# --- price validation --------------------------------------------------------


def test_a_missing_price_entity_is_rejected():
    hass = _FakeHass()
    result = _run(_flow(hass).async_step_user({CONF_PRICE_ENTITY: "sensor.nope"}))
    assert result["type"] == "form"
    assert result["errors"] == {CONF_PRICE_ENTITY: "entity_not_found"}


def test_an_unparseable_price_entity_is_rejected():
    hass = _FakeHass()
    hass.states.set("sensor.price", {"totally": "unknown"})
    result = _run(_flow(hass).async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))
    assert result["errors"] == {CONF_PRICE_ENTITY: "unsupported_price_format"}


def test_a_price_entity_with_only_past_slots_is_rejected():
    hass = _FakeHass()
    past = datetime.now(TZ) - timedelta(days=2)
    hass.states.set(
        "sensor.price",
        {
            "prices": [
                {
                    "start_time": (past + timedelta(hours=i)).isoformat(),
                    "end_time": (past + timedelta(hours=i + 1)).isoformat(),
                    "marketprice": 100.0,
                }
                for i in range(24)
            ]
        },
    )
    result = _run(_flow(hass).async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))
    assert result["errors"] == {CONF_PRICE_ENTITY: "no_future_prices"}


# --- the happy path ----------------------------------------------------------


def test_the_full_setup_walks_every_step_and_starts_safe():
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)

    assert (
        _run(
            flow.async_step_user(
                {
                    CONF_PRICE_ENTITY: "sensor.price",
                    CONF_PRICE_OFFSET: 0.15,
                    CONF_FEED_IN_TARIFF: 0.08,
                }
            )
        )["step_id"]
        == "battery"
    )
    assert _run(flow.async_step_battery(dict(BATTERY_INPUT)))["step_id"] == "control"
    assert _run(flow.async_step_control(dict(CONTROL_INPUT)))["step_id"] == "consumption"
    assert (
        _run(
            flow.async_step_consumption(
                {CONF_CONSUMPTION_ENTITY: "sensor.load", CONF_HAS_HEAT_PUMP: False}
            )
        )["step_id"]
        == "pv"
    )

    entry = _run(flow.async_step_pv({CONF_PV_FORECAST_TODAY: "sensor.pv"}))
    assert entry["type"] == "create_entry"
    assert entry["data"][CONF_PRICE_ENTITY] == "sensor.price"
    assert entry["data"][CONF_SOC_ENTITY] == "sensor.soc"
    assert entry["data"][CONF_PV_FORECAST_TODAY] == "sensor.pv"
    # Shipped safe: disabled is the switch default, dry-run is an option.
    assert entry["options"][CONF_DRY_RUN] is True
    assert entry["options"][CONF_DISCHARGE_MODE] == DISCHARGE_MODE_SELF_CONSUMPTION


def test_the_unique_id_tracks_the_steered_battery():
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)
    _run(flow.async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))
    _run(flow.async_step_battery(dict(BATTERY_INPUT)))
    assert flow.unique_id == "sensor.soc"


def test_a_second_entry_for_the_same_battery_aborts():
    """Two entries steering one inverter would fight slot by slot."""
    existing = ConfigEntry(data={}, entry_id="first", unique_id="sensor.soc")
    hass = _FakeHass(entries=[existing])
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)
    _run(flow.async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))

    with pytest.raises(AbortFlow) as err:
        _run(flow.async_step_battery(dict(BATTERY_INPUT)))
    assert err.value.reason == "already_configured"


def test_a_different_battery_does_not_abort():
    existing = ConfigEntry(data={}, entry_id="first", unique_id="sensor.other_soc")
    hass = _FakeHass(entries=[existing])
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)
    _run(flow.async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))
    assert _run(flow.async_step_battery(dict(BATTERY_INPUT)))["step_id"] == "control"


@pytest.mark.parametrize(("min_soc", "max_soc"), [(95, 10), (50, 50)])
def test_an_inverted_soc_window_is_rejected(min_soc, max_soc):
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)
    _run(flow.async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))

    result = _run(
        flow.async_step_battery({**BATTERY_INPUT, CONF_MIN_SOC: min_soc, CONF_MAX_SOC: max_soc})
    )
    assert result["errors"] == {"base": "soc_range_invalid"}


# --- options flow ------------------------------------------------------------


def _options_flow(hass, entry) -> cf.SBPOptionsFlow:
    """Built the way Home Assistant builds it: through the config flow's hook.

    Home Assistant 2024.11 - the oldest supported core - never sets
    `config_entry` on an options flow, and current cores refuse to let it be
    set. The flow therefore has to carry the entry it was created for; a
    helper that assigned `config_entry` here hid that the options dialog
    crashed on 2024.11.
    """
    flow = cf.SBPConfigFlow.async_get_options_flow(entry)
    flow.hass = hass
    return flow


def _entry(**options) -> ConfigEntry:
    return ConfigEntry(
        data={
            CONF_PRICE_ENTITY: "sensor.price",
            CONF_SOC_ENTITY: "sensor.soc",
            CONF_FEED_IN_TARIFF: 0.08,
            **BATTERY_INPUT,
            **CONTROL_INPUT,
            CONF_SCRIPT_EXPORT: "script.export",
            CONF_CONSUMPTION_ENTITY: "sensor.load",
        },
        options={
            CONF_SPREAD_THRESHOLD: 0.20,
            CONF_DISCHARGE_MODE: DISCHARGE_MODE_SELF_CONSUMPTION,
            CONF_DRY_RUN: True,
            CONF_TRAINING_DAYS: DEFAULT_TRAINING_DAYS,
            **options,
        },
    )


def test_sections_only_persist_once_apply_is_chosen():
    """A reload per edited section would bounce the inverter repeatedly."""
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())

    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.05,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_SELF_CONSUMPTION,
                CONF_TRAINING_DAYS: 30,
            }
        )
    )
    assert result["type"] == "menu"
    assert flow._entry.options[CONF_SPREAD_THRESHOLD] == 0.20

    applied = _run(flow.async_step_apply())
    assert applied["type"] == "create_entry"
    assert applied["data"][CONF_SPREAD_THRESHOLD] == 0.05
    assert applied["data"][CONF_TRAINING_DAYS] == 30


def test_apply_keeps_options_the_menu_never_offers():
    """dry_run has no form field; it must survive an options edit."""
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.05,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_SELF_CONSUMPTION,
                CONF_TRAINING_DAYS: 30,
            }
        )
    )
    assert _run(flow.async_step_apply())["data"][CONF_DRY_RUN] is True


def test_clearing_an_optional_entity_really_clears_it():
    """An absent optional field means "removed", not "unchanged"."""
    hass = _FakeHass()
    entry = _entry()
    entry.data[CONF_TEMPERATURE_ENTITY] = "sensor.outside"
    flow = _options_flow(hass, entry)

    _run(
        flow.async_step_consumption(
            {CONF_CONSUMPTION_ENTITY: "sensor.load", CONF_HAS_HEAT_PUMP: False}
        )
    )
    assert _run(flow.async_step_apply())["data"][CONF_TEMPERATURE_ENTITY] is None


def test_a_changed_soc_entity_lands_in_options_not_data():
    """This is what makes the unique-id repair on startup necessary."""
    hass = _FakeHass()
    entry = _entry()
    flow = _options_flow(hass, entry)

    _run(flow.async_step_battery({**BATTERY_INPUT, CONF_SOC_ENTITY: "sensor.new_soc"}))
    applied = _run(flow.async_step_apply())

    assert applied["data"][CONF_SOC_ENTITY] == "sensor.new_soc"
    assert entry.data[CONF_SOC_ENTITY] == "sensor.soc"


def test_options_battery_step_validates_the_soc_window():
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    result = _run(flow.async_step_battery({**BATTERY_INPUT, CONF_MIN_SOC: 90, CONF_MAX_SOC: 20}))
    assert result["errors"] == {"base": "soc_range_invalid"}


def test_options_price_step_revalidates_the_entity():
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    result = _run(flow.async_step_prices({CONF_PRICE_ENTITY: "sensor.gone"}))
    assert result["errors"] == {CONF_PRICE_ENTITY: "entity_not_found"}


# --- export mode that could never fire ---------------------------------------


def test_export_mode_below_the_spread_is_refused():
    """Feed-in at or under the spread means no slot can ever qualify."""
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.20,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
                CONF_TRAINING_DAYS: 60,
            }
        )
    )
    assert result["errors"] == {"base": "export_spread_unreachable"}


def test_export_mode_above_the_spread_is_accepted():
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.05,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
                CONF_TRAINING_DAYS: 60,
            }
        )
    )
    assert result["type"] == "menu"


def test_market_price_export_is_never_refused():
    """Feed-in 0 means "sell at market price", which varies - cannot be judged."""
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    flow._pending[CONF_FEED_IN_TARIFF] = 0.0
    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.30,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
                CONF_TRAINING_DAYS: 60,
            }
        )
    )
    assert result["type"] == "menu"


def test_lowering_the_feed_in_under_an_active_export_mode_is_refused():
    """The other half of the pair: the tariff lives in the prices step."""
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _options_flow(hass, _entry(**{CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT}))
    result = _run(
        flow.async_step_prices(
            {CONF_PRICE_ENTITY: "sensor.price", CONF_PRICE_OFFSET: 0.0, CONF_FEED_IN_TARIFF: 0.10}
        )
    )
    assert result["errors"] == {"base": "export_spread_unreachable"}


# --- export mode without the script that carries it --------------------------


def _export_entry(**options) -> ConfigEntry:
    """An entry in export mode whose export script was never configured."""
    entry = _entry(**{CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT, **options})
    del entry.data[CONF_SCRIPT_EXPORT]
    return entry


def test_export_mode_without_an_export_script_is_refused():
    """Export mode is the one action whose script is optional everywhere else.

    Without it the planner still schedules export slots, the executor logs
    "no export script configured" at every slot boundary and falls back to
    auto mode - so the setting looks active while doing nothing at all.
    """
    hass = _FakeHass()
    flow = _options_flow(hass, _export_entry())
    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.05,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
                CONF_TRAINING_DAYS: 60,
            }
        )
    )
    assert result["errors"] == {"base": "export_script_missing"}


def test_an_export_script_staged_in_the_same_session_satisfies_the_check():
    """Sections are collected before they are applied; the check sees them."""
    hass = _FakeHass()
    flow = _options_flow(hass, _export_entry())
    _run(flow.async_step_control({**CONTROL_INPUT, CONF_SCRIPT_EXPORT: "script.export"}))
    result = _run(
        flow.async_step_tuning(
            {
                CONF_SPREAD_THRESHOLD: 0.05,
                CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
                CONF_TRAINING_DAYS: 60,
            }
        )
    )
    assert result["type"] == "menu"


def test_clearing_the_export_script_under_an_active_export_mode_is_refused():
    """The other half of the pair: the script lives in the control step."""
    hass = _FakeHass()
    flow = _options_flow(hass, _entry(**{CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT}))
    result = _run(flow.async_step_control(dict(CONTROL_INPUT)))
    assert result["errors"] == {"base": "export_script_missing"}


def test_the_export_script_stays_optional_in_self_consumption_mode():
    hass = _FakeHass()
    flow = _options_flow(hass, _entry())
    result = _run(flow.async_step_control(dict(CONTROL_INPUT)))
    assert result["type"] == "menu"
    assert _run(flow.async_step_apply())["data"][CONF_SCRIPT_EXPORT] is None


# --- cold-weather charging ------------------------------------------------------


def _derating_defaults(schema):
    """Default of every field of the cold-weather form, sliders included."""
    markers = list(schema.schema)
    markers += list(schema.schema[cf.SECTION_DERATING_CURVE].schema.schema)
    return {str(m): m.default() for m in markers if callable(getattr(m, "default", None))}


def _derating_input(enabled=True, entity="sensor.battery_temp", values=DEFAULT_DERATING_CURVE):
    data = {CONF_CHARGE_DERATING: enabled, **dict(zip(DERATING_CURVE_KEYS, values, strict=True))}
    if entity:
        data[CONF_BATTERY_TEMPERATURE_ENTITY] = entity
    return data


def test_the_derating_section_is_in_the_options_menu_only():
    flow = _options_flow(_FakeHass(), _entry())
    menu = _run(flow.async_step_init())
    assert "derating" in menu["menu_options"]
    assert menu["menu_options"][-1] == "apply"
    assert not hasattr(cf.SBPConfigFlow, "async_step_derating")


def test_the_derating_defaults_are_off_and_the_generic_lfp_curve():
    defaults = _derating_defaults(cf.schema_derating({}))
    assert defaults[CONF_CHARGE_DERATING] is False
    assert [defaults[k] for k in DERATING_CURVE_KEYS] == [10, 20, 50, 80, 100]


def test_a_valid_derating_section_is_saved_on_apply():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_derating(_derating_input(values=(10, 30, 60, 90, 100))))
    assert result["type"] == "menu"
    applied = _run(flow.async_step_apply())
    assert applied["data"][CONF_CHARGE_DERATING] is True
    assert applied["data"][CONF_BATTERY_TEMPERATURE_ENTITY] == "sensor.battery_temp"
    assert applied["data"]["derating_5c"] == 30


def test_falling_derating_values_are_refused():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_derating(_derating_input(values=(10, 50, 40, 80, 100))))
    assert result["type"] == "form"
    assert result["errors"] == {"base": "derating_not_monotonic"}


def test_derating_without_a_temperature_entity_is_refused():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_derating(_derating_input(entity=None)))
    assert result["errors"] == {"base": "derating_needs_temperature"}


def test_switched_off_derating_needs_no_temperature_entity():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_derating(_derating_input(enabled=False, entity=None)))
    assert result["type"] == "menu"


def test_a_battery_temperature_without_device_class_can_be_picked():
    """Modbus and template sensors often carry no device class; filtering on it
    would hide exactly the battery sensors this option needs."""
    [selector] = [
        value
        for marker, value in cf.schema_derating({}).schema.items()
        if str(marker) == CONF_BATTERY_TEMPERATURE_ENTITY
    ]
    assert "device_class" not in selector.config
    assert selector.config["domain"] == "sensor"


# --- backup reserve -------------------------------------------------------------


class _FakeCoordinator:
    """Just what the derating step and apply touch."""

    def __init__(self, samples=()):
        from smart_battery_pilot.forecast.charge_rate import (
            ChargeRateModel,
            curve_from_percentages,
        )

        self.charge_model = ChargeRateModel(curve_from_percentages(DEFAULT_DERATING_CURVE))
        for sample in samples:
            self.charge_model.add_sample(sample)
        self.resets = 0

    def charge_factor(self):
        return (1.0, "off", None)

    async def async_reset_charge_observations(self):
        self.resets += 1
        self.charge_model.clear()


def _learned_samples(count=6, temperature=12.0, ratio=0.74):
    from smart_battery_pilot.forecast.charge_rate import ChargeSample

    at = datetime(2026, 1, 10, 3, 0, tzinfo=UTC)
    return [ChargeSample(temperature, ratio, True, at) for _ in range(count)]


def _entry_with_coordinator(coordinator, **options) -> ConfigEntry:
    entry = _entry(**options)
    entry.runtime_data = SimpleNamespace(coordinator=coordinator)
    return entry


def test_the_derating_form_shows_what_was_learned():
    from smart_battery_pilot.forecast.charge_rate import ChargeSample

    at = datetime(2026, 1, 10, 3, 0, tzinfo=UTC)
    samples = [ChargeSample(t, 0.55, True, at) for t in (4.0, 5.5, 7.0, 8.0, 8.5, 9.0)]
    samples += [ChargeSample(12.0, 1.0, False, at)]
    entry = _entry_with_coordinator(_FakeCoordinator(samples))
    shown = _run(_options_flow(_FakeHass(), entry).async_step_derating())[
        "description_placeholders"
    ]
    assert shown["bands"] == "- 4..9 °C: **55 %** (6)\n- 12 °C: **100 %** (1)"
    assert (shown["measured"], shown["limited"]) == ("7", "6")
    assert (shown["conflicts"], shown["flag"]) == ("0", "")
    assert shown["chart"].startswith("![](data:image/svg+xml;base64,")


def test_the_derating_form_flags_a_temperature_that_explains_nothing():
    from smart_battery_pilot.forecast.charge_rate import ChargeSample

    at = datetime(2026, 1, 10, 3, 0, tzinfo=UTC)
    samples = [ChargeSample(t, 0.70, True, at) for t in (8.0, 10.0, 11.0, 12.0, 12.5, 13.0)]
    samples += [ChargeSample(9.0, 0.90, False, at)]
    entry = _entry_with_coordinator(_FakeCoordinator(samples))
    shown = _run(_options_flow(_FakeHass(), entry).async_step_derating())[
        "description_placeholders"
    ]
    assert shown["conflicts"] == "5"
    assert shown["flag"].strip()


def test_the_derating_form_works_without_a_loaded_entry():
    shown = _run(_options_flow(_FakeHass(), _entry()).async_step_derating())[
        "description_placeholders"
    ]
    assert (shown["bands"], shown["measured"], shown["limited"]) == ("\\-", "0", "0")
    # The sliders are drawn even when nothing runs yet.
    assert shown["chart"].startswith("![](data:image/svg+xml;base64,")


def test_using_the_learned_values_is_on_by_default_and_can_be_switched_off():
    defaults = _derating_defaults(cf.schema_derating({}))
    assert defaults[CONF_DERATING_USE_LEARNED] is True
    assert defaults[CONF_DERATING_ACTION] == DERATING_ACTION_KEEP

    flow = _options_flow(_FakeHass(), _entry())
    _run(flow.async_step_derating({**_derating_input(), CONF_DERATING_USE_LEARNED: False}))
    assert _run(flow.async_step_apply())["data"][CONF_DERATING_USE_LEARNED] is False


def test_the_chosen_action_is_never_stored():
    flow = _options_flow(_FakeHass(), _entry())
    _run(flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: "keep"}))
    assert CONF_DERATING_ACTION not in _run(flow.async_step_apply())["data"]


def test_adopting_fills_the_sliders_and_shows_the_form_again():
    coordinator = _FakeCoordinator(_learned_samples())
    flow = _options_flow(_FakeHass(), _entry_with_coordinator(coordinator))
    result = _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_ADOPT})
    )
    assert result["type"] == "form"
    assert result["errors"] == {}
    adopted = coordinator.charge_model.adopted_percentages()
    shown = _derating_defaults(result["data_schema"])
    assert [shown[k] for k in DERATING_CURVE_KEYS] == adopted
    assert shown[CONF_DERATING_ACTION] == DERATING_ACTION_KEEP
    applied = _run(flow.async_step_apply())["data"]
    assert [applied[k] for k in DERATING_CURVE_KEYS] == adopted
    assert coordinator.resets == 0


def test_adopting_with_nothing_learned_is_refused():
    flow = _options_flow(_FakeHass(), _entry_with_coordinator(_FakeCoordinator()))
    result = _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_ADOPT})
    )
    assert result["errors"] == {"base": "derating_nothing_learned"}


def test_discarding_happens_on_apply_not_before():
    coordinator = _FakeCoordinator(_learned_samples())
    flow = _options_flow(_FakeHass(), _entry_with_coordinator(coordinator))
    result = _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_RESET})
    )
    assert result["type"] == "menu"
    assert coordinator.resets == 0
    _run(flow.async_step_apply())
    assert coordinator.resets == 1
    assert coordinator.charge_model.samples == ()


def test_changing_ones_mind_cancels_the_discard():
    coordinator = _FakeCoordinator(_learned_samples())
    flow = _options_flow(_FakeHass(), _entry_with_coordinator(coordinator))
    _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_RESET})
    )
    _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_KEEP})
    )
    _run(flow.async_step_apply())
    assert coordinator.resets == 0


def test_the_reserve_section_sits_between_derating_and_apply():
    menu = _run(_options_flow(_FakeHass(), _entry()).async_step_init())
    options = menu["menu_options"]
    assert options.index("reserve") == options.index("derating") + 1
    assert options[-1] == "apply"


def test_the_reserve_defaults_are_off():
    defaults = {
        str(m): m.default()
        for m in cf.schema_reserve({}).schema
        if callable(getattr(m, "default", None))
    }
    assert defaults[CONF_BACKUP_RESERVE] == 0
    assert defaults[CONF_RESERVE_REFILL_HOURS] == 12
    assert defaults[CONF_RESERVE_BLOCK_DISCHARGE] is False


def test_a_reserve_section_is_saved_on_apply():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(
        flow.async_step_reserve(
            {
                CONF_BACKUP_RESERVE: 30,
                CONF_BACKUP_RESERVE_ENTITY: "input_number.reserve",
                CONF_RESERVE_REFILL_HOURS: 8,
                CONF_RESERVE_BLOCK_DISCHARGE: True,
            }
        )
    )
    assert result["type"] == "menu"
    data = _run(flow.async_step_apply())["data"]
    assert data[CONF_BACKUP_RESERVE] == 30
    assert data[CONF_BACKUP_RESERVE_ENTITY] == "input_number.reserve"
    assert data[CONF_RESERVE_BLOCK_DISCHARGE] is True


# --- EV charging and other controllers -----------------------------------------


def _ev_input(**overrides):
    return {
        CONF_EV_POWER_ENTITIES: ["sensor.wallbox_power"],
        CONF_EV_BATTERY_POLICY: EV_POLICY_BLOCK,
        CONF_EV_THRESHOLD_W: 1500,
        **overrides,
    }


def _suggested(result) -> dict:
    """Default or suggested value of every field the form shows."""
    values = {}
    for marker in result["data_schema"].schema:
        if callable(getattr(marker, "default", None)):
            values[str(marker)] = marker.default()
        description = getattr(marker, "description", None) or {}
        if "suggested_value" in description:
            values[str(marker)] = description["suggested_value"]
    return values


def test_the_ev_section_sits_between_reserve_and_apply():
    options = _run(_options_flow(_FakeHass(), _entry()).async_step_init())["menu_options"]
    assert options.index("ev") == options.index("reserve") + 1
    assert options[-1] == "apply"


def test_the_ev_defaults_change_nothing():
    """An upgrade must not start blocking the battery on its own."""
    defaults = _suggested({"data_schema": cf.schema_ev({})})
    assert defaults[CONF_EV_BATTERY_POLICY] == EV_POLICY_ALLOW
    assert defaults[CONF_EV_THRESHOLD_W] == 1000


def test_an_ev_section_is_saved_on_apply():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(
        flow.async_step_ev(_ev_input(**{CONF_EXTERNAL_CONTROL_ENTITY: "binary_sensor.hold"}))
    )
    assert result["type"] == "menu"
    data = _run(flow.async_step_apply())["data"]
    assert data[CONF_EV_POWER_ENTITIES] == ["sensor.wallbox_power"]
    assert data[CONF_EV_BATTERY_POLICY] == EV_POLICY_BLOCK
    assert data[CONF_EV_THRESHOLD_W] == 1500
    assert data[CONF_EXTERNAL_CONTROL_ENTITY] == "binary_sensor.hold"


def test_blocking_without_a_wallbox_sensor_is_refused():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_ev(_ev_input(**{CONF_EV_POWER_ENTITIES: []})))
    assert result["errors"] == {"base": "ev_block_needs_power"}


def test_the_external_policy_without_an_entity_is_refused():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_ev(_ev_input(**{CONF_EV_BATTERY_POLICY: EV_POLICY_EXTERNAL})))
    assert result["errors"] == {"base": "ev_external_needs_entity"}


def test_allow_only_cleans_the_forecast_and_needs_nothing_else():
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_ev(_ev_input(**{CONF_EV_BATTERY_POLICY: EV_POLICY_ALLOW})))
    assert result["type"] == "menu"


def test_evcc_entities_pre_fill_an_empty_ev_section():
    hass = _FakeHass()
    hass.states.set("sensor.evcc_driveway_charge_power", {"unit_of_measurement": "kW"})
    hass.states.set("sensor.evcc_garage_charge_power", {"unit_of_measurement": "kW"})
    hass.states.set("sensor.evcc_battery_mode", {}, state="normal")
    hass.states.set("sensor.evcc_pv_power", {"unit_of_measurement": "W"})
    form = _run(_options_flow(hass, _entry()).async_step_ev())
    values = _suggested(form)
    assert values[CONF_EV_POWER_ENTITIES] == [
        "sensor.evcc_driveway_charge_power",
        "sensor.evcc_garage_charge_power",
    ]
    assert values[CONF_EXTERNAL_CONTROL_ENTITY] == "sensor.evcc_battery_mode"
    assert values[CONF_EV_BATTERY_POLICY] == EV_POLICY_EXTERNAL


def test_evccs_translated_mode_sensor_is_never_suggested():
    """sensor.evcc_battery_mode_value reads "Unbekannt" or "entladen sperren"
    in German - no list of states could tell idle from active there."""
    hass = _FakeHass()
    hass.states.set("sensor.evcc_driveway_charge_power", {"unit_of_measurement": "kW"})
    hass.states.set("sensor.evcc_battery_mode_value", {}, state="Unbekannt")
    values = _suggested(_run(_options_flow(hass, _entry()).async_step_ev()))
    assert values[CONF_EV_POWER_ENTITIES] == ["sensor.evcc_driveway_charge_power"]
    assert values.get(CONF_EXTERNAL_CONTROL_ENTITY) is None
    assert values[CONF_EV_BATTERY_POLICY] == EV_POLICY_ALLOW


def test_a_configured_ev_section_is_not_overwritten_by_evcc():
    hass = _FakeHass()
    hass.states.set("sensor.evcc_driveway_charge_power", {"unit_of_measurement": "kW"})
    hass.states.set("sensor.evcc_battery_mode", {}, state="normal")
    entry = _entry(
        **{
            CONF_EV_POWER_ENTITIES: ["sensor.goe_power"],
            CONF_EV_BATTERY_POLICY: EV_POLICY_BLOCK,
        }
    )
    values = _suggested(_run(_options_flow(hass, entry).async_step_ev()))
    assert values[CONF_EV_POWER_ENTITIES] == ["sensor.goe_power"]
    assert values[CONF_EV_BATTERY_POLICY] == EV_POLICY_BLOCK
    assert values.get(CONF_EXTERNAL_CONTROL_ENTITY) is None


# --- planned sessions from evcc --------------------------------------------------


def _evcc_entry(host="192.0.2.5:7070"):
    return SimpleNamespace(domain="evcc_intg", data={"host": host})


class _EvccProbe:
    def __init__(self, monkeypatch, *, reachable=True) -> None:
        self.urls: list[str] = []
        self.reachable = reachable
        monkeypatch.setattr(cf, "async_fetch_state", self._fetch)

    async def _fetch(self, hass, url):
        self.urls.append(url)
        if not self.reachable:
            raise cf.EvccError("timeout")
        return {"loadpoints": []}


def test_the_ev_source_defaults_to_none():
    defaults = _suggested({"data_schema": cf.schema_ev({})})
    assert defaults[CONF_EV_SOURCE] == EV_SOURCE_NONE


def test_the_evcc_integration_suggests_its_url_and_the_source():
    hass = _FakeHass(entries=[_evcc_entry()])
    values = _suggested(_run(_options_flow(hass, _entry()).async_step_ev()))
    assert values[CONF_EVCC_URL] == "http://192.0.2.5:7070"
    assert values[CONF_EV_SOURCE] == EV_SOURCE_EVCC


def test_a_configured_section_still_gets_the_url_offered_but_keeps_its_source():
    hass = _FakeHass(entries=[_evcc_entry()])
    entry = _entry(**{CONF_EV_POWER_ENTITIES: ["sensor.goe_power"]})
    values = _suggested(_run(_options_flow(hass, entry).async_step_ev()))
    assert values[CONF_EVCC_URL] == "http://192.0.2.5:7070"
    assert values[CONF_EV_SOURCE] == EV_SOURCE_NONE


def test_evcc_as_source_is_checked_and_its_url_normalized(monkeypatch):
    probe = _EvccProbe(monkeypatch)
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(
        flow.async_step_ev(
            _ev_input(**{CONF_EV_SOURCE: EV_SOURCE_EVCC, CONF_EVCC_URL: " evcc.local:7070/ "})
        )
    )
    assert result["type"] == "menu"
    assert probe.urls == ["http://evcc.local:7070"]
    data = _run(flow.async_step_apply())["data"]
    assert data[CONF_EV_SOURCE] == EV_SOURCE_EVCC
    assert data[CONF_EVCC_URL] == "http://evcc.local:7070"


def test_evcc_as_source_needs_a_url(monkeypatch):
    probe = _EvccProbe(monkeypatch)
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(flow.async_step_ev(_ev_input(**{CONF_EV_SOURCE: EV_SOURCE_EVCC})))
    assert result["errors"] == {"base": "evcc_url_required"}
    assert probe.urls == []


def test_an_unreachable_evcc_is_refused(monkeypatch):
    _EvccProbe(monkeypatch, reachable=False)
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(
        flow.async_step_ev(
            _ev_input(**{CONF_EV_SOURCE: EV_SOURCE_EVCC, CONF_EVCC_URL: "evcc.local:7070"})
        )
    )
    assert result["errors"] == {"base": "evcc_unreachable"}


def test_a_url_without_evcc_as_source_is_not_probed(monkeypatch):
    probe = _EvccProbe(monkeypatch, reachable=False)
    flow = _options_flow(_FakeHass(), _entry())
    result = _run(
        flow.async_step_ev(
            _ev_input(**{CONF_EV_SOURCE: EV_SOURCE_NONE, CONF_EVCC_URL: "evcc.local:7070"})
        )
    )
    assert result["type"] == "menu"
    assert probe.urls == []


def test_a_grid_import_limit_is_saved_and_can_be_cleared():
    flow = _options_flow(_FakeHass(), _entry())
    _run(flow.async_step_ev(_ev_input(**{CONF_GRID_IMPORT_LIMIT_W: 11000})))
    assert _run(flow.async_step_apply())["data"][CONF_GRID_IMPORT_LIMIT_W] == 11000

    flow = _options_flow(_FakeHass(), _entry(**{CONF_GRID_IMPORT_LIMIT_W: 11000}))
    _run(flow.async_step_ev(_ev_input()))
    assert _run(flow.async_step_apply())["data"][CONF_GRID_IMPORT_LIMIT_W] is None


# --- currency ------------------------------------------------------------------


def _price_fields(result) -> dict:
    return {str(marker): selector for marker, selector in result["data_schema"].schema.items()}


def test_euro_installations_see_the_fields_they_always_had():
    result = _run(_flow(_FakeHass()).async_step_user())
    fields = _price_fields(result)
    assert fields[CONF_FEED_IN_TARIFF].config["unit_of_measurement"] == "EUR/kWh"
    assert fields[CONF_FEED_IN_TARIFF].config["max"] == 1
    assert fields[CONF_PRICE_OFFSET].config["min"] == -1
    assert _suggested(result)[CONF_FEED_IN_TARIFF] == 0.08


def test_price_fields_are_labelled_and_sized_in_home_assistants_currency():
    """0.08 SEK would be a feed-in tariff ten times too small."""
    result = _run(_flow(_FakeHass(currency="SEK")).async_step_user())
    fields = _price_fields(result)
    assert fields[CONF_FEED_IN_TARIFF].config["unit_of_measurement"] == "SEK/kWh"
    assert fields[CONF_FEED_IN_TARIFF].config["max"] == 11
    assert fields[CONF_PRICE_OFFSET].config["min"] == -11
    assert _suggested(result)[CONF_FEED_IN_TARIFF] == 0.88


def test_a_new_entry_starts_with_a_spread_sized_to_its_currency():
    hass = _FakeHass(currency="SEK")
    hass.states.set("sensor.price", _hourly_price_attrs())
    flow = _flow(hass)
    _run(flow.async_step_user({CONF_PRICE_ENTITY: "sensor.price", CONF_FEED_IN_TARIFF: 0.9}))
    _run(flow.async_step_battery(dict(BATTERY_INPUT)))
    _run(flow.async_step_control(dict(CONTROL_INPUT)))
    _run(flow.async_step_consumption({CONF_CONSUMPTION_ENTITY: "sensor.load"}))
    entry = _run(flow.async_step_pv({}))
    assert entry["options"][CONF_SPREAD_THRESHOLD] == 2.2


def _sek_price_attrs() -> dict:
    return {**_hourly_price_attrs(), "unit_of_measurement": "SEK/kWh"}


def test_a_price_entity_in_another_currency_is_pointed_out_once():
    """Shown where the mistake is made, but never a dead end: a sensor can
    declare its currency wrongly, so submitting again goes on."""
    hass = _FakeHass(currency="EUR")
    hass.states.set("sensor.price", _sek_price_attrs())
    flow = _flow(hass)
    user_input = {CONF_PRICE_ENTITY: "sensor.price", CONF_FEED_IN_TARIFF: 0.08}

    first = _run(flow.async_step_user(dict(user_input)))
    assert first["errors"] == {"base": "currency_mismatch"}
    assert first["description_placeholders"] == {"sensor_currency": "SEK", "ha_currency": "EUR"}
    # The choice survives the round trip; nobody has to pick it again.
    assert _suggested(first)[CONF_PRICE_ENTITY] == "sensor.price"

    assert _run(flow.async_step_user(dict(user_input)))["step_id"] == "battery"


def test_matching_currencies_go_straight_on():
    hass = _FakeHass(currency="SEK")
    hass.states.set("sensor.price", _sek_price_attrs())
    result = _run(_flow(hass).async_step_user({CONF_PRICE_ENTITY: "sensor.price"}))
    assert result["step_id"] == "battery"


def test_the_options_price_step_points_out_the_mismatch_too():
    hass = _FakeHass(currency="EUR")
    hass.states.set("sensor.price", _sek_price_attrs())
    flow = _options_flow(hass, _entry())
    user_input = {CONF_PRICE_ENTITY: "sensor.price", CONF_FEED_IN_TARIFF: 0.08}

    assert _run(flow.async_step_prices(dict(user_input)))["errors"] == {"base": "currency_mismatch"}
    assert _run(flow.async_step_prices(dict(user_input)))["type"] == "menu"


def test_the_tuning_step_uses_the_currency_too():
    result = _run(_options_flow(_FakeHass(currency="HUF"), _entry()).async_step_tuning())
    spread = _price_fields(result)[CONF_SPREAD_THRESHOLD]
    assert spread.config["unit_of_measurement"] == "HUF/kWh"
    assert spread.config["max"] == 400


# --- export price entity --------------------------------------------------------


TARIFF_PRICES_INPUT = {
    CONF_PRICE_ENTITY: "sensor.price",
    CONF_PRICE_OFFSET: 0.15,
    CONF_FEED_IN_TARIFF: 0.08,
}
EXPORT_PRICES_INPUT = {**TARIFF_PRICES_INPUT, CONF_EXPORT_PRICE_ENTITY: "sensor.export_price"}


def _past_price_attrs() -> dict:
    past = datetime.now(TZ) - timedelta(days=2)
    return {
        "prices": [
            {
                "start_time": (past + timedelta(hours=i)).isoformat(),
                "end_time": (past + timedelta(hours=i + 1)).isoformat(),
                "marketprice": 100.0,
            }
            for i in range(24)
        ]
    }


def _config_price_step(hass):
    return _flow(hass).async_step_user


def _options_price_step(hass):
    return _options_flow(hass, _entry()).async_step_prices


both_flows = pytest.mark.parametrize("price_step", [_config_price_step, _options_price_step])


def _went_on(result) -> bool:
    """The price step was accepted: next setup step, or back to the menu."""
    return result["type"] == "menu" or result["step_id"] == "battery"


@both_flows
def test_the_export_price_entity_follows_the_tariff_and_is_optional(price_step):
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    step = price_step(hass)
    fields = list(_price_fields(_run(step())))
    assert fields[-2:] == [CONF_FEED_IN_TARIFF, CONF_EXPORT_PRICE_ENTITY]
    assert _went_on(_run(step(dict(TARIFF_PRICES_INPUT))))


@both_flows
@pytest.mark.parametrize(
    ("attributes", "error"),
    [
        (None, "entity_not_found"),
        ({"totally": "unknown"}, "unsupported_price_format"),
        (_past_price_attrs(), "no_future_prices"),
    ],
)
def test_an_unusable_export_price_entity_is_rejected(price_step, attributes, error):
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    if attributes is not None:
        hass.states.set("sensor.export_price", attributes)
    result = _run(price_step(hass)(dict(EXPORT_PRICES_INPUT)))
    assert result["errors"] == {CONF_EXPORT_PRICE_ENTITY: error}


@both_flows
def test_two_unusable_price_entities_are_both_rejected_at_once(price_step):
    hass = _FakeHass()
    hass.states.set("sensor.price", {"totally": "unknown"})
    hass.states.set("sensor.export_price", _past_price_attrs())
    result = _run(price_step(hass)(dict(EXPORT_PRICES_INPUT)))
    assert result["errors"] == {
        CONF_PRICE_ENTITY: "unsupported_price_format",
        CONF_EXPORT_PRICE_ENTITY: "no_future_prices",
    }


@both_flows
def test_an_export_price_in_another_currency_is_pointed_out_once(price_step):
    hass = _FakeHass(currency="EUR")
    hass.states.set("sensor.price", _hourly_price_attrs())
    hass.states.set("sensor.export_price", _sek_price_attrs())
    step = price_step(hass)

    first = _run(step(dict(EXPORT_PRICES_INPUT)))
    # On its own field: the text says "this sensor".
    assert first["errors"] == {CONF_EXPORT_PRICE_ENTITY: "currency_mismatch"}
    assert first["description_placeholders"] == {"sensor_currency": "SEK", "ha_currency": "EUR"}
    assert _suggested(first)[CONF_EXPORT_PRICE_ENTITY] == "sensor.export_price"

    assert _went_on(_run(step(dict(EXPORT_PRICES_INPUT))))


@both_flows
def test_two_mismatched_currencies_are_each_pointed_out_once(price_step):
    """One at a time, as they share the placeholders - and never in a circle."""
    hass = _FakeHass(currency="EUR")
    hass.states.set("sensor.price", _sek_price_attrs())
    hass.states.set(
        "sensor.export_price", {**_hourly_price_attrs(), "unit_of_measurement": "DKK/kWh"}
    )
    step = price_step(hass)

    first = _run(step(dict(EXPORT_PRICES_INPUT)))
    assert first["errors"] == {"base": "currency_mismatch"}
    assert first["description_placeholders"]["sensor_currency"] == "SEK"
    second = _run(step(dict(EXPORT_PRICES_INPUT)))
    assert second["errors"] == {CONF_EXPORT_PRICE_ENTITY: "currency_mismatch"}
    assert second["description_placeholders"]["sensor_currency"] == "DKK"
    assert _went_on(_run(step(dict(EXPORT_PRICES_INPUT))))


def test_the_export_price_entity_is_stored_and_clearing_it_stores_none():
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    hass.states.set("sensor.export_price", _hourly_price_attrs())
    flow = _options_flow(hass, _entry())
    _run(flow.async_step_prices(dict(EXPORT_PRICES_INPUT)))
    stored = _run(flow.async_step_apply())["data"]
    assert stored[CONF_EXPORT_PRICE_ENTITY] == "sensor.export_price"

    flow = _options_flow(hass, _entry(**stored))
    assert _suggested(_run(flow.async_step_prices()))[CONF_EXPORT_PRICE_ENTITY] == (
        "sensor.export_price"
    )
    _run(flow.async_step_prices(dict(TARIFF_PRICES_INPUT)))
    assert _run(flow.async_step_apply())["data"][CONF_EXPORT_PRICE_ENTITY] is None


def test_a_tariff_below_the_spread_is_fine_while_the_export_price_entity_is_set():
    """The tariff is not what export is valued at then."""
    hass = _FakeHass()
    hass.states.set("sensor.price", _hourly_price_attrs())
    hass.states.set("sensor.export_price", _hourly_price_attrs())
    flow = _options_flow(hass, _entry())
    export_mode = {
        CONF_SPREAD_THRESHOLD: 0.20,
        CONF_DISCHARGE_MODE: DISCHARGE_MODE_EXPORT,
        CONF_TRAINING_DAYS: 60,
    }
    assert _run(flow.async_step_prices(dict(EXPORT_PRICES_INPUT)))["type"] == "menu"
    assert _run(flow.async_step_tuning(export_mode))["type"] == "menu"
    assert _run(flow.async_step_prices(dict(EXPORT_PRICES_INPUT)))["type"] == "menu"

    refused = _run(flow.async_step_prices(dict(TARIFF_PRICES_INPUT)))
    assert refused["errors"] == {"base": "export_spread_unreachable"}
    # Still cleared in the form shown again: the next submit must not bring
    # the entity back unnoticed.
    assert not _suggested(refused).get(CONF_EXPORT_PRICE_ENTITY)


# --- hourly PV forecast entries --------------------------------------------------


def _forecast_integrations(monkeypatch, available: dict[str, str], dashboard: list[str]):
    async def entries(hass):
        return dict(available)

    async def from_dashboard(hass):
        return list(dashboard)

    monkeypatch.setattr(cf, "async_solar_forecast_entries", entries)
    monkeypatch.setattr(cf, "async_energy_dashboard_forecast_entries", from_dashboard)


def _pv_fields(result) -> dict:
    return {str(m): m for m in result["data_schema"].schema}


def test_without_a_forecast_integration_the_pv_step_is_unchanged(monkeypatch):
    _forecast_integrations(monkeypatch, {}, [])
    result = _run(_options_flow(_FakeHass(), _entry()).async_step_pv())
    assert set(_pv_fields(result)) == {
        CONF_PV_FORECAST_TODAY,
        "pv_forecast_tomorrow",
        "pv_power_entity",
    }


def test_existing_entries_are_not_switched_to_the_dashboard_forecast(monkeypatch):
    _forecast_integrations(monkeypatch, {"east": "East (helios_forecast)"}, ["east"])
    result = _run(_options_flow(_FakeHass(), _entry()).async_step_pv())
    marker = _pv_fields(result)[CONF_PV_FORECAST_ENTRIES]
    assert marker.description == {"suggested_value": None}


def test_a_new_setup_suggests_the_dashboard_forecast(monkeypatch):
    _forecast_integrations(
        monkeypatch,
        {"east": "East (forecast_solar)", "west": "West (forecast_solar)"},
        ["west", "gone"],
    )
    result = _run(_flow(_FakeHass()).async_step_pv())
    marker = _pv_fields(result)[CONF_PV_FORECAST_ENTRIES]
    assert marker.description == {"suggested_value": ["west"]}


def test_a_picked_entry_that_disappeared_stays_selectable(monkeypatch):
    _forecast_integrations(monkeypatch, {}, [])
    flow = _options_flow(_FakeHass(), _entry(**{CONF_PV_FORECAST_ENTRIES: ["gone"]}))
    result = _run(flow.async_step_pv())
    selector = result["data_schema"].schema[_pv_fields(result)[CONF_PV_FORECAST_ENTRIES]]
    assert [o["value"] for o in selector.config["options"]] == ["gone"]


def test_clearing_the_hourly_entries_turns_them_off(monkeypatch):
    _forecast_integrations(monkeypatch, {"east": "East (helios_forecast)"}, [])
    flow = _options_flow(_FakeHass(), _entry(**{CONF_PV_FORECAST_ENTRIES: ["east"]}))
    _run(flow.async_step_pv({CONF_PV_FORECAST_TODAY: "sensor.pv"}))
    assert _run(flow.async_step_apply())["data"][CONF_PV_FORECAST_ENTRIES] is None


def test_the_sliders_arrive_nested_and_are_stored_flat():
    """The frontend sends a section's fields as a dict under its key."""
    flow = _options_flow(_FakeHass(), _entry())
    nested = {
        CONF_CHARGE_DERATING: True,
        CONF_BATTERY_TEMPERATURE_ENTITY: "sensor.battery_temp",
        cf.SECTION_DERATING_CURVE: dict(
            zip(DERATING_CURVE_KEYS, (10, 30, 60, 90, 100), strict=True)
        ),
    }
    assert _run(flow.async_step_derating(nested))["type"] == "menu"
    applied = _run(flow.async_step_apply())["data"]
    assert [applied[k] for k in DERATING_CURVE_KEYS] == [10, 30, 60, 90, 100]
    assert cf.SECTION_DERATING_CURVE not in applied


def test_the_sliders_are_open_while_setting_up_and_folded_afterwards():
    def collapsed(schema):
        return schema.schema[cf.SECTION_DERATING_CURVE].options["collapsed"]

    assert collapsed(cf.schema_derating({})) is False
    assert collapsed(cf.schema_derating({CONF_CHARGE_DERATING: True})) is True
    # Right after an adoption they are what the user wants to look at.
    coordinator = _FakeCoordinator(_learned_samples())
    flow = _options_flow(_FakeHass(), _entry_with_coordinator(coordinator))
    result = _run(
        flow.async_step_derating({**_derating_input(), CONF_DERATING_ACTION: DERATING_ACTION_ADOPT})
    )
    assert collapsed(result["data_schema"]) is False
