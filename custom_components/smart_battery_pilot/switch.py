"""Master enable, dry-run and away switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import SBPConfigEntry
from .coordinator import SBPCoordinator
from .entity import SBPEntity
from .forecast.away import running


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SBPConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    async_add_entities(
        [
            EnabledSwitch(runtime.coordinator, runtime.executor),
            DryRunSwitch(runtime.coordinator, runtime.executor),
            AwaySwitch(runtime.coordinator),
        ]
    )


class _ExecutorSwitch(SBPEntity, SwitchEntity, RestoreEntity):
    """Switch that controls a coordinator flag and re-applies the plan."""

    _flag: str

    def __init__(self, coordinator: SBPCoordinator, executor, key: str) -> None:
        super().__init__(coordinator, key)
        self._executor = executor

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            setattr(self.coordinator, self._flag, last.state == "on")
            # Entities set up before this one (the configuration sensor shows
            # whether the pilot is enabled) would show the default until the
            # next refresh.
            self.coordinator.async_update_listeners()

    @property
    def is_on(self) -> bool:
        return getattr(self.coordinator, self._flag)

    async def _set(self, value: bool) -> None:
        setattr(self.coordinator, self._flag, value)
        # Every entity, not only this one: the configuration sensor shows it too.
        self.coordinator.async_update_listeners()
        self.coordinator.sync_health_issues()
        await self._executor.async_apply_current()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class EnabledSwitch(_ExecutorSwitch):
    """Master switch: when off, no scripts are called."""

    _flag = "enabled"

    def __init__(self, coordinator: SBPCoordinator, executor) -> None:
        super().__init__(coordinator, executor, "enabled")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await super().async_turn_off(**kwargs)
        # Hand the battery back to the inverter's auto mode.
        await self._executor.async_stop(restore_auto=not self.coordinator.dry_run)
        await self._executor.async_start()


class DryRunSwitch(_ExecutorSwitch):
    """When on, the plan is computed and logged but no scripts are called."""

    _flag = "dry_run"

    def __init__(self, coordinator: SBPCoordinator, executor) -> None:
        super().__init__(coordinator, executor, "dry_run")


class AwaySwitch(SBPEntity, SwitchEntity, RestoreEntity):
    """Nobody is home: the coordinator keeps these days out of the training."""

    def __init__(self, coordinator: SBPCoordinator) -> None:
        super().__init__(coordinator, "away")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        # Only "on" and "off" are authoritative. Anything else (unavailable,
        # unknown, no state) must not end a running absence, yet the switch
        # has to agree with the coordinator or turning it on would be a no-op.
        if last is not None and last.state in ("on", "off"):
            on = last.state == "on"
        else:
            on = running(self.coordinator.away_periods) is not None
        self.coordinator.restore_away(on)
        self.coordinator.async_update_listeners()

    @property
    def is_on(self) -> bool:
        return self.coordinator.away

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_away(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_away(False)
