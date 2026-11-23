# A blocked build goes to the planner once, and a note from it builds on with no `rudnik retry`

## What
21 Nov 2026: an audit against the fleet rudnik-core was cut from found that every stop waits for the user. A builder that writes
`.rudnik/BLOCKED` stops its feature (`build._answer` answers `blocked <why>`, `loop.settle` stops it as `blocked`), and only
`rudnik retry <spec> <note>` moves it again. Many of these stops need no user: the spec already settles the doubt, or leaves it
to whoever builds. With many boxes and one user, each such stop is a feature parked until he looks. The planner reads a whole
spec well, and the kit already asks it on a scratch clone of main (`plan._ask`). So a blocked build goes to the planner once
first. Its note becomes a ruling, as a retry's note does, and the builder builds again. A second stop of the same feature goes
to the user as today, so this never loops, and the round cap keeps it within 3 builds.

The change:

- **rudnik/stops.py.** The ruling append in `lift` (the three lines that add `note` to `status["rulings"]` unless it is the last
  one) moves into `rule(status: Status, note: str) -> None`. `lift` calls it. Nothing else in `lift` changes.
- **rudnik/plan.py.** A new `mend(f: feature.Feature, why: str) -> str`, the answer line for a blocked round:
  1. In one `f.hold()`: if the status has a `mended` key, or its `round` (0 when absent) plus 1 reaches `CAPS["rounds"]`
     (from rudnik.ledger), return `f"blocked {why}"`. Otherwise set `status["mended"] = why` before anything is asked, so a
     child that dies in the ask never asks again.
  2. The spec's text is `project.show(f.project, f"specs/{f.spec}.md")`; when that is None, return `f"blocked {why}"`.
  3. The prompt is a new constant `MEND`, then `BLOCKED:` and `why`, then the spec's text. `MEND` says: the builder of this
     spec stopped and wrote why; read the repository; answer with exactly one JSON object, `{"note": "one ruling that lets
     the builder go on within the spec"}` or `{"question": "one question only the user can answer"}`; give a note only when
     the spec settles the matter or leaves it to the builder; a note never weakens, skips or deletes a test.
  4. `got = _ask(f.project, prompt, check)`, where the check accepts an object with a non-empty string `note` or `question`
     and otherwise returns one fault naming the two shapes.
     The call sits in a `try` that catches `cli.Refused`, `subprocess.TimeoutExpired` and `OSError` (the scratch clone's
     git and folders) and returns `f"blocked {why}"`, so no exception leaves `mend`: the BLOCKED file is already moved
     aside and `mended` set, and the stop keeps its why.
  5. A note (`got.state == "ok"` and `got.answer["note"]` a non-empty string): in one `f.hold()`,
     `stops.rule(status, MENDED + note)` with `MENDED = "The planner, on the builder's stop: "`; return `"again"`.
     A question: return `f"blocked {why} (the planner asks: {question})"`. Anything else (a failed or waiting call):
     return `f"blocked {why}"`.
- **rudnik/build.py.** In `_answer`, `return f"blocked {blocked}"` becomes `return plan.mend(f, blocked)`.

`again` with no why moves the feature to building at the next round with an empty brief (`loop._go_on`), so the builder's
prompt is the first round's, with the planner's ruling first (`build._build_prompt`), and the reviewer reads it under the
rulings (`review.py`). The loop, the ledger and the stop codes do not change.

## Acceptance
- [ ] In `test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands` (tests/test_stops.py), the walk is extended. Before the
  first tick it sets `roles["plan"] = ["codex"]` in the box's configuration (as tests/test_ledger_contract.py does) and walks two
  more specs, made by `_spec` and listed ready after spec 001 in the order (its `next` line raised to match):
  `002-the-planner-mends-a-stop`, built by `_blocked(BLOCKED_TEXT)` then `_commit("002.txt", "the feature")`, with
  `box.reviews(<it>, '{"note": "write 002.txt as the spec says"}', CLEAN)`; and `003-a-second-stop-goes-to-the-user`, built
  by `_blocked("the first doubt")` then `_blocked(BLOCKED_TEXT)`, with `box.reviews(<it>, '{"note": "go on"}')`. The
  project's check ends `test -f feature.txt || test -f 002.txt` in place of `test -f feature.txt`, so spec 002's commit
  passes the gate whether or not spec 001 has landed (spec 001's rounds do not change: its first round fails on wrong.txt
  before that test). The walk ticks until spec 001 and spec 002 read landed and spec 003 is stopped; the existing
  never-stopped assert in the walk's step stays on spec 001 only.
- [ ] Same walk: spec 002's line on the remote's main reads `landed`, `box.records(<002>, "stop") == []`,
  `box.called("claude", <002>) == 2` (two builds; `box.started` also counts the gate and land steps, so it is not used
  here), and `box.prompt(<002>, 2)` starts with `plan.MENDED + "write 002.txt as the spec says"`.
  No `rudnik retry` is run in the walk.
- [ ] Same walk: spec 003 is stopped with code `blocked` at round 1, its line's words end with `BLOCKED_TEXT`,
  `box.called("claude", <003>) == 2`, and `box.called("codex", <003>) == 1` (the planner was asked once, after the first
  stop only).
- [ ] The walk's existing asserts on spec 001 hold unchanged.
- [ ] `RUDNIK_LINES_BEFORE_143` in tests/test_module_budget.py rises by this spec's growth of rudnik/, at most 35, with a comment
  line `# a blocked build goes to the planner once (221): +<n>.`, and tests/test_module_budget.py passes.
- [ ] tests/test_stops.py, tests/test_hand.py, tests/test_build.py and tests/test_ledger_contract.py pass.

## Files
- rudnik/plan.py
- rudnik/stops.py
- rudnik/build.py
- tests/test_stops.py
- tests/test_module_budget.py
- tests/test_build.py (only if the planner's ask, made by its fake `claude`, moves a count its blocked round asserts)

## Size
About +33 lines in rudnik/ (plan.py about +31 with the `try`, stops.py +2, build.py 0); about +30 in the walk.

## Out of scope
- A planner that edits the spec on main: a changed spec resets a feature's counts (`stops.turn`), so it could loop.
- Any other stop (rounds, no-commit, no-review, no-verdict, cannot-check, cannot-land, kit): they stay the user's.
- Freeing stale claims, splitting a spec, turning a kit fault into a spec: later specs.
- A new ledger record for the planner's call.
