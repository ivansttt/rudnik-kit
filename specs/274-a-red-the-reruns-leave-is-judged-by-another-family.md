# A red the gate's reruns leave standing is judged by another family: the kit's red stops, the branch's red says why

## What
Spec 201 settles a red check by evidence: its named units run again on the merge (green: flaky), then on main (red there
too: main's). A red that survives both is the branch's, and costs a round. But some of those reds are the kit's, not the
branch's (the sandbox, the runner, a tool missing from the image), and three rounds of them stop the feature as `rounds`
with nobody told why. A judge of a family that did not write the branch, shown the red and the repository, tells the two
apart for one call. This spec adds that judge, opt-in, at the one place the reruns leave a red standing: `gate._run_named`'s
last return. It reuses the review role and its routing away from the authors, and the loop's own answers: `kit <why>` is a
stop the loop already knows (loop.py `STOPPING["kit"]`), and a red with the judge's why under it is the builder's brief as
any red is (`_go_on` briefs the whole answer).

A model's word never lands a branch: the judge can only stop a red as the kit's, or explain it. Flaky and main's reds stay
201's, settled by evidence alone.

A judge's answer must carry a reason: a `why` that is empty, only whitespace or not a string fails the answer's check, so
`role.ask` asks again, and a `kit` verdict that still has no reason never stops the feature (the red stands as it is). A
`kit` stop always says why, which is the point of this spec.

Opt-in: only when the user's config.toml holds `[review]` with `red = true` (`review.opted`, spec 271).

1. rudnik/review.py. A constant directly after `CONFIRM`:
```python
JUDGE = """The project's check stayed red on this branch when its red units ran again, and main does not fail them. Read
the output below and the repository. Answer {"verdict": "feature", "why": "<one line>"} when the branch broke them, or
{"verdict": "kit", "why": "<one line>"} when what runs the check broke them (the sandbox, the runner, a missing tool)."""
```
   and at the end of the module:
```python
def heard(f: Feature, red: str, units: list[str]) -> str:
    """A red the reruns left standing (spec 201) read by a family that did not write it, when [review] red is true (spec
    274): `kit <why>` on its kit verdict, else the red with its why under it; the red as it is when no judge answers."""
    if not opted("red"):
        return red
    text = project.show(f.project, f"specs/{f.spec}.md") or ""
    got = role.ask(
        "review",
        f"{JUDGE}\n\nThe red units: {' '.join(units)}\n\n{red}\n\nThe spec:\n{text}",
        cwd=f.tree,
        authors=tuple(str(author) for author in _list(f.status.get("authors")) or []),
        check=_verdict,
        box=creds.box(f.tree, "read", f.homes, "review"),
        record=lambda attempt: f.log("call", **attempt),
    )
    said = (got.answer or {}) if got.state == "ok" else {}
    why = _one_line(said.get("why", ""))
    if said.get("verdict") == "kit" and why:
        return f"kit a judge of another family read the red as the kit's: {why}"
    return f"{red}\nA judge of another family: {why}" if why else red


def _verdict(answer: object) -> list[str]:
    fields = _fields(answer) or {}
    if set(fields) == {"verdict", "why"} and fields["verdict"] in ("feature", "kit"):
        why = fields["why"]
        return [] if isinstance(why, str) and _one_line(why) else ["why is empty"]
    return [
        'answer {"verdict": "feature" or "kit", "why": "<one line>"} and nothing else'
    ]
```
2. rudnik/gate.py: the import line gains `review`
   (`from rudnik import build, cli, conf, detect, feature, project, review, sandbox`; review imports no gate: no cycle), and in
   `_run_named` the last red return, under `if line == "green" or not set(units) <= set(_failed(at[0])):  # main must name
   them`, becomes `return review.heard(f, first, units), {}`. No other line of gate.py changes: a red with no named unit, a
   rerun that answered `cannot` or a wait, and every green are as today.
3. A new file `tests/grants/274-a-red-the-reruns-leave-is-judged-by-another-family.txt`, one line: `rudnik +36 a red the reruns leave is judged by another family`
   (review.py +36, gate.py +0, measured on a copy of main's review.py with exactly the code above; if `just fmt` moves the
   count, the grant states the count after `just fmt`): spec 262's grant. tests/test_module_budget.py does not change.

## Acceptance
- [x] A new walk `test_a_red_the_reruns_leave_standing_is_judged_by_another_family` in tests/test_red_judge.py, exactly the
  file in "The walk" below, passes: with `[review] red = true`, a check red while `red.txt` is in the tree (naming
  `unit_red` in `$RUDNIK_FAILED`, which main never names), spec 001's judge (Codex, called once) answers `feature`: 001's
  second build prompt holds the red and `A judge of another family: red.txt makes unit_red fail`, and 001 lands; spec 002's
  judge answers `kit`: 002 is built once and stops with code `kit`, its why holding the judge's words.
- [x] `review._verdict` refuses an answer whose `why` is empty, whitespace or not a string, and `heard` stops as `kit` only
  with a non-empty why (the code in step 1, as written).
- [x] tests/test_gate.py passes unchanged: with no `[review] red` every gate line is as before.
- [x] `just check` passes.

### The walk
tests/test_red_judge.py, exactly:
```python
"""A red the gate's reruns leave standing is read by a family that did not write it, when config.toml's [review] red is
true (spec 274): its kit verdict stops the feature as the kit's, its feature verdict sends the red back with its why."""

import json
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

from test_loop import CLEAN, JUSTFILE, _end_ours, _script, _until  # pyright: ignore[reportPrivateUsage]
from test_stops import _commit, _spec, _Walk  # pyright: ignore[reportPrivateUsage]

from rudnik import conf, order

# The judge's prompt names the red units: this fake answers it from control/<spec>.judge, one line a call, and hands
# every other call (the reviews) to the walk's own fake codex.
JUDGE = """#!/bin/sh
if [ "$1" = "--version" ]; then exec {codex} "$@"; fi
prompt=$(cat)
case "$prompt" in
*"The red units:"*)
    for queue in {control}/*.judge; do
        name=$(basename "$queue" .judge)
        case "$prompt" in
        *"Kit spec $name."*)
            echo "judge $name" >> {calls}
            head -n 1 "$queue"
            tail -n +2 "$queue" > "$queue.next" && mv "$queue.next" "$queue"
            exit 0;;
        esac
    done;;
esac
printf '%s' "$prompt" | exec {codex} "$@"
"""
# Red while red.txt is in the tree, naming its unit; main never holds red.txt, so main never names it.
CHECK = (
    'if [ -e red.txt ]; then echo "unit_red failed: red.txt is here"; echo unit_red > "$RUDNIK_FAILED"; exit 1; fi; '
    "test -f feature.txt || test -f kit.txt"
)
BROKE = "red.txt makes unit_red fail"


def test_a_red_the_reruns_leave_standing_is_judged_by_another_family(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    mine_red, kits = "001-a-red-the-branch-made", "002-a-red-the-kit-made"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps(CHECK)}\n",
        f"specs/{mine_red}.md": _spec(mine_red, "feature.txt"),
        f"specs/{kits}.md": _spec(kits, "kit.txt"),
        order.ORDER: f"next 3\n{mine_red} ready\n{kits} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["review"] = {"red": True}
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        real = box.codex.with_name("codex-walk")
        _ = box.codex.rename(real)
        quoted = {"codex": real, "control": box.control, "calls": box.calls}
        _script(
            box.codex,
            JUDGE.format(**{k: shlex.quote(str(v)) for k, v in quoted.items()}),
        )

        # 001: red.txt turns the check red twice; the judge says the branch broke it; the next build takes it out.
        box.builds(
            mine_red,
            "printf 'x\\n' > red.txt && git add red.txt && "
            + _commit("feature.txt", "the feature"),
            "git rm -q red.txt && " + _commit("feature.txt", "fixed"),
        )
        box.reviews(mine_red, CLEAN, CLEAN)
        _ = (box.control / f"{mine_red}.judge").write_text(
            json.dumps({"verdict": "feature", "why": BROKE}) + "\n", "utf-8"
        )
        # 002: the same red; the judge says the kit broke it: the feature stops as the kit's, with no second build.
        box.builds(
            kits,
            "printf 'x\\n' > red.txt && git add red.txt && "
            + _commit("kit.txt", "kit"),
        )
        box.reviews(kits, CLEAN)
        _ = (box.control / f"{kits}.judge").write_text(
            json.dumps({"verdict": "kit", "why": "the runner lost its disk"}) + "\n",
            "utf-8",
        )

        def settled() -> bool:
            line = box.line(kits) or ["", ""]
            stopped = (
                line[1:2] == ["stopped"] and box.status(kits).get("stopped") is not None
            )
            return (box.line(mine_red) or [""])[0] == "landed" and stopped

        assert _until(settled, box.step), (
            [box.line(s) for s in (mine_red, kits)],
            " | ".join(box.model_calls()),
        )
        assert box.called("judge", mine_red) == 1, box.model_calls()
        assert box.called("claude", mine_red) == 2, box.model_calls()
        second = box.prompt(mine_red, 2)
        assert (
            "unit_red failed" in second
            and f"A judge of another family: {BROKE}" in second
        ), second
        assert box.called("judge", kits) == 1, box.model_calls()
        assert box.called("claude", kits) == 1, box.model_calls()
        stop = box.stopped(kits)
        assert stop.get("code") == "kit", stop
        assert "the runner lost its disk" in str(stop.get("why")), stop
    finally:
        _end_ours(box.tmp)
```

## Files
- rudnik/review.py
- rudnik/gate.py
- tests/test_red_judge.py
- tests/grants/274-a-red-the-reruns-leave-is-judged-by-another-family.txt

## Depends on
271-a-blocking-finding-costs-a-round-only-when-a-third-family-confirms-it
# 271 adds review.opted, which this spec reads.

## Size
~142 lines: +36 rudnik/review.py, +0 rudnik/gate.py, +105 tests/test_red_judge.py, +1 grant

## Out of scope
- A model's flaky or main verdict: 201's reruns settle those by evidence; a model's word never lands a branch.
- Judging a red that names no unit (no `$RUDNIK_FAILED`): the reruns cannot run, and the red stands as today.
- A `kit` stop's report: G2's report of kit stops reads it as any `kit` stop.
- A walk of an empty-why answer: the walk stays the one above (a spec's tests are at most two); the check is step 1's code.
