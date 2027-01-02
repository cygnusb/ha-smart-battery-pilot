# Export price entity

Issue #126, earlier #94.

## Why

Export is valued at a fixed feed-in tariff, or at "price entity minus offset".
Neither fits a dynamic contract whose import price carries percentage VAT and
fees and whose export price does not: the gap between the two then differs per
slot. With a fixed tariff the planner cannot see *when* selling pays.

## Goals

* The planner values every export slot at its own price.
* The savings sensors use the same price.
* Without the new entity, plans, savings and forms behave as before.

## Non-goals

* Fields for VAT and fees. A template sensor covers every country's formula.
* An export curve in the card.
* Curtailing PV at negative export prices.

## Approaches

1. **A second, optional price entity (chosen).** Read by the existing price
   adapters, so every supported format works.
2. VAT and fee fields. Rejected: formulas differ by country (Belgium clamps at
   zero), and each would need new fields.
3. An extra export value in the import entity's attributes. Rejected: a private
   format that no existing export price sensor delivers.

## Behaviour

* **Field** `export_price_entity`, optional, in the price step of the config
  and options flow. Clearing it returns to the feed-in tariff.
* **Precedence.** When set, its curve replaces the feed-in tariff. The price
  offset is not applied to it. Zero and negative prices are valid prices.
* **Resolution.** Export prices are matched to import slots by absolute time;
  differing resolutions give the time-weighted mean.
* **Gaps.** An import slot the curve does not cover completely is never planned
  for export. The same holds for all slots when the entity is unavailable, in
  an unknown format, or implausible. Import planning continues regardless.
* **Savings.** Stored PV and exported energy are valued at the export price of
  the slot in which the energy moved. Without one, the existing rule applies:
  feed-in tariff, else price minus offset.
* **Checks.** Format, future prices and currency are validated as for the
  import entity, including the currency repair. The "tariff at or below the
  spread" refusal does not apply while the entity is set.
* **Replanning.** A change of the entity triggers a re-plan, as the import
  entity's does.
* **Diagnostics** show the export price per plan slot, the adapter, and how
  many slots have a price.
