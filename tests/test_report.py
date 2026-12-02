"""`rudnik report` is the ready bar's evidence (spec 042): one file a tester sends, made of numbers, yes or no and
the kit's own words, what happened read from the ledger and from nowhere else.

The first walk is spec 027's box on a clock the test moves, every tick `rudnik run --once` as a new process (spec
63's walk): one feature waits on the remote, takes two rounds, waits twice for its seat and lands; another stops.
The second plants one marker word in every source a report could copy text from, and looks for them in the file.

A report is read by its words, never by its layout: a word is a run between spaces with the punctuation at its ends
taken off, and the line `paused 130` is the words `paused` and `130` side by side on one line, whatever marks are
around or between them (`paused: 130`, `| paused | 130 |`)."""

import importlib
import json
import os
import re
import socket
import string
import subprocess
import sys
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    ANOTHER_CLAIM,
    JUSTFILE,
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _is,  # pyright: ignore[reportPrivateUsage]
    _script,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    NOTHING,
    QUOTA_SECONDS,
    _commit,  # pyright: ignore[reportPrivateUsage]
    _quota,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import (
    cli,
    conf,
    detect,
    feature,
    gate,
    ledger,
    loop,
    order,
    project,
    quota,
    review,
    seats,
    stops,
)
from rudnik.verbs import doctor
from rudnik.verbs.version import declared_version

# Imported at the top, so the gate's load records name rudnik/verbs/report.py.
try:
    from rudnik.verbs import report
except ImportError:
    # Before the verb exists each walk fails at its first report, not the whole file's collection.
    report = None

PRIVACY = ROOT / "tools" / "privacy.py"
REPORT = "rudnik-report.md"
FAR = 7200  # Codex's reading stays fresh for the whole walk, so no tick asks the fake for one
REMOTE_WAITED = 45  # the first wait, on the remote with no time: 30 s of backoff, looked at again after 45
FIRST_WAITED = 90  # the quota's wait, whose `until` named 60
SECOND_WAITED = 40  # the second wait with the code `paused`
LAND_SECONDS = 30
ROUNDS = 2
STOP_ROUND = 1
OTHER_SPEC = "001-another-project-lands"
OTHER_CLAIM = "c0ffee42"
OTHER_ROUNDS = 3
OTHER_WAITED = 7
PUNCTUATION = string.punctuation + "–—·…“”‘’"
NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
PARTS = re.compile(r"[^0-9a-z]+")
# Words of the ledger: a line that holds one is about a spec or a stop, and two reports of one ledger agree on it.
LEDGER_WORDS = {"spec", "rounds", *ledger.WAITS, *ledger.STOPS}

# The markers, one a source. Each is a word no report of the kit's own words can hold.
BOX_WORD = "qxboxname"
PROJECT_WORD = "qxprojname"
SPEC_WORD = "qxspecname"
REMOTE_USER = "qxremoteuser"
REMOTE_HOST = "qxremotehost"
WAIT_WORD = "qxwaitwhy"
STOP_WORD = "qxstopwhy"
GATE_WORD = "qxgatelog"
FINDING_WORD = "qxfinding"
RULING_WORD = "qxruling"
OS_WORD = "qxosversion"
CLI_WORD = "qxcliversion"
RUNTIME_WORD = "qxruntimewords"
VENDOR_WORD = "qxvendorname"
FAMILY_WORD = "qxvendorfamily"
KEY_WORD = "qxkeysecret"
HOME_WORD = "qxhomepath"
MARKERS = (
    BOX_WORD,
    PROJECT_WORD,
    SPEC_WORD,
    REMOTE_USER,
    REMOTE_HOST,
    WAIT_WORD,
    STOP_WORD,
    GATE_WORD,
    FINDING_WORD,
    RULING_WORD,
    OS_WORD,
    CLI_WORD,
    RUNTIME_WORD,
    VENDOR_WORD,
    FAMILY_WORD,
    KEY_WORD,
    HOME_WORD,
)
OS_RELEASE = (
    'NAME="Debian GNU/Linux"\nID=debian\n'
    f'VERSION_ID="12 {OS_WORD}"\nVERSION="12 ({OS_WORD})"\n'
)


