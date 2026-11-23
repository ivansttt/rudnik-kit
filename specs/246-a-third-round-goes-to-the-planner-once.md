# A third round of red or findings, or a third build with no commit, goes to the planner once before it stops

## What
The stop a new user meets most is `rounds`: three rounds of a red check or review findings. Next is `no-commit`: three builds
that left no commit. Today each one stops the feature, and the user has to read logs and write a `rudnik retry` note. Spec 229
gave a builder's BLOCKED one ask of the planner first: `build._answer` -> `plan.mend` -> the planner's note becomes a ruling
(`stops.rule`) and the build goes on. This spec sends these two stops through that same mend, once. It adds no second
mechanism.

The planner call cannot run in the tick, because a tick never waits on a model. So `stops.turn` only marks the mend, and the
next build child (`build.round`) asks before the builder. The mend runs only when the user's configuration names a plan role
(`[roles] plan`), as in tests/test_ledger_contract.py. Walks that set no plan role keep their counts: eight test files assert
rounds stops, and none of them changes.

1. rudnik/stops.py. Below `LAST_BACKOFF_SECONDS`:
```python
# A capped turn of these goes to the planner once first, as a builder's BLOCKED does (spec 229), when a plan role is set.
MENDS = ("rounds", "no-commit")
```
In `turn`, inside its hold, everything from the `capped = ...` line to the end of the function becomes:
```python
        capped = count >= CAPS[kind]
        mend = capped and kind in MENDS and "mended" not in status and _planned()
        if mend:  # the next build round asks the planner first (plan.mend)
            status.update(mended=why, mend=f"{kind} {why}")
        elif not capped and kind == "rounds":
            status["round"] = count
        elif not capped:
            status["failures"] = {**counts, kind: count}
    if capped and not mend:
        stop(f, kind, why)
    return capped and not mend
```
`turn` has no guard on a `mend` already in the status: every turn counts as it does today. A mended turn stores no count: a
round still at 2 meets its cap again on its next red, finds `mended`, and stops as today; the same holds for `no-commit`.
A new function below `turn`:
```python
def _planned() -> bool:
    """Whether the user's configuration names a plan role: only then does a capped turn go to the planner."""
    return conf.is_table(roles := conf.load().get("roles")) and "plan" in roles
```
In `stop`, inside its hold, directly after `_ = status.pop("backoff", None)`:
```python
        _ = status.pop("mend", None)  # a stop overtook it: a retry does not ask the planner again
```

2. rudnik/loop.py.
- `_go_on` turns twice for one build that left no commit (`no-commit`, then `rounds`). Without a stop there, the `rounds` turn
  would stop the feature right after the `no-commit` turn set the mend. So in its `for kind in ...:` loop, directly after the
  `if kind and stops.turn(...): return` lines:
```python
        if "mend" in f.status:  # a capped turn goes to the planner (stops.MENDS): no later turn of this settle
            break
```
  This stops only the later turns of the one settle that set the mend; the step still moves to building with its brief. A mend
  left pending (a build child that died before `build.round` took it) does not hold any later settle's turns: those count, so
  the feature reaches its cap and stops (it finds `mended`), and `stop` drops the pending `mend`. No failure retries without end.
- `STOPPING` gains `"rounds": "rounds",` and `"no-commit": "no-commit",` after `"kit": "kit",`. A build child that answers
  `rounds <why>` or `no-commit <why>` (no note) stops with that code and that why. These are the stop's code and why as they
  are today.

3. rudnik/build.py, `round`. Directly after the `if f.status.get("set_up") is not True:` block and before `status = f.status`:
```python
    with _hold(f) as status:  # a capped turn stops.turn handed on: `<code> <why>`
        code, _, why = str(status.pop("mend", "")).partition(" ")
    if code and (said := plan.mend(f, why, code)) != "again":
        return said
```
So on a note the builder is asked in this same round, with the note as its newest ruling and the round's brief (the red, or the
findings) as before.

4. rudnik/plan.py, `mend` takes the code: `def mend(f: feature.Feature, why: str, code: str = "blocked") -> str:`, with the
docstring `"""A builder's stop, or a turn capped (stops.MENDS), put to the planner once: `again` under its note, else the stop
`<code> <why>`, with its question if it asks."""`.
- The round guard applies to `blocked` alone:
  `if code == "blocked" and ("mended" in status or whole(status.get("round")) + 1 >= CAPS["rounds"]):`. A capped turn reaches
  `mend` with `mended` already set and its round at the cap.
- Every `return f"blocked {why}"` becomes `return f"{code} {why}"`, including the question's return.
- The prompt: `got = _ask(f.project, f"{MEND}\n\n{code.upper()}: {why}\n\n{text}", faults)`. A step's answer is one line
  (`cli.one_line` in rudnik/verbs/step.py), so `why` holds the whole red or the whole findings.
- `MEND` becomes:
```python
MEND = """A feature stopped; why is below: BLOCKED is the builder's own words, ROUNDS the last of three red checks or
review findings, NO-COMMIT the last of three builds that left no commit. Read the repository, then answer with one
JSON object of exactly one key, never both: {"note": "a ruling to go on within the spec"} or {"question": "one
question only the user can answer"}. Give a note only when the spec settles it or leaves it to the builder; a note
never weakens, skips or deletes a test."""
```

