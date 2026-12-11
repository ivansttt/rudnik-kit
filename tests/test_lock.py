"""The lock plug-in writes a spec's tests first (spec 98): `rudnik run --once` in this process over a project added from
the kit's remote, with the plug-in installed as `uv tool install --with plugins/lock` would, the kit's scripted model
as the session that writes the tests, and a project check that runs only what RUDNIK_ONLY names, noting each request.

One walk: a spec with a test path is held and locked before any box may take it, its build starts from the lock, a
writer's tests are refused by code for what they are, a wait counts nothing, a claim taken over leaves the remote as
it was, a lock written for other text of the spec no longer holds, and a writer that fails three times holds the spec,
which `rudnik status` says, until `--again`."""

import hashlib
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    _Box,
)

from rudnik import call, cli, conf, feature, order

LOCKED = "01-one-answers-forty-two"
REFUSED = "02-two-answers-two"
UNTESTED = "03-three-says-what-it-is"
NOT_LOCKED = "its tests are not locked yet"
ONE_TEST = "tests/test_one.py"
ONE_NODE = f"{ONE_TEST}::test_one_answers_forty_two"
TWO_TEST = "tests/test_two.py"
TWO_REAL = "tests/real/test_two_real.py"
PASSES = f"{TWO_TEST}::test_two_answers_at_all"
REFUSED_PASSING = f"{PASSES}: the test passes on the code as it is"
REFUSED_PATH = f"{TWO_REAL}: the check does not run this path alone"
REFUSED_THREE = "3 tests; at most two"
REFUSED_STAR = (
    f"{TWO_TEST}: a star import may rebind a test's name; import each name by itself"
)
REFUSED_GLOBAL = f"{TWO_TEST}::test_two_answers_two: the name is bound more than once"
PROBE_PATH = "tests/test_rudnik_lock_probe.py"
STEPS_ASIDE = (
    "the lock steps aside: the check runs no test file that RUDNIK_ONLY names alone"
)

# The project's check: it notes what it was asked to run, refuses tests/real as the core's check does (exit 1, nothing
# run), and runs exactly the units RUDNIK_ONLY names.
CHECK = """printf '%s\\n' "${{RUDNIK_ONLY-the whole suite}}" >> {seen}
for unit in ${{RUDNIK_ONLY-}}; do
    case $unit in tests/real/*) echo "check: $unit is not run here"; exit 1 ;; esac
done
exec {python} -m pytest -q -p no:cacheprovider ${{RUDNIK_ONLY:-tests}}
"""
# A check of `rudnik demo`'s shape: it notes what it was asked to run as CHECK does, then runs the whole suite with
# unittest whatever RUDNIK_ONLY names.
UNITTEST_CHECK = """printf '%s\\n' "${{RUDNIK_ONLY-the whole suite}}" >> {seen}
exec {python} -m unittest discover -s tests -q
"""
# One unittest case that passes; its method is spelled apart so this file defines no test but its own walks.
UNITTEST_FILE = (
    "import unittest\n\n\nclass OneRuns(unittest.TestCase):\n"
    f"    {'def'} test_it_runs(self):\n        self.assertTrue(True)\n"
)


def _tests_file(module: str, *functions: tuple[str, str]) -> str:
    """The text of a test file the writer writes: module's answer imported, then each (name, body) a top-level
    function, its body's lines indented. Built here, never written out, so this file defines no test but its own walk."""
    text = "".join(
        f"\n\n{'def'} {name}():\n"
        + "".join(f"    {line}\n" for line in body.splitlines())
        for name, body in functions
    )
    return f"from {module} import answer\n{text}"


