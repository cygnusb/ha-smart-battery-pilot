"""Deterministic charge plan optimizer.

Pure functions, no Home Assistant dependencies. The optimizer works on
price slots (any resolution) with a net consumption forecast per slot
and produces an action per slot:

* ``charge``  – force-charge the battery from the grid (cheap slot)
* ``auto``    – inverter auto mode, battery covers house consumption
* ``idle``    – block discharging to preserve energy for pricier slots
* ``export``  – force-discharge into the grid (export mode only)

Algorithm: greedy pairing with a stored-energy timeline simulation.
Discharge candidates - covering a slot's demand, and in export mode
selling into the grid - are visited from the most valuable use down;
each first consumes already-stored (PV/initial) energy, then is paired
with the cheapest earlier grid-charge slots whose price plus efficiency
losses and the configured spread still undercut the discharge price.
All assignments are validated against SOC and power limits over time -
including PV curtailment, which makes energy spent before a full battery
free to spend. Energy held for a late slot is handed to an earlier one when
a charge slot in between can buy it back within the spread. A plan that still
comes out worse than doing nothing is discarded in favour of leaving the
inverter alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
import math

from .const import (
    ACTION_AUTO,
    ACTION_CHARGE,
    ACTION_EXPORT,
    ACTION_IDLE,
    DISCHARGE_MODE_EXPORT,
)
from .price_adapters.base import PriceSlot

# Plain logging keeps the module free of Home Assistant; the logger name sits
# under the integration's, so HA's "enable debug logging" switch covers it.
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class BatteryState:
    """Battery parameters and current state."""

    capacity_kwh: float
    soc: float  # current state of charge, percent
    min_soc: float
    max_soc: float
    max_charge_power_w: float
    max_discharge_power_w: float
    efficiency: float  # roundtrip efficiency, percent (e.g. 90)
    # Share of max_charge_power_w a cold battery is expected to accept. A
    # planning assumption only: it shrinks the charge the model counts on per
    # slot, while the power requested from the script is scaled back up.
    charge_factor: float = 1.0
    # Backup reserve, percent. Arbitrage never spends below it, and a SOC
    # under it is refilled by a deadline. None or <= min_soc: inactive.
    reserve_soc: float | None = None


@dataclass(frozen=True, slots=True)
class OptimizerConfig:
    """Tunables for the planner."""

    spread_threshold: float  # EUR/kWh minimum charge/discharge spread
    discharge_mode: str  # self_consumption | export
    feed_in_tariff: float = 0.0  # EUR/kWh; 0 = use market price for export
    # Import surcharge already included in slot prices (EUR/kWh). Subtracted
    # again when valuing grid export, which does not collect those fees.
    price_offset: float = 0.0
    # Export is valued at each slot's own `export_price`; feed_in_tariff and
    # price_offset then play no part in it.
    export_price_per_slot: bool = False
    # Deadline for refilling a backup reserve the SOC is below.
    reserve_refill_hours: float = 12.0
    # Another controller holds the battery while the car charges (EV policy
    # "external"): the pilot's charge script would not run there either.
    ev_no_grid_charge: bool = False
    # Grid connection limit (W) the pilot's grid charge stays under, on top of
    # what the house and the car draw. None or 0: no limit.
    grid_import_limit_w: float | None = None


@dataclass(frozen=True, slots=True)
class InputSlot:
    """One price slot with the forecasted net demand (consumption - PV)."""

    price_slot: PriceSlot
    net_demand_kwh: float  # the house alone, never the car
    pv_kwh: float = 0.0  # forecasted PV production in this slot (for display/simulation)
    # Energy a planned EV session draws in this slot (AC side).
    ev_kwh: float = 0.0
    # The EV policy keeps the house battery out of this slot's session.
    battery_blocked: bool = False
    # Own export price of the slot (EUR/kWh); None when none is known.
    export_price: float | None = None


@dataclass(slots=True)
class PlanSlot:
    """Planned action for one slot."""

    start: datetime
    end: datetime
    action: str
    price: float
    net_demand_kwh: float
    pv_kwh: float = 0.0
    # Power the slot's action runs at: charge power in a `charge` slot,
    # discharge power in an `export` one. Named for the action, not for one
    # direction, because it is handed to whichever script the action selects.
    power_w: float = 0.0
    discharge_kwh: float = 0.0  # energy delivered (to load or grid)
    soc_forecast: float = 0.0  # SOC at end of slot, percent
    ev_kwh: float = 0.0
    battery_blocked: bool = False
    export_price: float | None = None

    # Both comparisons go through timestamps on purpose. Comparing two aware
    # datetimes that share one tzinfo object is documented to ignore the
    # timezone, which picks the wrong one of the two 02:00 slots on the
    # autumn clock-change day - and those two have different prices.
    def covers(self, moment: datetime) -> bool:
        """True when `moment` falls inside this slot."""
        return self.start.timestamp() <= moment.timestamp() < self.end.timestamp()

    def starts_after(self, moment: datetime) -> bool:
        """True when this slot has not begun at `moment`."""
        return self.start.timestamp() > moment.timestamp()


@dataclass(slots=True)
class Plan:
    """The optimization result."""

    slots: list[PlanSlot] = field(default_factory=list)
    estimated_savings_eur: float = 0.0
    grid_charge_kwh: float = 0.0
    battery_discharge_kwh: float = 0.0
    warnings: list[str] = field(default_factory=list)
    # Grid energy and cost of refilling the backup reserve. Mandatory, not an
    # arbitrage choice, so kept out of estimated_savings_eur.
    reserve_refill_kwh: float = 0.0
    reserve_refill_cost_eur: float = 0.0
    # Charge slots whose power the grid import limit capped.
    grid_limited_slots: int = 0


def build_plan(slots: list[InputSlot], battery: BatteryState, config: OptimizerConfig) -> Plan:
    """Compute the charge/discharge plan over the given horizon."""
    if not slots or battery.capacity_kwh <= 0:
        return Plan()

    n = len(slots)
    eta = max(0.5, min(1.0, battery.efficiency / 100.0))
    eta_one_way = math.sqrt(eta)

    capacity = battery.capacity_kwh
    reserve_active = battery.reserve_soc is not None and battery.reserve_soc > battery.min_soc
    # Stored energy is counted above this floor. With a backup reserve the
    # floor is the reserve, and a SOC below it starts as a negative level: a
    # deficit that nothing may withdraw from and the refill pass covers.
    floor = min(battery.reserve_soc, battery.max_soc) if reserve_active else battery.min_soc
    e_init = (battery.soc - floor) / 100.0 * capacity
    if not reserve_active:
        e_init = max(0.0, e_init)
    e_max = max(0.0, (battery.max_soc - floor) / 100.0 * capacity)
    e_init = min(e_init, e_max)

    hours = [s.price_slot.hours for s in slots]
    prices = [s.price_slot.price for s in slots]
    # The car is a load on the same AC bus: it takes PV surplus first, and
    # whatever it draws from the grid beyond that is demand the battery may
    # serve - unless the EV policy keeps the battery out of the session.
    blocked = [s.battery_blocked and s.ev_kwh > 0 for s in slots]
    ev_from_pv = [min(max(0.0, s.ev_kwh), max(0.0, -s.net_demand_kwh)) for s in slots]
    demand = [
        max(0.0, s.net_demand_kwh) + (0.0 if blocked[i] else max(0.0, s.ev_kwh) - ev_from_pv[i])
        for i, s in enumerate(slots)
    ]
    charge_factor = max(0.0, min(1.0, battery.charge_factor))
    # The pairing loop runs thousands of times on a 15-minute horizon; the
    # messages are only formatted when someone is actually listening.
    debug = _LOGGER.isEnabledFor(logging.DEBUG)

    def label(i: int) -> str:
        return slots[i].price_slot.start.strftime("%a %H:%M")

    if debug:
        _LOGGER.debug(
            "Planning %d slots %s .. %s: prices %.4f..%.4f EUR/kWh, demand %.2f kWh, "
            "stored %.2f of %.2f kWh usable (SOC %.1f%%, window %.0f-%.0f%%, floor %.0f%%), "
            "eta %.3f, spread %.4f, mode %s, feed-in %s, charge factor %.2f",
            n,
            label(0),
            label(n - 1),
            min(prices),
            max(prices),
            sum(demand),
            e_init,
            e_max,
            battery.soc,
            battery.min_soc,
            battery.max_soc,
            floor,
            eta,
            config.spread_threshold,
            config.discharge_mode,
            "per slot" if config.export_price_per_slot else f"{config.feed_in_tariff:.4f}",
            charge_factor,
        )

    # Stored energy added/removed per slot (kWh measured inside the battery).
    charge_stored = [0.0] * n
    discharge_stored = [0.0] * n
    export_stored = [0.0] * n

    power_cap = [
        battery.max_charge_power_w * charge_factor / 1000.0 * h * eta_one_way for h in hours
    ]
    discharge_cap = [
        0.0 if blocked[i] else battery.max_discharge_power_w / 1000.0 * h
        for i, h in enumerate(hours)
    ]

    # PV surplus (negative net demand) charges the battery in auto mode -
    # model it so summer days don't trigger needless reservations (idle) or
    # grid charging, and the SOC forecast rises with the sun.
    pv_surplus_stored = [
        min(
            (max(0.0, -slots[i].net_demand_kwh) - ev_from_pv[i]) * eta_one_way,
            power_cap[i],
        )
        for i in range(n)
    ]

    # What the battery may take in a slot, PV included. PV keeps charging a
    # battery another controller holds - a hold only stops discharging.
    charge_cap = [
        pv_surplus_stored[i] if blocked[i] and config.ev_no_grid_charge else power_cap[i]
        for i in range(n)
    ]
    # A grid import limit leaves the pilot's grid charge only what the house
    # and the car do not already draw. The pilot never throttles either.
    grid_limited = [False] * n
    if config.grid_import_limit_w:
        for i in range(n):
            ev_grid = max(0.0, slots[i].ev_kwh) - ev_from_pv[i]
            drawn = max(0.0, slots[i].net_demand_kwh) + ev_grid
            room = max(0.0, config.grid_import_limit_w / 1000.0 * hours[i] - drawn)
            limited = pv_surplus_stored[i] + room * eta_one_way
            if limited < charge_cap[i] - 1e-9:
                charge_cap[i] = limited
                grid_limited[i] = True

    def timeline() -> tuple[list[float], list[float]]:
        """Stored energy (above min SOC) at the END of each slot, and the PV
        curtailed in each slot.

        PV surplus charging is clamped at max SOC; whatever does not fit is
        curtailed (exported or throttled away) and is reported per slot."""
        levels = []
        curtailed = []
        e = e_init
        for i in range(n):
            e += charge_stored[i] - discharge_stored[i] - export_stored[i]
            e += pv_surplus_stored[i]
            curtailed.append(max(0.0, e - e_max))
            e = min(e, e_max)
            levels.append(e)
        return levels, curtailed

    def _export_sell_price(i: int) -> float:
        if config.export_price_per_slot:
            # Without a known price a slot is never worth exporting in.
            price = slots[i].export_price
            return -math.inf if price is None else price
        if config.feed_in_tariff > 0:
            return config.feed_in_tariff
        return prices[i] - config.price_offset

    export_mode = config.discharge_mode == DISCHARGE_MODE_EXPORT

    # --- backup reserve refill ------------------------------------------------
    # Before any arbitrage: a SOC below the reserve is brought back up by the
    # deadline - PV first (already in the timeline), the rest from the
    # cheapest grid slots, whether or not the spread pays for it.
    # Until then the battery sits under the reserve, where nothing may be
    # spent, so the cheapest slot before the deadline is not always the
    # cheapest refill: one behind a price peak gives that peak away. Each
    # earlier slot the refill could be finished by, in front of a slot worth
    # more than the energy it could buy before it, is planned as well, and
    # the cheapest whole plan wins. A tie keeps the latest deadline.
    def refill_by(last: int, bare_levels: list[float]) -> tuple[list[float], float]:
        """Grid energy stored per slot to refill the reserve by the end of slot
        `last` in the cheapest slots up to it, and what does not fit."""
        stored = [0.0] * n
        missing = max(0.0, -bare_levels[last])
        for i in sorted(range(last + 1), key=lambda i: prices[i]):
            if missing <= 1e-9:
                break
            q = min(missing, charge_cap[i] - pv_surplus_stored[i])
            if q <= 1e-9:
                continue
            stored[i] = q
            missing -= q
        return stored, missing

    refill_options: list[tuple[list[float], float]] = [([0.0] * n, 0.0)]
    if e_init < -1e-9:
        deadline = slots[0].price_slot.start.timestamp() + config.reserve_refill_hours * 3600.0
        k = max(
            (i for i in range(n) if slots[i].price_slot.start.timestamp() < deadline),
            default=0,
        )
        bare_levels, _ = timeline()
        if debug:
            _LOGGER.debug(
                "Reserve deficit %.3f kWh; by %s PV leaves %.3f kWh to refill from the grid",
                -e_init,
                label(k),
                max(0.0, -bare_levels[k]),
            )
        # Finishing before slot d opens it up for the battery. That only pays
        # where d is worth more, after losses, than the cheapest slot in front.
        lasts = [k]
        cheapest = math.inf
        for d in range(1, k + 1):
            cheapest = min(cheapest, prices[d - 1])
            worth = max(prices[d], _export_sell_price(d)) if export_mode else prices[d]
            if worth * eta > cheapest:
                lasts.append(d - 1)
        refill_options = []
        seen: set[tuple[float, ...]] = set()
        for last in sorted(set(lasts), reverse=True):
            stored, missing = refill_by(last, bare_levels)
            if last < k and missing > 1e-9:
                # An earlier deadline leaves less PV and fewer slots: it can
                # only fall shorter still.
                break
            key = tuple(round(q, 6) for q in stored)
            if key not in seen:
                seen.add(key)
                refill_options.append((stored, missing))

    def withdrawable(levels: list[float], curtailed: list[float], d: int) -> float:
        """Stored energy that slot d may spend without emptying a later slot.

        Taking energy out at d lowers every later level by the same amount -
        unless a slot in between curtails PV. There the surplus that was about
        to be thrown away refills the gap for free, so a withdrawal before such
        a slot costs the tail nothing up to the curtailed amount. Reserving
        energy across a curtailment window therefore buys nothing: it only
        replaces free PV with energy the household paid for.
        """
        if d >= n:
            return 0.0
        room = math.inf
        absorbed = 0.0
        for j in range(d, n):
            absorbed += curtailed[j]
            room = min(room, levels[j] + absorbed)
        return max(0.0, room)

    def _delivers(i: int) -> bool:
        """True when slot i is already planned to take energy out of the battery."""
        return discharge_stored[i] > 1e-9 or export_stored[i] > 1e-9

    def assign_discharge(d: int, want_stored: float, store: list[float]) -> float:
        """Try to supply `want_stored` kWh at slot d; returns assigned amount."""
        assigned = 0.0

        # 1. Use energy that is already in the battery at slot d.
        levels, curtailed = timeline()
        available = withdrawable(levels, curtailed, d)
        use = min(want_stored, available)
        if use > 1e-9:
            store[d] += use
            assigned += use
            if debug:
                _LOGGER.debug(
                    "%s @ %.4f: %.3f kWh from stored energy (%.3f available)",
                    label(d),
                    prices[d],
                    use,
                    available,
                )

        # 2. Pair with cheap earlier grid-charge slots. A pairing leaves the
        # level at the end of d unchanged, so if that level is still below the
        # floor - a backup reserve not yet refilled - the paired discharge would
        # run from inside the reserve. No pairing then.
        remaining = want_stored - assigned
        if remaining > 1e-9 and timeline()[0][d] < -1e-9:
            if debug:
                _LOGGER.debug("%s: no pairing - still below the backup reserve", label(d))
            remaining = 0.0
        if remaining > 1e-9:
            sell_price = _export_sell_price(d) if store is export_stored else prices[d]
            candidates = sorted(
                (
                    i
                    for i in range(d)
                    if charge_cap[i] - charge_stored[i] - pv_surplus_stored[i] > 1e-9
                    and not _delivers(i)
                ),
                key=lambda i: prices[i],
            )
            for c in candidates:
                if remaining <= 1e-9:
                    break
                # Cost to deliver 1 kWh from grid via battery vs. discharge value
                if prices[c] / eta + config.spread_threshold >= sell_price:
                    if debug:
                        _LOGGER.debug(
                            "%s @ %.4f: spread not reached - cheapest open charge "
                            "slot %s @ %.4f costs %.4f with losses + spread",
                            label(d),
                            sell_price,
                            label(c),
                            prices[c],
                            prices[c] / eta + config.spread_threshold,
                        )
                    break  # candidates are price-sorted: none cheaper left
                levels, _ = timeline()
                headroom = e_max - max(levels[c:d])
                q = min(
                    remaining,
                    charge_cap[c] - charge_stored[c] - pv_surplus_stored[c],
                    max(0.0, headroom),
                )
                if q <= 1e-9:
                    if debug:
                        _LOGGER.debug(
                            "%s: charge slot %s skipped - no headroom (%.3f kWh) "
                            "or no charge power left",
                            label(d),
                            label(c),
                            headroom,
                        )
                    continue
                charge_stored[c] += q
                store[d] += q
                assigned += q
                remaining -= q
                if debug:
                    _LOGGER.debug(
                        "pair charge %s @ %.4f -> %s %s @ %.4f: %.3f kWh stored",
                        label(c),
                        prices[c],
                        "export" if store is export_stored else "discharge",
                        label(d),
                        sell_price,
                        q,
                    )
            if debug and remaining > 1e-9:
                _LOGGER.debug(
                    "%s: %.3f of %.3f kWh left uncovered", label(d), remaining, want_stored
                )
        return assigned

    def charge_request_w(i: int, stored: float) -> float:
        """Power to ask the charge script for, to store `stored` kWh from the
        grid in slot i.

        It is the battery's charge power, the slot's forecast PV surplus
        included: the timeline counts that surplus on top of the grid charge.
        A hybrid inverter's forced charge rate sends PV to the battery first
        and only draws the rest from the grid; a battery that only follows
        commands draws it from the house, where the surplus covers part of it.
        Asking for the grid share alone would leave the surplus out on both."""
        if (
            0.0 < charge_factor < 1.0
            and not grid_limited[i]
            and stored + pv_surplus_stored[i] >= charge_cap[i] - 1e-9
        ):
            # Filled to the cold limit: the planned power is that limit, and
            # passing it on would make the pilot throttle the battery itself.
            # Ask for the maximum and let the BMS cap it. A slot that needs
            # less keeps its planned power - a cold BMS caps the current, it
            # does not take a share of the request, so asking for more there
            # would overshoot the plan (and max SOC). Under a grid import
            # limit the planned power is the limit, and must stay it.
            return battery.max_charge_power_w
        return (stored + pv_surplus_stored[i]) / eta_one_way / hours[i] * 1000.0

    def plan_with(refill_stored: list[float], missing: float) -> tuple[Plan, float, float]:
        """The plan around one refill, what it costs in total, and what doing
        nothing but that refill costs - both refill included."""
        charge_stored[:] = refill_stored
        discharge_stored[:] = [0.0] * n
        export_stored[:] = [0.0] * n
        warnings: list[str] = []
        if debug:
            for i in range(n):
                if refill_stored[i] > 1e-9:
                    _LOGGER.debug(
                        "refill %s @ %.4f: %.3f kWh stored", label(i), prices[i], refill_stored[i]
                    )
        if missing > 1e-9:
            warnings.append("reserve_refill_incomplete")
            if debug:
                _LOGGER.debug("Reserve refill incomplete: %.3f kWh missing", missing)

        # --- discharge: the most valuable use of the battery first ------------
        # Covering a slot's demand is worth its import price; in export mode,
        # selling into the grid is worth the sell price. Both kinds of use compete
        # for the same stored energy in one value-ordered list - visited one kind
        # after the other, cheap self-consumption would drain the battery before
        # an export peak worth far more is even looked at. An export ranks at its
        # sell price minus the spread: a slot whose demand the battery can cover
        # keeps that energy unless selling it elsewhere clearly pays more.
        uses = [(prices[d], False, d) for d in range(n)]
        if export_mode:
            uses += [
                (_export_sell_price(d) - config.spread_threshold, True, d)
                for d in range(n)
                if _export_sell_price(d) > config.spread_threshold
            ]
        # Most valuable first; on a tie, covering demand before selling.
        uses.sort(key=lambda u: (-u[0], u[1]))
        for _, export, d in uses:
            if charge_stored[d] > 1e-9:
                # A slot already paired as a cheap charge slot for a pricier hour
                # will be force-charged. The inverter cannot serve the house from
                # the battery or export at the same time, so that demand comes
                # from the grid.
                if debug and not export:
                    _LOGGER.debug("%s: not discharged - already a charge slot", label(d))
                continue
            if export:
                room = discharge_cap[d] - (discharge_stored[d] + export_stored[d]) * eta_one_way
                want_stored = max(0.0, room) / eta_one_way
                if want_stored <= 1e-9:
                    continue
                assign_discharge(d, want_stored, export_stored)
                continue
            if prices[d] <= 0:
                # Import is paid (or free). Hold the energy for a later positive hour.
                continue
            # Energy delivered to the load is limited by demand and by the power an
            # export in this slot has not already taken.
            deliverable = min(demand[d], discharge_cap[d] - export_stored[d] * eta_one_way)
            want_stored = max(0.0, deliverable) / eta_one_way
            if want_stored <= 1e-9:
                continue
            assign_discharge(d, want_stored, discharge_stored)

        # --- reroute: held energy for an earlier slot, a later charge instead ------
        # Stored energy went to the dearest slots first, wherever they lie. A
        # slot before them then only finds charge slots *earlier* than itself, and
        # stays on the grid when those are dear - while the battery carries energy
        # right through it, to a slot that a cheap charge in between could serve
        # just as well. Classic case: an evening at a middling price, a cheap
        # night, a dear morning. Covering the evening from the held energy and
        # charging that much more in the night leaves every level from the charge
        # slot on untouched, so nothing planned later is affected.
        for u in sorted(range(n), key=lambda i: -prices[i]):
            if prices[u] <= 0 or charge_stored[u] > 1e-9:
                continue
            deliverable = min(demand[u], discharge_cap[u] - export_stored[u] * eta_one_way)
            want = max(0.0, deliverable) / eta_one_way - discharge_stored[u]
            if want <= 1e-9:
                continue
            levels, curtailed = timeline()
            # The energy must be carried through every slot from u up to the
            # charge slot: the first empty level ends the search.
            reach = u
            while reach < n and levels[reach] > 1e-9:
                reach += 1
            candidates = sorted(
                (
                    c
                    for c in range(u + 1, min(reach, n - 1) + 1)
                    if charge_cap[c] - charge_stored[c] - pv_surplus_stored[c] > 1e-9
                    and not _delivers(c)
                ),
                key=lambda c: prices[c],
            )
            for c in candidates:
                if want <= 1e-9:
                    break
                if prices[c] / eta + config.spread_threshold >= prices[u]:
                    break  # price-sorted: none cheaper left
                q = min(
                    want,
                    charge_cap[c] - charge_stored[c] - pv_surplus_stored[c],
                    min(levels[u:c]),
                )
                if q <= 1e-9:
                    continue
                discharge_stored[u] += q
                charge_stored[c] += q
                new_levels, new_curtailed = timeline()
                # PV curtailed between u and c would refill the gap by itself, and
                # the charge at c would then spill over max SOC: paid for, wasted.
                if (
                    sum(new_curtailed) > sum(curtailed) + 1e-9
                    or min(new_levels[u:c]) < -1e-9
                    or any(new_levels[j] < levels[j] - 1e-9 for j in range(c, n))
                ):
                    discharge_stored[u] -= q
                    charge_stored[c] -= q
                    continue
                levels, curtailed = new_levels, new_curtailed
                want -= q
                if debug:
                    _LOGGER.debug(
                        "reroute %s @ %.4f: %.3f kWh from held energy, refilled at %s @ %.4f",
                        label(u),
                        prices[u],
                        q,
                        label(c),
                        prices[c],
                    )

        export_spread_unreachable = export_mode and all(
            _export_sell_price(i) <= config.spread_threshold for i in range(n)
        )

        # --- build plan slots -----------------------------------------------
        if export_spread_unreachable:
            warnings.append("export_spread_unreachable")
        plan = Plan(warnings=list(warnings))
        levels, _ = timeline()

        for i, slot in enumerate(slots):
            action = ACTION_AUTO
            charge_power = 0.0
            delivered = (discharge_stored[i] + export_stored[i]) * eta_one_way

            if charge_stored[i] > 1e-9:
                action = ACTION_CHARGE
                grid_kwh = charge_stored[i] / eta_one_way
                charge_power = charge_request_w(i, charge_stored[i])
                plan.grid_charge_kwh += grid_kwh
                if grid_limited[i] and (
                    charge_stored[i] + pv_surplus_stored[i] >= charge_cap[i] - 1e-6
                ):
                    plan.grid_limited_slots += 1
            elif export_stored[i] > 1e-9:
                action = ACTION_EXPORT
                if hours[i] > 0:
                    charge_power = min(
                        delivered / hours[i] * 1000.0,
                        battery.max_discharge_power_w,
                    )
            elif discharge_stored[i] > 1e-9:
                action = ACTION_AUTO
            elif demand[i] > 1e-9 and levels[i] > 1e-9 and not blocked[i]:
                # The battery holds energy and the house is drawing, so the
                # inverter would discharge here - but the assignment did not spend
                # this slot's energy, which means it is reserved for a pricier slot
                # later (or the price here is negative, where importing pays).
                # Blocking is what makes the rest of the plan come true; without it
                # the cost model and the inverter disagree. Surplus slots (no
                # demand) stay in auto mode: the inverter charges from PV and won't
                # discharge anyway.
                # A slot held for a car stays auto on purpose: the wallbox block or
                # the other controller holds the battery exactly while the car
                # really draws. An idle here would keep it blocked for a session
                # that ends early or never starts.
                action = ACTION_IDLE

            if delivered > 0:
                plan.battery_discharge_kwh += delivered

            plan.slots.append(
                PlanSlot(
                    start=slot.price_slot.start,
                    end=slot.price_slot.end,
                    action=action,
                    price=prices[i],
                    net_demand_kwh=slot.net_demand_kwh,
                    pv_kwh=slot.pv_kwh,
                    power_w=round(charge_power, 1),
                    discharge_kwh=round(delivered, 3),
                    soc_forecast=round(floor + levels[i] / capacity * 100.0, 1),
                    ev_kwh=round(slot.ev_kwh, 3),
                    battery_blocked=blocked[i],
                    export_price=slot.export_price,
                )
            )

        # --- savings: planned grid cost vs. doing nothing --------------------
        # The baseline is what the inverter does on its own - plain self
        # consumption from whatever the battery happens to hold - not "buy
        # everything from the grid". Otherwise an all-auto plan that changes
        # nothing would still report a fat saving.
        # It gets the same mandatory reserve refill, so both sides compare
        # arbitrage against arbitrage.
        baseline_delivered, baseline_levels = _simulate_self_consumption(
            n, demand, discharge_cap, pv_surplus_stored, refill_stored, e_init, e_max, eta_one_way
        )
        cost_plan = 0.0
        cost_baseline = 0.0
        for i in range(n):
            delivered_to_load = discharge_stored[i] * eta_one_way
            cost_plan += (demand[i] - delivered_to_load) * prices[i]
            cost_plan += charge_stored[i] / eta_one_way * prices[i]
            if export_stored[i] > 1e-9:
                cost_plan -= export_stored[i] * eta_one_way * _export_sell_price(i)
            cost_baseline += (demand[i] - baseline_delivered[i]) * prices[i]
        refill_kwh = sum(refill_stored) / eta_one_way
        refill_cost = sum(refill_stored[i] / eta_one_way * prices[i] for i in range(n))
        cost_plan -= refill_cost
        savings = cost_baseline - cost_plan

        if savings < -1e-9:
            # Doing nothing is always available and is the very baseline the number
            # is measured against, so a plan that loses money is never worth
            # running. Should not happen - but a wrong plan costs the user money,
            # while a needless fallback only costs an optimization.
            warnings.append("plan_worse_than_baseline")
            if debug:
                _LOGGER.debug(
                    "Plan cost %.4f EUR vs. baseline %.4f EUR - falling back to all-auto",
                    cost_plan,
                    cost_baseline,
                )
            # The refill stays: it was kept out of this check precisely so that
            # "worse than doing nothing" cannot throw it away.
            refill_power = [
                charge_request_w(i, refill_stored[i]) if refill_stored[i] > 1e-9 else 0.0
                for i in range(n)
            ]
            fallback = _auto_plan(
                slots,
                prices,
                baseline_delivered,
                baseline_levels,
                battery,
                floor,
                warnings,
                refill_power,
            )
            fallback.grid_charge_kwh = refill_kwh
            fallback.reserve_refill_kwh = round(refill_kwh, 3)
            fallback.reserve_refill_cost_eur = round(refill_cost, 2)
            return fallback, cost_baseline + refill_cost, cost_baseline + refill_cost

        plan.estimated_savings_eur = round(savings, 2)
        plan.reserve_refill_kwh = round(refill_kwh, 3)
        plan.reserve_refill_cost_eur = round(refill_cost, 2)
        if debug:
            counts: dict[str, int] = {}
            for planned in plan.slots:
                counts[planned.action] = counts.get(planned.action, 0) + 1
            _LOGGER.debug(
                "Plan result: %s; grid charge %.3f kWh, battery delivers %.3f kWh, "
                "cost %.4f EUR vs. baseline %.4f EUR (saves %.4f), warnings %s",
                ", ".join(f"{k}={v}" for k, v in sorted(counts.items())),
                plan.grid_charge_kwh,
                plan.battery_discharge_kwh,
                cost_plan,
                cost_baseline,
                savings,
                plan.warnings or "none",
            )
        return plan, cost_plan + refill_cost, cost_baseline + refill_cost

    if len(refill_options) == 1:
        return plan_with(*refill_options[0])[0]
    # Weigh the refill options quietly; only the chosen plan is logged.
    verbose, debug = debug, False
    results = [plan_with(*option) for option in refill_options]
    costs = [cost for _, cost, _ in results]
    do_nothing = [nothing for _, _, nothing in results]
    debug = verbose
    best = 0
    for j, cost in enumerate(costs):
        if cost < costs[best] - 1e-6:
            best = j
    if debug and best:
        first = min(i for i in range(n) if refill_options[best][0][i] > 1e-9)
        _LOGGER.debug(
            "Reserve refilled from %s on: the plan costs %.4f EUR instead of %.4f EUR",
            label(first),
            costs[best],
            costs[0],
        )
    plan = plan_with(*refill_options[best])[0]
    if best:
        # The refill itself stays out of the savings, but only the cheapest
        # one is mandatory: what finishing earlier costs on top is the price
        # of the arbitrage it opens up.
        plan.estimated_savings_eur = round(do_nothing[0] - costs[best], 2)
    return plan


def _auto_plan(
    slots: list[InputSlot],
    prices: list[float],
    delivered: list[float],
    levels: list[float],
    battery: BatteryState,
    floor: float,
    warnings: list[str],
    refill_power: list[float],
) -> Plan:
    """The do-nothing plan: leave the inverter in auto mode all the way -
    except for the mandatory backup reserve refill (`refill_power` > 0)."""
    plan = Plan(warnings=list(warnings))
    for i, slot in enumerate(slots):
        plan.battery_discharge_kwh += delivered[i]
        refill = refill_power[i] > 0.0
        plan.slots.append(
            PlanSlot(
                start=slot.price_slot.start,
                end=slot.price_slot.end,
                action=ACTION_CHARGE if refill else ACTION_AUTO,
                power_w=round(refill_power[i], 1),
                price=prices[i],
                net_demand_kwh=slot.net_demand_kwh,
                pv_kwh=slot.pv_kwh,
                discharge_kwh=round(delivered[i], 3),
                soc_forecast=round(floor + levels[i] / battery.capacity_kwh * 100.0, 1),
                ev_kwh=round(slot.ev_kwh, 3),
                battery_blocked=slot.battery_blocked and slot.ev_kwh > 0,
                export_price=slot.export_price,
            )
        )
    return plan


def _simulate_self_consumption(
    n: int,
    demand: list[float],
    discharge_cap: list[float],
    pv_surplus_stored: list[float],
    refill_stored: list[float],
    e_init: float,
    e_max: float,
    eta_one_way: float,
) -> tuple[list[float], list[float]]:
    """Energy the battery would deliver to the load without any planning, and
    the stored energy left at the end of each slot.

    The do-nothing reference: discharge whatever is stored as soon as there
    is demand, recharge from PV surplus, never touch the grid.
    """
    delivered = [0.0] * n
    levels = [0.0] * n
    energy = e_init
    for i in range(n):
        want_stored = min(demand[i], discharge_cap[i]) / eta_one_way
        # A negative level is a reserve deficit: nothing to deliver from it.
        used = min(want_stored, max(0.0, energy))
        delivered[i] = used * eta_one_way
        energy = min(energy - used + pv_surplus_stored[i] + refill_stored[i], e_max)
        levels[i] = energy
    return delivered, levels
