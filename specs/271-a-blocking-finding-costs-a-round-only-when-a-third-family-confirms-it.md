# A blocking finding costs a round only when a third family confirms it

## What
A review's blocking finding sends the branch back to building and costs a round (loop.py `NEXT[("gated", "findings")]`). A
finding that is wrong costs the round all the same, and three of them stop the feature (`rounds`). A second reader of a
third family, given the same prompt and the findings, keeps the ones that hold and drops the ones that do not, for one call,
and only on a review that blocks. This spec adds that confirm, opt-in, inside `review.run`: the same review role, routed away
from every author and from the reviewer's own family (`role.ask(..., authors=(*authors, got.family))`, as rudnik/route.py
`_open_to` routes a review), the same answer and checker (`review.check`), and the same `_judged` on what it answers.

Opt-in: only when the user's config.toml holds `[review]` with `confirm = true` (the table spec 264 opened for `spec`).
On a box with two families there is no third: the role answers `wait` (`route.why_none` "no-reviewer") and the first
review's findings stand as today. Without the key, no call and no walk changes.

1. rudnik/review.py.
   - Imports gain `import json` and `from functools import partial`.
   - A constant directly after the `CONTRACT += ANSWER` line:
```python
CONFIRM = """A reviewer of another family reported the findings below. Check each against the diff: answer with each one
that holds, as it is or corrected, and leave out each that does not. Report nothing new."""
```
   - In `run`, inside the `with tempfile.TemporaryDirectory(...)` block, the lines from `got: role.Result | None = None` to the
     end of the `role.ask(...)` call become:
```python
        got: role.Result | None = None
        prompt = _prompt(f, clone, head, base, status, notes)
        ask = partial(
            role.ask,
            "review",
            cwd=clone,
            check=check,
            box=creds.box(clone, "read", f.homes, "review"),
            record=lambda attempt: f.log("call", **attempt),
        )
        if not line:
            got = ask(prompt, authors=authors)
        if got and _judged(got, head)[2] and opted("confirm"):
            said = f"{prompt}\n\n{CONFIRM}\n{json.dumps(got.answer)}"
            again = ask(said, authors=(*authors, got.family))
            got = again if again.state == "ok" else got
```
     So the reviewer's prompt and call are as today; the confirm runs only when that answer has a blocking finding (`_judged`'s
     count), and its answer replaces the first only when it is `ok`: then `_judged` reads the confirmer's findings (none
     blocking: `clean`, with the confirmer's model and family in the record and in the ledger's `review` record).
   - At the end of the module, the opt-in reader (nothing else is added at the end), which spec 264's `read` now uses too (its test
     `if "read" in f.status or not (conf.is_table(table) and table.get("spec") is True):` becomes
     `if "read" in f.status or not opted("spec"):`, and its `table = conf.load().get("review")` line goes):
```python
def opted(key: str) -> bool:
    """Whether config.toml's [review] table sets key to true: the review's extra reads are opt-in."""
    return conf.is_table(table := conf.load().get("review")) and table.get(key) is True
```
2. A new file `tests/grants/271-a-blocking-finding-costs-a-round-only-when-a-third-family-confirms-it.txt`, one line: `rudnik +13 a third family confirms a blocking finding` (review.py,
   after `just fmt`, 288 to 301 lines on main: +2 imports, +2 CONFIRM, +5 in `run`, -1 in `read`, +5 `opted`): spec 262's grant. tests/test_module_budget.py does not change.

Checked on a copy of main (spec 264 landed) with exactly this change, after `ruff format`: rudnik/review.py goes from 288 to 301
lines, `ruff check` is clean, and tests/test_confirm.py, tests/test_spec_read.py, tests/test_stops.py, tests/test_review.py,
tests/test_module_budget.py and tests/test_conf.py's ruff walk pass.

