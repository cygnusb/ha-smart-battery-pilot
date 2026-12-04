"""Consistency checks: does what the plan counts on really happen?

The plan rests on assumptions nothing else verifies: a script that returned
really changed the battery's mode, auto and idle slots really charge from surplus,
the SOC sensor is alive. When one fails nothing errors, the plan and the
battery just drift apart. These checks compare the two and name the problem.
They only ever report; no plan or script call depends on them.

No Home Assistant imports, like the optimizer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
import logging
from typing import Any

from .const import ACTION_AUTO, ACTION_CHARGE, ACTION_EXPORT, ACTION_IDLE
from .forecast.away import AwayPeriod

_LOGGER = logging.getLogger(__name__)

CHECK_SCRIPT_FAILING = "script_failing"
CHECK_PLAN_INVALID = "plan_invalid"
CHECK_EXTERNAL_STUCK = "external_control_stuck"
CHECK_SOC_FROZEN = "soc_frozen"
CHECK_PV_REMAINING = "pv_today_is_remaining"
CHECK_CAPACITY = "capacity_mismatch"
CHECK_CHARGE = "charge_ineffective"
CHECK_IDLE = "idle_discharges"
CHECK_EXPORT = "export_ineffective"
CHECK_COVER = "auto_not_covering"
CHECK_CAPTURE = "auto_not_capturing"
CHECK_RESERVE = "reserve_not_enforced"
CHECK_AWAY_SHORT = "away_short"
CHECK_AWAY_NORMAL = "away_normal"

ALL_CHECKS = (
    CHECK_SCRIPT_FAILING,
    CHECK_PLAN_INVALID,
    CHECK_EXTERNAL_STUCK,
    CHECK_SOC_FROZEN,
    CHECK_PV_REMAINING,
    CHECK_CAPACITY,
    CHECK_CHARGE,
    CHECK_IDLE,
    CHECK_EXPORT,
    CHECK_COVER,
    CHECK_CAPTURE,
    CHECK_RESERVE,
    CHECK_AWAY_SHORT,
    CHECK_AWAY_NORMAL,
)
# These say something about the sensors or the plan, so they hold in dry-run too.
_WITHOUT_STEERING = frozenset(
    {
        CHECK_PLAN_INVALID,
        CHECK_SOC_FROZEN,
        CHECK_PV_REMAINING,
        CHECK_CAPACITY,
        CHECK_AWAY_SHORT,
        CHECK_AWAY_NORMAL,
    }
)

# The Away switch is meant for absences of a day or more. Several short ones in
# a week mean it is used as a presence toggle, which skews the learned load.
AWAY_SHORT_HOURS = 12
AWAY_SHORT_WINDOW = timedelta(days=7)
AWAY_SHORT_COUNT = 3
# A day at this share of a typical day or more does not look like an empty house.
AWAY_NORMAL_SHARE = 0.7
AWAY_NORMAL_DAYS = 2

STRIKES = 3  # days (or capacity windows) in a row before a check fires
HISTORY_DAYS = 7  # daily verdicts kept for the diagnostics
MAX_FLOW_SAMPLES = 180  # a minute apart, more than the longest span holds
SCRIPT_FAILURES = 3
PLAN_INVALID_AFTER = timedelta(hours=12)
EXTERNAL_STUCK_AFTER = timedelta(hours=24)
# A longer gap is a restart or an outage: what moved in it has no known mode.
MAX_SEGMENT = timedelta(hours=2)
# The BMS tapers near the top, and the battery rightly stops near the floor.
SOC_MARGIN = 5.0

MIN_AUTO_SHARE = 0.10  # of capacity at stake before an auto day says anything
MIN_FORCED_SHARE = 0.05  # the same for charge and export slots
AUTO_BAD = 0.20
AUTO_GOOD = 0.50
FORCED_BAD = 0.50
FORCED_GOOD = 0.75
IDLE_MIN_HOURS = 1.0
IDLE_LEAK_BAD = 0.05  # of capacity
IDLE_LEAK_GOOD = 0.02
# Auto below the backup reserve: what the battery gives there, from its
# highest point, so an integer SOC flickering by one point moves nothing.
RESERVE_LEAK_BAD = 0.03  # of capacity
RESERVE_LEAK_GOOD = 0.01
RESERVE_MIN_HOURS = 1.0

FROZEN_MIN_TIME = timedelta(hours=2)
FROZEN_MIN_MOVED = 0.10  # of capacity

PV_MIN_HIGH_KWH = 2.0
PV_LAST_BAD = 0.15
PV_LAST_GOOD = 0.50

# Middle of the SOC range only: outside it the BMS tapers and recalibrates.
CAPACITY_SOC_LOW = 15.0
CAPACITY_SOC_HIGH = 90.0
CAPACITY_WINDOW_SOC = 40.0
CAPACITY_BAD = 0.25
CAPACITY_GOOD = 0.15


def issue_id(entry_id: str, check: str) -> str:
    """Issue registry id of one check on one config entry."""
    return f"{check}_{entry_id}"


@dataclass(frozen=True, slots=True)
class Observation:
    """The battery and what was asked of it at one instant."""

    at: datetime
    day: str  # local date, where a day's verdict closes
    steering: bool  # the pilot really drives the battery
    action: str | None  # mode really applied
    power_w: float = 0.0  # what the current slot asked the script for
    soc: float | None = None
    charge_kwh: float | None = None
    discharge_kwh: float | None = None
    pv_w: float | None = None
    load_w: float | None = None  # the house without a car
    no_pv_expected: bool = False  # no PV forecast for this slot: dark
    ev_active: bool = False
    external: bool = False
    pv_today_kwh: float | None = None  # only set in daylight, when the plan uses it
    capacity_kwh: float = 0.0
    floor_soc: float = 0.0  # min SOC, or the reserve above it
    reserve_soc: float | None = None  # the backup reserve in force
    reserve_block: bool = False  # the pilot's fallback discharge block is on
    max_soc: float = 100.0
    eta_one_way: float = 1.0
    max_charge_w: float = 0.0
    max_discharge_w: float = 0.0
    charge_factor: float = 1.0


def _fresh_tally() -> dict[str, float]:
    return {
        "surplus": 0.0,
        "taken": 0.0,
        "deficit": 0.0,
        "given": 0.0,
        "charge_expected": 0.0,
        "charge_taken": 0.0,
        "export_expected": 0.0,
        "export_given": 0.0,
        "idle_hours": 0.0,
        "idle_leak": 0.0,
        # Net energy into the battery over auto spans below the reserve, its
        # highest value, and the furthest it fell from there.
        "reserve_hours": 0.0,
        "reserve_level": 0.0,
        "reserve_peak": 0.0,
        "reserve_leak": 0.0,
    }


def _kwh(value: float) -> str:
    return f"{value:.1f}"


# What one closed day meant for a check's series.
VERDICT_STRIKE = "strike"
VERDICT_PASS = "pass"
VERDICT_BETWEEN = "between"  # neither bad nor clearly good: the series stays
VERDICT_TOO_LITTLE = "too_little"  # too little at stake to count either way


@dataclass(frozen=True, slots=True)
class FlowSample:
    """PV and house load at one instant between two observations."""

    at: datetime
    pv_w: float | None
    load_w: float | None


def _integrate_kwh(
    points: list[FlowSample], power_w: Callable[[FlowSample], float | None]
) -> float:
    """Trapezoid over consecutive points; a pair without a value counts nothing."""
    total = 0.0
    for left, right in pairwise(points):
        p1, p2 = power_w(left), power_w(right)
        if p1 is None or p2 is None:
            continue
        total += (p1 + p2) / 2.0 / 1000.0 * (right.at - left.at).total_seconds() / 3600.0
    return total


def _delta(after: float | None, before: float | None) -> float | None:
    """What a cumulative meter moved; a reset or a gap tells nothing."""
    if after is None or before is None or after < before:
        return None
    return after - before


class HealthMonitor:
    """Tallies each day's expectations against what the meters saw."""

    def __init__(self) -> None:
        self._prev: Observation | None = None
        # PV and load between two observations: those come every 15-30
        # minutes, too far apart to integrate a changing sky.
        self._flow: list[FlowSample] = []
        self._capacity = 0.0
        self._active: dict[str, dict[str, str]] = {}
        self._strikes: dict[str, int] = {}
        self._day: str | None = None
        self._tally = _fresh_tally()
        self._history: list[dict[str, Any]] = []
        self._pv_high: float | None = None
        self._pv_last: float | None = None
        self._cap_stored = 0.0
        self._cap_soc = 0.0
        self._frozen_soc: float | None = None
        self._frozen_since: datetime | None = None
        self._frozen_moved = 0.0
        self._invalid_since: datetime | None = None
        self._external_since: datetime | None = None
        self._script_failures: dict[str, int] = {}
        self._script_entities: dict[str, str] = {}

    # --- what the coordinator reads ----------------------------------------------

    def issues(self, *, enabled: bool, dry_run: bool) -> dict[str, dict[str, str]]:
        """Checks to show, with their translation placeholders."""
        if not enabled:
            return {}
        return {
            check: placeholders
            for check, placeholders in self._active.items()
            if not dry_run or check in _WITHOUT_STEERING
        }

    # --- verdicts --------------------------------------------------------------

    def _raise(self, check: str, placeholders: dict[str, str]) -> None:
        if check not in self._active:
            _LOGGER.warning("Consistency check '%s' failed: %s", check, placeholders)
        self._active[check] = placeholders

    def _clear(self, check: str) -> None:
        if self._active.pop(check, None) is not None:
            _LOGGER.info("Consistency check '%s' passes again", check)

    def _strike(self, check: str, placeholders: dict[str, str]) -> str:
        self._strikes[check] = self._strikes.get(check, 0) + 1
        _LOGGER.info(
            "Consistency check '%s': strike %d of %d (%s)",
            check,
            self._strikes[check],
            STRIKES,
            placeholders,
        )
        if self._strikes[check] >= STRIKES:
            self._raise(check, placeholders)
        return VERDICT_STRIKE

    def _pass(self, check: str) -> str:
        if self._strikes.pop(check, None) is not None:
            _LOGGER.info("Consistency check '%s': a good day resets its strikes", check)
        self._clear(check)
        return VERDICT_PASS

    def _judge_share(
        self, check: str, expected: float, actual: float, minimum: float, bad: float, good: float
    ) -> dict[str, Any] | None:
        """A day where `actual` should have reached `expected`; too little at
        stake, or a share between the bounds, leaves the series as it is."""
        if expected <= 0 or minimum <= 0:
            return None
        if expected < minimum:
            verdict = VERDICT_TOO_LITTLE
        else:
            share = actual / expected
            if share < bad:
                verdict = self._strike(
                    check, {"expected_kwh": _kwh(expected), "actual_kwh": _kwh(actual)}
                )
            elif share >= good:
                verdict = self._pass(check)
            else:
                verdict = VERDICT_BETWEEN
        return {
            "expected_kwh": round(expected, 3),
            "actual_kwh": round(actual, 3),
            "verdict": verdict,
        }

    def _close_day(self) -> None:
        tally = self._tally
        capacity = self._capacity
        auto_min = MIN_AUTO_SHARE * capacity
        forced_min = MIN_FORCED_SHARE * capacity
        verdicts: dict[str, dict[str, Any] | None] = {
            CHECK_CAPTURE: self._judge_share(
                CHECK_CAPTURE, tally["surplus"], tally["taken"], auto_min, AUTO_BAD, AUTO_GOOD
            ),
            CHECK_COVER: self._judge_share(
                CHECK_COVER, tally["deficit"], tally["given"], auto_min, AUTO_BAD, AUTO_GOOD
            ),
            CHECK_CHARGE: self._judge_share(
                CHECK_CHARGE,
                tally["charge_expected"],
                tally["charge_taken"],
                forced_min,
                FORCED_BAD,
                FORCED_GOOD,
            ),
            CHECK_EXPORT: self._judge_share(
                CHECK_EXPORT,
                tally["export_expected"],
                tally["export_given"],
                forced_min,
                FORCED_BAD,
                FORCED_GOOD,
            ),
        }
        if tally["idle_hours"] > 0 and capacity > 0:
            if tally["idle_hours"] < IDLE_MIN_HOURS:
                verdict = VERDICT_TOO_LITTLE
            elif tally["idle_leak"] >= IDLE_LEAK_BAD * capacity:
                verdict = self._strike(CHECK_IDLE, {"actual_kwh": _kwh(tally["idle_leak"])})
            elif tally["idle_leak"] <= IDLE_LEAK_GOOD * capacity:
                verdict = self._pass(CHECK_IDLE)
            else:
                verdict = VERDICT_BETWEEN
            verdicts[CHECK_IDLE] = {
                "hours": round(tally["idle_hours"], 2),
                "actual_kwh": round(tally["idle_leak"], 3),
                "verdict": verdict,
            }
        if tally["reserve_hours"] > 0 and capacity > 0:
            verdicts[CHECK_RESERVE] = self._judge_reserve(tally, capacity)
        if self._pv_high is not None and self._pv_high > 0:
            last = self._pv_last or 0.0
            if self._pv_high < PV_MIN_HIGH_KWH:
                verdict = VERDICT_TOO_LITTLE
            elif last < PV_LAST_BAD * self._pv_high:
                verdict = self._strike(
                    CHECK_PV_REMAINING, {"high_kwh": _kwh(self._pv_high), "last_kwh": _kwh(last)}
                )
            elif last >= PV_LAST_GOOD * self._pv_high:
                verdict = self._pass(CHECK_PV_REMAINING)
            else:
                verdict = VERDICT_BETWEEN
            verdicts[CHECK_PV_REMAINING] = {
                "high_kwh": round(self._pv_high, 3),
                "last_kwh": round(last, 3),
                "verdict": verdict,
            }
        self._record_day(verdicts)
        self._tally = _fresh_tally()
        self._pv_high = self._pv_last = None

    def _judge_reserve(self, tally: dict[str, float], capacity: float) -> dict[str, Any]:
        """A bad day already raised the check; a day that held the reserve
        long enough clears it."""
        leak = tally["reserve_leak"]
        if leak >= RESERVE_LEAK_BAD * capacity - 1e-9:
            verdict = VERDICT_STRIKE
        elif tally["reserve_hours"] < RESERVE_MIN_HOURS:
            verdict = VERDICT_TOO_LITTLE
        elif leak <= RESERVE_LEAK_GOOD * capacity:
            verdict = VERDICT_PASS
            self._clear(CHECK_RESERVE)
        else:
            verdict = VERDICT_BETWEEN
        return {
            "hours": round(tally["reserve_hours"], 2),
            "actual_kwh": round(leak, 3),
            "verdict": verdict,
        }

    def _record_day(self, verdicts: dict[str, dict[str, Any] | None]) -> None:
        """Keep what each check made of the day, with its series afterwards, so
        a strike that a later good day reset can still be seen."""
        checks = {
            check: {**verdict, "strikes": self._strikes.get(check, 0)}
            for check, verdict in verdicts.items()
            if verdict is not None
        }
        if not checks:
            return
        self._history.append({"day": self._day, **checks})
        del self._history[:-HISTORY_DAYS]

    # --- inputs --------------------------------------------------------------------

    def plan_result(self, now: datetime, error: str | None) -> None:
        """Called after every refresh with why there is no plan, or None."""
        if error is None:
            self._invalid_since = None
            self._clear(CHECK_PLAN_INVALID)
            return
        if self._invalid_since is None:
            self._invalid_since = now
        if now - self._invalid_since >= PLAN_INVALID_AFTER:
            self._raise(CHECK_PLAN_INVALID, {"error": error})

    def away_periods(self, periods: Sequence[AwayPeriod], now: datetime) -> None:
        """Called with the Away history: many short closed periods in a week."""
        short = sum(
            1
            for period in periods
            if period.end is not None
            and period.end >= now - AWAY_SHORT_WINDOW
            and period.end - period.start < timedelta(hours=AWAY_SHORT_HOURS)
        )
        if short >= AWAY_SHORT_COUNT:
            self._raise(CHECK_AWAY_SHORT, {"count": str(short)})
        else:
            self._clear(CHECK_AWAY_SHORT)

    def away_days(
        self,
        away: bool,
        days: Sequence[tuple[date, float]],
        typical_kwh: float | None,
    ) -> None:
        """Called with the daily totals of the Away days: a house that consumes
        like a typical day is not empty. Without a typical day or a finished
        day there is nothing to judge, so a raised check stays as it is."""
        if not away:
            self._clear(CHECK_AWAY_NORMAL)
            return
        if not typical_kwh or not days:
            return
        threshold = AWAY_NORMAL_SHARE * typical_kwh
        last = days[-1]
        if last[1] < threshold:
            self._clear(CHECK_AWAY_NORMAL)
            return
        recent = days[-AWAY_NORMAL_DAYS:]
        if (
            len(recent) == AWAY_NORMAL_DAYS
            and (recent[1][0] - recent[0][0]).days == 1
            and recent[0][1] >= threshold
        ):
            self._raise(
                CHECK_AWAY_NORMAL,
                {"kwh": _kwh(last[1]), "typical_kwh": _kwh(typical_kwh)},
            )

    def script_result(self, action: str, entity_id: str | None, success: bool) -> None:
        """Failures count per action: a failed charge falls back to a working
        auto script, which must not make the charge script look fine."""
        if success:
            self._script_failures.pop(action, None)
        else:
            self._script_failures[action] = self._script_failures.get(action, 0) + 1
            self._script_entities[action] = entity_id or "-"
        failing = next(
            (a for a, count in self._script_failures.items() if count >= SCRIPT_FAILURES), None
        )
        if failing is None:
            self._clear(CHECK_SCRIPT_FAILING)
        else:
            self._raise(
                CHECK_SCRIPT_FAILING,
                {"action": failing, "script": self._script_entities.get(failing, "-")},
            )

    def sample_flow(self, at: datetime, pv_w: float | None, load_w: float | None) -> None:
        """PV and load between observations, for the surplus in auto and idle
        slots and the deficit in auto slots; the battery side comes from its
        meters at each observation."""
        if self._prev is None or at <= self._prev.at:
            return
        if len(self._flow) >= MAX_FLOW_SAMPLES:
            return
        self._flow.append(FlowSample(at, pv_w, load_w))

    def observe(self, obs: Observation) -> None:
        """Take one sample; settles the span since the previous one."""
        self._capacity = obs.capacity_kwh
        if self._day is not None and obs.day != self._day:
            self._close_day()
        self._day = obs.day
        if obs.pv_today_kwh is not None:
            self._pv_high = max(self._pv_high or 0.0, obs.pv_today_kwh)
            self._pv_last = obs.pv_today_kwh
        self._check_external(obs)
        if obs.reserve_soc is None or obs.reserve_block:
            # Nothing to enforce, or the pilot enforces it itself.
            self._clear(CHECK_RESERVE)
        prev, self._prev = self._prev, obs
        flow, self._flow = self._flow, []
        if prev is not None and timedelta(0) < obs.at - prev.at <= MAX_SEGMENT:
            self._settle(prev, obs, [s for s in flow if prev.at < s.at < obs.at])
        self._check_frozen(prev, obs)

    def _check_external(self, obs: Observation) -> None:
        if not obs.external:
            self._external_since = None
            self._clear(CHECK_EXTERNAL_STUCK)
            return
        if self._external_since is None:
            self._external_since = obs.at
        if obs.at - self._external_since >= EXTERNAL_STUCK_AFTER:
            self._raise(CHECK_EXTERNAL_STUCK, {})

    def _check_frozen(self, prev: Observation | None, obs: Observation) -> None:
        """A SOC that stands still means nothing unless energy demonstrably moved."""
        if obs.soc is None:
            return
        if obs.soc != self._frozen_soc:
            self._frozen_soc = obs.soc
            self._frozen_since = obs.at
            self._frozen_moved = 0.0
            self._clear(CHECK_SOC_FROZEN)
            return
        if prev is None or not timedelta(0) < obs.at - prev.at <= MAX_SEGMENT:
            return
        charged = _delta(obs.charge_kwh, prev.charge_kwh)
        discharged = _delta(obs.discharge_kwh, prev.discharge_kwh)
        if charged is not None or discharged is not None:
            # Net, like the idle check: trading around a held SOC moves both
            # meters and rightly leaves the SOC where it is.
            self._frozen_moved += abs((charged or 0.0) - (discharged or 0.0))
        elif prev.steering and prev.action in (ACTION_CHARGE, ACTION_EXPORT):
            hours = (obs.at - prev.at).total_seconds() / 3600.0
            self._frozen_moved += prev.power_w / 1000.0 * hours
        since = self._frozen_since
        if (
            since is not None
            and obs.capacity_kwh > 0
            and obs.at - since >= FROZEN_MIN_TIME
            and self._frozen_moved >= FROZEN_MIN_MOVED * obs.capacity_kwh
        ):
            self._raise(
                CHECK_SOC_FROZEN,
                {"soc": f"{obs.soc:g}", "moved_kwh": _kwh(self._frozen_moved)},
            )

    def _settle(self, a: Observation, b: Observation, flow: list[FlowSample]) -> None:
        hours = (b.at - a.at).total_seconds() / 3600.0
        charged = _delta(b.charge_kwh, a.charge_kwh)
        discharged = _delta(b.discharge_kwh, a.discharge_kwh)
        self._track_capacity(a, b, charged, discharged)
        if not (a.steering and b.steering) or a.external or b.external:
            return
        if a.ev_active or b.ev_active or a.soc is None or b.soc is None:
            return
        soc_kwh = (b.soc - a.soc) / 100.0 * b.capacity_kwh
        taken = charged if charged is not None else max(0.0, soc_kwh)
        given = discharged if discharged is not None else max(0.0, -soc_kwh)
        room_above = max(a.soc, b.soc) < b.max_soc - SOC_MARGIN
        room_below = min(a.soc, b.soc) > b.floor_soc + SOC_MARGIN
        tally = self._tally

        if a.action == ACTION_CHARGE:
            limit = b.max_charge_w * b.charge_factor
            power = min(a.power_w, limit) if limit > 0 else a.power_w
            if room_above and power > 0:
                tally["charge_expected"] += power / 1000.0 * hours * b.eta_one_way
                tally["charge_taken"] += taken
        elif a.action == ACTION_EXPORT:
            if room_below and a.power_w > 0:
                tally["export_expected"] += a.power_w / 1000.0 * hours
                tally["export_given"] += given
        elif a.action == ACTION_IDLE:
            # Net: with PV around, some inverters trade small amounts in and out
            # around a held SOC. That moves both meters but spends nothing.
            tally["idle_hours"] += hours
            tally["idle_leak"] += max(0.0, given - taken)
            # Idle only blocks discharging: surplus still charges the battery,
            # and the plan counts on it as in auto. The deficit is the house's,
            # since the energy is held for later on purpose.
            self._settle_flow(a, b, flow, taken, given, room_above, room_below, cover=False)
        elif a.action == ACTION_AUTO:
            self._settle_reserve(a, b, hours, taken, given)
            self._settle_flow(a, b, flow, taken, given, room_above, room_below, cover=True)

    def _settle_reserve(
        self, a: Observation, b: Observation, hours: float, taken: float, given: float
    ) -> None:
        """An auto span that starts at or below the reserve may not discharge:
        the plan counts on something holding it there - the inverter's own
        minimum SOC, written from `reserve_soc`, or the fallback block."""
        reserve = a.reserve_soc
        tally = self._tally
        if reserve is None or a.reserve_block or b.reserve_block or a.soc is None:
            return
        if a.soc > reserve:
            # Above the reserve the battery may discharge: a new excursion
            # starts when it falls under it again.
            tally["reserve_level"] = tally["reserve_peak"] = 0.0
            return
        tally["reserve_hours"] += hours
        tally["reserve_level"] += taken - given
        tally["reserve_peak"] = max(tally["reserve_peak"], tally["reserve_level"])
        drop = tally["reserve_peak"] - tally["reserve_level"]
        tally["reserve_leak"] = max(tally["reserve_leak"], drop)
        if b.capacity_kwh > 0 and drop >= RESERVE_LEAK_BAD * b.capacity_kwh - 1e-9:
            # Not a trend over days: the reserve is there for an outage that
            # may come tonight.
            self._raise(CHECK_RESERVE, {"reserve": f"{reserve:g}", "actual_kwh": _kwh(drop)})

    def _settle_flow(
        self,
        a: Observation,
        b: Observation,
        flow: list[FlowSample],
        taken: float,
        given: float,
        room_above: bool,
        room_below: bool,
        cover: bool,
    ) -> None:
        """Measured surplus against what the battery took; with `cover`, the
        measured deficit against what it gave as well."""
        if a.load_w is None or b.load_w is None:
            return
        tally = self._tally
        points = [FlowSample(a.at, a.pv_w, a.load_w), *flow, FlowSample(b.at, b.pv_w, b.load_w)]
        # The battery can't take or give more than its limits, and takes less
        # when cold; capped per instant, since a peak above them is lost.
        charge_cap = b.max_charge_w * b.charge_factor
        # Without a PV reading the deficit is only known in the dark.
        dark = a.pv_w is None or b.pv_w is None
        if dark and not (a.no_pv_expected and b.no_pv_expected):
            return

        def surplus_w(p: FlowSample) -> float | None:
            if p.pv_w is None or p.load_w is None:
                return None
            return min(max(0.0, p.pv_w - p.load_w), charge_cap)

        def deficit_w(p: FlowSample) -> float | None:
            if p.load_w is None:
                return None
            if dark:
                return min(p.load_w, b.max_discharge_w)
            if p.pv_w is None:
                return None
            return min(max(0.0, p.load_w - p.pv_w), b.max_discharge_w)

        if not dark:
            surplus = _integrate_kwh(points, surplus_w)
            if room_above and surplus > 0:
                tally["surplus"] += surplus
                tally["taken"] += taken
        if not cover:
            return
        deficit = _integrate_kwh(points, deficit_w)
        if room_below and deficit > 0:
            tally["deficit"] += deficit
            tally["given"] += given

    def _track_capacity(
        self, a: Observation, b: Observation, charged: float | None, discharged: float | None
    ) -> None:
        """Energy charged per SOC point, in spans where nothing else moved."""
        if (
            charged is None
            or discharged is None
            or discharged > 0.01
            or charged <= 0
            or a.soc is None
            or b.soc is None
            or a.soc < CAPACITY_SOC_LOW
            or b.soc > CAPACITY_SOC_HIGH
            or b.capacity_kwh <= 0
        ):
            return
        self._cap_stored += charged * b.eta_one_way
        self._cap_soc += b.soc - a.soc
        if self._cap_soc < CAPACITY_WINDOW_SOC:
            return
        implied = self._cap_stored / (self._cap_soc / 100.0)
        off = abs(implied / b.capacity_kwh - 1.0)
        if off > CAPACITY_BAD:
            self._strike(
                CHECK_CAPACITY,
                {"implied_kwh": _kwh(implied), "configured_kwh": _kwh(b.capacity_kwh)},
            )
        elif off < CAPACITY_GOOD:
            self._pass(CHECK_CAPACITY)
        self._cap_stored = self._cap_soc = 0.0

    # --- persistence ---------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Everything but the last sample, which a restart makes meaningless."""
        return {
            "active": self._active,
            "strikes": self._strikes,
            "day": self._day,
            "tally": {key: round(value, 3) for key, value in self._tally.items()},
            "history": list(self._history),
            "capacity_kwh": self._capacity,
            "pv_high": self._pv_high,
            "pv_last": self._pv_last,
            "cap_stored": round(self._cap_stored, 3),
            "cap_soc": round(self._cap_soc, 2),
            "invalid_since": self._invalid_since.isoformat() if self._invalid_since else None,
            "external_since": self._external_since.isoformat() if self._external_since else None,
            "script_failures": self._script_failures,
            "script_entities": self._script_entities,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HealthMonitor:
        monitor = cls()
        monitor._active = {
            str(check): {str(k): str(v) for k, v in placeholders.items()}
            for check, placeholders in data.get("active", {}).items()
            if check in ALL_CHECKS
        }
        monitor._strikes = {
            str(check): int(count)
            for check, count in data.get("strikes", {}).items()
            if check in ALL_CHECKS
        }
        monitor._day = data.get("day")
        monitor._tally = {
            **_fresh_tally(),
            **{
                key: float(value)
                for key, value in data.get("tally", {}).items()
                if key in _fresh_tally()
            },
        }
        history = data.get("history")
        if isinstance(history, list):
            monitor._history = [day for day in history if isinstance(day, dict)][-HISTORY_DAYS:]
        monitor._capacity = float(data.get("capacity_kwh", 0.0))
        for name in ("pv_high", "pv_last"):
            if data.get(name) is not None:
                setattr(monitor, f"_{name}", float(data[name]))
        monitor._cap_stored = float(data.get("cap_stored", 0.0))
        monitor._cap_soc = float(data.get("cap_soc", 0.0))
        for name in ("invalid_since", "external_since"):
            if data.get(name):
                setattr(monitor, f"_{name}", datetime.fromisoformat(data[name]))
        monitor._script_failures = {
            str(k): int(v) for k, v in data.get("script_failures", {}).items()
        }
        monitor._script_entities = {
            str(k): str(v) for k, v in data.get("script_entities", {}).items()
        }
        return monitor