# The test declares its own name `global` and binds it nowhere: the declaration rebinds nothing, so it is locked.
ONE_TEST_TEXT = _tests_file(
    "one",
    (
        "test_one_answers_forty_two",
        "global test_one_answers_forty_two\nassert answer() == 42",
    ),
)
# Spec 391: main already holds the first spec's test file, two tests that pass there. The writer keeps them as they are
# and adds ONE_TEST_TEXT's test: only that one is counted and proved red, and the lock holds the whole file.
ONE_HELD = _tests_file(
    "one",
    ("test_one_answers_at_all", "assert answer() is not None"),
    ("test_one_answers_an_int", "assert isinstance(answer(), int)"),
)
ONE_LOCKED = ONE_HELD + ONE_TEST_TEXT.removeprefix("from one import answer\n")
KEPT_NOT_COUNTED = "A test a file already holds stays as it is and is not counted."
# One test fails on main and the other passes: the passing one is refused even though the file as a whole is red.
TWO_MIXED = _tests_file(
    "two",
    ("test_two_answers_two", "assert answer() == 2"),
    ("test_two_answers_at_all", "assert answer() is not None"),
)
TWO_REAL_TEXT = _tests_file(
    "two", ("test_two_answers_two_for_real", "assert answer() == 2")
)
TWO_THREE = _tests_file(
    "two",
    ("test_two_answers_two", "assert answer() == 2"),
    ("test_two_answers_two_again", "assert answer() == 2"),
    ("test_two_answers_two_once_more", "assert answer() == 2"),
)
# A function that declares the test's name `global` and assigns it rebinds the test: pytest would run what it binds.
TWO_GLOBAL = _tests_file(
    "two",
    ("test_two_answers_two", "assert answer() == 2"),
    ("_rebind", "global test_two_answers_two\ntest_two_answers_two = None"),
)
# A star import's names cannot be read without running the module, so it may bring in or rebind a test.
TWO_STAR = _tests_file("two", ("test_two_answers_two", "assert answer() == 2")).replace(
    "import answer", "import *"
)


def _spec(title: str, what: str, files: list[str]) -> str:
    listed = "".join(f"- {name}\n" for name in files)
    return f"# {title}\n\n## Size: ~10 lines\n\n## What\n{what}\n\n## Files\n{listed}"


def _write(path: str, text: str) -> str:
    """A shell line of the writer's that writes text at path in its tree and says so (an empty answer is a failed call)."""
    quoted = shlex.quote(path)
    return (
        f"mkdir -p {shlex.quote(str(Path(path).parent))} && printf %s {shlex.quote(text)} > {quoted}"
        f" && echo wrote {quoted}"
    )


