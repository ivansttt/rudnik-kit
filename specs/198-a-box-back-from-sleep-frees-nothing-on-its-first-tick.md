# A box back from sleep frees nothing on its first tick

## What
20 Nov 2026: a box that slept or was off the network comes back with an old view of the fleet. Its `unnamed.json` sightings aged while it slept, so its first tick frees claims it never watched for five minutes. A box's own beat cannot judge this. `tick` pushes the beat before it judges the others, and a box that holds nothing never beats at all. So the observation point is this home's previous tick that saw the remote.

- `beat.tick` reads the time of this home's previous tick before it beats. The time is kept in `last-tick` in the project's state folder, written with `conf.write_atomic` under `conf.locked`.
- `last-tick` records a tick that saw the remote, not a tick that only started. `tick` writes the time of this tick only after `_beats` returns, which means the fetch of the beats succeeded. A tick whose push or fetch fails raises `cli.Refused`, as it does today. It writes no `last-tick` and touches no sightings, so `last-tick` keeps the last time the box saw the fleet. A box that was off the network for six minutes but ticked every minute is therefore stale on its first tick that reaches the remote again.
- The previous tick is stale when there is none, when it is not a finite time, or when it is older than `SILENT_AFTER_SECONDS`. A stale previous tick means this tick still beats, but it frees nothing. Every sighting in `unnamed.json` starts again at now.
- The next tick, a minute later, judges as today. A claim whose holder's beat on the remote is five minutes old is freed then. A claim no beat names is freed five minutes after the new sighting.

## Acceptance
- [x] Test first: extend `test_a_second_box_takes_its_own_spec_and_frees_a_silent_boxs` in `tests/test_beat.py`.
  - b's `last-tick` is aged past `SILENT_AFTER_SECONDS` and a's beat is aged as well. b's remote is made unreachable (its `origin` URL set to a missing path). b's tick refuses, and `last-tick` reads as it was before.
  - With the URL restored, b's next tick leaves a's line as it was and logs no `freed`. Its `unnamed.json` sightings and its `last-tick` read now.
  - The tick after that frees a's line.
  - On the kit as it is, the first tick that reaches the remote frees it, so this fails before the change.
- [x] Bounded growth: `rudnik/` grows by no more than 8 lines. `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` is raised by the measured growth, with one comment line.

## Files
- rudnik/ticks/beat.py
- tests/test_beat.py
- tests/test_module_budget.py

## Size
~6 lines in beat.py: read and judge `last-tick` before the beat, write it after `_beats` returns, reset the sightings. ~14 lines in the walk.

## Depends on
- 187-a-freed-claim-keeps-its-count-and-the-third-free-stops-the-line (both extend the same walk and raise the same budget)
