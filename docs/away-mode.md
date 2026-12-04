# Away mode

The pilot learns the household consumption from the recorder history and
plans the battery with that forecast. Without the Away switch, an absence of a
day or more breaks this in two ways:

1. **While you are away** the forecast still expects a normal household:
   cooking in the evening, showers in the morning, the usual standby. The plan
   charges and holds back energy for a load that does not come.
2. **After the return** the empty days are part of the history. The hourly
   profile weighs each day with a half-life of two weeks: two weeks after the
   return, the last holiday day still counts half as much as the newest day. The
   regression weighs every day of the training window (60 days by default)
   the same. For
   weeks the forecast runs low, and the plan buys too little cheap energy for
   the evenings.

The **Away** switch handles both. While it is on, the pilot plans for an empty
house, and the hours it is on never enter the learned consumption. There is no
field for how much the house uses while you are away: that consumption is
measured, not entered.

## Turning it on

The switch is `switch.…_away` (*Away*; on an English installation
`switch.smart_battery_pilot_away`). It is off by default. Turn it on by hand
or let an automation do it. It is meant for absences of a day or more: an
evening out is part of a normal day, and the learned forecast should keep it.

An automation that turns it on and off by itself. Put it into a new
automation in YAML mode (*Settings → Automations → Create → Edit in YAML*),
or into `automations.yaml` as a list item:

```yaml
alias: "Battery pilot: away mode"
triggers:
  - trigger: numeric_state
    entity_id: zone.home
    below: 1
    for: { hours: 24 }
    id: away
  - trigger: numeric_state
    entity_id: sensor.home_nearest_distance  # Proximity integration, in m
    above: 100000
    id: away
  - trigger: numeric_state
    entity_id: zone.home
    above: 0
    id: home
actions:
  - action: "switch.turn_{{ 'on' if trigger.id == 'away' else 'off' }}"
    target:
      entity_id: switch.smart_battery_pilot_away
```

* **Nobody home for 24 hours.** `zone.home` counts the persons in the home
  zone. When it has been 0 for a day, the absence is long enough to matter.
