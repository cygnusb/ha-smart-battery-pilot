"""Tests for consumption and PV forecasting."""

from datetime import datetime, timedelta, timezone
import math
import statistics

import pytest

from smart_battery_pilot.forecast import consumption
from smart_battery_pilot.forecast.consumption import (
    MIN_REGRESSION_SAMPLES,
    ConsumptionForecaster,
    TrainingSample,
)
from smart_battery_pilot.forecast.pv import pv_kwh_for_slot

TZ = timezone(timedelta(hours=2))

# Enough history for the ridge regression, too little to hold two weeks back
# and compare it with the profile: these tests are about the ridge itself.
RIDGE_ONLY_DAYS = 20


def _synthetic_samples(days: int, with_temp: bool = False) -> list[TrainingSample]:
    """Synthetic household: base 0.3 kWh/h, morning/evening peaks, weekend +20%."""
    samples = []
    start = datetime(2026, 4, 1, 0, 0, tzinfo=TZ)
    for d in range(days):
        for h in range(24):
            when = start + timedelta(days=d, hours=h)
            kwh = 0.3
            if 6 <= h <= 8:
                kwh += 0.5
            if 18 <= h <= 21:
                kwh += 0.8
            if when.weekday() >= 5:
                kwh *= 1.2
            temp = 10.0 + 8 * (h - 12) / 12 if with_temp else None
            samples.append(TrainingSample(start=when, kwh=kwh, temperature=temp))
    return samples


def test_profile_fallback_with_few_days():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=5))
    assert forecaster.model_type == "hourly_profile"

    monday_evening = datetime(2026, 6, 8, 19, 0, tzinfo=TZ)
    monday_night = datetime(2026, 6, 8, 2, 0, tzinfo=TZ)
    assert forecaster.predict_kwh(monday_evening, 1.0) == pytest.approx(1.1, abs=0.05)
    assert forecaster.predict_kwh(monday_night, 1.0) == pytest.approx(0.3, abs=0.05)


def test_ridge_with_enough_days():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=RIDGE_ONLY_DAYS))
    assert forecaster.model_type == "ridge_regression"

    evening = forecaster.predict_kwh(datetime(2026, 6, 8, 19, 30, tzinfo=TZ), 1.0)
    night = forecaster.predict_kwh(datetime(2026, 6, 8, 2, 0, tzinfo=TZ), 1.0)
    # Smooth model: peaks less sharp than profile, but ordering must hold
    assert evening > night
    assert evening > 0.6
    assert 0.0 <= night < 0.6


def test_slot_scaling():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=5))
    when = datetime(2026, 6, 8, 2, 0, tzinfo=TZ)
    full = forecaster.predict_kwh(when, 1.0)
    quarter = forecaster.predict_kwh(when, 0.25)
    assert quarter == pytest.approx(full / 4)


def test_empty_training_uses_default():
    forecaster = ConsumptionForecaster()
    forecaster.train([])
    assert forecaster.model_type == "default"
    assert forecaster.predict_kwh(datetime(2026, 6, 8, 12, 0, tzinfo=TZ), 1.0) > 0


def test_heat_pump_flag_uses_sparse_temperature():
    """has_heat_pump forces the heating-demand feature even with few temp samples."""
    samples = _synthetic_samples(days=RIDGE_ONLY_DAYS, with_temp=False)
    for i, s in enumerate(samples):
        if i % 5 == 0:
            samples[i] = TrainingSample(start=s.start, kwh=s.kwh, temperature=5.0)
    forced = ConsumptionForecaster()
    forced.train(samples, require_temperature=True)
    assert forced._uses_temperature is True

    auto = ConsumptionForecaster()
    auto.train(samples)
    assert auto._uses_temperature is False


def test_roundtrip_serialization():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=RIDGE_ONLY_DAYS, with_temp=True))
    restored = ConsumptionForecaster.from_dict(forecaster.to_dict())
    when = datetime(2026, 6, 8, 19, 0, tzinfo=TZ)
    assert restored.predict_kwh(when, 1.0, temperature=5.0) == pytest.approx(
        forecaster.predict_kwh(when, 1.0, temperature=5.0)
    )


