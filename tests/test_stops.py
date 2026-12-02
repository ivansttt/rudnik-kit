"""A failure costs a round, a wait costs none, and three rounds stop (specs 027 and 181): the walk of spec 026, ticked by
`rudnik run --once` in this process, with fakes that fail on purpose.

The fake `claude` runs, for its n-th call on a spec, control/<spec>.build.<n> (else the highest one below) in the tree,
and keeps its prompt and the status it was called under. The fake `codex` answers a review of a spec from the queue
control/<spec>.review, one line a call, the last line kept; a spec with no queue is reviewed clean. Seated as the
planner too, it answers a stop's ask from the same queue. The `rudnik` the loop starts its children by notes each
start, and a child of a spec with control/<spec>.die dies with no answer.

The clock: the kit reads it as `time.time()`. A walk with a clock reads it from one file, in this process, in each
child and in a loop that is a new process, so a wait of 90 seconds passes when the test says so."""

import functools
import json
import shlex
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import override

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    CLEAN,
    JUSTFILE,
    MARK,
    TICK_SECONDS,
    _Box,  # pyright: ignore[reportPrivateUsage]
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _ours,  # pyright: ignore[reportPrivateUsage]
    _script,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, loop, order, plan, stops
from rudnik.feature import Feature, Status

SLOTS = 20
MOST_TICKS = 6
QUOTA_SECONDS = 60
SECOND_QUOTA_SECONDS = 30
LATER_TICKS = 10
RED = "kit-red: red.txt is not allowed here"
BLOCKED_TEXT = "the spec asks for a file and forbids it"
WRONG = "wrong.txt: the check rejects this file"
WRONG_LAST = "kit red: take wrong.txt out"
CLAIM = "feature.txt never says it was fixed"
FIXED = "the feature says it was fixed"
BUG = json.dumps(
    {
        "findings": [
            {
                "severity": "BUG",
                "file": "feature.txt",
                "line": 1,
                "claim": CLAIM,
                "scenario": "a reader of feature.txt",
            }
        ]
    }
)
JUNK = "I would rather not review this today."
NO_TIME_WAIT = "wait - remote the remote did not answer"

# `rudnik <args>` on the clock file named first: time.time() reads it while it holds a number.
CLOCKED = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "real = time.time\n"
    "def now(clock=Path(sys.argv[1])):\n"
    "    try:\n"
    "        return float(clock.read_text())\n"
    "    except (OSError, ValueError):\n"
    "        return real()\n"
    "time.time = now\n"
    "from rudnik import cli\n"
    "sys.exit(cli.main(sys.argv[2:]))\n"
)

# The `rudnik` the loop starts its children by: each start of a step noted by its spec; a spec told to die dies with
# no answer, a spec given an answer (control/<spec>.answer, or control/<spec>.<step>.answer for one step alone)
# answers it at once. A real gated child makes its deps venv with pip, 1.4 s, one gated child a box at a time: the
# walk gives a gate's answer this way where the box asks for no gate.
RUDNIK = """#!/bin/sh
if [ "$1" = step ]; then
    echo "$3" >> {starts}
    if [ -e {control}/"$3".die ]; then exit 3; fi
    if [ -e {control}/"$3".answer ]; then cat {control}/"$3".answer > work/step.result; exit 0; fi
    step=$(grep -o '"step": *"[a-z]*"' work/status.json | sed 's/.*"\\([a-z]*\\)"$/\\1/')
    if [ -e {control}/"$3".$step.answer ]; then
        cat {control}/"$3".$step.answer > work/step.result; exit 0
    fi
fi
exec {python} -c {clocked} {clock} "$@"
"""

