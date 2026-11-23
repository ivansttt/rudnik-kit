# A broken npm cache is rebuilt at once: a stop the box knows a fix for runs its step again

## What
Re-specced from 258-a-stop-the-box-knows-a-fix-for-is-fixed-at-once, withdrawn while 246 (now 265) was rewritten; the text is
the same, with 265 as its dependency and its grant a file of its own (spec 262).

Core keeps each feature's download caches across setups (rudnik/handover.py `CACHES`, spec 012), so a run that breaks the
npm cache breaks every later setup of that feature. A cache can be cut short by a full disk, a killed install or a registry
that dropped the connection. The setup fails with `npm ERR! code EINTEGRITY` (or ENOTEMPTY, or a cache error) and the feature
stops `cannot-check`. The user then has to find the folder and delete it. The live kit keeps a small table of such faults,
each with one fix the box applies at once. This spec gives core that table, with the one row that applies to it, inside
`stops.stop`, the one door every stop goes through. A fix is made once a claim. If the same fault stops the feature again,
the stop stands.

The kit's other row (empty git objects after a write cut short) is not here. In core a broken clone fails in the tick's
`project.fetch`, which the loop reports and never stops on, so `stop` never sees it.

rudnik/stops.py. Add `import shutil`. Directly above `def stop`:
```python
def _caches(f: Feature) -> None:
    """f's npm download caches go (the deps folders keep them across setups, spec 012); the next setup fetches anew."""
    for job in ("build", "gate"):
        shutil.rmtree(f.deps / job / "npm-cache", ignore_errors=True)


# A stop whose why names a fault the box knows a fix for: (its words, the fix, its name). The fix is made at once, once
# a claim, and the step runs again instead of the stop; a second stop of the same fault stops (the kit's KNOWN).
KNOWN = (
    (
        re.compile(r"npm (ERR!|error) .*(EINTEGRITY|ENOTEMPTY|cache)"),
        _caches,
        "npm cache rebuilt",
    ),
)


def _fixed(f: Feature, code: str, why: str) -> bool:
    """Whether a known fix of why was made now, and f goes on at its step."""
    known = [row for row in KNOWN if row[0].search(why)]
    if code == "by-hand" or not known or f.status.get("fixed") == known[0][2]:
        return False
    known[0][1](f)
    with f.hold() as status:
        status["fixed"] = known[0][2]
        _ = status.pop("child", None)
    say(f.project, f"{f.spec}: {known[0][2]}, and its step runs again")
    return True
```
In `stop`, directly after the `if code not in STOPS:` raise:
```python
    if _fixed(f, code, why):
        return
```
A capped turn whose stop was fixed returns True from `turn` as before, so `loop._go_on` leaves the step as it is. With the
child dropped and no stop, the next tick starts that same step again: a building step runs its setup again
(`set_up` is not yet True), and a gated step runs the gate again.

## Acceptance
- [x] A new walk `test_a_known_fault_is_fixed_at_once_and_its_step_runs_again` in a new file tests/test_known.py, exactly:
```python
"""A stop whose why names a fault the box knows a fix for is fixed at once, once a claim, and its step runs again
(stops.KNOWN): the walk of spec 026, ticked by `rudnik run --once` in this process, with test_stops' fakes."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import JUSTFILE, _end_ours, _until  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
from test_stops import _commit, _spec, _Walk  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]

from rudnik import order

FIXED = "001-a-broken-npm-cache-is-rebuilt"
STAYS = "002-a-cache-that-stays-broken-stops"
BROKEN = "npm ERR! code EINTEGRITY sha512 checksum failed"


def test_a_known_fault_is_fixed_at_once_and_its_step_runs_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The setup fails on a broken npm cache, and always in 002's folder.
    setup = (
        f'case "$PWD" in */{STAYS}/*) echo "{BROKEN}" >&2; exit 1;; esac; '
        f'if [ -e "$npm_config_cache/broken" ]; then echo "{BROKEN}" >&2; exit 1; fi'
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\nsetup = {json.dumps(setup)}\n",
        f"specs/{FIXED}.md": _spec(FIXED, "001.txt"),
        f"specs/{STAYS}.md": _spec(STAYS, "002.txt"),
        order.ORDER: f"next 3\n{FIXED} ready\n{STAYS} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(FIXED, _commit("001.txt", "the feature"))
        box.builds(STAYS, _commit("002.txt", "the feature"))
        said = [box.step()]
        cache = box.feature(FIXED).deps / "build" / "npm-cache"
        cache.mkdir(parents=True)
        (cache / "broken").touch()

        def settled() -> bool:
            stopped = box.folder(STAYS).exists() and box.status(STAYS).get("stopped")
            return (box.line(FIXED) or [""])[0] == "landed" and bool(stopped)

        assert _until(settled, lambda: said.append(box.step())), (
            box.line(FIXED),
            box.line(STAYS),
        )

        # 001: its first setup failed on the broken cache; the cache went, the step ran again, and it landed.
        assert box.records(FIXED, "stop") == [], box.records(FIXED, "stop")
        assert any(
            f"{FIXED}: npm cache rebuilt, and its step runs again" in s for s in said
        ), said
        assert box.called("claude", FIXED) == 1, box.model_calls()

        # 002: fixed once, its second setup failed the same way, and it stopped `cannot-check`.
        held = box.stopped(STAYS)
        assert held.get("code") == "cannot-check" and "EINTEGRITY" in str(
            held.get("why")
        ), held
        assert box.status(STAYS).get("fixed") == "npm cache rebuilt", box.status(STAYS)
        assert box.started(STAYS) == 2, box.starts.read_text("utf-8")
        assert box.called("claude", STAYS) == 0, box.model_calls()
    finally:
        _end_ours(box.tmp)
```
- [x] Unchanged: tests/test_stops.py passes as it is. Its `004-a-check-cannot-run` stops `cannot-check` after one start, and
  its why names no known fault.
- [x] The lines this spec adds under rudnik/ after `just fmt` are granted by a new file of its own,
  `tests/grants/267-a-broken-npm-cache-is-rebuilt-at-once.txt`, one line `rudnik +<n> a broken npm cache is rebuilt at once`
  (the trial: +33, all in stops.py; at most 36). tests/test_module_budget.py does not change.
- [x] tests/test_known.py, tests/test_stops.py, tests/test_loop.py, tests/test_unfinished_stops.py, tests/test_waits.py,
  tests/test_stop_by_hand.py and tests/test_module_budget.py pass.

## Inputs
- what: the why of a stop: a setup's last line (`cannot setup failed: ...`), a gate's red, a build's failure, as the loop
  passes them to `stops.stop`
- from: the loop's own children; the npm cache folders `<feature>/deps/build/npm-cache` and `<feature>/deps/gate/npm-cache`

## Files
- rudnik/stops.py
- tests/test_known.py
- tests/grants/267-a-broken-npm-cache-is-rebuilt-at-once.txt

## Depends on
265-a-third-round-goes-to-the-planner-once-again   # it changes rudnik/stops.py `turn` and `stop`; this one adds above `stop`

## Size
~33 lines in rudnik/, ~75 in the walk. A trial build passed the suite (453 tests; the walk 12 s). The only failure was main's
own: tests/test_conf.py's ruff format check on tests/test_rehearse.py and spec 245's markdown.

## Out of scope
- Empty git objects (above), and a pip cache: a pip hash mismatch is more often a wrong lock file than a broken cache, and
  deleting the cache would hide it.
- Faults of the kit's own code: `rudnik report` already lists every stop by its code (spec 042's `## stops`), `kit` among
  them, and that file is what a user sends.