def test_pv_distribution():
    now = datetime(2026, 6, 11, 8, 0, tzinfo=TZ)
    noon = pv_kwh_for_slot(datetime(2026, 6, 11, 13, 0, tzinfo=TZ), 1.0, 30.0, 20.0, now)
    night = pv_kwh_for_slot(datetime(2026, 6, 11, 23, 0, tzinfo=TZ), 1.0, 30.0, 20.0, now)
    tomorrow_noon = pv_kwh_for_slot(datetime(2026, 6, 12, 13, 0, tzinfo=TZ), 1.0, 30.0, 20.0, now)
    assert noon > 2.0  # noon hour carries far more than average
    assert night == 0.0
    assert tomorrow_noon == pytest.approx(noon * 20 / 30, rel=0.05)

    # Sum over all hours of today ≈ daily total
    total = sum(
        pv_kwh_for_slot(datetime(2026, 6, 11, h, 0, tzinfo=TZ), 1.0, 30.0, None, now)
        for h in range(24)
    )
    assert total == pytest.approx(30.0, rel=0.02)


def test_pv_none_forecast():
    now = datetime(2026, 6, 11, 8, 0, tzinfo=TZ)
    assert pv_kwh_for_slot(now, 1.0, None, None, now) == 0.0


def _with_frozen_hours(
    samples: list[TrainingSample], hours: range, days: int
) -> list[TrainingSample]:
    """Pin `hours` to exactly 0.0 on the first `days` days, as a stuck meter does."""
    out = []
    first = min(s.start for s in samples).date()
    for s in samples:
        stuck = (s.start.date() - first).days < days and s.start.hour in hours
        out.append(TrainingSample(s.start, 0.0, s.temperature) if stuck else s)
    return out


def test_frozen_meter_samples_are_dropped():
    """A meter stuck at 0 W must not drag the afternoon forecast down.

    Fronius `P_Load` reports a constant 0 W for whole hours while the rest of
    the inverter data keeps flowing; those hours reach training as genuine
    zeroes and the model learns an afternoon hole that is not there.
    """
    clean = _synthetic_samples(days=RIDGE_ONLY_DAYS)
    poisoned = _with_frozen_hours(clean, range(13, 18), days=13)

    good = ConsumptionForecaster()
    good.train(clean)
    bad = ConsumptionForecaster()
    bad.train(poisoned)

    # Under-forecasting is the harmful direction: the planner then spends the
    # battery before the evening peak. Filtering cannot recover the discarded
    # hours, so it lands high - that is the safe side.
    for hour in (14, 15, 16):
        when = datetime(2026, 6, 8, hour, 0, tzinfo=TZ)
        reference = good.predict_kwh(when, 1.0)
        assert reference > bad.predict_kwh(when, 1.0) * 0.6
        assert bad.predict_kwh(when, 1.0) >= reference


def test_exact_zero_samples_never_train():
    forecaster = ConsumptionForecaster()
    samples = _synthetic_samples(days=RIDGE_ONLY_DAYS)
    forecaster.train(samples + [TrainingSample(s.start, 0.0, None) for s in samples])
    assert forecaster.sample_count == len(samples)


def test_all_zero_history_falls_back_to_default():
    """Dropping implausible samples must not leave the model untrained."""
    forecaster = ConsumptionForecaster()
    forecaster.train([TrainingSample(s.start, 0.0, None) for s in _synthetic_samples(5)])
    assert forecaster.model_type == "default"
    assert forecaster.predict_kwh(datetime(2026, 6, 8, 12, 0, tzinfo=TZ), 1.0) > 0


def test_retraining_on_a_shorter_history_drops_the_ridge_model():
    """A ridge fitted on an earlier history must not survive a smaller one.

    Pointing the integration at a different consumption entity restarts the
    history at zero. The profile is refitted from the new entity, but the
    ridge was kept because it is only ever *replaced*, never cleared - so
    prediction kept answering from a model fitted to the old sensor.
    """
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=RIDGE_ONLY_DAYS))
    assert forecaster.model_type == "ridge_regression"

    # New entity: five days of a household drawing twice as much.
    fresh = [TrainingSample(s.start, s.kwh * 2, s.temperature) for s in _synthetic_samples(days=5)]
    forecaster.train(fresh)

    assert forecaster.model_type == "hourly_profile"
    evening = datetime(2026, 6, 8, 19, 0, tzinfo=TZ)
    assert forecaster.predict_kwh(evening, 1.0) == pytest.approx(2.2, abs=0.1)


