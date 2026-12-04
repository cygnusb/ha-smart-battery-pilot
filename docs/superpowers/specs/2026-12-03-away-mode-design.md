# Away mode

Issue #115.

## Why

The consumption forecast is learned from the last 60 days of hourly statistics.
An absence of one or two weeks hurts it twice:

* **After the return** (the bigger cost). The hourly profile weights recent days
  with a two-week half-life, so the low holiday days dominate it. The holdout
  that picks profile or ridge is the last 14 days, which are now holiday days.
  The forecast stays too low for two to four weeks, and the pilot buys less
  cheap energy than it should, every day.
* **During the absence.** The pilot plans for a normal household. It charges
  once for consumption that never comes; after that the battery stays full and
  the plan, re-made from the real SOC, buys little. Small cost, but the plan and
  SOC forecast look wrong.

#89 (a manual kWh adjustment of the forecast, absence among its use cases) was
declined: an offset has to be set and reset per event and needs rules for how
it spreads over the horizon. Away mode avoids both. It is an on/off state, and
the consumption while away is measured, not entered.

A reporter pointed out that a base load differs by season (heating in winter),
so a profile learned in one holiday does not fit the next. The design therefore
never reuses a past absence: it starts from the base load of the weeks just
before, and then learns from the absence that is running.

## Goals

* Hours while away never enter the normal model.
* While away, the forecast follows what the empty house draws, in the current
  season.
* No value to type in.
* Misuse of the switch is reported, not silently absorbed.

## Non-goals

* Absences scheduled in advance. The switch means "away now"; the forecast
  assumes the absence lasts through the whole horizon.
* Profiles from earlier absences, kept across holidays.
* Modelling heating while away from outdoor temperature (too little data).
* Detecting absence automatically from consumption or presence. The switch is
  set by hand or by the user's own automation; the docs show one.
* Any change to script calls or the executor.

## Anti-goals

* A user who never turns the switch on sees any change in training, forecast or
  plan.
* Away hours vanishing from training without the user being able to see why.

## Approaches

* **A: training filter only, absence detected from consumption, no switch.**
  No input at all. Rejected: detection guesses. Spring, when heating fades over
  weeks, or a meter stuck at 0 looks like an absence and removes real days. And
  it only works after the fact; the forecast while away is unchanged.
* **B: switch, training filter only.** Fixes the return reliably. Rejected
  because the switch is there anyway, and the forecast while away costs little
  on top. It is also what the reporter asked for.
* **C: switch, training filter, and a forecast of its own while away.** Chosen.

## Design

### Switch

A new switch entity `away` ("Away") per config entry, restored on restart like
`enabled` and `dry_run`. It does not re-apply the current slot itself; turning
it on or off triggers a retrain and a re-plan, and the executor applies the new
plan as usual.

### Away periods

The coordinator records each period the switch is on as `(start, end)`, `end`
empty while it runs, in the entry's store. Periods whose end lies further back
than the training window (`training_days`) plus one day are dropped. The recorder
cannot supply this: a switch has no long-term statistics, and its state history
is purged after 10 days by default.

On restart, a restored "on" with an open period keeps it open. A restored "off"
with an open period closes it at the time of the restore (the real end is
unknown).

### Training

`_build_samples` already takes the wallbox energy off each hour. Every hourly
sample that overlaps an away period is split off there:

* **Normal samples** (no overlap) train profile and ridge exactly as today.
* **Away samples of the running period** (only while the switch is on) feed the
  away forecast below. EV energy is subtracted from them too.

Samples of closed periods are dropped. The holdout (the 14 days before the
newest sample) is left as it is. After a return from an absence of a week or
more, those 14 days are mostly away hours, so for about a week the holdout
holds under half its hours, no comparison is made, and the ridge forecasts,
even in a household where the profile had won before (`train()` resets that
choice on every run). Accepted: both models are then trained on clean data, so
the cost is a week of the second-best clean model. Not changed, because keeping
the earlier choice would either need the away periods inside the forecaster or
change behaviour for users who never use the switch (after a meter outage, for
example). A test documents the behaviour.

