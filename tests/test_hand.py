"""`retry` is the user's hand on a stop (spec 029): spec 027's walk, ticked by `rudnik run --once` in this process,
with the user's `rudnik retry` given between ticks.

The fakes are spec 027's, with two changes: the fake `codex` keeps each prompt it is given, so the walk can read what
the reviewer was told, and the remote holds a push to `main` alone while the test's hold file is there (a home's beat,
spec 033, is a push to a ref of its own and is never held)."""

import json
import shlex
import shutil
import subprocess
import sys
import threading
import time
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
    BOX,
    CLEAN,
    JUSTFILE,
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _script,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    NOTHING,
    _blocked,  # pyright: ignore[reportPrivateUsage]
    _commit,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, loop, order
from rudnik.feature import Feature, Status

NOTE = "use the old parser"
WALK_SECONDS = 40
WAIT_SECONDS = 20
POLL_SECONDS = 0.1
HOLD_SECONDS = 5
LANDED_CALLS = 3
OTHER_BOX = "elsewhere"
OTHER_CLAIM = "feedbeef"
KEY = "kit_child_said"
CHILD_SAID = "a key a running child wrote"

# The fake `codex`: each prompt kept in a file of its own, then no findings.
CODEX = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
echo "codex" >> {calls}
cat > "$(mktemp {control}/codex.prompt.XXXXXX)"
printf '%s\\n' {clean}
"""

# The remote holds a push to main while the test's hold file is there, and says it is holding one.
HOOK = """#!/bin/sh
main=
while read -r old new ref; do
    if [ "$ref" = refs/heads/main ]; then main=1; fi
done
if [ -n "$main" ] && [ -e {control}/hold-push ]; then
    : > {control}/push-waiting
    n=0
    while [ -e {control}/hold-push ] && [ $n -lt 300 ]; do sleep 0.1; n=$((n + 1)); done