def test_restored_model_ignores_weights_that_its_sample_count_cannot_justify():
    """Stored weights below the regression threshold are stale by definition."""
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(days=RIDGE_ONLY_DAYS))
    stored = forecaster.to_dict()
    stored["sample_count"] = MIN_REGRESSION_SAMPLES - 1

    restored = ConsumptionForecaster.from_dict(stored)
    assert restored.model_type == "hourly_profile"


# --- model selection by holdout skill ---------------------------------------------


def _history(days: int, kwh_at, temp_at=None) -> list[TrainingSample]:
    start = datetime(2026, 4, 1, 0, 0, tzinfo=TZ)
    samples = []
    for d in range(days):
        for h in range(24):
            temp = temp_at(d, h) if temp_at else None
            samples.append(
                TrainingSample(start + timedelta(days=d, hours=h), kwh_at(d, h, temp), temp)
            )
    return samples


def _block_history(days: int = 40) -> list[TrainingSample]:
    """Flat base load plus a two-hour appliance run at 13:00 every day."""
    return _history(days, lambda d, h, temp: 0.3 + (2.0 if h in (13, 14) else 0.0))


def _temperature_history(days: int = 40) -> list[TrainingSample]:
    """Smooth daily wave plus heating that grows as the weeks get colder."""

    def temp_at(d: int, h: int) -> float:
        slow = 12.0 - 0.35 * d + 3.0 * math.sin(2 * math.pi * d / 9)
        return slow + 2.0 * math.sin(2 * math.pi * (h - 9) / 24)

    def kwh_at(d: int, h: int, temp: float) -> float:
        wave = 0.2 * math.sin(2 * math.pi * (h - 6) / 24)
        return 0.6 + wave + 0.15 * max(0.0, 15.0 - temp)

    return _history(days, kwh_at, temp_at)


def _ridge_of(forecaster: ConsumptionForecaster, when: datetime) -> float:
    """What the fitted ridge says, whichever model is selected."""
    return consumption._ridge_kwh_per_hour(
        forecaster._weights, forecaster._uses_temperature, when, None
    )


def test_a_sharp_daily_block_selects_the_profile():
    """Two harmonics cannot draw a two-hour block; the profile can."""
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())

    assert forecaster.model_type == "hourly_profile"
    errors = forecaster.holdout_mae
    assert errors["hourly_profile"] < errors["ridge_regression"]

    block = datetime(2026, 6, 8, 13, 0, tzinfo=TZ)
    before = datetime(2026, 6, 8, 10, 0, tzinfo=TZ)
    assert forecaster.predict_kwh(block, 1.0) == pytest.approx(2.3, abs=0.05)
    assert forecaster.predict_kwh(before, 1.0) == pytest.approx(0.3, abs=0.05)
    # The ridge is still fitted, and smears the block over the hours around it.
    assert abs(_ridge_of(forecaster, block) - 2.3) > 0.5
    assert abs(_ridge_of(forecaster, before) - 0.3) > 0.2


def test_a_temperature_driven_load_keeps_the_ridge():
    """The profile only knows the hour; a cold spell needs the temperature."""
    forecaster = ConsumptionForecaster()
    forecaster.train(_temperature_history())

    assert forecaster.model_type == "ridge_regression"
    errors = forecaster.holdout_mae
    assert errors["ridge_regression"] < errors["hourly_profile"]

    when = datetime(2026, 6, 8, 12, 0, tzinfo=TZ)
    cold = forecaster.predict_kwh(when, 1.0, temperature=-5.0)
    mild = forecaster.predict_kwh(when, 1.0, temperature=14.0)
    assert cold > mild + 1.0


def test_no_comparison_without_two_weeks_to_hold_back():
    """Below the comparison threshold the ridge is used exactly as before."""
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history(days=27))

    assert forecaster.model_type == "ridge_regression"
    assert forecaster.holdout_mae is None


def test_a_tie_keeps_the_ridge(monkeypatch):
    monkeypatch.setattr(consumption, "_mean_abs_error", lambda predict, samples: 0.1)
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())

    assert forecaster.holdout_mae == {"ridge_regression": 0.1, "hourly_profile": 0.1}
    assert forecaster.model_type == "ridge_regression"


def test_out_of_order_samples_are_split_by_time():
    ordered = ConsumptionForecaster()
    ordered.train(_block_history())
    shuffled = ConsumptionForecaster()
    shuffled.train(list(reversed(_block_history())))

    assert shuffled.model_type == ordered.model_type
    assert shuffled.holdout_mae == pytest.approx(ordered.holdout_mae)


