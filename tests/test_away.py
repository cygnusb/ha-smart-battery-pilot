"""Tests for the away periods."""

from datetime import date, datetime, timedelta, timezone

from smart_battery_pilot.forecast.away import (
    AwayPeriod,
    day_totals,
    overlaps,
    periods_from_list,
    periods_to_list,
    prune,
    running,
    typical_day_kwh,
)
from smart_battery_pilot.forecast.consumption import TrainingSample

TZ = timezone(timedelta(hours=1))


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def _day_samples(day: date, count: int, kwh: float = 1.0) -> list[TrainingSample]:
    # Spread the samples over the date itself so that even a 25 hour DST day
    # stays on one date; the exact times do not matter for the totals.
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    return [TrainingSample(start + timedelta(minutes=57 * i), kwh) for i in range(count)]


def test_running_finds_the_open_period():
    closed = AwayPeriod(_at(1, 8), _at(2, 8))
    open_ = AwayPeriod(_at(3, 8), None)
    assert running([closed, open_]) == open_
    assert running([closed]) is None


def test_an_hour_touching_the_start_overlaps():
    period = AwayPeriod(_at(5, 10, 30), _at(5, 12))
    now = _at(6, 0)
    assert overlaps(period, _at(5, 10), _at(5, 11), now) is True
    assert overlaps(period, _at(5, 12), _at(5, 13), now) is False
    assert overlaps(period, _at(5, 9), _at(5, 10), now) is False


def test_a_running_period_ends_now():
    period = AwayPeriod(_at(5, 10), None)
    now = _at(5, 12, 30)
    assert overlaps(period, _at(5, 12), _at(5, 13), now) is True
    assert overlaps(period, _at(5, 13), _at(5, 14), now) is False


def test_prune_keeps_running_and_recent():
    now = _at(1, 12)
    old = AwayPeriod(now - timedelta(days=70), now - timedelta(days=62))
    recent = AwayPeriod(now - timedelta(days=70), now - timedelta(days=60))
    open_ = AwayPeriod(now - timedelta(days=90), None)
    assert prune([old, recent, open_], now, timedelta(days=61)) == [recent, open_]


def test_periods_round_trip_and_skip_garbage():
    periods = [AwayPeriod(_at(1, 8), _at(2, 8)), AwayPeriod(_at(3, 8), None)]
    assert periods_from_list(periods_to_list(periods)) == periods
    assert periods_from_list([["x", None], None, ["2026-12-01T10:00:00+01:00"]]) == []
    assert periods_from_list("nonsense") == []


def test_day_totals_cover_whole_days_between_the_bounds():
    samples = []
    for d in range(1, 5):
        samples += _day_samples(date(2026, 12, d), 24, kwh=d)
    assert day_totals(samples, date(2026, 12, 2), date(2026, 12, 4)) == [
        (date(2026, 12, 2), 48.0),
        (date(2026, 12, 3), 72.0),
    ]


def test_typical_day_counts_dst_days():
    # Totals 24, 46 and 75 count; the 10 and 22 sample days are too patchy.
    samples = []
    for d, count, kwh in ((1, 24, 1.0), (2, 23, 2.0), (3, 25, 3.0), (4, 10, 100.0), (5, 22, 100.0)):
        day_samples = _day_samples(date(2026, 12, d), count, kwh)
        assert {s.start.date() for s in day_samples} == {date(2026, 12, d)}
        samples += day_samples
    assert typical_day_kwh(samples) == 46.0


def test_typical_day_without_full_days_is_none():
    assert typical_day_kwh(_day_samples(date(2026, 12, 1), 10)) is None
    assert typical_day_kwh([]) is None