def _tokens(line: str) -> list[str]:
    """The line's words: each run between spaces with the punctuation at its ends taken off; marks alone are none."""
    return [core for chunk in line.split() if (core := chunk.strip(PUNCTUATION))]


def _lines(text: str) -> list[list[str]]:
    return [words for words in (_tokens(line) for line in text.splitlines()) if words]


def _words(text: str) -> list[str]:
    return [word for words in _lines(text) for word in words]


def _side(text: str, first: str, second: str) -> bool:
    """Whether first and second stand side by side on one line."""
    return any(
        words[at : at + 2] == [first, second]
        for words in _lines(text)
        for at in range(len(words) - 1)
    )


def _first(text: str, first: str, second: str) -> int:
    """Where first and second first stand side by side, counted in the file's words."""
    flat = _words(text)
    for at in range(len(flat) - 1):
        if flat[at : at + 2] == [first, second]:
            return at
    raise AssertionError(f"no `{first} {second}` in the report:\n{text}")


def _numbers_after(text: str, word: str) -> list[str]:
    """Every number that follows word on a line."""
    return [
        words[at + 1]
        for words in _lines(text)
        for at in range(len(words) - 1)
        if words[at] == word and NUMBER.fullmatch(words[at + 1])
    ]


def _on_a_line(text: str, *wanted: str) -> bool:
    return any(all(word in words for word in wanted) for words in _lines(text))


def _numbers_moved(old: str, new: str) -> bool:
    """Whether the two lines have the same words but for numbers (a disk's free GB read twice)."""
    a, b = _tokens(old), _tokens(new)
    return len(a) == len(b) and all(
        x == y or (NUMBER.fullmatch(x) and NUMBER.fullmatch(y)) for x, y in zip(a, b)
    )


def _one_number_is_other(old: str, new: str) -> bool:
    """Whether new is old with exactly one number read as `other`."""
    a, b = _tokens(old), _tokens(new)
    moved = [(x, y) for x, y in zip(a, b) if x != y]
    return (
        len(a) == len(b)
        and len(moved) == 1
        and bool(NUMBER.fullmatch(moved[0][0]))
        and moved[0][1] == "other"
    )


def _changed(old: str, new: str) -> list[tuple[str, str]]:
    a, b = old.splitlines(), new.splitlines()
    assert len(a) == len(b), f"--- before\n{old}\n--- after\n{new}"
    return [(x, y) for x, y in zip(a, b) if x != y]


def _same_report(old: str, new: str) -> None:
    """Two reports of one ledger agree on every line of a spec and a stop; the box's own numbers may move."""
    for x, y in _changed(old, new):
        assert not LEDGER_WORDS & set(_tokens(x)) and _numbers_moved(x, y), (
            f"{x!r} became {y!r}\n--- before\n{old}\n--- after\n{new}"
        )


def _spec_facts(text: str) -> None:
    """The landed spec of the walk and the stop, in a report that holds that one landing."""
    assert _side(text, "spec", "1") and not _side(text, "spec", "2"), text
    assert _on_a_line(text, "rounds", str(ROUNDS)), text
    assert "anthropic" in _words(text) and "openai" in _words(text), text
    # One sum for the code, of the time that really passed: 90 and 40, never the 60 the first `until` named.
    assert _numbers_after(text, "paused") == [str(FIRST_WAITED + SECOND_WAITED)], text
    assert _numbers_after(text, "remote") == [str(REMOTE_WAITED)], text
    assert _on_a_line(text, "blocked", str(STOP_ROUND)), text