CLAUDE = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
spec=$(git rev-parse --abbrev-ref HEAD) || exit 1
echo "claude $spec" >> {calls}
n=$(grep -cxF "claude $spec" {calls})
cat > {control}/"$spec".prompt.$n
cp ../work/status.json {control}/"$spec".status.$n 2>/dev/null
k=$n
while [ "$k" -gt 0 ] && [ ! -e {control}/"$spec".build.$k ]; do k=$((k - 1)); done
if [ "$k" -eq 0 ]; then echo "kit: no build for $spec" >&2; exit 1; fi
N=$n exec sh {control}/"$spec".build.$k
"""

CODEX = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
prompt=$(cat)
for queue in {control}/*.review; do
    [ -e "$queue" ] || continue
    name=$(basename "$queue" .review)
    case "$prompt" in
    *"Kit spec $name."*)
        echo "codex $name" >> {calls}
        printf '%s\\n' "$prompt" >> {control}/"$name".asked
        head -n 1 "$queue"
        if [ "$(wc -l < "$queue")" -gt 1 ]; then
            tail -n +2 "$queue" > "$queue.next" && mv "$queue.next" "$queue"
        fi
        exit 0;;
    esac
done
echo "codex" >> {calls}
printf '%s\\n' {clean}
"""

# The remote refuses every push while the test's refuse file is there, and holds one while its hold file is.
HOOK = """#!/bin/sh
cat > /dev/null
if [ -e {control}/refuse-push ]; then echo "kit: the remote refuses pushes" >&2; exit 1; fi
if [ -e {control}/hold-push ]; then
    : > {control}/push-waiting
    n=0
    while [ -e {control}/hold-push ] && [ $n -lt 300 ]; do sleep 0.1; n=$((n + 1)); done
fi
exit 0
"""

NOTHING = 'echo "I read the spec and changed nothing"'


def _commit(file: str, text: str) -> str:
    """A build that writes text (and the call's number) to file and commits it."""
    return (
        f'printf "%s\\n" "{text}" > {file} && git add -- {file} '
        '&& git -c user.name="Kit Builder" -c user.email=builder@example.invalid commit -q -m "build $N" '
        f'&& echo "committed {file}"'
    )


def _quota(seconds: int) -> str:
    return f'echo "You have hit your usage limit. retry-after: {seconds}" >&2; exit 1'


def _blocked(text: str) -> str:
    return f'mkdir -p .rudnik && printf "%s\\n" "{text}" > .rudnik/BLOCKED && echo "I wrote BLOCKED"'


def _spec(name: str, file: str) -> str:
    return (
        f"# {name}\n\n## Size: ~10 lines\n\n## What\nKit spec {name}. {file} says what it is.\n\n"
        f"## Files\n- {file}\n"
    )