def _git(remote: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "--git-dir", str(remote), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _ref(remote: Path, ref: str) -> str | None:
    """The commit ref names on the remote, or None when there is no such ref."""
    listed = _git(remote, "for-each-ref", "--format=%(objectname) %(refname)", ref)
    found = [line.split()[0] for line in listed.splitlines() if line.split()[1] == ref]
    return found[0] if found else None


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _writer(tmp: Path, *answers: str) -> Callable[[], list[str]]:
    """tmp/bin/claude, the builder's seat: `--version` answered by itself, every other call the kit's scripted model
    answering in turn. Returned: what each call so far was asked, its prompt and arguments."""
    models = tmp / "models"
    real = kit.model(models, "claude", *answers)
    shim = tmp / "bin" / "claude"
    _ = shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    calls = models / "calls" / "claude"

    def asked() -> list[str]:
        numbers = sorted(int(path.stem) for path in calls.glob("*.prompt"))
        return [
            (calls / f"{n}.prompt").read_text(encoding="utf-8")
            + (calls / f"{n}.argv").read_text(encoding="utf-8")
            for n in numbers
        ]

    return asked


def _lock_entry(group: str) -> ModuleType:
    found = [entry for entry in cli.plugins(group) if entry.name == "lock"]
    assert [cli.package(entry) for entry in found] == ["rudnik-lock"], group
    return found[0].load()


def test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path.resolve()
    seen = tmp / "only-seen"
    seen.touch()
    one_spec = _spec(
        "One answers forty-two",
        "one.answer() answers 42.",
        ["one.py", ONE_TEST],
    )
    two_spec = _spec(
        "Two answers two",
        "two.answer() answers 2, even where it is checked for real.",
        ["two.py", TWO_TEST, TWO_REAL],
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "sh check.sh"\n',
        "check.sh": CHECK.format(
            seen=shlex.quote(str(seen)), python=shlex.quote(sys.executable)
        ),
        "pytest.ini": "[pytest]\npythonpath = .\n",
        "one.py": "def answer():\n    return 41\n",
        "two.py": "def answer():\n    return 1\n",
        ONE_TEST: ONE_HELD,
        f"specs/{LOCKED}.md": one_spec,
        f"specs/{REFUSED}.md": two_spec,
        f"specs/{UNTESTED}.md": _spec(
            "Three says what it is", "three.txt says what it is.", ["three.txt"]
        ),
        order.ORDER: f"next 4\n{LOCKED} ready\n{REFUSED} ready\n{UNTESTED} ready\n",
    }
    box = _Box(tmp, files, capsys, monkeypatch)
    monkeypatch.setattr(call, "before", [])
    name, remote = box.name, box.remote
    rival = tmp / "rival-claim"
    take_over = (
        f"empty=$(git --git-dir={shlex.quote(str(remote))} mktree < /dev/null)\n"
        f"claim=$(git --git-dir={shlex.quote(str(remote))} -c user.name=Rival -c user.email=rival@example.invalid"
        f' commit-tree "$empty" -m "{{\\"box\\": \\"rival-box\\", \\"started\\": \\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\\"}}")\n'
        f'git --git-dir={shlex.quote(str(remote))} update-ref refs/rudnik/locking/{LOCKED} "$claim"\n'
        f'printf %s "$claim" > {shlex.quote(str(rival))}'
    )
    asked = _writer(
        tmp,
        # 1: the lock of the first spec; the code it also writes, and a stray file, are no test path of the spec.
        "\n".join(
            [
                _write(ONE_TEST, ONE_LOCKED),
                _write("one.py", "def answer():\n    return 42\n"),
                _write("notes.txt", "what I did\n"),
            ]
        ),
        # 2-4: the second spec's three refused writers.
        _write(TWO_TEST, TWO_MIXED),
        _write(TWO_REAL, TWO_REAL_TEXT),
        _write(TWO_TEST, TWO_THREE),
        # 5: the second spec's writer after --again, its test rebound by a `global` assignment.
        _write(TWO_TEST, TWO_GLOBAL),
        # 6: then its writer imports with `*`.
        _write(TWO_TEST, TWO_STAR),
        # 7: a good test again for the first spec, while another box takes its locking ref over.
        _write(ONE_TEST, ONE_LOCKED) + "\n" + take_over,
        # 8-11: the second spec's writer fails, three times and once more after --again.
        *["exit 1"] * 4,
    )
    (tmp / "site").mkdir()
    _ = kit.plugin("lock", tmp / "site", monkeypatch)
    hold = _lock_entry(cli.PLUGIN_HOLDS).hold
    start = _lock_entry(cli.PLUGIN_STARTS).start
    for group in (cli.PLUGIN_TICKS, cli.PLUGIN_VERBS):
        _ = _lock_entry(group)

    def tick() -> str:
        code = cli.main(["run", "--once"])
        said = capsys.readouterr()
        assert code == 0, said.err
        return said.err

    def listing() -> list[str]:
        code = cli.main(["lock"])
        said = capsys.readouterr()
        assert code == 0, said.err
        return said.out.splitlines()

    def no_claims() -> None:
        assert _git(remote, "for-each-ref", "refs/rudnik/locking/") == ""

    def set_codex(use: bool) -> None:
        mine = conf.mine()
        mine["seats"] = {"codex": {"use": use}}
        conf.write_atomic(conf.mine_path(), conf.dump(mine))

    # A ready spec that names a test path is held; one that names none never is, and has no start.
    assert hold(name, LOCKED) == NOT_LOCKED
    assert hold(name, REFUSED) == NOT_LOCKED
    assert hold(name, UNTESTED) is None
    assert start(name, LOCKED) is None
    assert start(name, UNTESTED) is None

    # One tick: the held specs stay ready while the untested one is taken; then the tick locks the first held spec.
    main = box.main()
    err = tick()
    assert box.line(LOCKED) == ["ready"], err
    assert box.line(REFUSED) == ["ready"], err
    untested = box.line(UNTESTED)
    assert untested is not None and untested[:2] == [BOX, "building"], (untested, err)
    assert _ref(remote, f"refs/rudnik/lock/{UNTESTED}") is None
    assert len(asked()) == 1, err
    assert "one.answer() answers 42." in asked()[0]
    assert KEPT_NOT_COUNTED in asked()[0]
    lock = _ref(remote, f"refs/rudnik/lock/{LOCKED}")
    assert lock is not None, err
    # One commit on a main (the take above moved main in this same tick): it adds the test file and nothing else.
    _ = _git(remote, "merge-base", "--is-ancestor", f"{lock}^", "refs/heads/main")
    _ = _git(remote, "merge-base", "--is-ancestor", main, f"{lock}^")
    assert _git(remote, "rev-list", "--count", f"{lock}^..{lock}") == "1"
    assert (
        _git(remote, "diff-tree", "--no-commit-id", "--name-only", "-r", lock)
        == ONE_TEST
    )
    assert _git(remote, "show", f"{lock}:{ONE_TEST}") == ONE_LOCKED.strip()
    assert _git(remote, "show", f"{lock}:one.py") == "def answer():\n    return 41"
    assert _git(remote, "log", "-1", "--format=%s", lock) == f"Lock {LOCKED}"
    trailer = "--format=%(trailers:key={},valueonly)"
    assert _git(remote, "log", "-1", trailer.format("Spec-Sha256"), lock) == _sha256(
        one_spec
    )
    assert _git(remote, "log", "-1", trailer.format("Locked"), lock) == ONE_TEST
    # The probe ran the check on that path alone, and the proof on the writer's one test alone: the two tests main's
    # file already held are kept, neither counted nor run alone.
    # Spec 266: first, once for the check, a failing probe beside the test path, named alone, was red.
    assert seen.read_text(encoding="utf-8").splitlines() == [
        PROBE_PATH,
        ONE_TEST,
        ONE_NODE,
    ]
    no_claims()
    lines = listing()
    assert f"{name} {LOCKED} locked" in lines, lines
    assert f"{name} {REFUSED} waiting" in lines, lines
    assert not [line for line in lines if line.startswith(f"{name} {UNTESTED}")], lines
    assert hold(name, LOCKED) is None
    assert start(name, LOCKED) == f"refs/rudnik/lock/{LOCKED}"

    # The next tick takes the locked spec, its branch starting at the lock; the tick then locks the second spec, whose
    # file holds a test that fails on main and one that passes there: refused for the passing one.
    box.set_line({UNTESTED: ["withdrawn"]})
    err = tick()
    taken = box.line(LOCKED)
    assert taken is not None and taken[:2] == [BOX, "building"], (taken, err)
    assert feature.Feature(name, LOCKED).status["base"] == lock
    assert len(asked()) == 2, err
    assert "two.answer() answers 2" in asked()[1]
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None
    no_claims()

    # A writer whose role.ask answers wait (no seat of a second family is left to review a builder) counts nothing.
    box.set_line({LOCKED: ["withdrawn"]})
    set_codex(False)
    err = tick()
    assert len(asked()) == 2, err
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None
    no_claims()
    lines = listing()
    assert f"{name} {REFUSED} refused 1: {REFUSED_PASSING}" in lines, (lines, err)
    set_codex(True)

    # A test at a path the project's check refuses to run alone: its red would prove nothing, so it is refused unrun.
    err = tick()
    assert len(asked()) == 3, err
    assert REFUSED_PASSING in asked()[2]
    assert not [
        line
        for line in seen.read_text("utf-8").splitlines()
        if line.startswith(f"{TWO_REAL}::")
    ]
    lines = listing()
    assert f"{name} {REFUSED} refused 2: {REFUSED_PATH}" in lines, (lines, err)
    assert hold(name, REFUSED) == NOT_LOCKED
    no_claims()

    # Three tests: the third refusal holds the spec with its line, and no writer is asked again until --again.
    again = f"rudnik lock {name}/{REFUSED} --again"
    stopped = f"lock refused three times: {REFUSED_THREE}; {again}"
    err = tick()
    assert len(asked()) == 4, err
    assert hold(name, REFUSED) == stopped, err
    no_claims()
    err = tick()
    assert len(asked()) == 4, err
    assert hold(name, REFUSED) == stopped
    assert box.line(REFUSED) == ["ready"]
    assert cli.main(["lock", f"{name}/{REFUSED}", "--again"]) == 0, (
        capsys.readouterr().err
    )
    _ = capsys.readouterr()
    assert hold(name, REFUSED) == NOT_LOCKED
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None

    # Asked again, the writer's file holds a function that declares the test's name `global` and assigns it: a binding
    # in the declaring scope still counts, so the test is bound more than once and refused unrun.
    ran = seen.read_text("utf-8")
    err = tick()
    assert len(asked()) == 5, err
    lines = listing()
    assert f"{name} {REFUSED} refused 1: {REFUSED_GLOBAL}" in lines, (lines, err)
    assert seen.read_text("utf-8") == ran
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None
    no_claims()

    # A star import is still refused unrun: what it binds cannot be read.
    err = tick()
    assert len(asked()) == 6, err
    assert REFUSED_GLOBAL in asked()[5]
    lines = listing()
    assert f"{name} {REFUSED} refused 2: {REFUSED_STAR}" in lines, (lines, err)
    assert seen.read_text("utf-8") == ran
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None
    no_claims()

    # The first spec's text changes on main: its lock no longer holds, so it is held again and locked anew; another box
    # takes the locking ref over while the writer works, and the tick leaves the old lock and the new claim as they were.
    changed = one_spec.replace("answers 42.", "answers 42, and says so.")
    clone = kit.clone(
        remote, tmp / "clones" / str(time.monotonic_ns()), dict(os.environ)
    )

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        text = read(order.ORDER)
        assert text is not None and f"\n{LOCKED} withdrawn\n" in text, text
        rows = text.replace(f"\n{LOCKED} withdrawn\n", f"\n{LOCKED} ready\n")
        return {f"specs/{LOCKED}.md": changed, order.ORDER: rows}

    assert order.commit(clone, make, "the first spec says more") is not None
    err = tick()
    assert box.line(LOCKED) == ["ready"], err
    assert hold(name, LOCKED) == NOT_LOCKED
    assert start(name, LOCKED) is None
    assert len(asked()) == 7, err
    assert "answers 42, and says so." in asked()[6]
    assert rival.exists(), err
    assert _ref(remote, f"refs/rudnik/lock/{LOCKED}") == lock
    assert _ref(remote, f"refs/rudnik/locking/{LOCKED}") == rival.read_text("utf-8")
    lines = listing()
    assert f"{name} {LOCKED} waiting" in lines, (lines, err)

    # A writer that fails is a miss the lock counts like a refusal: the third holds the spec, which stays ready, and the
    # fourth tick asks no writer; status says what holds it. --again lifts the hold and the writer is asked again.
    box.set_line({LOCKED: ["withdrawn"]})
    assert cli.main(["lock", f"{name}/{REFUSED}", "--again"]) == 0
    _ = capsys.readouterr()
    for count in (1, 2, 3):
        err = tick()
        assert len(asked()) == 7 + count, err
        assert _ref(remote, f"refs/rudnik/locking/{REFUSED}") is None, err
    missed = "the writer answered failed"
    err = tick()
    assert len(asked()) == 10, err
    held = f"lock refused three times: {missed}; {again}"
    assert hold(name, REFUSED) == held, err
    assert box.line(REFUSED) == ["ready"], err
    assert f"{name} {REFUSED} refused 3: {missed}" in listing()
    assert _ref(remote, f"refs/rudnik/lock/{REFUSED}") is None
    assert cli.main(["status", name]) == 0
    shown = capsys.readouterr().out.splitlines()
    assert f"  {REFUSED}  ready, held by rudnik-lock: {held}" in shown, shown
    assert cli.main(["lock", f"{name}/{REFUSED}", "--again"]) == 0
    _ = capsys.readouterr()
    err = tick()
    assert len(asked()) == 11, err
    assert f"{name} {REFUSED} refused 1: {missed}" in listing(), err


def test_a_check_that_runs_no_named_file_alone_sets_the_lock_aside_and_the_spec_builds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 266: a check that runs the whole suite whatever RUDNIK_ONLY names runs a failing probe named alone green, so
    the lock steps aside for the project: no writer is asked, nothing is refused or claimed, and the spec builds from
    main; the answer is kept for the check, which is not proved again."""
    tmp = tmp_path.resolve()
    seen = tmp / "only-seen"
    seen.touch()
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "sh check.sh"\n',
        "check.sh": UNITTEST_CHECK.format(
            seen=shlex.quote(str(seen)), python=shlex.quote(sys.executable)
        ),
        "one.py": "def answer():\n    return 41\n",
        ONE_TEST: UNITTEST_FILE,
        f"specs/{LOCKED}.md": _spec(
            "One answers forty-two", "one.answer() answers 42.", ["one.py", ONE_TEST]
        ),
        order.ORDER: f"next 2\n{LOCKED} ready\n",
    }
    box = _Box(tmp, files, capsys, monkeypatch)
    monkeypatch.setattr(call, "before", [])
    name, remote = box.name, box.remote
    asked = _writer(tmp, "exit 1")
    (tmp / "site").mkdir()
    _ = kit.plugin("lock", tmp / "site", monkeypatch)
    hold = _lock_entry(cli.PLUGIN_HOLDS).hold
    start = _lock_entry(cli.PLUGIN_STARTS).start
    for group in (cli.PLUGIN_TICKS, cli.PLUGIN_VERBS):
        _ = _lock_entry(group)

    def tick() -> str:
        code = cli.main(["run", "--once"])
        said = capsys.readouterr()
        assert code == 0, said.err
        return said.err

    # Not yet proved: the spec is held for its lock as any spec with a test path.
    assert hold(name, LOCKED) == NOT_LOCKED

    # One tick proves the check once, with a failing probe beside the test path named alone: green, so the lock steps
    # aside before any writer is asked, and leaves no lock and no claim on the remote.
    err = tick()
    assert f"{STEPS_ASIDE}; {LOCKED} builds unlocked" in err, err
    assert seen.read_text(encoding="utf-8").splitlines() == [PROBE_PATH], err
    assert asked() == [], err
    assert hold(name, LOCKED) is None
    assert start(name, LOCKED) is None
    assert _ref(remote, f"refs/rudnik/lock/{LOCKED}") is None
    assert _git(remote, "for-each-ref", "refs/rudnik/locking/") == ""
    code = cli.main(["lock"])
    said = capsys.readouterr()
    assert code == 0, said.err
    assert said.out.splitlines() == [f"{name}: {STEPS_ASIDE}"], said

    # The next tick takes the spec from main as without the plug-in; the answer is kept, so the check is not run again.
    err = tick()
    taken = box.line(LOCKED)
    assert taken is not None and taken[:2] == [BOX, "building"], (taken, err)
    assert seen.read_text(encoding="utf-8").splitlines() == [PROBE_PATH], err


def test_a_changed_check_is_proved_again_while_a_lock_stands_and_an_aside_drops_the_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 266, the review: a spec locked under a check that runs a named file alone; then main's check becomes one
    that runs the whole suite. The spec is held until the changed check is proved, the next tick proves it though the
    spec's lock stands, and the lock steps aside: the spec no longer starts from its lock."""
    tmp = tmp_path.resolve()
    seen = tmp / "only-seen"
    seen.touch()
    quoted = {"seen": shlex.quote(str(seen)), "python": shlex.quote(sys.executable)}
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "sh check.sh"\n',
        "check.sh": CHECK.format(**quoted),
        "unittest.sh": UNITTEST_CHECK.format(**quoted),
        "pytest.ini": "[pytest]\npythonpath = .\n",
        "one.py": "def answer():\n    return 41\n",
        "tests/test_other.py": UNITTEST_FILE,
        f"specs/{LOCKED}.md": _spec(
            "One answers forty-two", "one.answer() answers 42.", ["one.py", ONE_TEST]
        ),
        order.ORDER: f"next 2\n{LOCKED} ready\n",
    }
    box = _Box(tmp, files, capsys, monkeypatch)
    monkeypatch.setattr(call, "before", [])
    name, remote = box.name, box.remote
    _ = _writer(tmp, _write(ONE_TEST, ONE_TEST_TEXT))
    (tmp / "site").mkdir()
    _ = kit.plugin("lock", tmp / "site", monkeypatch)
    hold = _lock_entry(cli.PLUGIN_HOLDS).hold
    start = _lock_entry(cli.PLUGIN_STARTS).start
    for group in (cli.PLUGIN_TICKS, cli.PLUGIN_VERBS):
        _ = _lock_entry(group)

    def tick() -> str:
        code = cli.main(["run", "--once"])
        said = capsys.readouterr()
        assert code == 0, said.err
        return said.err

    # Locked under the check that runs a named file alone: its failing probe was red.
    err = tick()
    assert _ref(remote, f"refs/rudnik/lock/{LOCKED}") is not None, err
    assert seen.read_text(encoding="utf-8").splitlines() == [
        PROBE_PATH,
        ONE_TEST,
        ONE_NODE,
    ], err
    assert start(name, LOCKED) == f"refs/rudnik/lock/{LOCKED}"

    # Main's check becomes the whole-suite one: the answer kept was for the old check, so the take waits for a proof.
    work = kit.clone(remote, tmp / "change-check", kit.home(tmp))
    _ = (work / ".rudnik.toml").write_text(
        'check = "sh unittest.sh"\n', encoding="utf-8"
    )
    owner = ["-c", "user.name=Owner", "-c", "user.email=owner@example.invalid"]
    _ = _git(work / ".git", *owner, "--work-tree", str(work), "commit", "-qam", "whole")
    _ = _git(work / ".git", "push", "-q", "origin", "HEAD:main")

    # The next tick proves the changed check though the lock stands: green, so the lock steps aside and drops the lock.
    err = tick()
    assert f"{STEPS_ASIDE}; {LOCKED} builds unlocked" in err, err
    assert seen.read_text(encoding="utf-8").splitlines()[3:] == [PROBE_PATH], err
    assert box.line(LOCKED) == ["ready"], err
    assert hold(name, LOCKED) is None
    assert start(name, LOCKED) is None
    code = cli.main(["lock"])
    said = capsys.readouterr()
    assert code == 0, said.err
    assert said.out.splitlines() == [f"{name}: {STEPS_ASIDE}"], said
