"""The loop cuts the plan, and ticks a line whose specs landed (spec 036): `rudnik run --once`, a new process each
time, over a project added from the kit's remote with no sandbox, as spec 026's walk drives it.

The fake `claude` tells a plan call from a build by its tree: the plan role asks on a detached scratch clone of main,
a build runs on the feature's own branch. The kit's `rudnik` on the PATH notes every start before it runs, so a
test counts the cuts the loop started by the lines `plan <project>` there."""

import io
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    CLEAN,
    JUSTFILE,
    SLEEP_SECONDS,
    _alive,
    _Box,
    _end_ours,
    _lstart,
    _script,
    _until,
)

from rudnik import cli, conf, order

PLAN = "PLAN.md"
LINE = "- [ ] build the feature file"
SECOND = "- [ ] export the feature as one zip"
THIRD = "- [ ] print the feature on paper"
PLAN_TEXT = (
    f"# Plan\n\n## The feature\n\n{LINE}\n\nThe user's own words stay as they are.\n"
)
SLUG = "feature-file"
CUT = f"001-{SLUG}"
WALK_SECONDS = 90
ENDED_LSTART = "Thu Jan  1 00:00:00 1970"

# The fake `claude`: a plan call (a detached tree) notes itself, waits while the test holds it, then answers the
# test's answer file; a build call notes its spec, sleeps when told to, else commits its spec's first file.
CLAUDE = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
cat > /dev/null
branch=$(git rev-parse --abbrev-ref HEAD) || exit 1
if [ "$branch" = HEAD ]; then
    echo "claude plan" >> {calls}
    : > {control}/planning
    n=0
    while [ -e {control}/hold-plan ] && [ $n -lt 600 ]; do sleep 0.1; n=$((n + 1)); done
    exec cat {control}/answer.json
fi
echo "claude $branch" >> {calls}
if [ -e {control}/"$branch".sleep ]; then
    echo $$ > {control}/"$branch".pid.new && mv {control}/"$branch".pid.new {control}/"$branch".pid
    exec sleep {sleep}
fi
file=$(sed -n '/^## Files/,/^## /s/^- //p' "specs/$branch.md" | head -n 1)
echo "the $branch feature" > "$file" && git add -- "$file" \\
    && git -c user.name='Kit Builder' -c user.email=builder@example.invalid commit -q -m "build $branch" \\
    && echo "committed $file"
"""

# The fake `codex`: spec 026's, with no app-server, so the spec 032 reading of each tick fails at once rather than
# holding the tick for its two seconds.
CODEX = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
if [ "$1" = "app-server" ]; then exit 1; fi
cat > /dev/null
echo "codex" >> {calls}
printf '%s\\n' {clean}
"""

# The installed `rudnik`, noting each start first; with {cut} a cut is a sleep, its shell kept as the process.
RUDNIK = """#!/bin/sh
echo "$*" >> {starts}
if [ "$1" = plan ] && [ -n "{cut}" ]; then sleep {sleep}; exit 0; fi
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""

# What the test starts as `<tmp>/rudnik plan <project>`: a start that died before its pid, still running.
SLEEPER = "#!/bin/sh\nsleep {sleep}\n"
BROKEN_PS = "#!/bin/sh\necho 'ps: broken on purpose' >&2\nexit 1\n"
# The fake `ps` on the kit's PATH. Armed, only the `ps` the plan tick runs while it holds the cut record's lock frees
# the held plan call, waits until the cut's pid is gone or a zombie, then lists; unarmed, or under no lock, the real one.
PS = """#!/bin/sh
if [ -e {control}/release-on-ps ] && ! flock -n {record}.lock true; then
    rm -f {control}/release-on-ps {control}/hold-plan
    pid=$(sed -n 's/.*"pid": *\\([0-9]*\\).*/\\1/p' {record})
    n=0
    while [ -n "$pid" ] && [ $n -lt 600 ] && {ps} -o stat= -p "$pid" | grep -qv Z; do sleep 0.1; n=$((n + 1)); done