def _now(clock: Path, real: Callable[[], float]) -> float:
    try:
        return float(clock.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return real()


class _Walk(_Box):
    """spec 026's box with the fakes above, ticked in this process; with a clock, every process reads the test's."""

    def __init__(
        self,
        tmp: Path,
        files: dict[str, str],
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        clock: int | None = None,
    ) -> None:
        super().__init__(tmp, files, capsys, monkeypatch)
        self.capsys: pytest.CaptureFixture[str] = capsys
        self.starts: Path = self.tmp / "starts"
        self.starts.touch()
        self.clock: Path = self.tmp / "clock"
        quoted = {
            name: shlex.quote(str(path))
            for name, path in (
                ("calls", self.calls),
                ("control", self.control),
                ("starts", self.starts),
                ("clock", self.clock),
            )
        }
        _script(self.claude, CLAUDE.format(**quoted))
        _script(self.codex, CODEX.format(clean=shlex.quote(CLEAN), **quoted))
        _script(
            self.tmp / "bin" / "rudnik",
            RUDNIK.format(
                python=shlex.quote(sys.executable),
                clocked=shlex.quote(CLOCKED),
                **quoted,
            ),
        )
        _script(self.remote / "hooks" / "pre-receive", HOOK.format(**quoted))
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["limits"] = {"slots": SLOTS}
        mine["roles"] = {"build": ["claude"]}
        mine["review"] = {"spec": False}  # no spec read (spec 264) unless a walk asks
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        for name in ("PYTHONPATH", MARK):
            monkeypatch.setenv(name, self.env[name])
        if clock is not None:
            self.set_clock(clock)
            monkeypatch.setattr(
                time, "time", functools.partial(_now, self.clock, time.time)
            )

    def set_clock(self, moment: int) -> None:
        conf.write_atomic(self.clock, f"{moment}\n")

    def now(self) -> int:
        return int(float(self.clock.read_text(encoding="utf-8")))

    @override
    def tick(self) -> str:
        """One `rudnik run --once` in this process; its stderr."""
        _ = self.capsys.readouterr()
        code = cli.main(["run", "--once"])
        said = self.capsys.readouterr()
        assert code == 0, said.err
        return said.err

    def tick_apart(self) -> str:
        """One `rudnik run --once` as a new process on the clock; its stderr."""
        done = subprocess.run(
            [sys.executable, "-c", CLOCKED, str(self.clock), "run", "--once"],
            env=self.env,
            cwd=self.cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TICK_SECONDS,
            start_new_session=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stderr

    def busy(self) -> bool:
        """Whether a child of the loop still runs in a feature folder."""
        root = conf.state_dir() / self.name / "features"
        return bool(_ours(self.tmp, within=root))

    def settle(self) -> None:
        assert _until(lambda: not self.busy()), self.held()

    def step(self) -> str:
        """A tick, then its children's end; the tick's stderr."""
        said = self.tick()
        self.settle()
        return said

    def feature(self, spec: str) -> Feature:
        return Feature(self.name, spec)

    def status(self, spec: str) -> Status:
        return self.feature(spec).status

    def stopped(self, spec: str) -> dict[str, object]:
        """The status's stop, a table."""
        stop = self.status(spec).get("stopped")
        assert conf.is_table(stop), (spec, stop)
        return stop

    def builds(self, spec: str, *scripts: str) -> None:
        for number, script in enumerate(scripts, start=1):
            _ = (self.control / f"{spec}.build.{number}").write_text(
                script + "\n", "utf-8"
            )

    def reviews(self, spec: str, *answers: str) -> None:
        _ = (self.control / f"{spec}.review").write_text(
            "".join(a + "\n" for a in answers), "utf-8"
        )

    def prompt(self, spec: str, number: int) -> str:
        return (self.control / f"{spec}.prompt.{number}").read_text(encoding="utf-8")

    def called_at(self, spec: str, number: int) -> object:
        """The round of the status the builder's call number was made under."""
        status: object = json.loads(  # pyright: ignore[reportAny]
            (self.control / f"{spec}.status.{number}").read_text("utf-8")
        )
        assert conf.is_table(status), status
        return status.get("round")

    def started(self, spec: str) -> int:
        return self.starts.read_text(encoding="utf-8").splitlines().count(spec)

    def called(self, vendor: str, spec: str) -> int:
        return self.model_calls().count(f"{vendor} {spec}")


def _ends_with(words: list[str] | None, tail: str) -> bool:
    want = tail.split()
    return words is not None and words[-len(want) :] == want


def _one_stop(box: _Walk, spec: str, claim: str) -> dict[str, object]:
    stops = box.records(spec, "stop")
    assert len(stops) == 1, stops
    [stop] = stops
    assert stop.get("claim") == claim, stop
    return stop


def test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = "001-the-fix-lands"
    mends = "002-the-planner-mends-a-stop"
    asks = "003-a-second-stop-goes-to-the-user"
    check = (
        f'if [ -e wrong.txt ]; then echo "{WRONG}"; echo "{WRONG_LAST}"; exit 1; fi; '
        "test -f feature.txt || test -f 002.txt"
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps(check)}\n",
        f"specs/{spec}.md": _spec(spec, "feature.txt"),
        f"specs/{mends}.md": _spec(mends, "002.txt"),
        f"specs/{asks}.md": _spec(asks, "003.txt"),
        order.ORDER: f"next 4\n{spec} ready\n{mends} ready\n{asks} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        # Codex is the planner too: a builder's stop is put to it before the feature stops.
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        roles = mine.get("roles")
        assert conf.is_table(roles), mine
        roles["plan"] = ["codex"]
        conf.write_atomic(conf.mine_path(), conf.dump(mine))

        # Spec 002's builder stops, the planner's note sends it on, and its next build lands with no `rudnik retry`.
        # Spec 003's builder stops twice: the planner is asked once, and the second stop is the user's.
        box.builds(mends, _blocked(BLOCKED_TEXT), _commit("002.txt", "the feature"))
        box.reviews(mends, '{"note": "write 002.txt as the spec says"}', CLEAN)
        box.builds(asks, _blocked("the first doubt"), _blocked(BLOCKED_TEXT))
        box.reviews(asks, '{"note": "go on"}')

        # Claude commits a file the check rejects, then the right one, then the finding's fix. Codex has nothing to
        # say of the rejected file, then answers one BUG, then no findings.
        box.builds(
            spec,
            _commit("wrong.txt", "a file the check rejects"),
            "git rm -q wrong.txt && " + _commit("feature.txt", "the feature"),
            _commit("feature.txt", FIXED),
        )
        box.reviews(spec, CLEAN, BUG, CLEAN)
        rounds: list[object] = []

        def reads_landed(name: str) -> bool:
            return (box.line(name) or [""])[0] == "landed"

        def settled(name: str) -> bool:
            stopped = (box.line(name) or ["", ""])[1:2] == ["stopped"]
            return reads_landed(name) or (
                stopped and box.status(name).get("stopped") is not None
            )

        def came() -> bool:
            # 002 and 003 each landed or stopped: a walk that goes wrong ends as soon as the asserts below can say so.
            return (
                reads_landed(spec)
                and not box.folder(spec).exists()
                and settled(mends)
                and settled(asks)
            )

        def walk() -> None:
            _ = box.step()
            assert (box.line(spec) or ["", ""])[1:2] != ["stopped"], (
                box.line(spec),
                rounds,
            )
            if box.folder(spec).exists():
                rounds.append(box.status(spec).get("round"))

        assert _until(came, walk), (
            rounds,
            [box.line(s) for s in (spec, mends, asks)],
            box.model_calls(),
        )

        # Spec 002: the planner's note, ruled for the builder, opened the second build, and the feature landed with
        # no stop.
        assert reads_landed(mends), box.line(mends)
        assert box.records(mends, "stop") == [], box.records(mends, "stop")
        assert box.called("claude", mends) == 2, box.model_calls()
        mended = box.prompt(mends, 2)
        assert mended.startswith(plan.MENDED + "write 002.txt as the spec says"), mended

        # Spec 003: the planner answered its first stop; its second stops it as `blocked` at round 1, the planner
        # not asked again.
        held = box.stopped(asks)
        assert held.get("code") == "blocked" and held.get("round") == 1, held
        assert _ends_with(box.line(asks), BLOCKED_TEXT), box.line(asks)
        assert box.called("claude", asks) == 2, box.model_calls()
        assert box.called("codex", asks) == 1, box.model_calls()

        # Each failure brought its words to the next round: the check's last lines, then the finding's claim.
        assert box.called("claude", spec) == 3, box.model_calls()
        second = box.prompt(spec, 2)
        assert WRONG in second and WRONG_LAST in second, second
        assert CLAIM in box.prompt(spec, 3), box.prompt(spec, 3)

        # The status reached round 2, and the remote's main holds the fixed file.
        assert max(r for r in rounds if isinstance(r, int)) == 2, rounds
        [landed] = box.records(spec, "landed")
        assert landed["rounds"] == 2, landed
        shown = subprocess.run(
            ["git", "--git-dir", str(box.remote), "show", "main:feature.txt"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert shown.stdout.startswith(FIXED), shown.stdout
        listed = subprocess.run(
            ["git", "--git-dir", str(box.remote), "ls-tree", "--name-only", "main"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert "wrong.txt" not in listed.stdout.split(), listed.stdout
    finally:
        _end_ours(box.tmp)


def _plan_role(box: _Walk, seats: tuple[str, ...] = ("codex",)) -> None:
    """Codex is the planner too: a capped turn is put to it once before the feature stops. No seats: no planner."""
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    roles = mine.get("roles")
    assert conf.is_table(roles), (box.name, mine)
    roles["plan"] = list(seats)
    conf.write_atomic(conf.mine_path(), conf.dump(mine))


def test_a_third_round_goes_to_the_planner_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    found = "001-a-third-finding-is-mended"
    empty = "002-a-third-empty-build-asks-the-user"
    red = "003-a-mended-feature-stops-at-its-next-cap"
    specs = {found: "001.txt", empty: "002.txt", red: "003.txt"}
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('test ! -f 003.txt')}\n",
        order.ORDER: "next 4\n" + "".join(f"{s} ready\n" for s in specs),
    }
    for spec, file in specs.items():
        files[f"specs/{spec}.md"] = _spec(spec, file)
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        _plan_role(box)

        # 001: three rounds of a finding; the third goes to the planner, whose note sends a fourth build that lands.
        box.builds(
            found,
            *(_commit("001.txt", t) for t in ("one", "two", "three")),
            _commit("001.txt", FIXED),
        )
        box.reviews(found, BUG, BUG, BUG, '{"note": "say it was fixed"}', CLEAN)
        # 002: three builds with no commit; the planner asks the user, and the feature stops.
        box.builds(empty, NOTHING)
        box.reviews(empty, '{"question": "which file should it write?"}')
        # 003: red every round; the planner's note buys one more build, whose red stops it at its next cap.
        box.builds(
            red, *(_commit("003.txt", t) for t in ("one", "two", "three", "four"))
        )
        box.reviews(red, CLEAN, CLEAN, CLEAN, '{"note": "go on"}', CLEAN)

        def settled(name: str) -> bool:
            words = box.line(name) or ["", ""]
            stopped = words[1:2] == ["stopped"]
            return words[0] == "landed" or (
                stopped and box.status(name).get("stopped") is not None
            )

        assert _until(lambda: all(settled(s) for s in specs), box.step), (
            [box.line(s) for s in specs],
            box.model_calls(),
        )

        # 001: the planner's note on the third finding, ruled for the builder, opened a fourth build, and it landed
        # with no stop, at round 2.
        assert (box.line(found) or [""])[0] == "landed", box.line(found)
        assert box.records(found, "stop") == [], box.records(found, "stop")
        assert box.called("claude", found) == 4, box.model_calls()
        assert box.called("codex", found) == 5, box.model_calls()
        mended = box.prompt(found, 4)
        assert mended.startswith(plan.MENDED + "say it was fixed"), mended
        asked = (box.control / f"{found}.asked").read_text(encoding="utf-8")
        assert "ROUNDS: " in asked, asked
        assert CLAIM in asked.split("ROUNDS: ", 1)[1], asked
        [landed] = box.records(found, "landed")
        assert landed["rounds"] == 2, landed

        # 002: the planner was asked once and asked the user back; its question ends the stop's words.
        held = box.stopped(empty)
        assert held.get("code") == "no-commit" and held.get("round") == 2, held
        assert _ends_with(
            box.line(empty), "(the planner asks: which file should it write?)"
        ), box.line(empty)
        assert box.called("claude", empty) == 3, box.model_calls()
        assert box.called("codex", empty) == 1, box.model_calls()
        assert "mend" not in box.status(empty), box.status(empty)

        # 003: mended once, then red at its cap again: it stops as `rounds` at round 2, the planner not asked twice.
        held = box.stopped(red)
        assert held.get("code") == "rounds" and held.get("round") == 2, held
        assert box.called("claude", red) == 4, box.model_calls()
        assert box.called("codex", red) == 5, box.model_calls()
        assert len(box.records(red, "stop")) == 1, box.records(red, "stop")
    finally:
        _end_ours(box.tmp)


def test_the_last_rounds_findings_land_as_a_spec_of_their_own(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    left = "001-findings-are-left-to-a-spec"
    severe = "002-a-security-finding-is-never-left"
    follow = "003-001-review-left"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{left}.md": _spec(left, "feature.txt"),
        f"specs/{severe}.md": _spec(severe, "002.txt"),
        order.ORDER: f"next 3\n{left} ready\n{severe} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        _plan_role(box)

        # 001: a finding every round; the third goes to the planner, whose note buys a fourth build, and its review
        # still names the finding.
        box.builds(
            left, *(_commit("feature.txt", t) for t in ("one", "two", "three", "four"))
        )
        box.reviews(left, BUG, BUG, BUG, '{"note": "go on"}', BUG)

        # One tick takes both; 002 is walked by hand to its last round, mended, green on its head: a SECURITY
        # finding is never left to a spec, and it stops as `rounds`, as before.
        _ = box.step()
        _ = _claim(box, left)
        _ = _claim(box, severe)
        f = box.feature(severe)
        head = "feed" * 10
        with f.hold() as status:
            status["step"] = "gated"
            status["round"] = 2
            status["mended"] = "red"
            status["head"] = head
            status["gated"] = {"verdict": "green", "head": head}
        loop.settle(
            f, f"findings feature.txt:1 SECURITY {CLAIM} (a reader of feature.txt)"
        )
        held = box.stopped(severe)
        assert held.get("code") == "rounds" and held.get("round") == 2, held
        assert "reviewed" not in f.status, f.status

        # 001 walks until it lands or stops.
        def settled() -> bool:
            words = box.line(left) or ["", ""]
            return words[0] == "landed" or (
                words[1:2] == ["stopped"]
                and box.status(left).get("stopped") is not None
            )

        assert _until(settled, box.step), (box.line(left), box.model_calls())

        # The last round's findings landed with it, at round 2, no stop, the planner asked once.
        assert (box.line(left) or [""])[0] == "landed", (
            box.line(left),
            box.status(left) if box.folder(left).exists() else None,
        )
        assert box.records(left, "stop") == [], box.records(left, "stop")
        assert box.called("claude", left) == 4, box.model_calls()
        assert box.called("codex", left) == 5, box.model_calls()
        [landed] = box.records(left, "landed")
        assert landed["rounds"] == 2, landed
        commit = landed.get("commit")
        assert isinstance(commit, str), landed

        # The landing commit itself adds the findings as a ready spec of their own.
        remote = ("--git-dir", str(box.remote))
        lines = order.Order(_git(*remote, "show", f"{commit}:{order.ORDER}")).specs()
        assert lines.get(follow) == ["ready"], lines
        assert (lines.get(left) or [""])[0] == "landed", lines
        assert (lines.get(severe) or ["", ""])[1] == "stopped", lines
        text = _git(*remote, "show", f"{commit}:specs/{follow}.md")
        assert text.startswith(f"# {left}'s review, after it landed"), text
        assert "feature.txt:1 BUG " + CLAIM in text, text
        assert "## Files\n- feature.txt" in text, text
        message = _git(*remote, "log", "-1", "--format=%B", commit)
        assert "Reviewed-By: none: the findings it left are a spec" in message, message
    finally:
        _end_ours(box.tmp)


def test_a_stop_names_its_cause(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = "001-a-builder-says-blocked"
    nothing = "002-a-builder-commits-nothing"
    unfit = "003-a-reviewer-never-fits"
    cannot = "004-a-check-cannot-run"
    dying = "005-a-judge-dies"
    red = "006-red-three-times"
    raised = "007-a-gate-raises"
    landing = "008-a-landing-fails"
    walked = [blocked, nothing, unfit, cannot, dying]
    settled = [red, raised, landing]
    # The check's setup cannot run in the one feature's folder, and runs everywhere else.
    setup = (
        'case "$PWD" in '
        f'*/{cannot}/*) echo "kit: no toolchain to run the check" >&2; exit 1;; esac'
    )
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\nsetup = {json.dumps(setup)}\n",
        order.ORDER: "next 9\n" + "".join(f"{s} ready\n" for s in walked + settled),
    }
    for spec in walked + settled:
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(blocked, _blocked(BLOCKED_TEXT))
        box.builds(nothing, NOTHING)
        box.builds(unfit, _commit("003.txt", "the feature"))
        box.reviews(unfit, JUNK)

        # One tick takes all eight; none of them has started a child yet.
        _ = box.step()
        for spec in walked + settled:
            assert _claim(box, spec) and box.started(spec) == 0, (spec, box.line(spec))

        # A code outside the list raises, and stops nothing.
        f = box.feature(red)
        with pytest.raises((ValueError, LookupError, cli.Refused)):
            stops.stop(f, "nonsense", "no such cause")
        assert f.status.get("stopped") is None, f.status

        # `red x` at gated at rounds 0 to 2, `building` between: the third stops as `rounds` at round 2, naming it,
        # and starts no fourth round. The loop's own words say three rounds, never a sixth.
        assert "sixth" not in (loop._go_on.__doc__ or ""), loop._go_on.__doc__  # pyright: ignore[reportPrivateUsage]
        assert "0 to 4" not in Path(loop.__file__).read_text("utf-8")
        with f.hold() as status:
            status["step"] = "gated"
        for at in range(2):
            loop.settle(f, "red x")
            status = f.status
            assert status.get("step") == "building" and status.get("round") == at + 1, (
                status
            )
            assert status.get("stopped") is None, status
            loop.settle(f, "built")
            assert f.status.get("step") == "gated", f.status
        loop.settle(f, "red x")
        # A seat can plan (the shipped ranks), so the third red goes to the planner first; the next red stops it.
        assert f.status.get("mend") == "rounds red x" and "stopped" not in f.status, (
            f.status
        )
        loop.settle(f, "built")
        loop.settle(f, "red x")
        held = box.stopped(red)
        assert held.get("code") == "rounds" and held.get("round") == 2, held
        assert f.status.get("round") == 2, f.status
        words = box.line(red)
        assert words is not None and words[:3] == [BOX, "stopped", _claim_of(f)], words
        assert _ends_with(words, "red x"), words
        assert _one_stop(box, red, _claim_of(f)).get("round") == 2
        assert "mend" not in f.status, f.status
        # `[roles] plan = []` turns the mend off: the children's stops below come at their caps.
        _plan_role(box, ())

        # `settle` at gated: `raised` twice is gated again at the same round; a green starts the count again,
        # a failed does not, and the third raised since the green stops as `no-verdict`.
        f = box.feature(raised)
        with f.hold() as status:
            status["step"] = "gated"
        for answer, step in (
            ("raised boom", "gated"),
            ("raised boom", "gated"),
            ("green", "landing"),
            ("moved main moved under the push", "gated"),
            ("raised boom", "gated"),
            ("raised boom", "gated"),
            ("failed boom", "gated"),
        ):
            loop.settle(f, answer)
            status = f.status
            assert status.get("step") == step and status.get("round") == 0, (
                answer,
                status,
            )
            assert status.get("stopped") is None, (answer, status)
        loop.settle(f, "raised boom")
        assert box.stopped(raised).get("code") == "no-verdict", f.status
        assert f.status.get("round") == 0, f.status

        # `settle` at landing: `failed` three times in a row stops as `cannot-check`, the round unchanged, the line
        # stopped, the folder kept.
        f = box.feature(landing)
        with f.hold() as status:
            status["step"] = "landing"
        for _ in range(2):
            loop.settle(f, "failed boom")
            assert f.status.get("step") == "landing" and f.status.get("round") == 0, (
                f.status
            )
            assert f.status.get("stopped") is None, f.status
        loop.settle(f, "failed boom")
        assert box.stopped(landing).get("code") == "cannot-check", f.status
        assert f.status.get("round") == 0, f.status
        assert (box.line(landing) or ["", ""])[:3] == [BOX, "stopped", _claim_of(f)], (
            box.line(landing)
        )
        assert f.folder.is_dir()

        # A judge's child that dies with no answer counts as a raised: after two raised and two failed, its one
        # death stops it as `no-verdict`, never as `no-review`.
        f = box.feature(dying)
        with f.hold() as status:
            status["step"] = "gated"
        for answer in ("raised boom", "raised boom", "failed boom", "failed boom"):
            loop.settle(f, answer)
            assert f.status.get("stopped") is None, (answer, f.status)
        (box.control / f"{dying}.die").touch()

        # The check child that cannot run is a gate of the feature as it was taken.
        with box.feature(cannot).hold() as status:
            status["step"] = "gated"

        # The five children's features walk at once until each is stopped.

        def stopped() -> bool:
            return all(
                box.folder(s).exists() and box.status(s).get("stopped") is not None
                for s in walked
            )

        def walk() -> None:
            _ = box.step()
            if box.folder(unfit).exists():
                assert "reviewed" not in box.status(unfit), box.status(unfit)
            assert (box.line(unfit) or [""])[0] != "landed", box.line(unfit)

        assert _until(stopped, walk), {s: box.status(s) for s in box.held()}
        claims = {s: (box.line(s) or ["", "", ""])[2] for s in walked}

        # The builder child that wrote BLOCKED: its text on the order line, a `blocked` stop record of round 0, its
        # folder.
        words = box.line(blocked)
        assert words is not None and words[:3] == [BOX, "stopped", claims[blocked]], (
            words
        )
        assert _ends_with(words, BLOCKED_TEXT), words
        stop = _one_stop(box, blocked, claims[blocked])
        assert stop.get("code") == "blocked" and stop.get("round") == 0, stop
        assert stop.get("stopped") == box.stopped(blocked).get("at"), (
            stop,
            box.stopped(blocked),
        )
        assert box.folder(blocked).is_dir()

        # A builder child that commits nothing three times: `no-commit` at round 2.
        assert box.called("claude", nothing) == 3, box.model_calls()
        held = box.stopped(nothing)
        assert held.get("code") == "no-commit" and held.get("round") == 2, held
        assert held.get("claim") == claims[nothing], held
        assert _one_stop(box, nothing, claims[nothing]).get("code") == "no-commit"

        # A check child that cannot run: `cannot-check` at round 0.
        held = box.stopped(cannot)
        assert held.get("code") == "cannot-check" and held.get("round") == 0, held
        assert "no toolchain to run the check" in str(held.get("why")), held
        assert box.started(cannot) == 1

        # A reviewer child whose answers never fit: three reviews of two calls each, then `no-review`.
        assert box.called("codex", unfit) == 6, box.model_calls()
        assert box.stopped(unfit).get("code") == "no-review", box.stopped(unfit)
        assert (box.line(unfit) or ["", ""])[1] == "stopped", box.line(unfit)

        # The dying judge: one child, and the stop is `no-verdict` at round 0.
        assert box.started(dying) == 1, box.status(dying)
        assert box.stopped(dying).get("code") == "no-verdict", box.status(dying)
        assert box.status(dying).get("round") == 0, box.status(dying)

        # Ten children in all; none for a feature `settle` moved by hand.
        assert [box.started(s) for s in walked] == [1, 3, 4, 1, 1], (
            box.starts.read_text("utf-8")
        )
        assert [box.started(s) for s in settled] == [0, 0, 0]
    finally:
        _end_ours(box.tmp)


def test_a_mend_left_pending_holds_no_later_turn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = "001-a-build-dies-before-its-mend"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{spec}.md": _spec(spec, "001.txt"),
        order.ORDER: f"next 2\n{spec} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        _plan_role(box)
        _ = box.step()
        claim = _claim(box, spec)

        # A red at round 2 meets the cap: the turn hands it to the next build round as a mend, and stops nothing.
        f = box.feature(spec)
        with f.hold() as status:
            status["step"] = "gated"
            status["round"] = 2
        loop.settle(f, "red x")
        status = f.status
        assert status.get("step") == "building" and status.get("round") == 2, status
        assert status.get("mend") == "rounds red x", status
        assert status.get("stopped") is None, status

        # Its build child died before `build.round` took the mend: the pending mend holds no turn of this settle,
        # so the round meets its cap again, finds it mended, and stops; the stop drops the mend.
        loop.settle(f, "failed the step died")
        held = box.stopped(spec)
        assert held.get("code") == "rounds" and held.get("round") == 2, held
        assert held.get("claim") == claim, held
        assert "mend" not in f.status, f.status
    finally:
        _end_ours(box.tmp)


def _claim_of(f: Feature) -> str:
    claim = f.status.get("claim")
    assert isinstance(claim, str), f.status
    return claim