fi
exit 0
"""

# `rudnik <args>` as the installed command runs it, a process of its own.
RUDNIK = "import sys\nfrom rudnik import cli\nsys.exit(cli.main(sys.argv[1:]))\n"


class _Hand(_Walk):
    """spec 027's box, whose `codex` keeps its prompts and whose remote holds pushes to main alone."""

    def __init__(
        self,
        tmp: Path,
        files: dict[str, str],
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        super().__init__(tmp, files, capsys, monkeypatch)
        quoted = {
            "calls": shlex.quote(str(self.calls)),
            "control": shlex.quote(str(self.control)),
        }
        _script(self.codex, CODEX.format(clean=shlex.quote(CLEAN), **quoted))
        _script(self.remote / "hooks" / "pre-receive", HOOK.format(**quoted))
        self.hold: Path = self.control / "hold-push"
        self.waiting: Path = self.control / "push-waiting"

    def hand(self, *args: str) -> tuple[int, str]:
        """`rudnik <args>` in this process: its exit code and its stderr."""
        _ = self.capsys.readouterr()
        code = cli.main(list(args))
        return code, self.capsys.readouterr().err

    def reviewed(self, spec: str) -> list[str]:
        """Every prompt the fake `codex` was given for spec."""
        prompts = (
            path.read_text("utf-8")
            for path in sorted(self.control.glob("codex.prompt.*"))
        )
        return [text for text in prompts if f"Kit spec {spec}." in text]

    def until(
        self, what: Callable[[], object], why: Callable[[], object], settle: bool = True
    ) -> None:
        """Tick (and, with settle, wait for the tick's children) until what() holds; why() says what it was."""
        deadline = time.monotonic() + WALK_SECONDS
        while not what():
            assert time.monotonic() < deadline, why()
            if settle:
                _ = self.step()
            else:
                _ = self.tick()
                time.sleep(POLL_SECONDS)

    def gone(self, f: Feature) -> None:
        """Wait, with no tick, until f's folder is gone."""
        deadline = time.monotonic() + WAIT_SECONDS
        while f.folder.exists():
            assert time.monotonic() < deadline, f.status
            time.sleep(POLL_SECONDS)


def _authors(status: Status) -> list[str]:
    authors = status.get("authors")
    return [str(a) for a in authors] if isinstance(authors, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _stopped_unpushed(f: Feature, why: str) -> None:
    """The stop written into f's status in one hold, as `loop.stop` writes it, and nothing pushed: a stop whose push
    failed."""
    with f.hold() as status:
        status["stopped"] = {
            "code": "blocked",
            "why": why,
            "round": status.get("round"),
            "claim": status.get("claim"),
            "at": time.time(),
        }
        _ = status.pop("child", None)
        _ = status.pop("failures", None)


def _retry_while_a_child_writes(box: _Hand, f: Feature, *args: str) -> None:
    """`rudnik retry <args>` as a process of its own, its push to main held while a child adds a key in a hold."""
    box.hold.touch()
    retry = subprocess.Popen(
        [sys.executable, "-c", RUDNIK, "retry", *args],
        env=box.env,
        cwd=box.cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    deadline = time.monotonic() + WAIT_SECONDS
    while not box.waiting.exists() and retry.poll() is None:
        assert time.monotonic() < deadline, f.status
        time.sleep(POLL_SECONDS)
    if not box.waiting.exists():
        out, err = retry.communicate()
        pytest.fail(f"retry ended before its push: {retry.returncode} {out!r} {err!r}")

    def child_adds() -> None:
        with f.hold() as status:
            status[KEY] = CHILD_SAID

    adding = threading.Thread(target=child_adds, daemon=True)
    adding.start()
    adding.join(HOLD_SECONDS)
    box.hold.unlink()
    box.waiting.unlink()
    out, err = retry.communicate(timeout=WAIT_SECONDS)
    assert retry.returncode == 0, (out, err)
    adding.join(WAIT_SECONDS)


def _landing_copied(box: _Hand, f: Feature, backup: Path) -> Status:
    """Tick until f's landing pushes, copy its folder while the push is held, let it land; the status copied."""
    box.hold.touch()
    box.until(box.waiting.exists, lambda: (f.status, box.model_calls()), settle=False)
    _ = shutil.copytree(f.folder, backup, symlinks=True)
    landing = f.status
    box.hold.unlink()
    box.waiting.unlink()
    box.gone(f)
    return landing


def test_a_retry_with_a_note_lifts_a_stop_and_the_builder_reads_the_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    parser = "001-the-parser-is-chosen"
    pushless = "002-a-stop-whose-push-failed"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{parser}.md": _spec(parser, "001.txt"),
        f"specs/{pushless}.md": _spec(pushless, "002.txt"),
        order.ORDER: f"next 3\n{parser} ready\n{pushless} ready\n",
    }
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    try:
        # Spec 027's walk: the builder commits nothing, then says the spec cannot be met; after the retry it builds.
        box.builds(
            parser,
            NOTHING,
            _blocked("the spec names two parsers"),
            _commit("001.txt", "the feature, on the old parser"),
        )
        box.builds(pushless, _blocked("the second stop is pushed"))
        _ = box.step()
        claim = _claim(box, parser)
        pushless_claim = _claim(box, pushless)

        # A feature stopped in its status whose stop's push failed: the stop written in one hold, nothing pushed, and
        # no tick before the retry. `retry` pushes nothing, clears the stop, and the next tick starts the builder.
        f = box.feature(pushless)
        _stopped_unpushed(f, "a stop whose push failed")
        before = box.main()
        code, said = box.hand("retry", pushless)
        assert code == 0, said
        assert box.main() == before, box.line(pushless)
        assert box.line(pushless) == [BOX, "building", pushless_claim]
        assert f.status.get("stopped") is None, f.status
        _ = box.step()
        assert box.started(pushless) == 1, box.starts.read_text("utf-8")
        assert box.called("claude", pushless) == 1, box.model_calls()

        # The ticks: the parser's builder fails once (round 1), then is blocked.
        box.until(
            lambda: box.status(parser).get("stopped") is not None,
            lambda: box.status(parser),
        )
        held = box.stopped(parser)
        assert held.get("code") == "blocked" and held.get("round") == 1, held
        assert (box.line(parser) or [])[:3] == [BOX, "stopped", claim], box.line(parser)
        assert "anthropic" in _authors(box.status(parser)), box.status(parser)

        # `retry <spec> use the old parser`, its push held by the remote while a running child adds a key in a hold:
        # the line is back to building under the same claim; the stop is cleared, the round kept (spec 185), the
        # authors kept, and the child's key is still there.
        f = box.feature(parser)
        _retry_while_a_child_writes(box, f, parser, *NOTE.split())
        assert box.line(parser) == [BOX, "building", claim], box.line(parser)
        status = f.status
        assert status.get("stopped") is None, status
        assert status.get("round") == 1 and status.get("step") == "building", status
        assert "anthropic" in _authors(status), status
        assert status.get(KEY) == CHILD_SAID, status

        # The next ticks: the builder's prompt opens with the note, and the reviewer's holds it. The landing's push is
        # held while the folder is copied, as a landing child killed after its push would leave it.
        backup = box.tmp / "parser-before-its-record"
        landing = _landing_copied(box, f, backup)
        assert box.called("claude", parser) == LANDED_CALLS, box.model_calls()
        assert box.prompt(parser, LANDED_CALLS).startswith(NOTE), box.prompt(
            parser, LANDED_CALLS
        )
        reviews = box.reviewed(parser)
        assert reviews and all(NOTE in text for text in reviews), reviews
        landed_words = box.line(parser)
        assert landed_words is not None and landed_words[0] == "landed", landed_words
        assert landing.get("step") == "landing", landing

        # The landing as a child killed after its push left it; its landings die, and it stops for want of its record.
        _ = shutil.copytree(backup, f.folder, symlinks=True)
        box.cut(parser, "landed")
        (box.control / f"{parser}.die").touch()
        box.until(lambda: f.status.get("stopped") is not None, lambda: f.status)
        assert f.status.get("finishing"), f.status
        (box.control / f"{parser}.die").unlink()

        # `retry <spec>` writes nothing to the order: the line stays landed; the stop is cleared, `finishing` 0, the
        # step landing at the round it had.
        before = box.main()
        code, said = box.hand("retry", parser)
        assert code == 0, said
        assert box.main() == before, box.line(parser)
        assert box.line(parser) == landed_words, box.line(parser)
        status = f.status
        assert status.get("stopped") is None, status
        assert status.get("finishing", 0) == 0, status
        assert status.get("step") == "landing", status
        assert status.get("round") == landing.get("round"), (status, landing)

        # The next tick's child writes the record: exactly one `landed` of its claim, and the folder is gone.
        box.until(lambda: not f.folder.exists(), lambda: f.status)
        records = box.records(parser, "landed")
        assert len(records) == 1 and records[0].get("claim") == claim, records
    finally:
        _end_ours(box.tmp)


def test_a_retry_of_what_this_box_does_not_hold_is_refused_or_released(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    building = "001-building-here"
    lost = "002-a-stopped-line-taken-by-another"
    elsewhere = "003-stopped-on-another-box"
    shared = "004-two-projects-hold-it"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: (
            f"next 5\n{building} ready\n{lost} ready\n{elsewhere} withdrawn\n{shared} ready\n"
        ),
    }
    for spec in (building, lost, elsewhere, shared):
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    try:
        # A second project holds a spec of the same name.
        second = kit.remote(
            box.tmp,
            {
                "justfile": JUSTFILE,
                ".rudnik.toml": f"check = {json.dumps('true')}\n",
                f"specs/{shared}.md": _spec(shared, "004.txt"),
                order.ORDER: f"next 5\n{shared} ready\n",
            },
        )
        code, said = box.hand("add", str(second), "--yes")
        assert code == 0, said
        other = second.name.removesuffix(".git")

        # One tick takes every ready spec of both projects.
        _ = box.tick()
        claims = {spec: _claim(box, spec) for spec in (building, lost, shared)}
        assert Feature(other, shared).folder.is_dir()

        # A name two projects hold is refused, with both `<project>/<spec>` forms.
        code, said = box.hand("retry", shared)
        assert code == cli.EXIT_REFUSED, said
        assert f"{box.name}/{shared}" in said and f"{other}/{shared}" in said, said

        # `retry` of a spec that is building is refused, naming its state.
        before = box.main()
        code, said = box.hand("retry", building, *NOTE.split())
        assert code == cli.EXIT_REFUSED and "building" in said, said
        assert box.line(building) == [BOX, "building", claims[building]]
        assert box.main() == before

        # Another box takes the line of a feature stopped here under a new claim, and stops a spec this box never
        # held; no tick runs after.
        _ = loop.stop(box.feature(lost), "blocked", "kit stops it here")
        assert (box.line(lost) or [])[:3] == [BOX, "stopped", claims[lost]]
        box.set_line(
            {
                lost: [OTHER_BOX, "building", OTHER_CLAIM],
                elsewhere: [OTHER_BOX, "stopped", OTHER_CLAIM, "its", "own", "why"],
            }
        )
        before = box.main()

        # `retry` of the feature whose line was taken is refused, naming who holds it; the line is unchanged.
        code, said = box.hand("retry", lost, "go", "on")
        assert code == cli.EXIT_REFUSED and OTHER_BOX in said, said
        assert box.main() == before
        assert box.line(lost) == [OTHER_BOX, "building", OTHER_CLAIM]

        # A spec stopped on another box, with no feature here: the retry and its note travel on the line to that box.
        code, said = box.hand("retry", elsewhere, *NOTE.split())
        assert code == 0, said
        assert box.line(elsewhere) == [OTHER_BOX, "retry", OTHER_CLAIM, *NOTE.split()]

        # `stop` of the feature whose line was taken travels to the box that holds it now (spec 164): the line reads
        # stopped under that box and its claim, with the reason.
        code, said = box.hand("stop", lost, "from", "here")
        assert code == 0, said
        assert box.line(lost) == [OTHER_BOX, "stopped", OTHER_CLAIM, "from", "here"]

        # The holder's side: a stop given on another box reaches this box as a stopped line under its claim; the next
        # tick stops the feature by hand with the line's why, and no child runs.
        claim = claims[building]
        f = box.feature(building)
        box.set_line({building: [BOX, "stopped", claim, "stopped", "afar"]})
        _ = box.step()
        status = f.status
        held = box.stopped(building)
        assert held.get("code") == "by-hand" and held.get("why") == "stopped afar", held
        assert "child" not in status and "ending" not in status, status

        # A retry given on another box reaches it as a retry line: the next tick lifts the stop with the note as a
        # ruling, at round 0, and puts the line back to building.
        box.set_line({building: [BOX, "retry", claim, *NOTE.split()]})
        _ = box.step()
        status = f.status
        assert status.get("stopped") is None, status
        assert status.get("rulings") == [NOTE], status
        assert status.get("round") == 0 and status.get("step") == "building", status
        assert box.line(building) == [BOX, "building", claim], box.line(building)

        # Run twice (a lift whose push back to building failed), the lift does nothing more.
        box.set_line({building: [BOX, "retry", claim, *NOTE.split()]})
        _ = box.step()
        status = f.status
        assert status.get("rulings") == [NOTE], status
        assert status.get("round") == 0 and status.get("step") == "building", status
        assert box.line(building) == [BOX, "building", claim], box.line(building)
    finally:
        _end_ours(box.tmp)


def test_a_retry_reaches_the_holder_past_a_stale_status_here(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = "001-stopped-here-then-taken-and-stopped-elsewhere"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 2\n{stale} ready\n",
        f"specs/{stale}.md": _spec(stale, "001.txt"),
    }
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    try:
        # This box takes the spec and stops it; another box then holds the line, stopped under its own claim.
        _ = box.tick()
        _ = loop.stop(box.feature(stale), "blocked", "kit stops it here")
        status = box.status(stale)
        box.set_line({stale: [OTHER_BOX, "stopped", OTHER_CLAIM, "its", "why"]})

        # `retry` here follows the line, not the stale status: the retry and its note travel under that box's claim.
        code, said = box.hand("retry", stale, *NOTE.split())
        assert code == 0, said
        assert box.line(stale) == [OTHER_BOX, "retry", OTHER_CLAIM, *NOTE.split()]
        assert box.status(stale) == status
    finally:
        _end_ours(box.tmp)


def test_a_retry_reaches_the_holder_past_a_status_here_that_owes_its_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    owed = "001-landed-here-then-reopened-and-stopped-elsewhere"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 2\n{owed} ready\n",
        f"specs/{owed}.md": _spec(owed, "001.txt"),
    }
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    try:
        # This box takes the spec, and its landing is stopped for want of its record (spec 026); meanwhile another
        # box holds the line, stopped under its own claim, and this box has not fetched since.
        _ = box.tick()
        f = box.feature(owed)
        with f.hold() as held:
            held["finishing"] = loop.FINISHING_STARTS
        loop._stop_finishing(f, loop.FINISHING_STARTS)  # pyright: ignore[reportPrivateUsage]
        status = box.status(owed)
        box.set_line({owed: [OTHER_BOX, "stopped", OTHER_CLAIM, "its", "why"]})

        # `retry` reads the line, not the stale status: the retry and its note travel under that box's claim.
        code, said = box.hand("retry", owed, *NOTE.split())
        assert code == 0, said
        assert box.line(owed) == [OTHER_BOX, "retry", OTHER_CLAIM, *NOTE.split()]
        assert box.status(owed) == status
    finally:
        _end_ours(box.tmp)
