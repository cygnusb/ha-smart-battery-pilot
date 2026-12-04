"""The pilot's switches restore their flag and tell every entity about it."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from smart_battery_pilot.forecast.away import AwayPeriod
from smart_battery_pilot.switch import AwaySwitch, DryRunSwitch, EnabledSwitch

_T = datetime(2026, 6, 1, tzinfo=UTC)


class _Coordinator:
    def __init__(self) -> None:
        self.entry = SimpleNamespace(entry_id="entry")
        self.enabled = False
        self.dry_run = True
        self.updates = 0
        self.away = False
        self.away_periods: list[AwayPeriod] = []
        self.restored_away: list[bool] = []
        self.set_away_calls: list[bool] = []

    def restore_away(self, on: bool) -> None:
        self.restored_away.append(on)
        self.away = on

    async def async_set_away(self, on: bool) -> None:
        self.set_away_calls.append(on)
        self.away = on

    def async_update_listeners(self) -> None:
        self.updates += 1

    def sync_health_issues(self) -> None:
        pass


class _Executor:
    def __init__(self) -> None:
        self.applied = 0

    async def async_apply_current(self) -> None:
        self.applied += 1

    async def async_stop(self, restore_auto: bool) -> None:
        pass

    async def async_start(self) -> None:
        pass


def _restored(switch, state: str):
    async def last_state():
        return SimpleNamespace(state=state)

    switch.async_get_last_state = last_state
    return switch


def test_a_restored_flag_reaches_every_entity():
    """The configuration sensor is set up first and showed "inactive" after
    a restart until the next refresh."""
    coord = _Coordinator()
    switch = _restored(EnabledSwitch(coord, _Executor()), "on")
    asyncio.run(switch.async_added_to_hass())
    assert coord.enabled is True
    assert coord.updates == 1


def test_no_restored_state_keeps_the_safe_default():
    coord = _Coordinator()
    switch = DryRunSwitch(coord, _Executor())
    asyncio.run(switch.async_added_to_hass())
    assert coord.dry_run is True
    assert coord.updates == 0


def test_switching_updates_every_entity_and_re_applies():
    coord = _Coordinator()
    executor = _Executor()
    switch = DryRunSwitch(coord, executor)
    asyncio.run(switch.async_turn_off())
    assert coord.dry_run is False
    assert coord.updates == 1
    assert executor.applied == 1


def test_away_restores_through_the_coordinator():
    coord = _Coordinator()
    switch = _restored(AwaySwitch(coord), "on")
    asyncio.run(switch.async_added_to_hass())
    assert coord.restored_away == [True]
    assert coord.set_away_calls == []
    assert switch.is_on is True


def test_away_without_a_restored_state_restores_off():
    """A stored open period must not leave the coordinator away while the
    switch shows off, or turning it on would do nothing."""
    coord = _Coordinator()
    switch = AwaySwitch(coord)
    asyncio.run(switch.async_added_to_hass())
    assert coord.restored_away == [False]
    assert coord.set_away_calls == []


def test_away_restored_off_restores_off():
    coord = _Coordinator()
    coord.away_periods = [AwayPeriod(_T, None)]
    asyncio.run(_restored(AwaySwitch(coord), "off").async_added_to_hass())
    assert coord.restored_away == [False]


def test_away_restored_unavailable_keeps_a_running_absence():
    coord = _Coordinator()
    coord.away_periods = [AwayPeriod(_T, None)]
    asyncio.run(_restored(AwaySwitch(coord), "unavailable").async_added_to_hass())
    assert coord.restored_away == [True]


def test_away_restored_unavailable_without_a_period_is_off():
    coord = _Coordinator()
    asyncio.run(_restored(AwaySwitch(coord), "unavailable").async_added_to_hass())
    assert coord.restored_away == [False]


def test_away_without_a_state_keeps_a_running_absence():
    coord = _Coordinator()
    coord.away_periods = [AwayPeriod(_T, None)]
    asyncio.run(AwaySwitch(coord).async_added_to_hass())
    assert coord.restored_away == [True]


def test_away_turn_on_and_off_go_to_the_coordinator():
    coord = _Coordinator()
    switch = AwaySwitch(coord)
    asyncio.run(switch.async_turn_on())
    assert coord.set_away_calls == [True]
    assert switch.is_on is True
    asyncio.run(switch.async_turn_off())
    assert coord.set_away_calls == [True, False]
    assert switch.is_on is False