## Acceptance
- [x] A new walk `test_a_blocking_finding_costs_a_round_only_when_a_third_family_confirms_it` in tests/test_confirm.py, exactly
  the file in "The walk" below, passes: with `[review] confirm = true` and a kimi seat (`KIMI_API_KEY` set; kimi runs the
  `claude` binary with `ANTHROPIC_BASE_URL` set, which the walk's fake tells apart), spec 001's BUG from Codex is dropped by
  Kimi and 001 lands after one build, its one `review` record `("clean", "moonshot")`; spec 002's BUG is kept by Kimi, 002
  is built twice (the second prompt holds the finding's claim), its fix is reviewed clean by Codex with no confirm, and its
  `review` records are `[("findings", "moonshot"), ("clean", "openai")]`.
- [x] `test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands` (tests/test_stops.py) passes unchanged: with no
  `[review] confirm` a finding costs its round as before.
- [x] `just check` passes.

### The walk
tests/test_confirm.py, exactly:
```python
"""A blocking finding is confirmed by a third family before it costs a round, when config.toml's [review] confirm is
true (spec 271): a finding the confirmer drops leaves the review clean, one it keeps sends the branch back."""

import shlex
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportPrivateUsage]
    CLEAN,
    JUSTFILE,
    _end_ours,
    _script,
    _until,
)
from test_stops import (  # pyright: ignore[reportPrivateUsage]
    BUG,
    CLAIM,
    _commit,
    _spec,
    _Walk,
)

from rudnik import conf, order

# The kimi seat runs `claude` with its base URL set: this fake answers it from control/<spec>.confirm, one line a call,
# and hands every other call to the walk's own fake claude.
KIMI = """#!/bin/sh
if [ -z "$ANTHROPIC_BASE_URL" ] || [ "$1" = "--version" ]; then exec {claude} "$@"; fi
prompt=$(cat)
for queue in {control}/*.confirm; do
    name=$(basename "$queue" .confirm)
    case "$prompt" in
    *"Kit spec $name."*)
        echo "kimi $name" >> {calls}
        head -n 1 "$queue"
        tail -n +2 "$queue" > "$queue.next" && mv "$queue.next" "$queue"
        exit 0;;
    esac
done
echo "kit: no confirm queued" >&2
exit 1
"""


def test_a_blocking_finding_costs_a_round_only_when_a_third_family_confirms_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped, kept = (
        "001-a-dropped-finding-costs-no-round",
        "002-a-kept-finding-sends-it-back",
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt || test -f kept.txt"\n',
        f"specs/{dropped}.md": _spec(dropped, "feature.txt"),
        f"specs/{kept}.md": _spec(kept, "kept.txt"),
        order.ORDER: f"next 3\n{dropped} ready\n{kept} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        monkeypatch.setenv("KIMI_API_KEY", "kit-kimi-key")
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["review"] = {"confirm": True}
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        real = box.claude.with_name("claude-walk")
        _ = box.claude.rename(real)
        quoted = {"claude": real, "control": box.control, "calls": box.calls}
        _script(
            box.claude,
            KIMI.format(**{k: shlex.quote(str(v)) for k, v in quoted.items()}),
        )

        # 001: Codex finds a BUG, Kimi drops it: clean, landed after one build.
        box.builds(dropped, _commit("feature.txt", "the feature"))
        box.reviews(dropped, BUG)
        _ = (box.control / f"{dropped}.confirm").write_text(CLEAN + "\n", "utf-8")
        # 002: Codex finds a BUG, Kimi keeps it: a round; the fix is reviewed clean with no confirm.
        box.builds(
            kept, _commit("kept.txt", "the feature"), _commit("kept.txt", "fixed")
        )
        box.reviews(kept, BUG, CLEAN)
        _ = (box.control / f"{kept}.confirm").write_text(BUG + "\n", "utf-8")

        def landed() -> bool:
            return all((box.line(s) or [""])[0] == "landed" for s in (dropped, kept))

        assert _until(landed, box.step), (
            [box.line(s) for s in (dropped, kept)],
            " | ".join(box.model_calls()),
        )
        counts = {
            (v, s): box.called(v, s)
            for v in ("claude", "codex", "kimi")
            for s in (dropped, kept)
        }
        assert counts == {
            ("claude", dropped): 1,
            ("codex", dropped): 1,
            ("kimi", dropped): 1,
            ("claude", kept): 2,
            ("codex", kept): 2,
            ("kimi", kept): 1,
        }, counts
        assert CLAIM in box.prompt(kept, 2), box.prompt(kept, 2)
        reviews = [(r["verdict"], r["family"]) for r in box.records(dropped, "review")]
        assert reviews == [("clean", "moonshot")], box.records(dropped, "review")
        reviews = [(r["verdict"], r["family"]) for r in box.records(kept, "review")]
        assert reviews == [("findings", "moonshot"), ("clean", "openai")], box.records(
            kept, "review"
        )
    finally:
        _end_ours(box.tmp)
```

## Files
- rudnik/review.py
- tests/test_confirm.py
- tests/grants/271-a-blocking-finding-costs-a-round-only-when-a-third-family-confirms-it.txt

## Depends on
264-a-spec-is-read-by-another-family-before-its-build
# 264 adds the [review] table and the review.py `CONTRACT += ANSWER` line this spec writes below.

## Size
~135 lines: +13 rudnik/review.py (measured), +121 tests/test_confirm.py, +1 the grant

## Out of scope
- A confirm by the builder's family, or by the reviewer's: a family that wrote the branch or reported the finding confirms
  nothing. With two families the findings stand.
- Confirming a plug-in judge's blocking line (spec 89): judges answer for themselves; only the model review is confirmed.
- Asking the confirmer finding by finding, or a verdict schema of its own: it answers the review's own schema.