fi
exec {ps} "$@"
"""


def _spec_text(slug: str, files: list[str]) -> str:
    return "\n".join(
        [
            f"# The {slug}",
            "",
            "## Size: ~20 lines",
            "",
            "## What",
            f"The {slug} is written, because the user asked for it.",
            "",
            "## Acceptance",
            f"- [ ] `test_{slug.replace('-', '_')}` passes.",
            "",
            "## Files",
            *[f"- {p}" for p in files],
            "",
        ]
    )


def _answer(box: _Box, answer: object) -> None:
    _ = (box.control / "answer.json").write_text(json.dumps(answer), encoding="utf-8")


def _fakes(box: _Box, cut_sleeps: bool) -> Path:
    """This file's `claude` and `rudnik` over _Box's; the file the starts are noted in."""
    starts = box.tmp / "starts"
    starts.touch()
    quoted = {
        "calls": shlex.quote(str(box.calls)),
        "control": shlex.quote(str(box.control)),
    }
    _script(box.claude, CLAUDE.format(sleep=SLEEP_SECONDS, **quoted))
    _script(box.codex, CODEX.format(clean=shlex.quote(CLEAN), **quoted))
    _script(
        box.tmp / "bin" / "ps",
        PS.format(
            record=shlex.quote(str(_record(box))),
            ps=shlex.quote(shutil.which("ps") or "ps"),
            **quoted,
        ),
    )
    _script(
        box.tmp / "bin" / "rudnik",
        RUDNIK.format(
            starts=shlex.quote(str(starts)),
            cut="yes" if cut_sleeps else "",
            sleep=SLEEP_SECONDS,
            python=shlex.quote(sys.executable),
        ),
    )
    return starts


def _cuts(starts: Path, name: str) -> int:
    return starts.read_text(encoding="utf-8").splitlines().count(f"plan {name}")


def _show(box: _Box, path: str, remote: Path | None = None) -> str | None:
    done = subprocess.run(
        ["git", "--git-dir", str(remote or box.remote), "show", f"main:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def _head(remote: Path) -> str:
    done = subprocess.run(
        ["git", "--git-dir", str(remote), "rev-parse", "main"],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _push(
    box: _Box,
    make: Callable[[Callable[[str], str | None]], dict[str, str]],
    message: str,
) -> None:
    """Another clone of the remote commits make's files on main."""
    clone = kit.clone(
        box.remote, box.tmp / "clones" / str(time.monotonic_ns()), dict(os.environ)
    )
    assert order.commit(clone, make, message) is not None


def _plan_gains(box: _Box, line: str) -> None:
    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        text = read(PLAN)
        assert text is not None
        return {PLAN: text.replace("\n\nThe user's", f"\n{line}\n\nThe user's", 1)}

    _push(box, make, f"the user adds {line}")


def _cutting(box: _Box) -> list[str]:
    text = _show(box, order.ORDER) or ""
    return [line for line in text.splitlines() if line.startswith("cutting")]


def _slots(count: int) -> None:
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    mine["limits"] = {"slots": count}
    conf.write_atomic(conf.mine_path(), conf.dump(mine))


