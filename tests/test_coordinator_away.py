"""Coordinator side of away mode: periods, the training split, retrain cadence."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from types import SimpleNamespace

from homeassistant.helpers import issue_registry
from homeassistant.util import dt as dt_util
from test_coordinator import NOW, _coordinator, _FakeHass, _run

from smart_battery_pilot.const import CONF_CONSUMPTION_ENTITY, CONF_TRAINING_DAYS, DOMAIN
from smart_battery_pilot.diagnostics import async_get_config_entry_diagnostics
from smart_battery_pilot.forecast.away import AwayPeriod
from smart_battery_pilot.forecast.consumption import (
    MODEL_AWAY_PROFILE,
    ConsumptionForecaster,
    TrainingSample,
)
from smart_battery_pilot.health import CHECK_AWAY_NORMAL, issue_id

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


def _setup(**data):
    """A coordinator with an hourly energy meter; refreshes are only counted.

    The stub refresh would run a whole update, retraining on its own and
    spoiling every count of training runs.
    """
    hass = _FakeHass()
    hass.states.set("sensor.house", 0, {"unit_of_measurement": "kWh"})
    coord = _coordinator(hass, **{CONF_CONSUMPTION_ENTITY: "sensor.house", **data})
    refreshes: list[bool] = []

    async def _refresh():
        refreshes.append(True)

    coord.async_request_refresh = _refresh
    return coord, refreshes


def _rows(first: datetime, hours: int, kwh=lambda start: 0.5) -> list[dict]:
    starts = [first + i * HOUR for i in range(hours)]
    return [{"start": start, "mean": None, "change": kwh(start)} for start in starts]


def _serve(coord, rows: list[dict]) -> list[datetime]:
    """Answer every statistics query with ``rows``; returns the query times."""
    queries: list[datetime] = []

    async def _fetch(start, end, ids):
        queries.append(end)
        return {"sensor.house": rows}

    coord._fetch_statistics = _fetch
    return queries


def _samples(first: datetime, hours: int) -> list[TrainingSample]:
    return [TrainingSample(start=first + i * HOUR, kwh=0.5) for i in range(hours)]


# --- switching -----------------------------------------------------------------


def test_turning_away_on_opens_a_period_and_retrains():
    coord, refreshes = _setup()
    coord._last_training = NOW - HOUR
    coord._last_attempt = NOW - HOUR

    _run(coord.async_set_away(True, NOW))

    assert coord.away_periods == [AwayPeriod(NOW, None)]
    assert coord.away is True
    assert coord.forecaster.away is True
    assert coord._last_training is None
    assert coord._last_attempt is None
    assert refreshes == [True]
    assert coord._store._data["away_periods"] == [[NOW.isoformat(), None]]

    # Already on: nothing to record, nothing to re-plan.
    _run(coord.async_set_away(True, NOW + HOUR))
    assert coord.away_periods == [AwayPeriod(NOW, None)]
    assert refreshes == [True]


def test_turning_away_off_closes_the_period():
    coord, refreshes = _setup()
    _run(coord.async_set_away(True, NOW))
    _run(coord.async_set_away(False, NOW + 3 * DAY))

    assert coord.away_periods == [AwayPeriod(NOW, NOW + 3 * DAY)]
    assert coord.away is False
    assert coord.forecaster.away is False
    assert refreshes == [True, True]


def test_restart_while_away_keeps_the_period_open():
    coord, refreshes = _setup()
    coord._store._data = {"away_periods": [[NOW.isoformat(), None]]}
    _run(coord.async_setup())
    # The first refresh runs before the switch restores its state; it already
    # plans for an empty house.
    assert coord.away is True

    coord.restore_away(True, NOW + 2 * DAY)

    assert coord.away_periods == [AwayPeriod(NOW, None)]
    assert coord.away is True
    assert refreshes == []


def test_setup_with_a_model_and_a_running_period_is_away():
    """The flag is not stored with the model: it must be set after loading it."""
    coord, _ = _setup()
    model = ConsumptionForecaster()
    model.train(_samples(NOW - 30 * DAY, 30 * 24))
    coord._store._data = {
        "model": model.to_dict(),
        "away_periods": [[NOW.isoformat(), None]],
    }
    _run(coord.async_setup())

    assert coord.away is True
    assert coord.forecaster.away is True


def _with_away_profile(coord):
    coord.forecaster.train(
        _samples(NOW - 30 * DAY, 30 * 24),
        away_samples=_samples(NOW - 2 * DAY, 48),
    )
    assert coord.forecaster.away_profile


def test_switching_on_clears_the_previous_away_profile():
    coord, _ = _setup()
    _with_away_profile(coord)

    _run(coord.async_set_away(True, NOW))

    assert coord.forecaster.away_profile == {}


def test_switching_off_clears_the_away_profile():
    coord, _ = _setup()
    _run(coord.async_set_away(True, NOW))
    _with_away_profile(coord)

    _run(coord.async_set_away(False, NOW + DAY))

    assert coord.forecaster.away_profile == {}


def test_a_restore_that_changes_nothing_keeps_the_away_profile():
    coord, _ = _setup()
    coord._store._data = {"away_periods": [[NOW.isoformat(), None]]}
    _run(coord.async_setup())
    _with_away_profile(coord)

    coord.restore_away(True, NOW + DAY)

    assert coord.forecaster.away_profile


def test_restored_off_closes_a_running_period_at_restore():
    coord, refreshes = _setup()
    coord._store._data = {"away_periods": [[NOW.isoformat(), None]]}
    _run(coord.async_setup())
    restored_at = NOW + 2 * DAY

    coord.restore_away(False, restored_at)

    assert coord.away_periods == [AwayPeriod(NOW, restored_at)]
    assert coord.away is False
    assert coord.forecaster.away is False
    assert coord._store._data["away_periods"] == [[NOW.isoformat(), restored_at.isoformat()]]
    assert refreshes == []


def test_restored_on_without_a_period_opens_one_at_restore():
    coord, _ = _setup()
    coord.restore_away(True, NOW)
    assert coord.away_periods == [AwayPeriod(NOW, None)]
    assert coord.forecaster.away is True


def test_a_stored_period_without_timezone_is_skipped():
    """Comparing it with the aware times of the samples would raise."""
    coord, _ = _setup()
    naive = NOW.replace(tzinfo=None).isoformat()
    coord._store._data = {
        "away_periods": [[naive, None], [NOW.isoformat(), (NOW + DAY).isoformat()]]
    }
    _run(coord.async_setup())
    assert coord.away_periods == [AwayPeriod(NOW, NOW + DAY)]
    assert coord.away is False


# --- training split ---------------------------------------------------------------


def test_hours_overlapping_the_edges_count_as_away():
    coord, _ = _setup()
    day = NOW.replace(hour=0, minute=0)
    coord.away_periods = [
        AwayPeriod(day.replace(hour=10, minute=30), day.replace(hour=14, minute=30))
    ]
    samples = _samples(day.replace(hour=9), 8)  # 09:00 .. 16:00

    normal, away = coord._split_away(samples, day.replace(hour=20))

    assert [s.start for s in normal] == [day.replace(hour=h) for h in (9, 15, 16)]
    # The period is over: its hours go nowhere.
    assert away == []


def test_samples_of_the_running_period_feed_the_away_profile():
    coord, _ = _setup()
    day = NOW.replace(hour=0, minute=0)
    coord.away_periods = [AwayPeriod(day.replace(hour=10), None)]
    samples = _samples(day.replace(hour=8), 6)  # 08:00 .. 13:00

    normal, away = coord._split_away(samples, day.replace(hour=14))

    assert [s.start for s in normal] == [day.replace(hour=h) for h in (8, 9)]
    assert [s.start for s in away] == [day.replace(hour=h) for h in (10, 11, 12, 13)]


# --- retraining -----------------------------------------------------------------


def test_retrain_every_six_hours_while_away():
    coord, _ = _setup()
    queries = _serve(coord, _rows(NOW - 2 * DAY, 48))

    async def scenario():
        await coord.async_set_away(True, NOW)
        await coord._maybe_retrain(NOW)
        assert len(queries) == 1
        await coord._maybe_retrain(NOW + 5 * HOUR)
        assert len(queries) == 1
        await coord._maybe_retrain(NOW + 6 * HOUR)
        assert len(queries) == 2

        # Back home: the toggle retrains once, then daily again.
        await coord.async_set_away(False, NOW + 7 * HOUR)
        await coord._maybe_retrain(NOW + 7 * HOUR)
        assert len(queries) == 3
        await coord._maybe_retrain(NOW + 13 * HOUR)
        assert len(queries) == 3
        await coord._maybe_retrain(NOW + 31 * HOUR)
        assert len(queries) == 4

    _run(scenario())


def test_all_hours_away_still_trains_and_does_not_warn(caplog):
    coord, _ = _setup()
    _serve(coord, _rows(NOW - 2 * DAY, 48))
    calls: list[tuple[list, bool, list]] = []
    train = coord.forecaster.train

    def _spy(samples, require_temperature=False, away_samples=()):
        calls.append((list(samples), require_temperature, list(away_samples)))
        train(samples, require_temperature, away_samples)

    coord.forecaster.train = _spy

    async def scenario():
        await coord.async_set_away(True, NOW - 3 * DAY)
        with caplog.at_level(logging.WARNING):
            await coord._maybe_retrain(NOW)

    _run(scenario())

    [(normal, _, away)] = calls
    assert normal == []
    assert len(away) == 48
    assert coord._last_training == NOW
    assert coord.forecaster.away_model == MODEL_AWAY_PROFILE
    assert "No statistics found" not in caplog.text


def test_periods_are_pruned_after_the_training_window():
    coord, _ = _setup(**{CONF_TRAINING_DAYS: 60})
    _serve(coord, _rows(NOW - 2 * DAY, 48))
    kept = AwayPeriod(NOW - 65 * DAY, NOW - 60 * DAY)
    coord.away_periods = [AwayPeriod(NOW - 70 * DAY, NOW - 62 * DAY), kept]

    _run(coord._maybe_retrain(NOW))

    assert coord.away_periods == [kept]
    assert coord._store._data["away_periods"] == [[kept.start.isoformat(), kept.end.isoformat()]]


def _away_since(left_after_midnight: timedelta, away_day_kwh: float):
    """A household of 10 kWh a day, away since some time three days back."""
    coord, _ = _setup()
    now = dt_util.as_local(NOW)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    left = midnight - 3 * DAY + left_after_midnight
    history = 20 * 24
    hours = history + int((now - left) / HOUR)
    _serve(
        coord,
        _rows(
            left - history * HOUR,
            hours,
            lambda start: (away_day_kwh if start >= left else 10.0) / 24,
        ),
    )

    async def scenario():
        await coord.async_set_away(True, left)
        coord.async_start_health()
        await coord._maybe_retrain(now)

    _run(scenario())
    return coord, now


def test_away_days_reach_the_health_monitor():
    """Two full days at 90 % of a typical day: the switch was left on."""
    coord, now = _away_since(timedelta(0), 9.0)
    key = (DOMAIN, issue_id(coord.entry.entry_id, CHECK_AWAY_NORMAL))

    assert CHECK_AWAY_NORMAL in coord.health.issues(enabled=True, dry_run=False)
    assert key in issue_registry.issues

    # Back home: the check clears with the switch, before any retrain.
    _run(coord.async_set_away(False, now))
    assert CHECK_AWAY_NORMAL not in coord.health.issues(enabled=True, dry_run=False)
    assert key not in issue_registry.issues


def test_the_day_of_leaving_is_not_judged():
    """Left at 01:00 two days ago: only yesterday is a whole day away."""
    coord, _ = _away_since(DAY + HOUR, 10.0)
    assert CHECK_AWAY_NORMAL not in coord.health.issues(enabled=True, dry_run=False)


def test_never_using_the_switch_changes_nothing():
    """The same statistics train the same model as before away mode existed."""
    coord, _ = _setup()
    rows = _rows(NOW - 30 * DAY, 30 * 24, lambda start: 0.3 + 0.1 * (start.hour % 5))
    _serve(coord, rows)

    _run(coord._maybe_retrain(NOW))

    before = ConsumptionForecaster()
    before.train(coord._build_samples(rows, [], {}), False)
    assert coord.forecaster.to_dict() == before.to_dict()
    assert coord._store._data["away_periods"] == []
    assert coord.health.issues(enabled=True, dry_run=False) == {}


# --- diagnostics -----------------------------------------------------------------


def test_diagnostics_show_the_away_state():
    coord, _ = _setup()
    _run(coord.async_set_away(True, NOW))
    entry = SimpleNamespace(
        data=dict(coord.entry.data),
        options={},
        runtime_data=SimpleNamespace(coordinator=coord, executor=SimpleNamespace(decisions=[])),
    )

    dump = _run(async_get_config_entry_diagnostics(coord.hass, entry))

    assert dump["runtime"]["away"] == {
        "on": True,
        "periods": [[NOW.isoformat(), None]],
        "model": "base_load",
        "base_load_kwh": coord.forecaster.base_load_kwh,
        "profile": {},
    }
