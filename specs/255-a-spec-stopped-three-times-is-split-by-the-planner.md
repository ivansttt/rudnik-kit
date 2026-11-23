# A spec that stopped three times is split by the planner into smaller specs, and its line is withdrawn

## What
A feature that stops, is retried and stops again three times is too big or wrong for a builder. Today it stays stopped until
the user rewrites the spec by hand. With this change the loop's cut child puts it to the planner once. The planner is asked
the way a plan line is cut (`plan._ask`, `plan.SHAPES`), and its answer is checked and written by the cut's own code
(`rudnik.plancheck.check` and `named`). One commit adds the planner's specs as ready lines (`Order.add`, through `named`)
and withdraws the stopped line (`Order.withdraw`, spec 238). The holder's next tick then ends and removes the feature's
folder (`loop._not_mine`). A planner that asks a question, or gives no answer, changes nothing, and the spec stays stopped
for the user.

"Three times" is read from this box's ledger: three `stop` records of the spec, `by-hand` ones not counted, and the spec's
line still reads `<this box> stopped`. A `cut` record that names the spec, written whatever came of the ask (an answer, a question,
none, a refused or timed-out ask or push, a main that moved under it), means it is never asked twice.

The answer is checked against the order with the stopped line already withdrawn (`_without`): a part that needs the
stopped spec is a fault, and the files taken are those every other open spec names (the stopped spec's own are free,
another's that it shares stay taken). The commit checks it again on the main it lands on: the stopped line and its
text as first read, and `check` against that main's order and taken files; any change is `order.Lost`, nothing is
pushed, and the cut record is still written.

1. A new module rudnik/split.py, exactly:
```python
"""A spec that stopped three times is cut again (spec 255): the planner splits it into smaller specs, checked and
written by the cut's own code (rudnik.plancheck), and the same commit withdraws its line (spec 238)."""

import functools
import subprocess
from pathlib import PurePosixPath

from rudnik import cli, feature, order, plan, project
from rudnik.plancheck import MAX_FILES, MAX_LINES, MAX_TESTS, check, named
from rudnik.stops import BOX

STOPS = 3  # the stops of a spec on this box, by hand not counted, before the planner splits it
SPLIT = """This spec stopped three times on this box without landing. Cut it into smaller specs a builder can land one
at a time, or ask one question. Its stops, the last first:"""
# What leaves a split unwritten: main moved under it, a refused push or ask, a timeout. Its cut record is kept.
FAILED = (order.Lost, order.Taken, cli.Refused, subprocess.TimeoutExpired, OSError)
Seen = tuple[list[str] | None, str | None]


def _stops(name: str) -> tuple[dict[str, list[str]], set[str]]:
    """Each spec's stop whys in the project's ledger, by hand left out, and the specs a cut record names."""
    whys: dict[str, list[str]] = {}
    cut: set[str] = set()
    for record in feature.records(name):
        named_spec = str(record.get("spec"))
        if record["kind"] == "stop" and record.get("code") != "by-hand":
            whys.setdefault(named_spec, []).append(str(record.get("why")))
        elif record["kind"] == "cut":
            cut.add(named_spec)
    return whys, cut


def due(name: str) -> str | None:
    """The first spec this box holds stopped, with STOPS stops in its ledger and no split asked for it yet."""
    whys, cut = _stops(name)
    held = order.read(project.main(name)).specs().items()
    mine = [each for each, words in held if words[:2] == [BOX, "stopped"]]
    return next(
        (s for s in mine if len(whys.get(s, [])) >= STOPS and s not in cut), None
    )


def _without(read: plan.Read, stopped: str) -> tuple[order.Order, set[str], Seen]:
    """The order with stopped withdrawn, the files its open specs name (stopped's own left out, no other's), and
    stopped's line and text as they were: what an answer is checked against, on each main it may land on."""
    held = plan.order_of(read)
    seen = held.specs().get(stopped), read(f"specs/{stopped}.md")
    held.withdraw(stopped)
    return held, plan.taken(read, held), seen


def split(name: str, stopped: str) -> plan.Cut:
    """The planner's split of stopped: its specs added and stopped withdrawn in one commit, else its question or
    nothing. Its cut record names stopped whatever came of it, so a spec is put to the planner once."""
    held, taken, seen = _without(functools.partial(project.show, name), stopped)
    whys = reversed(_stops(name)[0].get(stopped, [])[-STOPS:])
    bounds = f"Bounds: a spec names at most {MAX_FILES} files and {MAX_TESTS} tests, and runs to at most {MAX_LINES} lines."
    needs = "It needs only ids of the answer or open specs, never this spec: the same commit withdraws it."
    files = f"Files open specs name: {', '.join(sorted(taken)) or '(none)'}"
    prompt = "\n".join(
        [SPLIT, *whys, "", plan.SHAPES, bounds, needs, files, "", seen[1] or ""]
    )
    answer: dict[str, object] | None = None
    names: list[str] = []
    failed = ""

    def make(read: plan.Read) -> dict[str, str]:
        now, now_taken, now_seen = _without(read, stopped)
        if answer is None or now_seen != seen or check(answer, now, now_taken):
            raise order.Lost(
                f"{stopped} or the specs beside it changed while the planner split it"
            )
        written = named(answer, now)
        names[:] = [PurePosixPath(path).stem for path in written]
        return {**written, order.ORDER: now.text()}

    try:
        got = plan._ask(name, prompt, lambda a: check(a, held, taken))  # pyright: ignore[reportPrivateUsage]
        answer = got.answer if got.state == "ok" else None
        if answer is not None and "question" not in answer:
            message = f"{stopped} withdrawn: split after {STOPS} stops on {BOX}"
            _ = order.commit(project.main(name), make, message, project.env(name))
    except FAILED as error:
        names.clear()
        failed = f"{stopped}: the split was not written: {error}"
    question = answer.get("question") if answer else None
    feature.log(name, stopped, "cut", specs=names, question=question)
    if failed:
        return plan.Cut("lost", failed)
    if names:
        return plan.Cut("specs", f"{stopped}: split into {', '.join(names)}")
    asks = f"the planner asks: {question}" if question else "the planner gave no split"
    return plan.Cut("asked" if question else "none", f"{stopped}: {asks}")
```

2. rudnik/ticks/plan.py. Import `split` with the others (`from rudnik import conf, loop, order, plan, project, split`).
- In `tick`: `if text is None:` becomes `if text is None and split.due(name) is None:`, and `text = text or ""` follows
  that `return`.
- In `_cut`: the first test becomes
  `due = plan.first_line(text) is not None or split.due(name) is not None` then `if not due or loop.free_slots(name) <= 0:`.
- Under the lock: `if not _runs(name, record, listing) and line is not None:` becomes
  `if not _runs(name, record, listing) and (line or split.due(name)):`.
- The module docstring's last sentence, `A project with no PLAN.md gets neither.`, becomes
  `With no PLAN.md only a split (spec 255) runs.`

So the same child, under the same record, slot and two-family rules, cuts a split when one is due.

3. rudnik/verbs/plan.py. Import `split`. The module docstring becomes
`"""Cut the first open line of a project's PLAN.md into specs, or one question; a spec stopped three times first."""`,
and `main` becomes:
```python
def main(args: list[str]) -> int:
    # A model's or a seat's words may hold line breaks; what the verb prints is one line.
    name = chosen("plan", args)
    stopped = split.due(name)  # a spec stopped three times first (spec 255)
    print(
        cli.one_line((split.split(name, stopped) if stopped else plan.cut(name)).said)
    )
    return 0
```

## Acceptance
- [x] A new walk `test_a_spec_stopped_three_times_is_split_by_the_planner_and_withdrawn` in a new file tests/test_split.py.
  It imports `BOX`, `JUSTFILE`, `_Box`, `_end_ours` and `_until` from test_loop, and `_answer`, `_cuts`, `_fakes`, `_show`
  and `_spec_text` from test_plan_tick. The remote holds `.rudnik.toml` `check = "true"`, no PLAN.md, the specs
  `001-too-big-to-land` (files `big.txt`, `tests/test_big.py`) and `002-stopped-twice-and-by-hand` (files `twice.txt`,
  `tests/test_twice.py`), made by `_spec_text`, and the order `next 3` with both ready. The box is `_Box` with
  `_fakes(box, cut_sleeps=False)`. `_answer` gives the planner two specs: `big-part-one` (files `big.txt`,
  `tests/test_big.py`, no needs) and `big-part-two` (files `big2.txt`, `tests/test_big2.py`, needs `["a"]`), each text by
  `_spec_text`.
- [x] Same walk: `box.set_line` makes 001 `[BOX, "stopped", "c1", "red", "three"]` and 002
  `[BOX, "stopped", "c2", "by", "hand"]`. `feature.log` writes three `stop` records of 001 (code `rounds`, round 2, claim
  `c1`, `stopped` 0, 1, 2) and three of 002 with codes `rounds`, `no-commit` and `by-hand`. After `project.fetch(box.name)`,
  `split.due(box.name) == "001-too-big-to-land"`.
- [x] Same walk: `box.tick` (through `_until`) runs until 001's line reads `["withdrawn"]`. Then the order on main lists
  `003-big-part-one` and `004-big-part-two`, and 002's line still reads stopped. `specs/004-big-part-two.md` on main starts
  with `# The big-part-two` and holds `## Depends on\n- 003-big-part-one`. The ledger holds exactly one `cut` record: spec
  001, `specs` `["003-big-part-one", "004-big-part-two"]`, `question` None. The fake `claude` was asked as the planner
  (`claude plan` in `box.model_calls()`) exactly once.
- [x] Same walk: after two more `box.tick()` and `project.fetch`, `split.due(box.name)` is None, and
  `_cuts(starts, box.name) == 1`.
- [x] Unchanged: tests/test_plan_tick.py, tests/test_plan.py and tests/test_plan_verb.py pass as they are. A project with no
  PLAN.md and no spec stopped three times starts no cut.
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ after
  `just fmt` (the trial: +99, split.py 93, verbs/plan.py +4, ticks/plan.py +2; at most 104). The line
  `# a spec stopped three times is split by the planner (255): +<n>.` goes directly below the last grant comment under the
  constant. No other line of that file changes.
- [x] tests/test_split.py, tests/test_plan_tick.py, tests/test_plan.py, tests/test_plan_verb.py, tests/test_withdraw.py,
  tests/test_ledger_contract.py and tests/test_module_budget.py pass.

## Inputs
- what: this box's ledger (`feature.records`): `stop` records with `code`, `why`; `cut` records with `spec`; the order on
  origin/main as last fetched; the planner's one JSON answer of `plan.SHAPES`, checked by `plancheck.check`
- from: the loop (its stops), the plan role's seat

## Files
- rudnik/split.py
- rudnik/ticks/plan.py
- rudnik/verbs/plan.py
- tests/test_split.py
- tests/test_module_budget.py

## Depends on
-

## Size
~99 lines in rudnik/, ~75 in the walk. An earlier trial of this spec (split.py at 76 lines) passed the suite (452 tests;
the walk 1 s); the only failure was main's own: tests/test_conf.py's ruff format check on tests/test_rehearse.py and spec
245's markdown. The split.py above is that trial's file mended after review; it is `ruff format`ed and passes ruff check.

## Out of scope
- Showing the planner's question to the user: it is kept in the `cut` record, and the spec stays stopped for `rudnik retry`
  or a hand edit. A board or status line for it is a later spec.
- Moving another open spec's `## Depends on` from the windrawn spec onto its parts (the live kit's `move`). A spec that
  waited on it waits on a withdrawn line, as after `rudnik withdraw`.
- A split of a spec stopped on another box: that box's own ledger and its own tick split it.