def test_retraining_on_a_shorter_history_drops_the_selection():
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())
    assert forecaster.model_type == "hourly_profile"

    forecaster.train(_block_history(days=RIDGE_ONLY_DAYS))

    assert forecaster.model_type == "ridge_regression"
    assert forecaster.holdout_mae is None


def test_selection_survives_a_round_trip():
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())

    restored = ConsumptionForecaster.from_dict(forecaster.to_dict())

    assert restored.model_type == "hourly_profile"
    assert restored.holdout_mae == forecaster.holdout_mae
    block = datetime(2026, 6, 8, 13, 0, tzinfo=TZ)
    assert restored.predict_kwh(block, 1.0) == pytest.approx(forecaster.predict_kwh(block, 1.0))

    ridge = ConsumptionForecaster()
    ridge.train(_temperature_history())
    restored = ConsumptionForecaster.from_dict(ridge.to_dict())
    assert restored.model_type == "ridge_regression"
    assert restored.holdout_mae == ridge.holdout_mae


def test_stored_model_without_a_selection_loads_as_ridge():
    """A model stored before the comparison existed keeps predicting as it did."""
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())
    stored = forecaster.to_dict()
    del stored["selected_model"]
    del stored["holdout_mae"]

    restored = ConsumptionForecaster.from_dict(stored)

    assert restored.model_type == "ridge_regression"
    assert restored.holdout_mae is None
    block = datetime(2026, 6, 8, 13, 0, tzinfo=TZ)
    assert restored.predict_kwh(block, 1.0) == pytest.approx(_ridge_of(forecaster, block))


def test_unknown_stored_selection_is_ignored():
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())
    stored = forecaster.to_dict()
    stored["selected_model"] = "something_else"
    stored["holdout_mae"] = "nonsense"

    restored = ConsumptionForecaster.from_dict(stored)

    assert restored.model_type == "ridge_regression"
    assert restored.holdout_mae is None


# --- away mode: base load and away profile -----------------------------------------


def _away_run(days: int, kwh_at, first_day: int = 40) -> list[TrainingSample]:
    """Away samples on the days right after a 40-day normal history."""
    start = datetime(2026, 4, 1, 0, 0, tzinfo=TZ) + timedelta(days=first_day)
    return [
        TrainingSample(start + timedelta(days=d, hours=h), kwh_at(d, h))
        for d in range(days)
        for h in range(24)
    ]


def test_base_load_is_the_median_of_night_hours_of_the_last_two_weeks():
    samples = _history(30, lambda d, h, temp: (0.2 if d >= 16 else 0.6) if 1 <= h <= 4 else 0.5)
    forecaster = ConsumptionForecaster()
    forecaster.train(samples)

    assert forecaster.base_load_kwh == pytest.approx(0.2)


def test_base_load_falls_back_to_the_lower_quartile():
    kept = [s for s in _synthetic_samples(2) if s.start.hour not in range(1, 5)]
    forecaster = ConsumptionForecaster()
    forecaster.train(kept)

    assert forecaster.base_load_kwh == statistics.quantiles([s.kwh for s in kept], n=4)[0]


def test_base_load_without_history_is_the_mean():
    assert ConsumptionForecaster().base_load_kwh == 0.5


def test_away_forecast_starts_at_base_load():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=_away_run(1, lambda d, h: 0.1)[:10])
    forecaster.away = True

    for hour in (3, 14, 19):
        when = datetime(2026, 6, 8, hour, 0, tzinfo=TZ)
        assert forecaster.predict_kwh(when, 1.0) == pytest.approx(forecaster.base_load_kwh)
    assert forecaster.away_model == "base_load"


def test_away_profile_follows_the_running_absence():
    def kwh_at(d: int, h: int) -> float:
        if h == 14:
            return 1.0 if d == 1 else 0.2
        return 0.1

    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=_away_run(2, kwh_at))
    forecaster.away = True

    assert forecaster.away_model == "away_profile"
    # Ages count from the newest away sample (day 1, 23:00).
    w1 = 0.5 ** (1 + 9 / 24)
    w2 = 0.5 ** (9 / 24)
    expected = (1.0 * w2 + 0.2 * w1) / (w1 + w2)
    assert expected > 0.6
    when = datetime(2026, 6, 8, 14, 0, tzinfo=TZ)
    assert forecaster.predict_kwh(when, 1.0) == pytest.approx(expected)
    assert forecaster.predict_kwh(when, 2.0) == pytest.approx(2 * expected)