def test_one_line_in_the_plan_is_cut_built_landed_and_ticked_by_the_loop_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt"\n',
        PLAN: PLAN_TEXT,
        order.ORDER: "next 1\n",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    try:
        starts = _fakes(box, cut_sleeps=False)
        # One spec with no needs, as a planner cuts a first feature on an empty order.
        needs: list[str] = []
        text = _spec_text(SLUG, ["feature.txt", "tests/test_feature_file.py"])
        _answer(
            box, {"specs": [{"id": "a", "slug": SLUG, "needs": needs, "text": text}]}
        )
        # A second project, with no PLAN.md: its specs are written by hand.
        bare = kit.remote(
            box.tmp,
            {
                "justfile": JUSTFILE,
                ".rudnik.toml": 'check = "true"\n',
                order.ORDER: "next 1\n",
            },
        )
        monkeypatch.setattr(sys, "stdin", io.StringIO(""))
        _ = capsys.readouterr()
        assert cli.main(["add", str(bare), "--yes"]) == 0, capsys.readouterr()
        handmade = bare.name.removesuffix(".git")
        handmade_head = _head(bare)
        said: list[str] = []

        def tick() -> None:
            said.append(box.tick())

        # The cut's child is held in its plan call: the ticks while it runs start no second cut.
        (box.control / "hold-plan").touch()
        assert _until(lambda: (box.control / "planning").exists(), tick), (
            said,
            starts.read_text(),
        )
        tick()
        tick()
        assert _cuts(starts, box.name) == 1, starts.read_text()
        # The cut answers and ends between the tick's read of PLAN.md and its `ps`: still one cut.
        (box.control / "release-on-ps").touch()
        tick()
        assert _cuts(starts, box.name) == 1, starts.read_text()

        ticked = f"- [x] {LINE.removeprefix('- [ ] ')} <!-- spec {CUT} -->"
        deadline = time.monotonic() + WALK_SECONDS
        while ticked not in (_show(box, PLAN) or "").splitlines():
            assert time.monotonic() < deadline, (
                box.ticks,
                _show(box, PLAN),
                box.line(CUT),
                box.held(),
                said[-3:],
            )
            tick()
            time.sleep(0.2)

        # main holds the spec, its Land commit, its landed line and the plan line ticked; nothing else of the plan moved.
        assert _show(box, f"specs/{CUT}.md") is not None
        subjects = subprocess.run(
            ["git", "--git-dir", str(box.remote), "log", "--format=%s", "main"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
        assert f"Land {CUT}" in subjects, subjects
        assert (box.line(CUT) or [""])[0] == "landed", box.line(CUT)
        assert _show(box, PLAN) == PLAN_TEXT.replace(LINE, ticked), _show(box, PLAN)
        assert _cuts(starts, box.name) == 1, starts.read_text()
        assert box.model_calls().count("claude plan") == 1, box.model_calls()

        # Slots 1 and a feature building: a new plan line waits until the slot is free.
        _slots(1)
        hand: list[str] = []

        def handmade_spec(read: Callable[[str], str | None]) -> dict[str, str]:
            lines = order.Order(read(order.ORDER) or "")
            hand[:] = [lines.add("hand-made")]
            return {
                order.ORDER: lines.text(),
                f"specs/{hand[0]}.md": _spec_text(
                    "hand-made", ["hand.txt", "tests/test_hand.py"]
                ),
            }

        (box.control / "002-hand-made.sleep").touch()
        _push(box, handmade_spec, "a spec written by hand")
        assert hand == ["002-hand-made"], hand
        assert _until(lambda: box.sleeping(hand[0]) is not None, tick), (
            box.held(),
            said[-3:],
        )
        _plan_gains(box, SECOND)
        plan_before = _show(box, PLAN)
        for _ in range(3):
            tick()
        assert _cuts(starts, box.name) == 1, starts.read_text()
        assert _show(box, PLAN) == plan_before and _cutting(box) == []

        _answer(box, {"question": "Zip or tar?", "options": ["zip", "tar"]})
        box.set_line({hand[0]: ["withdrawn"]})
        assert _until(lambda: _cuts(starts, box.name) == 2, tick), (
            box.held(),
            said[-3:],
        )
        assert _until(lambda: "rudnik asks:" in (_show(box, path=PLAN) or "")), _show(
            box, PLAN
        )
        assert _cuts(starts, box.name) == 2, starts.read_text()

        # With the codex seat gone, a new line is not cut and no model is called.
        _plan_gains(box, THIRD)
        plan_before = _show(box, PLAN)
        _ = box.codex.rename(box.tmp / "codex.off")
        calls = box.model_calls()
        tick()
        tick()
        assert _cuts(starts, box.name) == 2, starts.read_text()
        assert box.model_calls() == calls
        assert _show(box, PLAN) == plan_before and _cutting(box) == []

        # The project with no PLAN.md ticked all along: no line of trouble, no commit.
        assert [
            line for err in said for line in err.splitlines() if handmade in line
        ] == []
        assert _head(bare) == handmade_head
        assert _cuts(starts, handmade) == 0
    finally:
        _end_ours(box.tmp)


def _record(box: _Box) -> Path:
    return conf.state_dir() / box.name / "cut"


def _write(box: _Box, text: str) -> None:
    record = _record(box)
    record.parent.mkdir(parents=True, exist_ok=True)
    with conf.locked(record):
        _ = record.write_text(text, encoding="utf-8")


def _held(box: _Box) -> dict[str, object]:
    with conf.locked(_record(box)):
        got: object = json.loads(_record(box).read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
    assert conf.is_table(got), got
    return got


def _command(pid: int) -> str:
    return (
        Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode().strip()
    )


def _names_a_cut(box: _Box, pid: int | None = None) -> int:
    """The record's pid, a live process whose command line ends with ` plan <project>`, at its start time."""
    held = _held(box)
    got = held.get("pid")
    assert isinstance(got, int) and _alive(got), held
    assert pid is None or got == pid, (held, pid)
    assert _command(got).endswith(f" plan {box.name}"), _command(got)
    lstart = held.get("lstart")
    assert isinstance(lstart, str) and " ".join(lstart.split()) == _lstart(got), (
        held,
        _lstart(got),
    )
    return got


def test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt"\n',
        PLAN: PLAN_TEXT,
        order.ORDER: "next 1\n",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    sleeper: subprocess.Popen[bytes] | None = None
    try:
        starts = _fakes(box, cut_sleeps=True)

        def started(count: int) -> None:
            assert _until(lambda: _cuts(starts, box.name) >= count), starts.read_text()
            time.sleep(0.5)
            assert _cuts(starts, box.name) == count, starts.read_text()

        # `starting`, and the start's process still runs: it is that cut; its pid and start time become the record.
        _script(box.tmp / "rudnik", SLEEPER.format(sleep=SLEEP_SECONDS))
        sleeper = subprocess.Popen(
            [str(box.tmp / "rudnik"), "plan", box.name],
            cwd=box.cwd,
            env=box.env,
            start_new_session=True,
        )
        assert _until(lambda: _lstart(sleeper.pid) is not None)
        _write(box, '{"starting": true}')
        _ = box.tick()
        started(0)
        _ = _names_a_cut(box, sleeper.pid)

        # Once it ends, the next tick starts one cut.
        os.killpg(sleeper.pid, signal.SIGKILL)
        _ = sleeper.wait()
        _ = box.tick()
        started(1)
        _ = _names_a_cut(box)

        # `starting`, and no such process: the record goes and one cut is started.
        _end_ours(box.tmp)
        _write(box, '{"starting": true}')
        _ = box.tick()
        started(2)
        _ = _names_a_cut(box)

        # A pid that names a live process at another start time is a cut that ended.
        _end_ours(box.tmp)
        _write(box, json.dumps({"pid": os.getpid(), "lstart": ENDED_LSTART}))
        _ = box.tick()
        started(3)
        _ = _names_a_cut(box)

        # A record cut short is read as `starting`, with no such process.
        _end_ours(box.tmp)
        _write(box, '{"pid": 12')
        _ = box.tick()
        started(4)
        _ = _names_a_cut(box)

        # A `ps` that fails: no cut, the record as it was, one line on stderr.
        _end_ours(box.tmp)
        broken = box.tmp / "broken-ps"
        _script(broken / "ps", BROKEN_PS)
        _write(box, '{"starting": true}')
        env = box.env
        box.env = {**env, "PATH": os.pathsep.join([str(broken), env["PATH"]])}
        said = box.tick()
        box.env = env
        started(4)
        assert _record(box).read_text(encoding="utf-8") == '{"starting": true}'
        # Spec 026's own line for the features is not this spec's; the cut says one line of its own.
        lines = [
            line for line in said.splitlines() if "no feature is touched" not in line
        ]
        assert len(lines) == 1, said
    finally:
        if sleeper is not None and sleeper.poll() is None:
            os.killpg(sleeper.pid, signal.SIGKILL)
            _ = sleeper.wait()
        _end_ours(box.tmp)
