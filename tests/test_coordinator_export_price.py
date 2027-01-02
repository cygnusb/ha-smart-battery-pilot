"""Coordinator: export prices read from an optional second price entity."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
import logging
import math
from types import SimpleNamespace

from homeassistant.helpers import issue_registry
import pytest
from test_coordinator import _coordinator, _FakeHass, _loaded_entry, _plan_slot, _run

from smart_battery_pilot import async_remove_entry, async_unload_entry
from smart_battery_pilot import coordinator as coordinator_module
from smart_battery_pilot.const import (
    ACTION_AUTO,
    ACTION_CHARGE,
    ACTION_EXPORT,
    CONF_DISCHARGE_MODE,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_FEED_IN_TARIFF,
    CONF_PRICE_OFFSET,
    DOMAIN,
)
from smart_battery_pilot.coordinator import MAX_PLAUSIBLE_PRICE_EUR_KWH
from smart_battery_pilot.currency import currency_issue_id, export_currency_issue_id
from smart_battery_pilot.diagnostics import async_get_config_entry_diagnostics
from smart_battery_pilot.optimizer import Plan
from smart_battery_pilot.price_adapters.base import PriceSlot

TZ = timezone(timedelta(hours=1))
NOW = datetime(2027, 1, 15, 12, 40, tzinfo=TZ)
MIDNIGHT = NOW.replace(hour=0, minute=0)
NOON = NOW.replace(minute=0)
HOUR = timedelta(hours=1)
QUARTER = timedelta(minutes=15)

EXPORT = "sensor.export_price"
ISSUE = (DOMAIN, currency_issue_id("test"))
EXPORT_ISSUE = (DOMAIN, export_currency_issue_id("test"))

# Cheap until 18:00, then expensive enough to sell a charged battery.
IMPORT_DAY = [0.10] * 18 + [0.90] * 6
EXPORT_DAY = [round(0.01 * hour, 2) for hour in range(18)] + [0.80] * 6


@pytest.fixture(autouse=True)
def _fixed_clock_and_no_issues(monkeypatch):
    monkeypatch.setattr(coordinator_module.dt_util, "now", lambda: NOW)
    issue_registry.issues.clear()
    yield
    issue_registry.issues.clear()


def _entries(prices, step=HOUR, start=MIDNIGHT):
    return [
        {
            "start": (start + i * step).isoformat(),
            "end": (start + (i + 1) * step).isoformat(),
            "value": price,
        }
        for i, price in enumerate(prices)
    ]


def _attrs(prices, step=HOUR, **extra):
    return {"raw_today": _entries(prices, step), **extra}


def _setup(export_attrs=None, *, export_state="0.1", entity=EXPORT, currency="EUR", **data):
    """A coordinator in export mode with a full battery and a readable import curve."""
    hass = _FakeHass(currency=currency)
    hass.states.set("sensor.price", 0.10, _attrs(IMPORT_DAY))
    hass.states.set("sensor.soc", 95.0)
    if export_attrs is not None:
        hass.states.set(EXPORT, export_state, export_attrs)
    options = {CONF_DISCHARGE_MODE: "export", CONF_FEED_IN_TARIFF: 0.0, **data}
    if entity:
        options[CONF_EXPORT_PRICE_ENTITY] = entity
    return hass, _coordinator(hass, **options)


def _export_prices(data):
    return [slot.export_price for slot in data.plan.slots]


def _actions(data):
    return [slot.action for slot in data.plan.slots]


def test_every_slot_carries_the_entitys_price_without_the_offset():
    _, coord = _setup(_attrs(EXPORT_DAY), **{CONF_PRICE_OFFSET: 0.15})

    data = _run(coord._async_update_data())

    assert _export_prices(data) == pytest.approx(EXPORT_DAY[12:])
    assert data.plan.slots[0].price == pytest.approx(0.25)
    assert "export" in _actions(data)
    assert data.inputs["export_price"] == {"entity": EXPORT, "adapter": "nordpool", "slots": 12}
    assert data.inputs["config"]["export_price_per_slot"] is True


def test_the_running_slot_keeps_its_price_when_the_export_curve_is_finer():
    """At 12:40 the quarters from 12:00 to 12:30 are over, but they are still
    part of the running import hour; without them an export would stop there."""
    quarters = [0.20] * 96
    quarters[48:52] = [0.10, 0.20, 0.30, 0.40]
    _, coord = _setup(_attrs(quarters, QUARTER))

    data = _run(coord._async_update_data())

    assert data.plan.slots[0].start == NOON
    assert _export_prices(data) == [pytest.approx(0.25)] + [pytest.approx(0.20)] * 11


def test_a_date_less_curve_means_today_while_a_slot_from_yesterday_runs():
    """Such a curve is dated by the time it is parsed with. The running slot
    began yesterday, which would shift every price by a day."""
    block = MIDNIGHT - 2 * HOUR
    six = MIDNIGHT + 6 * HOUR
    slots = [
        PriceSlot(start=block, end=six, price=0.10),
        *(PriceSlot(start=six + i * HOUR, end=six + (i + 1) * HOUR, price=0.10) for i in range(3)),
    ]
    _, coord = _setup({"today": EXPORT_DAY, "tomorrow": [0.50] * 24})

    prices = coord._read_export_prices(slots, MIDNIGHT + HOUR)

    # Nothing says what 22:00 to midnight earned, so the block has no price.
    assert prices == [None, *(pytest.approx(price) for price in EXPORT_DAY[6:9])]


def test_a_date_less_curve_means_today_when_the_import_slots_start_tomorrow():
    tomorrow = MIDNIGHT + 24 * HOUR
    slots = [
        PriceSlot(start=tomorrow + i * HOUR, end=tomorrow + (i + 1) * HOUR, price=0.10)
        for i in range(3)
    ]
    _, coord = _setup({"today": EXPORT_DAY, "tomorrow": [0.50, 0.60, 0.70] + [0.80] * 21})

    assert coord._read_export_prices(slots, NOW) == pytest.approx([0.50, 0.60, 0.70])


def test_naive_export_times_are_local_even_if_the_import_curve_is_in_utc():
    utc_start = NOON.astimezone(UTC)
    slots = [PriceSlot(start=utc_start, end=utc_start + HOUR, price=0.10)]
    naive = [
        {"start": f"2027-01-15T{hour:02d}:00:00", "value": price}
        for hour, price in enumerate(EXPORT_DAY)
    ]
    _, coord = _setup({"raw_today": naive})

    assert coord._read_export_prices(slots, NOW) == [pytest.approx(0.12)]


@pytest.mark.parametrize(
    ("attrs", "state"),
    [
        pytest.param(None, None, id="missing"),
        pytest.param(_attrs(EXPORT_DAY), "unavailable", id="unavailable"),
        pytest.param({"friendly_name": "Export"}, "0.1", id="unknown-format"),
        pytest.param(_attrs([*EXPORT_DAY[:23], "n/a"]), "0.1", id="unparseable-entry"),
        pytest.param(_attrs([*EXPORT_DAY[:23], "nan"]), "0.1", id="not-a-number"),
        pytest.param(_attrs([MAX_PLAUSIBLE_PRICE_EUR_KWH + 1] * 24), "0.1", id="implausible"),
        pytest.param(
            {"raw_today": _entries(EXPORT_DAY, start=MIDNIGHT - 24 * HOUR)}, "0.1", id="outdated"
        ),
    ],
)
def test_an_unusable_export_entity_only_stops_the_export(attrs, state, caplog):
    # A tariff that would pay for selling shows that nothing falls back to it.
    _, coord = _setup(attrs, export_state=state, **{CONF_FEED_IN_TARIFF: 0.80})

    with caplog.at_level(logging.WARNING):
        first = _run(coord._async_update_data())
        coord.data = first
        second = _run(coord._async_update_data())

    for data in (first, second):
        assert data.valid is True
        assert _export_prices(data) == [None] * 12
        assert "export" not in _actions(data)
        assert data.inputs["export_price"]["slots"] == 0
        assert data.inputs["config"]["export_price_per_slot"] is True
    assert sum("No export prices" in r.message for r in caplog.records) == 1


def test_a_new_reason_is_logged_again(caplog):
    hass, coord = _setup(_attrs(EXPORT_DAY), export_state="unavailable")

    with caplog.at_level(logging.WARNING):
        _run(coord._async_update_data())
        hass.states.set(EXPORT, 0.1, {"friendly_name": "Export"})
        _run(coord._async_update_data())
        hass.states.set(EXPORT, 0.1, _attrs(EXPORT_DAY))
        assert _export_prices(_run(coord._async_update_data()))[0] is not None
        hass.states.set(EXPORT, 0.1, {"friendly_name": "Export"})
        _run(coord._async_update_data())

    assert sum("No export prices" in r.message for r in caplog.records) == 3


@pytest.mark.parametrize("price", ["nan", "inf"])
def test_a_price_that_is_no_number_is_another_reason_than_an_unparseable_one(price, caplog):
    hass, coord = _setup(_attrs([*EXPORT_DAY[:23], "n/a"]))

    with caplog.at_level(logging.WARNING):
        _run(coord._async_update_data())
        hass.states.set(EXPORT, 0.1, _attrs([*EXPORT_DAY[:23], price]))
        _run(coord._async_update_data())

    messages = [r.getMessage() for r in caplog.records if "No export prices" in r.message]
    assert len(messages) == 2
    assert "PriceImplausible" in messages[1]


def test_a_failed_read_during_startup_is_warned_about_only_if_it_lasts(caplog):
    hass, coord = _setup(_attrs(EXPORT_DAY), export_state="unavailable")
    hass.is_running = False

    with caplog.at_level(logging.DEBUG):
        starting = _run(coord._async_update_data())
        levels = [r.levelno for r in caplog.records if "xport prices" in r.getMessage()]
        hass.is_running = True
        _run(coord._async_update_data())

    assert _export_prices(starting) == [None] * 12
    assert levels == [logging.DEBUG]
    warnings = [r for r in caplog.records if "No export prices" in r.message]
    assert [r.levelno for r in warnings] == [logging.WARNING]


def test_slots_past_the_export_curve_have_no_price():
    hass, coord = _setup(_attrs(EXPORT_DAY))
    both_days = _attrs(
        IMPORT_DAY,
        raw_tomorrow=_entries(IMPORT_DAY, start=MIDNIGHT + 24 * HOUR),
        tomorrow_valid=True,
    )
    hass.states.set("sensor.price", 0.10, both_days)

    data = _run(coord._async_update_data())

    assert _export_prices(data)[:12] == pytest.approx(EXPORT_DAY[12:])
    assert _export_prices(data)[12:] == [None] * 24
    assert "export" not in _actions(data)[12:]
    assert data.inputs["export_price"]["slots"] == 12


def test_without_the_entity_the_tariff_still_rules():
    _, coord = _setup(entity=None, **{CONF_FEED_IN_TARIFF: 0.80})

    data = _run(coord._async_update_data())

    assert data.inputs["export_price"] is None
    assert data.inputs["config"]["export_price_per_slot"] is False
    assert _export_prices(data) == [None] * 12
    assert "export" in _actions(data)


@pytest.mark.parametrize(("entity", "level"), [(EXPORT, logging.DEBUG), (None, logging.WARNING)])
def test_an_unreachable_spread_is_only_a_warning_with_a_fixed_tariff(entity, level, caplog):
    """A day whose export prices never pay is normal, a tariff that never does is not."""
    _, coord = _setup(_attrs([0.01] * 24), entity=entity, **{CONF_FEED_IN_TARIFF: 0.01})

    with caplog.at_level(logging.DEBUG):
        data = _run(coord._async_update_data())

    (record,) = [r for r in caplog.records if "beats the spread" in r.getMessage()]
    assert record.levelno == level
    assert (EXPORT in record.getMessage()) is (entity is not None)
    assert ("feed-in" in record.getMessage()) is (entity is None)
    assert "export_spread_unreachable" in data.plan.warnings


@pytest.mark.parametrize(
    ("entity", "expected"),
    [
        (EXPORT, ["sensor.price", EXPORT]),
        (None, ["sensor.price"]),
        ("sensor.price", ["sensor.price"]),
    ],
)
def test_a_change_of_either_price_entity_replans(entity, expected, monkeypatch):
    tracked = []

    def _track(_hass, entity_ids, action):
        tracked.append((entity_ids, action))
        return lambda: None

    monkeypatch.setattr(coordinator_module, "async_track_state_change_event", _track)
    _, coord = _setup(_attrs(EXPORT_DAY), entity=entity)

    _run(coord.async_setup())

    assert [ids for ids, action in tracked if action == coord._handle_price_update] == [expected]


# --- diagnostics --------------------------------------------------------------


@pytest.mark.parametrize(
    ("entity", "expected"), [(EXPORT, EXPORT_DAY[12:]), (None, [None] * 12)], ids=["set", "unset"]
)
def test_the_diagnostics_show_each_slots_export_price(entity, expected):
    _, coord = _setup(_attrs(EXPORT_DAY), entity=entity)
    coord.data = _run(coord._async_update_data())
    coord.last_update_success = True
    executor = SimpleNamespace(decisions=[], current_slot=lambda: None)
    entry = SimpleNamespace(
        data=dict(coord.entry.data),
        options={},
        runtime_data=SimpleNamespace(coordinator=coord, executor=executor),
    )

    dump = _run(async_get_config_entry_diagnostics(coord.hass, entry))

    assert [slot["export_price"] for slot in dump["plan"]["slots"]] == expected


# --- currency -----------------------------------------------------------------


def test_an_export_curve_in_another_currency_has_a_repair_of_its_own(caplog):
    hass, coord = _setup(_attrs(EXPORT_DAY, currency="SEK"))
    hass.states.set("sensor.price", 0.10, _attrs(IMPORT_DAY, currency="EUR"))

    with caplog.at_level(logging.WARNING):
        data = _run(coord._async_update_data())
        _run(coord._async_update_data())

    issue = issue_registry.issues[EXPORT_ISSUE]
    assert issue["translation_key"] == "currency_mismatch"
    assert issue["translation_placeholders"] == {
        "entity": EXPORT,
        "sensor_currency": "SEK",
        "ha_currency": "EUR",
    }
    assert ISSUE not in issue_registry.issues
    assert data.inputs["price_currency"] == "EUR"
    assert sum("delivers prices in" in r.message for r in caplog.records) == 1

    hass.states.set(EXPORT, 0.1, _attrs(EXPORT_DAY, currency="EUR"))
    _run(coord._async_update_data())
    assert EXPORT_ISSUE not in issue_registry.issues


def test_both_entities_in_another_currency_are_each_warned_about_once(caplog):
    hass, coord = _setup(_attrs(EXPORT_DAY, currency="NOK"))
    hass.states.set("sensor.price", 0.10, _attrs(IMPORT_DAY, currency="SEK"))

    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            _run(coord._async_update_data())

    assert {ISSUE, EXPORT_ISSUE} <= set(issue_registry.issues)
    assert sum("delivers prices in" in r.message for r in caplog.records) == 2


def test_clearing_the_entity_drops_its_repair_on_setup():
    issue_registry.issues[EXPORT_ISSUE] = {}
    _, coord = _setup(entity=None)

    _run(coord.async_setup())

    assert EXPORT_ISSUE not in issue_registry.issues


def test_setup_with_the_entity_leaves_its_repair_to_the_price_check():
    issue_registry.issues[EXPORT_ISSUE] = {}
    _, coord = _setup(_attrs(EXPORT_DAY))

    _run(coord.async_setup())

    assert EXPORT_ISSUE in issue_registry.issues


def test_unloading_the_entry_drops_the_repair():
    issue_registry.issues[EXPORT_ISSUE] = {}

    _run(async_unload_entry(_FakeHass(), _loaded_entry("test")))

    assert EXPORT_ISSUE not in issue_registry.issues


def test_removing_an_entry_that_never_finished_reloading_drops_the_repair():
    """Home Assistant unloads only loaded entries; one stuck in a setup retry
    goes straight to removal."""
    issue_registry.issues[EXPORT_ISSUE] = {}

    _run(async_remove_entry(_FakeHass(), _loaded_entry("test")))

    assert EXPORT_ISSUE not in issue_registry.issues


# --- savings ------------------------------------------------------------------


def _slot(action, export_price, start=NOON, hours=1.0, price=0.40):
    return replace(_plan_slot(action, price, start, hours), export_price=export_price)


def _meters(hass, charge, discharge):
    hass.states.set("sensor.charge_energy", charge)
    hass.states.set("sensor.discharge_energy", discharge)


def _savings_coordinator():
    hass = _FakeHass()
    hass.states.set("sensor.soc", 90.0)
    _meters(hass, 0.0, 0.0)
    return hass, _coordinator(hass, **{CONF_FEED_IN_TARIFF: 0.08})


@pytest.mark.parametrize(
    ("action", "charged", "discharged", "export_price", "benefit"),
    [
        pytest.param(ACTION_EXPORT, 0.0, 1.0, 0.70, 0.70, id="sold"),
        pytest.param(ACTION_EXPORT, 0.0, 1.0, None, 0.08, id="sold-without-a-price"),
        pytest.param(ACTION_AUTO, 1.0, 0.0, 0.10, -0.10, id="pv-stored"),
        pytest.param(ACTION_AUTO, 1.0, 0.0, 0.0, 0.0, id="pv-stored-at-zero"),
        pytest.param(ACTION_AUTO, 1.0, 0.0, -0.05, 0.05, id="pv-stored-at-a-negative-price"),
        pytest.param(ACTION_AUTO, 1.0, 0.0, None, -0.08, id="pv-stored-without-a-price"),
        pytest.param(ACTION_CHARGE, 1.0, 0.0, 0.10, -0.40, id="grid-charge-at-the-import-price"),
        pytest.param(ACTION_AUTO, 0.0, 1.0, 0.10, 0.40, id="house-supplied-at-the-import-price"),
    ],
)
@pytest.mark.parametrize("minutes", [30, 0], ids=["interval", "same-instant"])
def test_the_battery_benefit_uses_the_slots_export_price(
    action, charged, discharged, export_price, benefit, minutes
):
    hass, coord = _savings_coordinator()
    plan = Plan(slots=[_slot(action, export_price)])
    coord.last_applied = action

    coord._update_actual_savings(plan, NOON)
    _meters(hass, charged, discharged)
    coord._update_actual_savings(plan, NOON + timedelta(minutes=minutes))

    assert coord._acc_savings_eur == pytest.approx(benefit)


def test_a_change_of_only_the_export_price_splits_the_interval():
    hass, coord = _savings_coordinator()
    half = NOON + QUARTER
    plan = Plan(slots=[_slot("auto", 0.10, NOON, 0.25), _slot("auto", 0.30, half, 0.25)])
    coord.last_applied = ACTION_AUTO

    coord._update_actual_savings(plan, NOON)
    coord._note_conditions(plan, half)
    _meters(hass, 1.0, 0.0)
    coord._update_actual_savings(plan, half + QUARTER)

    assert coord._acc_savings_eur == pytest.approx(-0.20)


@pytest.mark.parametrize("next_export_price", [0.70, 0.05, None])
def test_the_pilot_earns_the_export_price_of_the_slot_it_sold_in(next_export_price):
    hass, coord = _savings_coordinator()
    plan = Plan(
        slots=[
            _slot("charge", 0.20, NOON, price=0.25),
            _slot("export", 0.70, NOON + HOUR),
            _slot("auto", next_export_price, NOON + 2 * HOUR),
        ]
    )

    coord._last_applied = ACTION_CHARGE
    coord._note_conditions(plan, NOON)
    _meters(hass, 1.0, 0.0)
    coord._last_applied = ACTION_EXPORT
    coord._note_conditions(plan, NOON + HOUR)
    _meters(hass, 1.0, 1.0)
    coord._last_applied = ACTION_AUTO
    coord._note_conditions(plan, NOON + 2 * HOUR)

    eta = math.sqrt(0.9)
    assert coord.pilot_ledger.savings_eur == pytest.approx(0.70 * eta - 0.25 / eta)