* **Everyone further than 100 km.** The
  [Proximity](https://www.home-assistant.io/integrations/proximity/)
  integration's nearest distance is the distance of the person closest to
  home. When even that person is more than 100 km away, nobody comes back for
  dinner, and the switch goes on at once instead of after 24 hours. This
  covers the first day of a trip. The threshold is in the unit the sensor
  shows: metres on a metric installation, unless you changed it. Check yours;
  with kilometres, use `above: 100`; in feet, use `328084`. A day trip further
  than 100 km turns the switch on too, and three of those in a week raise
  the [short absences](#the-away-switch-is-used-for-short-absences) message.
  Leave this trigger out if that happens often.
* **Back home.** As soon as one person is in the home zone again, the switch
  goes off.

The entity ids are examples. The switch's id follows the language of the
installation when it was created; check yours under *Settings → Entities*.

## What happens while it is on

### The moment it turns on

The pilot records the start of an away period, retrains the consumption model
and re-plans right away. Every hour that touches an away period counts as
away, the hour the switch turned on included, and stays out of the normal
model. From now on, every hour of the plan uses the away forecast. The outdoor
temperature plays no part in it: nobody is home to be heated for.

### The first day: the base load

Until 24 usable hours of this absence are measured, every hour of the plan
gets the same value: the household's base load. It is the median of the hours
from 01:00 to 05:00 over the 14 days before the newest normal hour, which
while away means the 14 days before you left.

Night hours, because they hold what runs when nobody uses the house: fridge,
freezer, router, standby, and the heating, which runs at night too. Fourteen
days, because they keep the season current: the base load of a January night
is not the one of a June night.

Two fallbacks:

* Fewer than 10 such night hours in those 14 days (gaps in the history, a new
  installation): the lower quartile of all normal hours in the training
  window, which sits close to the same floor.
* No normal history at all: the model's last base load. Only a model that
  has learned nothing yet falls back to 0.5 kWh per hour. This also holds
  when an absence covers the whole training window.

### From 24 hours on: the away profile

Once 24 usable hours of the absence are in, the forecast is the absence's own
profile: for each hour of the day, the average of the measured hours of this
absence at that hour. Recent days count more, with a half-life of one day:
the newest day counts twice as much as the day before. So a cold snap, a
heating that was turned down or a freezer that defrosts shows up within a day.
An hour of the day not measured yet in this absence uses the base load.

"Usable" leaves out hours in which the meter reported zero or next to it (a
dropout, not a real hour). They are judged by the household's normal
consumption: below 5 % of the median of a normal hour. So an empty house
cannot lower its own bar.

The consumption comes from the hourly long-term statistics, and the model is
retrained every 6 hours while the switch is on. The profile therefore takes
over at the first retrain after the 24th usable hour, a day to a day and a
quarter after the switch went on.

### Training every 6 hours

Normally the model is retrained once a day. While the switch is on it is
retrained every 6 hours, so the absence shows up in the forecast within the
day. Only the hours of the absence that is running feed the away profile.
Earlier absences were in another season and say nothing about this one.

### The whole horizon is away

The switch does not know when you come back. The forecast assumes the
absence lasts through the whole plan horizon, and the plan is made for an
empty house until the switch goes off.

## What happens when it turns off

The pilot closes the period, retrains and re-plans right away. The normal
model forecasts again at once. The hour the switch turned off touches the
period, so it counts as away too.

Nothing of this absence is kept for the next one: the away profile is dropped
at that retrain, and the next absence starts again from the base load. So a
summer holiday never plans with a winter profile.

The away hours stay out of training for as long as they are in the training
window (*Training days*, 60 by default). A period is kept for the training
window plus one day, then deleted.

## After the return

The learned forecast is clean: the empty days were never in it.

One thing takes a while. With 4 weeks of history the pilot compares its two
models, the hourly profile and the regression, on the last 14 days (see
[the forecast model](configuration.md#4-household-consumption)). The
comparison needs at least 7 days of normal hours among those 14. After an
absence of a week or more, that takes up to a week after the return. Until
then there is no comparison, and the regression forecasts, even if the
profile won the comparison before. If the absence leaves less than 14 days of
normal history in the training window, the profile forecasts instead, as on a
new installation. After a shorter absence the comparison runs
as usual, on the days that are left.

## Repairs

Two messages under **Settings → Repairs** watch how the switch is used. Both
also appear in dry-run, because they are about the switch, not about steering
the battery. Like all checks, they are hidden while the pilot is disabled. The pilot never turns the switch off itself: whether you are home
is for you or your automation to say.

### The Away switch is used for short absences

**When:** 3 away periods shorter than 12 hours ended within the last 7 days.
Only finished periods count.

**What it means:** the switch is used as a presence toggle. Every short period
takes ordinary hours out of the learned consumption, although evenings out are
part of normal life, and for as long as it is on, the plan expects an empty
house through its whole horizon.

**What to do:** turn it on only when nobody has been home for a day, or
everyone is far away. With the automation above, check the distance trigger:
day trips beyond the distance turn the switch on.

**When it clears:** by itself, once fewer than 3 short periods ended in the
last 7 days. It is checked when the switch changes, at a restart and at each
retrain, so it can stay up to a day longer than that.

### Away is on, but the house consumes as usual

**When:** the switch is on, and the last 2 full calendar days of the absence,
one after the other, each used 70 % or more of a typical day. A typical day is
the median of the complete normal days in the training window (days with at
least 23 hourly values, so the short day of the spring time change counts).
The day the switch went on and today are not judged, because neither is a
full day of the absence. It is checked at each retrain, every 6 hours while
the switch is on.

**What it means:** the house does not look empty. Someone is home, or the
switch was not turned off after the return. Until it is, the plan is made for
an empty house, and these days are left out of the learned consumption.

**What to do:** if you are back, turn the switch off and check the automation
that should have done it. If the house really draws that much while empty,
use *Ignore* on the message.

**When it clears:** by itself, at the first full day under 70 % of a typical
day, or at once when the switch goes off.

## Restarts

The switch and a running period survive a restart. The period keeps its
original start.

* The first plan after a restart is made before the switch has restored its
  state. A period still open already plans for an empty house.
* A switch that comes back **off** with a period still open closes the period
  at the restart: when the switch really went off is unknown. A switch without
  a stored state counts as off.
* A switch that comes back **on** without an open period opens one at the
  restart.

Training keeps its schedule across the restart.

## Limits

* **Heating from the outdoor temperature** is not modelled while away. The
  away profile learns the heating as it is measured, and the newest day counts
  most, so a change in the weather shows up within a day.
* **A lowered heating set point** is not known to the pilot. The base load
  comes from the nights before you left, at the normal set point, so the
  forecast of the first day is a bit high. That means slightly more cheap
  charging than needed. From the second day the measured profile takes over.
* **Absences planned in advance** are not modelled. The switch says "away
  now", not "away from Friday": the plan before you leave is a normal one.
* **A wallbox** is taken off the consumption history as usual (see
  [EV charging](ev-charging.md#forecast)), so a car charged at home while you
  are away does not enter the away profile.

## Where to see it

The diagnostics download shows the state under `runtime.away`:

| Field | Meaning |
|---|---|
| `on` | Whether the switch is on. |
| `periods` | The recorded away periods as `[start, end]`; `end` is `null` while a period runs. |
| `model` | Which away forecast is used: `base_load` or `away_profile`. Only matters while `on`. |
| `base_load_kwh` | The base load in kWh per hour. |
| `profile` | The away profile in kWh per hour, by hour of the day. Empty until 24 usable hours are measured, and cleared whenever the switch goes on or off, so an absence never starts from the previous one's profile. |

The `model_type` attribute of the plan status and consumption forecast
sensors keeps naming the normal model while the switch is on. The forecast
values themselves follow the away forecast.

With [debug logging](troubleshooting.md#where-to-look-first) on, each retrain
logs how the history was split (`Away periods: … normal samples, … of the
running absence, … dropped`) and, while the switch is on, which away forecast
is used (`Away forecast: base_load` or `away_profile`).
