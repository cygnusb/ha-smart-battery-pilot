# Export Price Entity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the planner and the savings sensors use an export price per slot, from an optional second price entity.

**Architecture:** The existing adapters parse the second entity. A pure function aligns its curve to the import slots; the result travels on `InputSlot` and `PlanSlot`. The optimizer reads it per slot, and the savings code carries it in its samples and ledger marks.

**Tech Stack:** Python, Home Assistant custom integration, pytest, ruff 0.16.5.

**Spec:** `docs/superpowers/specs/2027-01-02-export-price-entity-design.md`

## Global Constraints

- Works on Home Assistant 2024.11 and later; no new dependencies.
- `optimizer.py` and `price_adapters/` stay free of Home Assistant imports.
- Without `export_price_entity`, plans, savings and forms are unchanged; no existing test may be altered to pass.
- Everything for GitHub is in English and contains no details of a real installation.
- No version bump and no release.
- Paths below are relative to `custom_components/smart_battery_pilot/` unless they start with `tests/` or `docs/`.
- Run tests with `.venv/bin/python -m pytest tests/ -q`; lint with `ruff check . && ruff format --check .`.

## Review Focus

- Export price of exactly `0` or below: a real price, never "not set" (Tasks 1, 3).
- Export curve ends earlier than the import curve: no export in the tail (Tasks 1, 2).
- Export entity unavailable at startup or later: a valid plan without export (Task 2).
- Hourly export curve with 15-minute import slots, and the reverse, also on a clock-change day (Task 1).
- Entity cleared in the options: back to the feed-in tariff, no leftover repair (Tasks 2, 4).

---

### Task 1: Per-slot export price in the optimizer

**Files:**
- Modify: `price_adapters/base.py`, `optimizer.py`
- Test: `tests/test_export_price.py` (new)

**Interfaces:**
- Produces: `align_prices(targets: list[PriceSlot], curve: list[PriceSlot]) -> list[float | None]` in `price_adapters/base.py`
- Produces: `InputSlot.export_price: float | None = None`, `PlanSlot.export_price: float | None = None`, `OptimizerConfig.export_price_per_slot: bool = False`

- [ ] **Step 1: Write failing tests for `align_prices`**

  Compare by `timestamp()`, never by datetime. Cases:
  - hourly curve `[0.10, 0.20]`, eight 15-minute targets → `[0.10] * 4 + [0.20] * 4`
  - 15-minute curve `[0.10, 0.20, 0.30, 0.40]`, one hourly target → `pytest.approx(0.25)`
  - curve covering one hour, two hourly targets → `[0.10, None]`
  - target half covered → `None`; empty curve → all `None`
  - prices `0.0` and `-0.05` are returned as such, not as `None`
  - Europe/Amsterdam, 2027-10-31: the two 02:00 hours have export prices `0.10` and `0.20` and keep them

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/test_export_price.py -q`. Expected: FAIL, `align_prices` missing.

- [ ] **Step 3: Implement `align_prices`**: overlap-weighted mean per target; `None` when the covered time is more than 1 s short of the target's length.

- [ ] **Step 4: Write failing optimizer tests**

  Base: hourly slots, demand 0, 10 kWh battery at SOC 10 (min 10, max 95), 5 kW, efficiency 90, spread 0.20, mode `export`, `feed_in_tariff=0.08`, `price_offset=0.0`, `export_price_per_slot=True`.
  - import `[0.25, 0.25, 0.90, 0.90]`, export `[0.05, 0.05, 0.30, 0.70]` → slot 3 is `export`, slot 2 is not, `estimated_savings_eur > 0`
  - same, slot 3 export price `None` → no `export` slot (0.30 does not clear 0.25 / 0.9 + 0.20)
  - all export prices `None` → no `export` slot, `"export_spread_unreachable" in plan.warnings`
  - export prices all `0.0`, `feed_in_tariff=0.50` → no `export` slot
  - `export_price_per_slot=False` with export prices filled in → plan equals the one without them, apart from `export_price`
  - mode `self_consumption`, demand 0.5: same actions with and without export prices
  - every `PlanSlot.export_price` equals its input, also in the all-auto fallback plan (call the fallback builder directly)

- [ ] **Step 5: Implement.** `_export_sell_price(i)` returns the slot's `export_price` when `export_price_per_slot` is set, `-math.inf` when that is `None`; otherwise the existing rule. Fill `PlanSlot.export_price` at both construction sites.

- [ ] **Step 6: Run the full test suite and ruff.** Expected: all pass.

- [ ] **Step 7: Commit** `Optimizer: value export at a price per slot`

### Task 2: Read the export price entity

**Files:**
- Modify: `const.py`, `coordinator.py`, `currency.py`, `__init__.py`
- Test: `tests/test_coordinator_export_price.py` (new; reuse the fakes of `tests/test_coordinator.py`)

**Interfaces:**
- Consumes: Task 1
- Produces: `CONF_EXPORT_PRICE_ENTITY = "export_price_entity"` in `const.py`
- Produces: `SBPCoordinator._read_export_prices(slots: list[PriceSlot], now: datetime) -> list[float | None]`; never raises
- Produces: `export_currency_issue_id(entry_id: str) -> str` in `currency.py`
- Produces: `inputs["export_price"] = {"entity": str, "adapter": str | None, "slots": int}`, or `None` when not configured; `slots` counts slots with a price

- [ ] **Step 1: Write failing tests**
  - valid curve: `plan.slots[i].export_price` holds the entity's value although `price_offset` is `0.15`
  - entity missing, `unavailable`, in an unknown format, with an unparseable entry, or with prices above `MAX_PLAUSIBLE_PRICE_EUR_KWH`: `data.valid is True`, every `export_price is None`, no `export` slot, also on the first refresh
  - export curve only for today, import for two days: tomorrow's slots have `None`
  - not configured: `inputs["export_price"] is None` and `export_price_per_slot` is `False`
  - curve in SEK under EUR: an issue under `export_currency_issue_id`, none under `currency_issue_id`, and `inputs["price_currency"]` still describes the import entity; the issue is deleted once the currencies match, and on setup without the entity

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement**
  - Parse, check plausibility and currency, then `align_prices`. On failure log one warning when the reason changes and return all `None`.
  - Let the currency check take entity, issue id and its own "already warned" state, so the two entities do not overwrite each other. Reuse the `currency_mismatch` translation key.
  - Delete the new issue wherever `__init__.py` deletes the existing one.
  - Listen to both price entities in the existing state-change subscription.
  - The `export_spread_unreachable` log line names the export price entity when one is set, instead of advising to change the feed-in tariff.

- [ ] **Step 4: Run the full test suite and ruff.** Expected: all pass.

- [ ] **Step 5: Commit** `Read export prices from an optional second entity`

### Task 3: Savings at the slot's export price

**Files:**
- Modify: `coordinator.py`
- Test: `tests/test_coordinator_export_price.py`

**Interfaces:**
- Consumes: `PlanSlot.export_price`
- Produces: `_export_value(import_price: float, export_price: float | None = None) -> float`; the same optional last parameter on `_charge_unit_price` and `_discharge_unit_price`; `_LedgerMark.export_price: float | None = None`; `_conditions` samples become `(timestamp, price, export_price, action)`

- [ ] **Step 1: Write failing tests** (import 0.40, feed-in 0.08 unless stated)
  - 1 kWh discharged in an `export` slot at export price 0.70 → battery benefit +0.70
  - 1 kWh PV charged in `auto` at export price 0.10 → −0.10; at `0.0` → 0; at `-0.05` → +0.05
  - export price `None` → 0.08, as today
  - interval half at export price 0.10, half at 0.30, import price and mode unchanged, 1 kWh PV charged → −0.20
  - `charge` slot at import 0.25, then 1 kWh discharged in an `export` slot at 0.70: `pilot_ledger` gains `0.70 * eta - 0.25 / eta` with `eta = sqrt(0.9)`, also when the next slot's export price differs

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement.** `_export_value` returns `export_price` when it `is not None`. The ledger uses the mark's export price, not the current slot's. Update every place that unpacks or compares `_conditions`.

- [ ] **Step 4: Run the full test suite and ruff.** Expected: all pass.

- [ ] **Step 5: Commit** `Savings: value export at the slot's own price`