The implausible-sample floor (5 % of the median) is computed from the normal
samples and applied to the away samples with the same value; an empty house can
draw far less than the household median, but not under 5 % of it.

While the switch is on, training runs every 6 hours instead of daily, so the
running absence shows up in the forecast within the day. Toggling the switch
clears the training timestamp, so the next refresh retrains.

### Forecast while away

`ConsumptionForecaster` gets an away state. While it is set, `predict_kwh`
answers from it for every slot, regardless of date:

1. **Base load** (until 24 h of the running absence are measured): flat, per
   hour. Computed at training time from the normal samples of the last 14 days:
   the median of the hours 01:00 to 05:00 local time. Night hours carry what
   runs without anyone using the house, including a heat pump in winter, and the
   14 days keep the season current. Fewer than 10 such hours: the lower quartile
   of all normal samples. No normal samples: the model's existing default.
2. **Away profile** (once 24 hourly samples of the running absence exist): the
   mean per hour of day over the running absence's samples, recency-weighted with
   a one-day half-life so that a cold snap shows up. An hour of day without a
   sample uses the base load.

Turning the switch off restores the normal model at once; nothing of the absence
is kept.

### Repairs

Two new checks in `health.py`, raised and cleared through the existing issue
sync, shown in dry-run as well (they are not about steering), hidden while the
pilot is disabled like all checks.

* **`away_short`: the switch is used for short absences.** Fires when, within the
  last 7 days, at least 3 closed away periods lasted under 12 hours: the pattern
  of an automation that switches on every trip to work. Those hours are missing
  from training, and the forecast drops to base load for the evening when
  everyone is back. Clears by itself once fewer than 3 such periods remain in
  the window. A day trip or a weekend does not fire it.
* **`away_normal`: the switch is on, but the house consumes normally.** Fires
  when 2 consecutive complete local days inside the running period each consumed
  at least 70 % of a typical day (median daily total of the complete normal days
  in the training window, EV subtracted). Typical cause: the automation did not
  turn the switch off on return. The pilot plans with base load and the normal
  model misses those days. Clears when the switch turns off or a complete day
  stays under the threshold. The pilot never resets the switch itself.

The judging logic stays free of Home Assistant imports, as the rest of
`health.py`. The coordinator hands it the periods and, after each training, the
daily totals of the running period and the typical day. Thresholds are first
values, as for the existing checks.

### Visibility

* Diagnostics: away periods, base load, away profile, which one forecasts.
* The forecast and plan sensors and the card change through the forecast alone;
  no new card element.
* Debug log: when away samples are split off and which away forecast is used.

### Docs and translations

* `docs/configuration.md`: an "Away mode" section. What the switch does, that it
  is meant for absences of a day or more, and an example automation that turns
  it on when nobody has been home for 24 hours (`zone.home` at 0, `for: 24h`) or
  everyone is more than *x* km away (Proximity integration), and off when someone
  returns.
* The consistency-check docs list the two new repairs.
* Switch name and both repairs in all ten translation files.

### Tests

* Forecast module (no HA): base load from night hours and its fallbacks; away
  profile weighting and gaps; `predict_kwh` while away; normal samples unchanged
  by the presence of away samples.
* Health module: both checks firing, not firing on a single day trip or weekend,
  clearing.
* Coordinator (tests_ha): sample split at period edges (an hour overlapping the
  start or end counts as away); periods persisted, pruned, closed on restore;
  retrain on toggle and every 6 h while away; no change at all with the switch
  never used.
* Forecast module: after a return, the ridge forecasts while the holdout is too
  thin.

## Left to the builder

Names of internal helpers and store keys, where the period list lives in the
store payload, and the exact shape of the data handed to `health.py`. Also:
what the 14 days for the base load are counted back from, the first refresh
that runs before the switch has restored its state, clearing the 6-hour retry
block along with the training timestamp on a toggle, an absence longer than
`training_days`, and what counts as a complete day for `away_normal`.
