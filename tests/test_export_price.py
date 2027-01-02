"""Export is valued at a price of its own in every slot."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
import logging
from zoneinfo import ZoneInfo

import pytest

from smart_battery_pilot.optimizer import (
    BatteryState,
    InputSlot,
    OptimizerConfig,
    _auto_plan,
    build_plan,
)
from smart_battery_pilot.price_adapters.base import PriceSlot, align_prices

T0 = datetime(2027, 1, 15, 0, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
QUARTER = timedelta(minutes=15)


def _curve(prices, step=HOUR, start=T0):
    return [
        PriceSlot(start=start + i * step, end=start + (i + 1) * step, price=price)
        for i, price in enumerate(prices)
    ]


# --- align_prices -------------------------------------------------------------


def test_an_hourly_curve_covers_every_quarter_of_its_hour():
    targets = _curve([0.0] * 8, QUARTER)
    assert align_prices(targets, _curve([0.10, 0.20])) == [0.10] * 4 + [0.20] * 4


def test_a_quarter_hourly_curve_is_averaged_over_the_hour():
    curve = _curve([0.10, 0.20, 0.30, 0.40], QUARTER)
    assert align_prices(_curve([0.0]), curve) == [pytest.approx(0.25)]


def test_a_slot_past_the_curve_has_no_price():
    assert align_prices(_curve([0.0, 0.0]), _curve([0.10])) == [0.10, None]


def test_a_half_covered_slot_has_no_price():
    curve = _curve([0.10], start=T0 + timedelta(minutes=30))
    assert align_prices(_curve([0.0]), curve) == [None]


def test_an_empty_curve_prices_nothing():
    assert align_prices(_curve([0.0, 0.0]), []) == [None, None]


def test_zero_and_negative_prices_are_prices():
    assert align_prices(_curve([0.0, 0.0]), _curve([0.0, -0.05])) == [0.0, -0.05]


def test_the_two_autumn_two_oclock_hours_keep_their_own_price():
    zone = ZoneInfo("Europe/Amsterdam")
    # 00:00 and 01:00 UTC are both 02:00 local on the day the clock goes back.
    first = datetime(2027, 10, 31, 0, 0, tzinfo=UTC)
    slots = [
        PriceSlot(
            start=(first + i * HOUR).astimezone(zone),
            end=(first + (i + 1) * HOUR).astimezone(zone),
            price=price,
        )
        for i, price in enumerate([0.10, 0.20])
    ]
    assert [slot.start.hour for slot in slots] == [2, 2]
    assert align_prices(slots, slots) == [0.10, 0.20]


# --- optimizer ----------------------------------------------------------------

IMPORT = [0.25, 0.25, 0.90, 0.90]
EXPORT = [0.05, 0.05, 0.30, 0.70]


def _slots(export, demand=0.0):
    return [
        InputSlot(price_slot=price_slot, net_demand_kwh=demand, export_price=price)
        for price_slot, price in zip(_curve(IMPORT), export, strict=True)
    ]


def _battery():
    return BatteryState(
        capacity_kwh=10.0,
        soc=10,
        min_soc=10,
        max_soc=95,
        max_charge_power_w=5000,
        max_discharge_power_w=5000,
        efficiency=90,
    )


def _config(**changes):
    config = OptimizerConfig(
        spread_threshold=0.20,
        discharge_mode="export",
        feed_in_tariff=0.08,
        price_offset=0.0,
        export_price_per_slot=True,
    )
    return replace(config, **changes)


def _actions(plan):
    return [slot.action for slot in plan.slots]


def _without_export_price(plan):
    return replace(plan, slots=[replace(slot, export_price=None) for slot in plan.slots])


def test_export_goes_to_the_slot_whose_own_price_pays():
    plan = build_plan(_slots(EXPORT), _battery(), _config())

    assert plan.slots[3].action == "export"
    assert plan.slots[2].action != "export"
    assert plan.estimated_savings_eur > 0


def test_a_slot_without_an_export_price_is_never_exported():
    plan = build_plan(_slots([0.05, 0.05, 0.30, None]), _battery(), _config())

    assert "export" not in _actions(plan)


def test_no_export_price_at_all_means_no_export():
    plan = build_plan(_slots([None] * 4), _battery(), _config(feed_in_tariff=0.50))

    assert "export" not in _actions(plan)
    assert "export_spread_unreachable" in plan.warnings


def test_a_zero_export_price_does_not_fall_back_to_the_tariff():
    plan = build_plan(_slots([0.0] * 4), _battery(), _config(feed_in_tariff=0.50))

    assert "export" not in _actions(plan)


def test_slot_export_prices_are_ignored_unless_switched_on():
    config = _config(export_price_per_slot=False, feed_in_tariff=0.80)
    with_prices = build_plan(_slots(EXPORT), _battery(), config)
    without = build_plan(_slots([None] * 4), _battery(), config)

    assert "export" in _actions(without)
    assert _without_export_price(with_prices) == without


def test_export_prices_do_not_matter_in_self_consumption_mode():
    config = _config(discharge_mode="self_consumption")
    with_prices = build_plan(_slots(EXPORT, demand=0.5), _battery(), config)
    without = build_plan(_slots([None] * 4, demand=0.5), _battery(), config)

    assert _actions(with_prices) == _actions(without)


def test_the_plan_reports_each_slot_export_price():
    export = [0.05, None, 0.0, 0.70]
    plan = build_plan(_slots(export), _battery(), _config())

    assert [slot.export_price for slot in plan.slots] == export


def test_the_all_auto_fallback_reports_each_slot_export_price():
    export = [0.05, None, 0.0, 0.70]
    plan = _auto_plan(_slots(export), IMPORT, [0.0] * 4, [0.0] * 4, _battery(), 10.0, [], [0.0] * 4)

    assert [slot.export_price for slot in plan.slots] == export


@pytest.mark.parametrize(
    ("per_slot", "expected"), [(True, "feed-in per slot,"), (False, "feed-in 0.0800,")]
)
def test_the_debug_log_names_the_feed_in_the_plan_uses(caplog, per_slot, expected):
    caplog.set_level(logging.DEBUG, logger="smart_battery_pilot.optimizer")
    build_plan(_slots(EXPORT), _battery(), _config(export_price_per_slot=per_slot))

    assert expected in caplog.text