def test_clearing_the_away_profile_falls_back_to_the_base_load():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=_away_run(2, lambda d, h: 0.1))
    forecaster.away = True
    assert forecaster.away_model == "away_profile"

    forecaster.clear_away_profile()

    assert forecaster.away_profile == {}
    assert forecaster.away_model == "base_load"


def test_away_profile_gaps_use_the_base_load():
    away = [s for s in _away_run(2, lambda d, h: 0.1) if s.start.hour != 9]
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=away)
    forecaster.away = True

    assert forecaster.away_model == "away_profile"
    nine = datetime(2026, 6, 8, 9, 0, tzinfo=TZ)
    assert forecaster.predict_kwh(nine, 1.0) == pytest.approx(forecaster.base_load_kwh)


def test_away_samples_use_the_normal_floor():
    normal = _history(30, lambda d, h, temp: 1.0)
    start = datetime(2026, 6, 1, tzinfo=TZ)
    away = [TrainingSample(start + timedelta(hours=h), 0.01) for h in range(24)]
    away += [TrainingSample(start + timedelta(days=1, hours=h), 0.1) for h in range(24)]
    forecaster = ConsumptionForecaster()
    forecaster.train(normal, away_samples=away)

    assert forecaster.away_profile == {h: pytest.approx(0.1) for h in range(24)}
    assert forecaster.away_model == "away_profile"


def test_turning_away_off_restores_the_normal_forecast():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=_away_run(2, lambda d, h: 0.1))
    when = datetime(2026, 6, 8, 19, 0, tzinfo=TZ)
    before = forecaster.predict_kwh(when, 1.0, temperature=5.0)

    forecaster.away = True
    assert forecaster.predict_kwh(when, 1.0, temperature=5.0) == pytest.approx(0.1)
    forecaster.away = False

    assert forecaster.predict_kwh(when, 1.0, temperature=5.0) == before


def test_normal_model_ignores_away_samples():
    plain = ConsumptionForecaster()
    plain.train(_synthetic_samples(30))
    with_away = ConsumptionForecaster()
    with_away.train(_synthetic_samples(30), away_samples=_away_run(2, lambda d, h: 0.1))

    for key in ("weights", "profile", "selected_model"):
        assert with_away.to_dict()[key] == plain.to_dict()[key]


def test_training_with_only_away_samples_keeps_the_normal_model():
    forecaster = ConsumptionForecaster()
    forecaster.train(_block_history())
    before = forecaster.to_dict()

    forecaster.train([], away_samples=_away_run(2, lambda d, h: 0.1))

    after = forecaster.to_dict()
    for key in ("weights", "profile", "mean_kwh", "sample_count", "base_load_kwh", "holdout_mae"):
        assert after[key] == before[key]
    assert forecaster.model_type == "hourly_profile"
    assert forecaster.away_model == "away_profile"
    assert len(forecaster.away_profile) == 24


def test_after_a_return_the_ridge_forecasts_while_the_holdout_is_thin():
    """Accepted per the spec: the days of the absence leave the holdout thin.

    The profile wins with an unbroken history. With the ten days of an
    absence missing just before the newest samples, the holdout holds too
    little to compare on, so the ridge forecasts until the gap has left it.
    """
    full = _block_history(50)
    forecaster = ConsumptionForecaster()
    forecaster.train(full)
    assert forecaster.model_type == "hourly_profile"

    first_day = full[0].start + timedelta(days=36)
    after_return = [s for s in full if not first_day <= s.start < first_day + timedelta(days=10)]
    forecaster = ConsumptionForecaster()
    forecaster.train(after_return)

    assert forecaster.model_type == "ridge_regression"
    assert forecaster.holdout_mae is None


def test_away_state_survives_to_dict():
    forecaster = ConsumptionForecaster()
    forecaster.train(_synthetic_samples(30), away_samples=_away_run(2, lambda d, h: 0.1 + h / 100))

    restored = ConsumptionForecaster.from_dict(forecaster.to_dict())

    assert restored.base_load_kwh == forecaster.base_load_kwh
    assert restored.away_profile == forecaster.away_profile
    assert restored.away_model == "away_profile"

    stored = forecaster.to_dict()
    del stored["base_load_kwh"]
    del stored["away_profile"]
    old = ConsumptionForecaster.from_dict(stored)
    assert old.base_load_kwh == old._mean_kwh
    assert old.away_profile == {}
    assert old.away_model == "base_load"
