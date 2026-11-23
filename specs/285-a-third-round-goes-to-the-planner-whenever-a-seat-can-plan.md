# A third round, or a third build with no commit, goes to the planner whenever a seat on the box can plan

## What
Spec 265 sends a capped `rounds` or `no-commit` turn to the planner once before the feature stops, and spec 251 lands the last
round's findings as a spec of their own once that mend is spent. Both run only when the user's config.toml names `[roles] plan`
(`stops._planned`). But the shipped rudnik/roles.toml always ranks a planner (claude, codex, gemini, kimi, deepseek), so a
new user who sets nothing gets neither: every third red stops the feature and waits for a `rudnik retry`. The gate was put
there so the walks that assert those stops kept their counts.

With this change the mend runs whenever a seat on this box can fill the plan role, the same routing every other role uses
(`route.choices` over `role.seats_here` and `route.load_ranks`, the shipped ranks under the user's `[roles]`). The off switch
already exists: `[roles] plan = []` replaces the shipped list whole, no seat can fill the role, and every capped turn stops at
its cap as today. Spec 251 needs no change: it keys on `mended`, which the mend now sets by default. A builder's BLOCKED
(spec 229) is already asked of the planner with no gate, and stays as it is.

1. rudnik/stops.py.
   - The import line `from rudnik import conf, feature, order, project` becomes
     `from rudnik import conf, feature, order, project, role, route` (role and route import no stops: no cycle).
   - The comment above `MENDS` ends `..., as a builder's BLOCKED does (spec 229), when a seat can plan.` instead of
     `..., when a plan role is set.`
   - `_planned` becomes exactly:
     ```
     def _planned() -> bool:
         """Whether a seat on this box can fill the plan role; `[roles] plan = []` turns the mend off."""
         seats, ranks = role.seats_here(versions=False), route.load_ranks()
         return bool(route.choices("plan", seats, ranks))
     ```
     `versions=False` runs no seat's binary, so a tick never waits on one. `turn` and everything else is unchanged.

2. tests/test_stops.py, `_plan_role` takes the seats, so a walk can also turn the planner off:
   ```
   def _plan_role(box: _Walk, seats: tuple[str, ...] = ("codex",)) -> None:
       """Codex is the planner too: a capped turn is put to it once before the feature stops. No seats: no planner."""
   ```
   and its `roles["plan"] = ["codex"]` line becomes `roles["plan"] = list(seats)`. Its three callers (`_plan_role(box)`) are
   unchanged.

3. tests/test_stops.py, `test_a_stop_names_its_cause` (it sets no `[roles] plan`, so the shipped ranks apply and the box's fake
   claude and codex seats can plan). In its `006-red-three-times` block, directly after the third `loop.settle(f, "red x")`
   (the one after the `for at in range(2):` loop) and before `held = box.stopped(red)`:
   ```
   # A seat can plan (the shipped ranks), so the third red goes to the planner first; the next red stops it.
   assert f.status.get("mend") == "rounds red x" and "stopped" not in f.status, f.status
   loop.settle(f, "built")
   loop.settle(f, "red x")
   ```
   (`just fmt` wraps the assert.) Every assertion after it holds as it is: stopped `rounds` at round 2, the round still 2, the line `[BOX, "stopped", claim]`
   ending `red x`, one stop record of round 2. (The mended turn stores no count, so the next red meets its cap again, finds
   `mended`, and stops.) Directly after `assert _one_stop(box, red, _claim_of(f)).get("round") == 2`:
   ```
   assert "mend" not in f.status, f.status
   # `[roles] plan = []` turns the mend off: the children's stops below come at their caps.
   _plan_role(box, ())
   ```
   All of the walk's later assertions hold unchanged: `002-a-builder-commits-nothing` stops `no-commit` at round 2 after
   `box.called("claude", nothing) == 3`, the started counts stay `[1, 3, 4, 1, 1]` and `[0, 0, 0]`. No child is started for
   006: it is stopped by hand before the next tick.

4. tests/test_waits.py, `test_a_wait_goes_on_by_itself_and_keeps_the_count`: `_plan_role` joins the names imported from
   test_stops (after `QUOTA_SECONDS,`, with `# pyright: ignore[reportPrivateUsage]`), and directly after the
   `quota.note("codex", 1.0, start + FAR, "window")` line:
   ```
   _plan_role(box, ())  # no planner: the third empty build stops at its cap
   ```
   Every assertion holds unchanged (its `001-a-builder-waits-between-nothing` still stops `no-commit` at round 2 after
   `box.called("claude", walked) == 4`). The walk is about waits keeping the count, not about the mend.

5. A new file `tests/grants/285-a-third-round-goes-to-the-planner-whenever-a-seat-can-plan.txt`, one line:
   `rudnik +1 a third round goes to the planner whenever a seat can plan`. tests/test_module_budget.py does not change.

Checked on a copy of main with exactly this change: the whole suite (473 tests) and `just check` pass. With only item 1 and no
walk edits, exactly two walks fail, the two named above; no other walk asserts a rounds or no-commit stop on a box where a
seat can plan without also naming its own planner.

## Acceptance
- [x] `test_a_stop_names_its_cause` (tests/test_stops.py), edited exactly as item 3, passes: with no `[roles] plan` in the
  configuration, the third `red x` of 006 leaves `mend == "rounds red x"` and no stop, the next red stops it as `rounds` at
  round 2 with no `mend` left; after `_plan_role(box, ())` the children's stops come at their caps as before.
- [x] `test_a_wait_goes_on_by_itself_and_keeps_the_count` (tests/test_waits.py), edited exactly as item 4, passes.
- [x] Unchanged and passing: test_a_third_round_goes_to_the_planner_once, test_a_mend_left_pending_holds_no_later_turn,
  test_the_last_rounds_findings_land_as_a_spec_of_their_own, test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands
  (tests/test_stops.py) and tests/test_ledger_contract.py: each names Codex as its planner.
- [x] `rg -n '"plan" in roles' rudnik/stops.py` finds nothing.
- [x] `just check` passes.

## Inputs
- what: the plan role's seats as routing sees them: the shipped ranks under the user's roles table, and the seats found on
  this box without running their binaries
- from: rudnik/roles.toml, the user's config.toml, the seats table

## Files
- rudnik/stops.py
- tests/test_stops.py
- tests/test_waits.py
- tests/grants/285-a-third-round-goes-to-the-planner-whenever-a-seat-can-plan.txt

## Depends on
265-a-third-round-goes-to-the-planner-once-again   # landed: it added `_planned` and the mend this spec turns on

## Size
rudnik/ +1 (stops.py: 5 lines in, 4 out; the gate's config read is replaced, not added to: the seat check needs one line more
than the key check did). tests/ +12 in two walks, +1 grant file.

## Out of scope
- The spec read before a build (spec 264, `[review] spec`) by default: the next spec, since it changes six other test files.
- `[review] confirm` (spec 271) and `[review] red` (spec 274) stay opt-in: the confirm needs a third family that most boxes
  lack (with two it does nothing), and the red's judge costs a model call on every red the reruns leave.
- `cannot-land`, `no-review`, `no-verdict` and `cannot-check` stay unmended (spec 265's reasons).
- A README or docs line for `[roles] plan = []` as the off switch: the README is held at its line count.
