# `status` shows every spec and every seat

## Size: ~120 lines

## What
After this, `rudnik status` answers "what is it doing, and does it need me?" on one screen. It is
the core's whole board. Why it reads files only: the answer must come in under a second, with the
loop running or not, and asking it must never spend a call.

`rudnik status [project]` prints, for each project:
- One head line: the counts of specs landed, building, ready, stopped.
- **Yours first.** Each stopped spec: its reason and the command that resumes it,
  `rudnik retry <spec>`, or `rudnik retry <project>/<spec>` when two projects hold that spec's
  name (spec 029 refuses the bare name then). A feature stopped in its own status counts as stopped
  even when its order line reads `landed` (spec 026: its landing pushed, its record did not):
  `landed; local finalization stopped`, its reason and the same retry command.
- Each spec this box builds: its step, its round, and its wait with the reason and the time it
  ends (`waits for codex until 19:00`, `waits for the gate`).
- Each spec another box builds, with that box's name. Then the next three ready specs, each with
  why it has not started (`after 007-x`, `shares src/a.py with 008-y`), and the last three landed.

Then, once for the box:
- One line a seat: `ready`, or what it needs; `paused until <time>: <why>`, which for an ended
  login is the command that makes a new one (spec 015); `login ends in <N> days` under fourteen;
  and what it has left when a probe has read it (`62 % left, resets Fri 14:00`), else
  `left: unknown`.
- Who does each job now, from `route.choices`: `build -> ...`, `review -> ...`, the review
  computed against the build seat's family.
- **When nothing can land**, it says so before anything else on the screen. With one family:
  `held: nothing is built and nothing lands without a second model family`, and the cheapest
  second account (`route.second`, spec 009). With two families and one out: which seat the work
  waits for, and until when.

It reads the order as last fetched, each feature's status, the pauses and the readings. The loop
may be running while it reads: a landing removes a feature's folder, so a feature listed and then
gone (its folder or status file missing when read) is shown from its order line as last fetched,
never a traceback, and the rest of the board still prints.

Without `--fetch` it writes nothing and stays under the one-second bound. With `--fetch` it first
runs `project.fetch` for each project shown: that takes the clone's lock and updates the clone's
remote refs, the only writes `status` ever makes, and that run is exempt from the one-second bound.

## Acceptance
- [x] `test_status_puts_the_users_stops_first_and_explains_every_wait`, on a project with: one
  landed spec; one landed on the order line whose own status is stopped at landing; one this box builds at `gated`, round 1, waiting for a paused Codex; one stopped
  with a reason; one ready that depends on the building one; and a reading of 62 % for Claude:
  - the stopped spec's line comes before every other spec's and holds its reason and
    `rudnik retry <spec>`; the locally stopped landed spec is among the stops with
    `landed; local finalization stopped`, its reason and `rudnik retry <spec>`;
  - with a second project added that holds the stopped spec's name, that line says
    `rudnik retry <project>/<spec>`;
  - the building spec's line holds `gated`, `round 1`, `codex` and the pause's end time;
  - the ready spec's line names the spec it waits for;
  - Codex's seat line says `paused until` with the reason, and Claude's says `62 % left`;
  - the `review ->` line says the review waits for Codex and until when; it never names Claude;
  - with the landed-at-finalization feature's folder removed after it is listed and before its
    status is read, the screen still prints every other line and shows that spec from its order
    line, with no traceback;
  - with the `codex` seat removed, the first line of the screen starts with `held:` and names a
    second family and a DeepSeek key;
  - without `--fetch`, the fake models were not called and no file under the state folder changed.
- [ ] **you:** the screen on a box with three specs in flight: can you tell in five seconds whether
  it needs you?
- [x] `just check` is green.

## Files
- rudnik/verbs/status.py
- tests/test_status.py

## Depends on
- 015-a-login-that-ends-is-renewed-or-named
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