def _report(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    """`rudnik report <args>` in this process: it exits 0 and prints its file's path; the file's text."""
    _ = capsys.readouterr()
    code = cli.main(["report", *args])
    said = capsys.readouterr()
    assert code == 0, (args, said.out, said.err)
    assert REPORT in said.out, said.out
    return (Path.cwd() / REPORT).read_text(encoding="utf-8")


def _tick(box: _Walk) -> None:
    """One `rudnik run --once` as a new process on the clock, then its children's end."""
    _ = box.tick_apart()
    box.settle()


def _runtime(tmp: Path) -> Path:
    """spec 031's fake podman first on the kit's PATH, so no host runtime is asked or built on; its folder."""
    fakes = importlib.import_module("test_doctor")
    folder = tmp / "podman"
    folder.mkdir()
    _script(
        tmp / "bin" / "podman",
        str(fakes.FAKE_PODMAN).format(python=sys.executable, home=str(folder)),  # pyright: ignore[reportAny]
    )
    return folder


def _init(capsys: pytest.CaptureFixture[str]) -> None:
    _ = capsys.readouterr()
    code = cli.main(["init", "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err


def _tear(box: _Walk, spec: str) -> None:
    """The spec's `take` line torn in half, as a crash leaves it, and a take of another claim of it before that."""
    ledger = conf.state_dir() / box.name / feature.LEDGER
    with conf.locked(ledger):
        lines = ledger.read_text(encoding="utf-8").splitlines()
        [at] = [n for n, line in enumerate(lines) if _is(line, spec, "take")]
        taken: object = json.loads(lines[at])  # pyright: ignore[reportAny]
        assert conf.is_table(taken), taken
        earlier = taken | {"claim": ANOTHER_CLAIM}
        lines[at] = lines[at][: len(lines[at]) // 2]
        lines.insert(at, json.dumps(earlier))
        _ = ledger.write_text("".join(line + "\n" for line in lines), "utf-8")
    assert [r.get("claim") for r in box.records(spec, "take")] == [ANOTHER_CLAIM]


def _past(moment: object) -> None:
    """Wait until the ledger's clock (whole seconds, UTC) is past moment."""
    assert isinstance(moment, str), moment
    while (
        datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z") <= moment
    ):
        time.sleep(0.1)


def _vocabulary(words: object) -> set[str]:
    """report.WORDS as single words: each entry, its words, and the parts of those between marks."""
    assert isinstance(words, (list, tuple, set, frozenset)), type(words)
    vocabulary: set[str] = set()
    for entry in words:  # pyright: ignore[reportUnknownVariableType]
        assert isinstance(entry, str), entry
        vocabulary.add(entry.lower())
        for word in _tokens(entry):
            vocabulary.add(word.lower())
            vocabulary.update(part for part in PARTS.split(word.lower()) if part)
    return vocabulary


def _allowed(word: str, vocabulary: set[str]) -> bool:
    low = word.lower()
    if NUMBER.fullmatch(low) or low in vocabulary:
        return True
    parts = [part for part in PARTS.split(low) if part]
    return bool(parts) and all(
        NUMBER.fullmatch(part) or part in vocabulary for part in parts
    )


def test_a_report_tells_how_it_went_and_names_nobody(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    landed = "001-a-feature-that-lands"
    stopped = "002-a-feature-that-stops"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 3\n{landed} ready\n{stopped} ready\n",
        f"specs/{landed}.md": _spec(landed, "landed.txt"),
        f"specs/{stopped}.md": _spec(stopped, "stopped.txt"),
    }
    start = int(time.time())
    box = _Walk(tmp_path, files, capsys, monkeypatch, clock=start)
    try:
        quota.note("codex", 1.0, start + FAR, "window")
        _ = _runtime(box.tmp)
        box.builds(
            landed,
            NOTHING,
            _quota(QUOTA_SECONDS),
            NOTHING,
            _commit("landed.txt", "the feature"),
        )

        # One tick takes both. The second costs a round and then stops, with no child: `blocked` at round 1.
        _tick(box)
        for spec in (landed, stopped):
            assert _claim(box, spec) and box.started(spec) == 0, (spec, box.line(spec))
        walked, held = box.feature(landed), box.feature(stopped)
        loop.settle(held, "again do it once more")
        loop.settle(held, "blocked the spec asks for what it forbids")
        stop = box.stopped(stopped)
        assert stop.get("code") == "blocked" and stop.get("round") == STOP_ROUND, stop

        # The first waits on the remote with no time, and is looked at again 45 s on.
        loop.settle(walked, "wait - remote the remote did not answer")
        began = start + REMOTE_WAITED
        box.set_clock(began)
        # Nothing committed: a round. Then quota words: a wait `paused` whose `until` names 60 s on.
        _tick(box)
        _tick(box)
        _tick(box)
        [paused] = box.records(landed, "wait")[1:]
        assert paused.get("code") == "paused" and box.started(landed) == 2, paused
        # The tick that starts the step again comes 90 s after the wait began.
        box.set_clock(began + FIRST_WAITED)
        _tick(box)
        assert box.started(landed) == 3, walked.status
        # Nothing again: the second round. Then a second wait `paused`, 40 s long.
        loop.settle(walked, (walked.work / loop.RESULT).read_text(encoding="utf-8"))
        assert walked.status.get("round") == ROUNDS, walked.status
        loop.settle(walked, "wait - paused the seat is out again")
        box.set_clock(began + FIRST_WAITED + SECOND_WAITED)
        _tick(box)
        assert box.started(landed) == 4, walked.status

        # The commit is gated, reviewed clean and lands; the landing removes the feature's folder.
        deadline = time.monotonic() + LAND_SECONDS
        while (box.line(landed) or [""])[0] != "landed" or box.folder(landed).exists():
            assert time.monotonic() < deadline, (box.line(landed), box.model_calls())
            _tick(box)
        [record] = box.records(landed, "landed")
        assert record.get("rounds") == ROUNDS, record
        assert box.folder(stopped).exists(), box.held()

        # What a tester's box holds by now: found.toml from `rudnik init --yes`.
        _init(capsys)
        machine = conf.found().get("machine")
        assert conf.is_table(machine), conf.found()
        calls = box.model_calls()
        out = box.tmp / "out"
        out.mkdir()
        monkeypatch.chdir(out)

        # The kit's version, the cores and memory, the two families, the landed spec, the stop, a line a check.
        first = _report(capsys)
        assert declared_version() in _words(first), first
        assert _on_a_line(first, "cores", str(machine.get("cores"))), first
        assert _on_a_line(first, "memory", str(machine.get("ram_gb"))), first
        _spec_facts(first)
        for code, ok, _ in doctor.checks(calls=False):
            assert _on_a_line(first, code, "ok" if ok else "MISS"), (code, first)

        # A process that saw none of it, with no status file on the box, says the same of the spec and the stop.
        statuses = list(conf.state_dir().glob(f"*/features/*/work/{feature.STATUS}"))
        assert statuses, box.held()
        for status in statuses:
            status.unlink()
        second = _report(capsys)
        _same_report(first, second)
        _spec_facts(second)

        # A second project with one landing of its own, later than the first's; its name sorts before the first's.
        files[order.ORDER] = f"next 1\n{OTHER_SPEC} ready\n"
        made = kit.remote(box.tmp, files)
        other_remote = made.rename(made.with_name("a-second-project.git"))
        _ = capsys.readouterr()
        assert cli.main(["add", str(other_remote), "--yes"]) == 0, capsys.readouterr()
        other = other_remote.name.removesuffix(".git")
        assert project.projects() == [other, box.name], project.projects()
        feature.log(other, OTHER_SPEC, "take", claim=OTHER_CLAIM)
        _past(record.get("at"))
        feature.log(
            other,
            OTHER_SPEC,
            "landed",
            commit="0" * 40,
            claim=OTHER_CLAIM,
            rounds=OTHER_ROUNDS,
            authors=["openai"],
            reviewer="anthropic",
            waited={"gate-busy": OTHER_WAITED},
        )

        # Bare, both landings, numbered by their landings' times; by name, the first's alone.
        both = _report(capsys)
        assert not _side(both, "spec", "3"), both
        assert _on_a_line(both, "rounds", str(OTHER_ROUNDS)), both
        assert (
            _first(both, "spec", "1")
            < _first(both, "paused", str(FIRST_WAITED + SECOND_WAITED))
            < _first(both, "spec", "2")
            < _first(both, "gate-busy", str(OTHER_WAITED))
        ), both
        alone = _report(capsys, box.name)
        assert not _side(alone, "gate-busy", str(OTHER_WAITED)), alone
        _spec_facts(alone)
        _same_report(second, alone)

        # A name that is no project is refused, and the last report's file stays as it was.
        written = out / REPORT
        kept = (written.read_bytes(), written.stat().st_mtime_ns)
        _ = capsys.readouterr()
        assert cli.main(["report", "no-such-project"]) != 0
        assert (written.read_bytes(), written.stat().st_mtime_ns) == kept

        # The landed spec's take torn from the ledger: its landing stays, its seconds from take to landing `other`,
        # never 0 and never the start of the other claim or of the other spec.
        _tear(box, landed)
        torn = _report(capsys, box.name)
        _spec_facts(torn)
        changed = _changed(alone, torn)
        assert any(_one_number_is_other(x, y) for x, y in changed), (alone, torn)
        for x, y in changed:
            assert _one_number_is_other(x, y) or (
                not LEDGER_WORDS & set(_tokens(x)) and _numbers_moved(x, y)
            ), (x, y)

        # No report called a model.
        assert box.model_calls() == calls, box.model_calls()
    finally:
        _end_ours(box.tmp)


def test_a_private_word_planted_in_every_source_reaches_no_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The home folder's path, the box's name, os-release and the project's name hold a marker from the start.
    home = tmp_path / HOME_WORD
    home.mkdir()
    monkeypatch.setattr(socket, "gethostname", lambda: BOX_WORD)
    monkeypatch.setattr(stops, "BOX", BOX_WORD)
    read = detect._text  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(
        detect,
        "_text",
        lambda root, name: OS_RELEASE if name == "etc/os-release" else read(root, name),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    )
    made = kit.remote

    def named(tmp: Path, files: dict[str, str]) -> Path:
        bare = made(tmp, files)
        return bare.rename(bare.with_name(f"{PROJECT_WORD}.git"))

    monkeypatch.setattr(kit, "remote", named)
    landing, stopping = f"001-{SPEC_WORD}-lands", f"002-{SPEC_WORD}-stops"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 3\n{landing} ready\n{stopping} ready\n",
        f"specs/{landing}.md": _spec(landing, "a.txt"),
        f"specs/{stopping}.md": _spec(stopping, "b.txt"),
    }
    box = _Walk(home, files, capsys, monkeypatch)
    try:
        assert box.name == PROJECT_WORD, box.name
        quota.note("codex", 1.0, time.time() + FAR, "window")
        _ = box.tick()
        a, b = box.feature(landing), box.feature(stopping)
        words = box.line(landing)
        assert words is not None and words[:2] == [BOX_WORD, "building"], words
        claim = words[2]

        # A wait's why; a call and a landing whose families are the added vendor's.
        loop.settle(a, f"wait - remote {WAIT_WORD} the remote said no")
        a.log(
            "call",
            role="build",
            seat=VENDOR_WORD,
            model=VENDOR_WORD,
            family=FAMILY_WORD,
            state="ok",
            seconds=3,
        )
        a.log(
            "landed",
            commit="0" * 40,
            claim=claim,
            rounds=1,
            authors=["anthropic", FAMILY_WORD],
            reviewer=FAMILY_WORD,
            waited={"remote": 12},
        )
        a.remove()

        # A stop's why, a ruling given by retry, the gate's log and the review's findings; then a stop again.
        loop.settle(b, f"blocked {STOP_WORD} the spec forbids it")
        _ = capsys.readouterr()
        assert cli.main(["retry", stopping, RULING_WORD, "do", "it", "so"]) == 0, (
            capsys.readouterr()
        )
        _ = (b.work / gate.LOG).write_text(
            f"{GATE_WORD}: a test printed this\n", "utf-8"
        )
        _ = (b.work / review.REVIEW_FILE).write_text(
            f"findings {FINDING_WORD}\n", "utf-8"
        )
        b.log("gate", verdict="red", seconds=2)
        b.log(
            "review",
            verdict="findings",
            blocking=1,
            head="0" * 40,
            line=f"findings {FINDING_WORD} is wrong",
            seat="codex",
            model="gpt-5.1-codex",
            family="openai",
        )
        loop.settle(b, f"blocked {STOP_WORD} again")

        # A vendor added in config.toml, a key in keys.env, a CLI's --version and a runtime's last words.
        mine: dict[str, object] = tomllib.loads(conf.mine_path().read_text("utf-8"))
        _ = mine.pop("sandbox", None)
        added = mine["vendors"]
        assert conf.is_table(added), mine
        added[VENDOR_WORD] = {
            "family": FAMILY_WORD,
            "writes": True,
            "metered": False,
            "command": [str(box.claude), "-p", "--model", "{model}"],
            "install": "echo {version}",
            "models": {role: VENDOR_WORD for role in ("build", "review", "plan")},
            "login": {
                "kind": "token",
                "name": "CLAUDE_CODE_OAUTH_TOKEN",
                "make": "kit: none",
            },
        }
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        conf.write_atomic(seats.keys_path(), f"DEEPSEEK_API_KEY={KEY_WORD}\n")
        for fake in (box.claude, box.codex):
            text = fake.read_text(encoding="utf-8")
            _script(fake, text.replace('echo "1.0.0"', f'echo "{CLI_WORD} 1.0.0"'))
        podman = _runtime(box.tmp)
        _ = (podman / "run-fails").write_text(
            f"kit-podman: {RUNTIME_WORD} has no cgroup\n", "utf-8"
        )
        _init(capsys)
        address = (
            "https://"
            + REMOTE_USER
            + "@"
            + REMOTE_HOST
            + ".invalid/"
            + PROJECT_WORD
            + ".git"
        )
        done = project.git(box.name, "remote", "set-url", "origin", address)
        assert done.returncode == 0, done.stderr

        # Each marker is where it was planted.
        ledger = (conf.state_dir() / box.name / feature.LEDGER).read_text(
            encoding="utf-8"
        )
        for word in (
            BOX_WORD,
            PROJECT_WORD,
            SPEC_WORD,
            WAIT_WORD,
            STOP_WORD,
            FINDING_WORD,
            FAMILY_WORD,
        ):
            assert word in ledger, word
        found = conf.found_path().read_text(encoding="utf-8")
        for word in (BOX_WORD, OS_WORD, VENDOR_WORD, FAMILY_WORD):
            assert word in found, word
        assert RULING_WORD in json.dumps(b.status.get("rulings")), b.status
        assert KEY_WORD in seats.keys_path().read_text(encoding="utf-8")
        assert REMOTE_USER in (project.main(box.name) / ".git" / "config").read_text(
            "utf-8"
        )
        version = subprocess.run(
            [str(box.claude), "--version"], capture_output=True, text=True, check=True
        )
        assert CLI_WORD in version.stdout, version.stdout
        said = " ".join(text for _, _, text in doctor.checks(calls=False))
        assert RUNTIME_WORD in said and HOME_WORD in said, said

        # The report: none of the markers, every word a number, a mark or one of the kit's own.
        out = box.tmp / "out"
        out.mkdir()
        monkeypatch.chdir(out)
        text = _report(capsys)
        assert [word for word in MARKERS if word in text.lower()] == [], text
        assert report is not None
        vocabulary = _vocabulary(report.WORDS)
        strays = [word for word in _words(text) if not _allowed(word, vocabulary)]
        assert strays == [], (strays, text)
        private = box.tmp / "private-words"
        _ = private.write_text("".join(word + "\n" for word in MARKERS), "utf-8")
        checked = subprocess.run(
            [sys.executable, str(PRIVACY), REPORT],
            cwd=out,
            env={**os.environ, "RUDNIK_PRIVATE_WORDS": str(private)},
            capture_output=True,
            text=True,
            check=False,
            timeout=50,
        )
        assert checked.returncode == 0, (checked.stdout, checked.stderr, text)

        # A value not of its kind never gets in.
        with pytest.raises((ValueError, TypeError, LookupError)):
            _ = report.line("x", "anything else", "family")
    finally:
        _end_ours(box.tmp)