### Task 4: Config and options flow

**Files:**
- Modify: `config_flow.py`, all ten files in `translations/`
- Test: `tests/test_config_flow.py`

**Interfaces:**
- Consumes: `CONF_EXPORT_PRICE_ENTITY`

- [ ] **Step 1: Write failing tests**, for both flows unless stated
  - step submitted without the field: accepted as today
  - unknown entity → `errors["export_price_entity"] == "entity_not_found"`; unsupported format and past-only curve likewise, with their existing keys
  - export entity in another currency → `currency_mismatch` once, second submit goes on; with both entities mismatched, each is pointed out once
  - options: clearing the field stores `None`
  - options: export mode with feed-in 0.08 and spread 0.20 is accepted while the entity is set, and refused again when it is cleared

- [ ] **Step 2: Run them.** Expected: FAIL.

- [ ] **Step 3: Implement.** `vol.Optional` entity field after the feed-in tariff, prefilled with `_sugg`; add it to `STEP_FIELDS["prices"]`; `_export_mode_is_reachable` returns `True` when it is set.

- [ ] **Step 4: Translate** label and help text in `config.step.user` and `options.step.prices` in all ten languages. English copy:
  - label: `Export price entity (optional)`
  - help: `Entity with the price you receive per exported kWh, as a forecast in the same formats as the price entity. Replaces the feed-in tariff; the price offset is not applied. Slots without an export price are not planned for export.`

- [ ] **Step 5: Run the full test suite and ruff.** Expected: all pass, `tests/test_translations.py` included.

- [ ] **Step 6: Commit** `Config flow: optional export price entity`

### Task 5: Diagnostics and documentation

**Files:**
- Modify: `diagnostics.py`, `sensor.py`, `docs/configuration.md`, `docs/optimizer.md`, `docs/price-bridges.md`
- Test: `tests/test_coordinator_export_price.py`, `tests/test_sensor.py`

- [ ] **Step 1: Write failing tests**: the diagnostics' plan slots contain `export_price`; the sensor that exposes `feed_in_tariff_eur_kwh` also exposes `export_price_entity` (`None` when unset).

- [ ] **Step 2: Implement** and run the tests. Expected: PASS.

- [ ] **Step 3: Document**
  - `configuration.md`: the field in both tables, with precedence, offset, gaps and savings fallback as in the spec
  - `optimizer.md`: export valuation and the savings table
  - `price-bridges.md`: section "Import and export price from one market price": two template sensors built from one Nordpool-style sensor's `raw_today` / `raw_tomorrow`, import `(market + fees) * VAT`, export `market - fee`, with invented numbers; settings offset `0` and the second sensor as export price entity. Render both templates with Jinja and feed the result to `detect_adapter` before committing.

- [ ] **Step 4: Run** the full suite, ruff, and `tests_ha/` as in `.github/workflows/validate.yml`. Expected: all pass.

- [ ] **Step 5: Check the price form** in a real Home Assistant frontend: field visible, can be set and cleared.

- [ ] **Step 6: Commit** `Document the export price entity`

Then open a PR that references #126. Merging, version and release stay with the maintainer.
