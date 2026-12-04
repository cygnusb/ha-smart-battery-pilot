"""Away periods: when nobody was home, and what a normal day consumes.

The integration keeps the periods itself. A switch has no long-term
statistics, and the recorder purges state history after 10 days, so the
history of the away switch cannot be reconstructed later. The periods are
small, so they are stored with the integration and pruned once they are too
old to matter for training.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from .consumption import TrainingSample

# A day with fewer samples has gaps in the history and says little about a
# normal day. 23 keeps the short day of the spring DST change.
MIN_SAMPLES_PER_DAY = 23


@dataclass(frozen=True, slots=True)
class AwayPeriod:
    """A stretch of time nobody was home; ``end`` is None while it runs."""

    start: datetime
    end: datetime | None


def running(periods: Sequence[AwayPeriod]) -> AwayPeriod | None:
    """The period that has not ended yet, if any."""
    for period in periods:
        if period.end is None:
            return period
    return None


def overlaps(period: AwayPeriod, start: datetime, end: datetime, now: datetime) -> bool:
    """Whether the half-open interval [start, end) touches the period.

    A running period counts as ending now.
    """
    period_end = now if period.end is None else period.end
    return period.start < end and start < period_end


def prune(periods: Sequence[AwayPeriod], now: datetime, keep: timedelta) -> list[AwayPeriod]:
    """Drop closed periods that ended before ``now - keep``; running ones stay."""
    cutoff = now - keep
    return [p for p in periods if p.end is None or p.end >= cutoff]


def periods_to_list(periods: Sequence[AwayPeriod]) -> list[list[str | None]]:
    """Serialise the periods as ISO strings for storage."""
    return [[p.start.isoformat(), None if p.end is None else p.end.isoformat()] for p in periods]


def periods_from_list(data: Any) -> list[AwayPeriod]:
    """Read stored periods back; malformed entries are skipped, never raised."""
    if not isinstance(data, list):
        return []
    periods: list[AwayPeriod] = []
    for item in data:
        try:
            raw_start, raw_end = item
            start = datetime.fromisoformat(raw_start)
            end = None if raw_end is None else datetime.fromisoformat(raw_end)
        except (TypeError, ValueError):
            continue
        periods.append(AwayPeriod(start, end))
    return periods


def _totals_by_date(samples: Sequence[TrainingSample]) -> dict[date, list[float]]:
    by_date: dict[date, list[float]] = defaultdict(list)
    for sample in samples:
        by_date[sample.start.date()].append(sample.kwh)
    return by_date


def day_totals(
    samples: Sequence[TrainingSample], first_day: date, before: date
) -> list[tuple[date, float]]:
    """Consumption per local date for ``first_day <= date < before``, ascending."""
    return [
        (day, sum(values))
        for day, values in sorted(_totals_by_date(samples).items())
        if first_day <= day < before
    ]


def typical_day_kwh(samples: Sequence[TrainingSample]) -> float | None:
    """Median daily consumption over the days with a full set of samples."""
    totals = [
        sum(values)
        for values in _totals_by_date(samples).values()
        if len(values) >= MIN_SAMPLES_PER_DAY
    ]
    return float(median(totals)) if totals else None
