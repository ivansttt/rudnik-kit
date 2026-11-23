# A spec is read by another family before its first build, and the holes it finds are the builder's ruling

## What
Most rounds a feature loses go to holes its spec left: a path the spec names that main lacks, two boxes that cannot both
hold, a case the code must decide that the spec never names. The builder meets them mid-build and spends a round, or writes
BLOCKED; the review then sends the branch back over the same hole. A reader of another family, given the spec and the
repository before the build, finds many of them for one call. This spec adds that read, opt-in, built on what core has:
the review role and its routing away from a family (`role.ask("review", ..., authors=...)`, rudnik/route.py `_open_to`), the
review's answer and its checker (`review.ANSWER`, `review.check`, `review._findings`), and the builder's rulings
(`stops.rule`, read first by `build._build_prompt`, as spec 229's planner note is).

Opt-in: only when the user's config.toml holds `[review]` with `spec = true`. It costs one review call per feature, and
without the key no call and no walk changes. A key in `[review]` is new: no other code reads that table.

1. rudnik/review.py.
   - Imports: `from rudnik import cli, conf, creds, project, role, route` and, after the `rudnik.plan` import,
     `from rudnik.stops import rule` (stops imports no review: no cycle).
   - `CONTRACT` is cut in two, with no word changed: `CONTRACT` keeps its text through
     `the owner's to judge and no finding. What does not block is a NOTE.` and a newline; a new constant `ANSWER` holds the
     rest (from `Answer one JSON object and nothing else:` to the end); directly after it, `CONTRACT += ANSWER`. So the
     review's prompt is byte for byte what it was.
   - Two constants after that line:
```python
READ = """Read the spec below against this repository before anyone builds it. Report as a BUG each hole its builder
would fall into: a path, name or command the spec says exists that the repository lacks; two statements that
contradict; an acceptance box no test or command can check; a case the code must decide that the spec leaves open.
Style and wording are no findings; what does not block is a NOTE."""
READ_RULING = "A reader of another family found holes in the spec before the build; settle each within the spec, or write BLOCKED when only the user can: "
```
   - At the end of the module:
```python
def read(f: Feature) -> None:
    """Once a feature, when config.toml's [review] spec is true: a family other than the builder's reads the spec before
    the first build, and its holes become the builder's ruling (spec 264). An outage or a bad answer reads no hole."""
    table = conf.load().get("review")
    if "read" in f.status or not (conf.is_table(table) and table.get("spec") is True):
        return
    builders = route.choices("build", role.seats_here(), route.load_ranks())
    text = project.show(f.project, f"specs/{f.spec}.md") or ""
    got = role.ask(
        "review",
        f"{READ}\n{ANSWER}\n\nThe spec:\n{text}",
        cwd=f.tree,
        authors=tuple(choice.family for choice in builders[:1]),
        check=check,
        box=creds.box(f.tree, "read", f.homes, "review"),
        record=lambda attempt: f.log("call", **attempt),
    )
    holes = _findings(got.answer)[0] if got.state == "ok" and got.answer else []
    with f.hold() as status:
        status["read"] = got.family or got.state
        rule(status, READ_RULING + "; ".join(holes) if holes else "")
```
   The reader is routed as a review is, away from the family the build role would pick first
   (`route.choices("build", ...)[0]`), so with the shipped ranks Claude builds and Codex reads. A spec read once is never read
   again for that feature (`status["read"]` holds the reader's family, or the role's state when no seat answered), so later
   rounds cost nothing. Only blocking findings (`review.BLOCKS`) become the ruling; notes are dropped. An answer that fails
   `check` twice, a timeout, or every seat paused records the state and reads no hole: an outage never stops a build.
2. rudnik/build.py: the import line gains `review` (`from rudnik import cli, creds, feature, plan, review, role, route, spec`),
   and `round` calls `review.read(f)` on its own line directly before `status = f.status` (after the set-up block, and after
   any block another spec puts there). So round 1's prompt starts with the ruling, and every later round's too (rulings stay).
3. A new file `tests/grants/264-a-spec-is-read-by-another-family-before-its-build.txt`, one line: `rudnik +32 a spec is read by another family before its build`
   (review.py +30, build.py +2, after `just fmt`): the grant of spec 262. tests/test_module_budget.py does not change.

Checked on a copy of main with exactly this change: tests/test_spec_read.py, tests/test_stops.py, tests/test_review.py,
tests/test_loop.py and tests/test_module_budget.py pass, and `just check` passes.

## Acceptance
- [x] A new walk `test_a_spec_is_read_once_by_another_family_and_its_holes_are_the_builders_ruling` in tests/test_spec_read.py,
  exactly the file in "The walk" below, passes: with `[review] spec = true` and the review ranks `["claude", "codex"]`, spec 001's
  reader (Codex: Claude, the builder's family, is passed over) finds one BUG and one NOTE; both of 001's build prompts start
  with `review.READ_RULING` and the BUG's brief, the NOTE is in neither; Codex is called 3 times for 001 (one read, two
  reviews) and Claude twice; spec 002's reader finds nothing and its build prompt starts `Read specs/`; both land.
- [x] `test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands` (tests/test_stops.py) passes unchanged: with no
  `[review]` key nothing is read and its counts of model calls hold.
- [x] `just check` passes.

### The walk
tests/test_spec_read.py, exactly:
```python
"""A ready spec is read by a family other than its builder's before its first build, when config.toml's [review] spec
is true (spec 264): the holes the reader finds are the builder's ruling, and the spec is read once a feature."""

import json
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import CLEAN, JUSTFILE, _end_ours, _until  # pyright: ignore[reportPrivateUsage]
from test_stops import BUG, _commit, _spec, _Walk  # pyright: ignore[reportPrivateUsage]

from rudnik import conf, order, review

HOLE = "the spec names tests/test_feature.py, which the repository lacks"
READ_HOLE = json.dumps(
    {
        "findings": [
            {
                "severity": "BUG",
                "file": "specs/001-a-hole-is-read-first.md",
                "line": 5,
                "claim": HOLE,
                "scenario": "a builder that runs the named test",
            },
            {
                "severity": "NOTE",
                "file": "specs/001-a-hole-is-read-first.md",
                "line": None,
                "claim": "a word could be plainer",
                "scenario": "",
            },
        ]
    }
)


def test_a_spec_is_read_once_by_another_family_and_its_holes_are_the_builders_ruling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    holed, sound = "001-a-hole-is-read-first", "002-a-sound-spec-is-built-as-it-is"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt || test -f sound.txt"\n',
        f"specs/{holed}.md": _spec(holed, "feature.txt"),
        f"specs/{sound}.md": _spec(sound, "sound.txt"),
        order.ORDER: f"next 3\n{holed} ready\n{sound} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        # The review ranks put the builder's family first: the read must pass it over, as the review does.
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["review"] = {"spec": True}
        roles = mine["roles"]
        assert conf.is_table(roles), mine
        roles["review"] = ["claude", "codex"]
        conf.write_atomic(conf.mine_path(), conf.dump(mine))

        # 001: the reader finds one hole and one note; the review then answers one BUG, then nothing.
        box.reviews(holed, READ_HOLE, BUG, CLEAN)
        box.builds(
            holed,
            _commit("feature.txt", "the feature"),
            _commit("feature.txt", "fixed"),
        )
        # 002: the reader finds nothing; the review neither.
        box.reviews(sound, CLEAN, CLEAN)
        box.builds(sound, _commit("sound.txt", "sound"))

        def landed() -> bool:
            return all((box.line(s) or [""])[0] == "landed" for s in (holed, sound))

        assert _until(landed, box.step), (
            " ".join(box.line(sound) or []),
            box.model_calls(),
        )

        # Codex read each spec once and reviewed each round; Claude only built.
        assert box.called("codex", holed) == 3, box.model_calls()
        assert box.called("claude", holed) == 2, box.model_calls()
        assert box.called("codex", sound) == 2, box.model_calls()
        assert box.called("claude", sound) == 1, box.model_calls()
        ruling = f"{review.READ_RULING}specs/{holed}.md:5 BUG {HOLE} (a builder that runs the named test)"
        for number in (1, 2):
            assert box.prompt(holed, number).startswith(ruling + "\n\n"), box.prompt(
                holed, number
            )
        assert "a word could be plainer" not in box.prompt(holed, 1)
        assert box.prompt(sound, 1).startswith(f"Read specs/{sound}.md"), box.prompt(
            sound, 1
        )
        reads = [r for r in box.records(holed, "call") if "codex" in json.dumps(r)]
        assert len(reads) == 3, box.records(holed, "call")
    finally:
        _end_ours(box.tmp)
```

## Files
- rudnik/review.py
- rudnik/build.py
- tests/test_spec_read.py
- tests/grants/264-a-spec-is-read-by-another-family-before-its-build.txt

## Depends on
262-a-specs-line-grant-is-a-file-of-its-own
# 262 reads the grant file. Spec 246 (or what replaces it) also changes build.round: whichever lands first, this line goes
# directly before `status = f.status`.

## Size
~140 lines: +30 rudnik/review.py, +2 rudnik/build.py, +105 tests/test_spec_read.py

## Out of scope
- Reading by default: opt-in until a measurement says the call pays for itself; the README is held at its line count.
- Holding the spec in the order on a hole, or asking the planner: a hole is the builder's ruling, and a hole only the user can
  settle comes back through the builder's BLOCKED and the planner's mend (spec 229).
- Reading a spec again after it changed on main, and a ledger record of the read: the `call` record of the role is it.
- A new role with its own ranks: the review role reads, so its ranks and its families apply.