`cannot-land` is not mended. It is the remote refusing the landing's push twice (`land._push`), and no builder's change to the
branch answers that.

## Acceptance
- [ ] A new walk `test_a_third_round_goes_to_the_planner_once` in tests/test_stops.py, placed before
  `test_a_stop_names_its_cause`, on `_Walk` with `.rudnik.toml` `check = "test ! -f 003.txt"` (red for 003 alone), three specs made by `_spec`
  (`001-a-third-finding-is-mended`, `002-a-third-empty-build-asks-the-user`, `003-a-mended-feature-stops-at-its-next-cap`,
  files `001.txt`, `002.txt`, `003.txt`) and the order `next 4` with the three lines ready. Before the first tick it sets
  roles["plan"] = ["codex"] in the box's configuration, the way test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands
  does. In the fake `CODEX` script, right after its `echo "codex $name" >> {calls}` line, a new line
  `printf '%s\\n' "$prompt" >> {control}/"$name".asked` keeps every prompt of a spec. Builds and reviews:
  001 builds `_commit("001.txt", t)` for t in "one", "two", "three", then `_commit("001.txt", FIXED)`; reviews
  `BUG, BUG, BUG, '{"note": "say it was fixed"}', CLEAN`. 002 builds `NOTHING`; reviews
  `'{"question": "which file should it write?"}'`. 003 builds `_commit("003.txt", t)` for t in "one" to "four"; reviews
  `CLEAN, CLEAN, CLEAN, '{"note": "go on"}', CLEAN` (each red round is reviewed too). The walk runs `box.step` (through `_until`) until each line reads landed, or
  reads stopped with a stop in its status.
- [ ] Same walk, 001: its line reads `landed`; `box.records(<001>, "stop") == []`; `box.called("claude", <001>) == 4`;
  `box.called("codex", <001>) == 5`; `box.prompt(<001>, 4)` starts with `plan.MENDED + "say it was fixed"`; the text of
  `control/<001>.asked` after its first `ROUNDS: ` holds `CLAIM`; its one `landed` record has `rounds == 2`.
- [ ] Same walk, 002: stopped with code `no-commit` at round 2; its line's words end with
  `(the planner asks: which file should it write?)`; `box.called("claude", <002>) == 3`; `box.called("codex", <002>) == 1`;
  its status after the stop holds no `mend` key.
- [ ] Same walk, 003 (red every round): stopped with code `rounds` at round 2; `box.called("claude", <003>) == 4`;
  `box.called("codex", <003>) == 5`; exactly one `stop` record.
- [ ] `stops.turn` holds no `"mend" in status` guard (rg -n '"mend" in status' rudnik/stops.py finds nothing); the only
  check of a pending mend is the `break` in `loop._go_on`.
- [ ] Unchanged: test_a_stop_names_its_cause (no plan role) still stops `006-red-three-times` as `rounds` at round 2 and
  `002-a-builder-commits-nothing` as `no-commit` after 3 calls. test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands
  holds as it is.
- [ ] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ after
  `just fmt` (the estimate: +23, stops.py +10, plan.py +5, build.py +4, loop.py +4; at most 28). The line
  `# a third round goes to the planner once (246): +<n>.` goes directly below the last grant comment under the constant. No
  other line of that file changes.
- [ ] tests/test_stops.py, tests/test_loop.py, tests/test_waits.py, tests/test_land.py, tests/test_alerts_stop.py,
  tests/test_ledger_contract.py, tests/test_report.py, tests/test_unfinished_stops.py, tests/test_build.py,
  tests/test_hand.py, tests/test_privacy_notes.py and tests/test_module_budget.py pass.

## Inputs
- what: a gated answer `red ...` or `findings\n...`, or a build's `failed ...`, settled by `loop._go_on` -> `stops.turn`; the
  planner's one JSON answer, checked by `mend`'s `faults` as spec 229 has it
- from: the loop's own children and the plan role's seat; `[roles]` from the user's configuration (`conf.load()`)

## Files
- rudnik/stops.py
- rudnik/build.py
- rudnik/plan.py
- rudnik/loop.py
- tests/test_stops.py
- tests/test_module_budget.py

## Depends on
245-note-tells-a-building-feature-and-reject-sends-a-landing-back   # it changes rudnik/stops.py `given`; this one changes `turn`

## Size
~23 lines in rudnik/, ~80 in the walk. A trial build passed `just check` (451 tests; the walk 28 s) with a guard in `turn` this
spec now replaces by the `break` in `_go_on` (one line fewer); the new walk failed with main's rudnik/.

## Out of scope
- `cannot-land` (above), and `no-review`, `no-verdict`, `cannot-check`: a reviewer or a gate that will not answer is not
  the builder's to mend.
- A mend with no plan role set: the shipped `roles.toml` always ranks a planner, but a walk or a user that never named one
  keeps today's stops. Turning it on for everyone, and the eight walks that would then change, is a later spec.
- A follow-up spec from the last review's findings, and splitting a feature that stopped after three builds: later specs of
  this group.
