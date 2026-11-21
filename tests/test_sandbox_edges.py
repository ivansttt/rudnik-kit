"""The sandbox's edges: the deps venv, end's ten seconds and a folder whose path holds a mount's separators."""

import csv
import os
import re
import shlex
import sys
import tempfile
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

from rudnik import conf, gate, sandbox, sweep

# A runtime whose every call hangs: end must give up at its own deadline, not at the call's.
HANGING = "#!/bin/sh\nexec sleep 30\n"
# A runtime on PATH that does nothing, for the tests that only build a command line.
IDLE = "#!/bin/sh\nexit 0\n"
SHORT_END_SECONDS = 1.0
# Well under the hanging call's 30 s, well over SHORT_END_SECONDS plus a process start.
END_BOUND_SECONDS = 10.0


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The kit's home for this process, on podman, and its state folder."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    fake = tmp_path / "bin" / "podman"
    fake.write_text(IDLE, encoding="utf-8")
    fake.chmod(0o755)
    temp = tmp_path / "tmp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return conf.state_dir().resolve()


def test_a_setup_makes_the_deps_venv_its_pip_installs_into(state: Path) -> None:
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    tree, deps = state / "trees" / "one", state / "deps" / "one"
    for folder in (tree, deps):
        folder.mkdir(parents=True)

    rc = sandbox.run(
        ["sh", "-c", 'command -v pip > pip-is; echo "$VIRTUAL_ENV" > venv-is'],
        tree,
        "setup",
        deps=deps,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
        timeout=60,
        log=state / "setup.log",
    )

    assert rc == 0, (state / "setup.log").read_text(encoding="utf-8")
    venv = deps.resolve() / "venv"
    assert (venv / "bin" / "python").exists()
    assert (tree / "venv-is").read_text(encoding="utf-8").strip() == str(venv)
    assert (tree / "pip-is").read_text(encoding="utf-8").strip() == str(
        venv / "bin" / "pip"
    )


def test_a_container_with_deps_makes_the_venv_before_its_command(state: Path) -> None:
    tree, deps = state / "trees" / "two", state / "deps" / "two"
    for folder in (tree, deps):
        folder.mkdir(parents=True)

    line = sandbox.command(["pip", "install", "-e", "."], tree, "setup", deps=deps)

    image = line.index("rudnik:test")
    assert line[image + 1 : image + 3] == ["sh", "-c"]
    assert 'python3 -m venv "$VIRTUAL_ENV"' in line[image + 3]
    assert line[image + 4 :] == ["sh", "pip", "install", "-e", "."]

    # A reader's deps are read-only: it makes no venv there and runs its command as given.
    read = sandbox.command(["codex", "exec"], tree, "read", deps=deps)
    assert read[read.index("rudnik:test") + 1 :] == ["codex", "exec"]


@pytest.mark.usefixtures("state")
def test_end_gives_up_at_its_deadline_when_the_runtime_hangs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "bin" / "podman"
    fake.write_text(HANGING, encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setattr(sweep, "END_SECONDS", SHORT_END_SECONDS)

    began = time.monotonic()
    with pytest.raises(sandbox.Cannot, match="rudnik-gate-hung"):
        sandbox.end("rudnik-gate-hung")

    assert time.monotonic() - began < END_BOUND_SECONDS


# A runtime that notes each call's argv, one line a call, removes at once and lists no container: no call sleeps (spec 77).
# Podman's rm is told no stop grace (--time 0); docker's has no --time, so it is never given one.
RECORDING = """#!/bin/sh
printf '%s\\n' "$*" >> {log}
exit 0
"""
NO_GRACE_SECONDS = 2.0


def test_end_removes_the_container_with_no_stop_grace(
    state: Path, tmp_path: Path
) -> None:
    name = "rudnik-gate-stalled"
    bin_dir = tmp_path / "bin"
    for runtime, removal in (
        ("podman", ["rm", "--force", "--time", "0", name]),
        ("docker", ["rm", "--force", name]),
    ):
        table = conf.found()
        table["machine"] = {"runtime": runtime, "cores": 8, "ram_gb": 32}
        conf.write_found(table)
        for other in ("podman", "docker"):
            (bin_dir / other).unlink(missing_ok=True)
        log = state / f"{runtime}.calls"
        fake = bin_dir / runtime
        fake.write_text(RECORDING.format(log=shlex.quote(str(log))), encoding="utf-8")
        fake.chmod(0o755)

        began = time.monotonic()
        sandbox.end(name)
        took = time.monotonic() - began

        calls = [
            line.split(" ") for line in log.read_text(encoding="utf-8").splitlines()
        ]
        removals = [call for call in calls if call[:1] == ["rm"]]
        assert removals == [removal], (runtime, calls)
        listings = [call for call in calls if call[:1] == ["ps"]]
        assert listings and all(name in " ".join(call) for call in listings), calls
        assert took < NO_GRACE_SECONDS, (runtime, took)


# A colon splits `--volume`; a comma and a quote are CSV's own; docker refuses a value with a space at either end;
# CSV reads `\r\n` as `\n`: every one is a valid folder name inside the state.
ODD_NAMES = ["project:one", 'a,b "c"', "project ", " project", "tab\t", "line\r\nbreak"]
HEX_NAME = re.compile(r"[0-9a-f]+")


@pytest.mark.parametrize("odd", ODD_NAMES)
def test_any_folder_inside_the_state_is_mounted_whole(state: Path, odd: str) -> None:
    tree, home, deps = (
        state / "trees" / odd,
        state / "homes" / odd,
        state / "deps" / odd,
    )
    for folder in (tree, home, deps):
        folder.mkdir(parents=True)

    line = sandbox.command(["true"], tree, "build", home=home, deps=deps)

    mounts: dict[str, Path] = {}
    for i, arg in enumerate(line):
        if arg != "--mount":
            continue
        fields = _fields(line[i + 1])
        assert all(value == value.strip() for value in fields.values()), fields
        assert fields["type"] == "bind", fields
        source = Path(fields["source"])
        assert HEX_NAME.fullmatch(source.name), fields
        assert odd not in fields["source"], fields
        mounts[fields["target"]] = source.resolve()
    assert mounts == {"/work": tree, "/home/rudnik": home, "/deps": deps}, line
    assert "--volume" not in line


def _sources(line: list[str]) -> list[Path]:
    """The source of each `--mount` of line."""
    return [
        Path(_fields(line[i + 1])["source"])
        for i, arg in enumerate(line)
        if arg == "--mount"
    ]


def _fields(mount: str) -> dict[str, str]:
    """A `--mount` value read as the runtime reads it: one CSV record of key=value fields."""
    record: list[str] = next(csv.reader([mount]))
    return {key: value for key, _, value in (field.partition("=") for field in record)}


def test_a_mount_link_that_points_elsewhere_is_made_again(state: Path) -> None:
    tree, other = state / "trees" / "one", state / "trees" / "other"
    tree.mkdir(parents=True)
    other.mkdir()
    (link,) = _sources(sandbox.command(["true"], tree, "gate"))
    link.unlink()
    link.symlink_to(other)

    (again,) = _sources(sandbox.command(["true"], tree, "gate"))

    assert again == link
    assert again.resolve() == tree


def test_mount_links_others_can_write_are_refused(state: Path) -> None:
    tree = state / "trees" / "one"
    tree.mkdir(parents=True)
    (link,) = _sources(sandbox.command(["true"], tree, "gate"))
    link.parent.chmod(0o777)

    with pytest.raises(sandbox.Cannot, match="yours alone"):
        sandbox.command(["true"], tree, "gate")


@pytest.mark.parametrize("odd", ODD_NAMES)
def test_no_sandbox_runs_in_any_folder_inside_the_state(state: Path, odd: str) -> None:
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    tree = state / "trees" / odd
    tree.mkdir(parents=True)

    rc = sandbox.run(
        ["sh", "-c", "pwd > here"],
        tree,
        "gate",
        env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
        timeout=30,
        log=state / "odd.log",
    )

    assert rc == 0
    # Bytes, not text: reading text would turn a `\r\n` in the name into `\n`.
    assert (tree / "here").read_bytes() == os.fsencode(tree) + b"\n"


# Well under the step's 30 s timeout, well over SILENT_SECONDS of 1 plus the poll and the kill (spec 191).
HUNG_BOUND_SECONDS = 10.0
# How long a process the step left may take to be gone once the step has returned.
GONE_BOUND_SECONDS = 5.0
# A Python step that prints a line every 0.3 s for 3 s: never silent for a second, if its output is not buffered.
CHATTY = "import time\nfor n in range(10):\n    print('line', n)\n    time.sleep(0.3)\n"


def _alive(pid: int) -> bool:
    """Whether pid is a process that is not a zombie waiting for its parent to reap it."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _gone_soon(pid: int) -> bool:
    deadline = time.monotonic() + GONE_BOUND_SECONDS
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    return not _alive(pid)


def test_a_step_whose_log_stops_growing_is_killed_as_hung(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    # raising=False: on a kit without the rule the walk still runs, and fails where the step runs to its timeout.
    monkeypatch.setattr(sandbox, "SILENT_SECONDS", 1, raising=False)
    tree = state / "trees" / "hung"
    tree.mkdir(parents=True)
    env = {"PATH": sandbox.DEFAULT_PATH}

    # One line, then 30 s of silence, by a sleeper in the step's group: hung, not timed out at 30 s.
    log = state / "hung.log"
    began = time.monotonic()
    code = sandbox.run(
        ["sh", "-c", "sleep 30 & echo $! > sleeper; echo started; wait"],
        tree,
        "gate",
        env=env,
        timeout=30,
        log=log,
    )
    took = time.monotonic() - began
    assert code != sandbox.TIMED_OUT, "the silent step ran to its timeout"
    assert code == sandbox.HUNG, (code, log.read_text(encoding="utf-8"))
    assert took < HUNG_BOUND_SECONDS, took
    # The gate reads it as a red, not as a kill, and the red names why.
    assert code not in gate.SIGNAL_CODES, code
    assert code != sandbox.TIMED_OUT and code not in sandbox.RUNTIME_FAILED, code
    red = gate.red(log, 0, code)
    assert red.startswith("red ") and "started" in red, red
    assert "hung" in red.splitlines()[-1], red
    sleeper = int((tree / "sleeper").read_text(encoding="utf-8"))
    assert _gone_soon(sleeper), "a process of the hung step is left"

    # A Python step that keeps printing is not hung, even when the caller asked for buffered output.
    chatty = state / "chatty.log"
    code = sandbox.run(
        [sys.executable, "-c", CHATTY],
        tree,
        "gate",
        env={**env, "PYTHONUNBUFFERED": ""},
        timeout=30,
        log=chatty,
    )
    assert code == 0, (code, chatty.read_text(encoding="utf-8"))
    assert "line 9" in chatty.read_text(encoding="utf-8")

    # A step whose shell leaves a process behind and exits: the step is over, and so is that process.
    left = state / "left.log"
    began = time.monotonic()
    code = sandbox.run(
        ["sh", "-c", "sleep 30 & echo $! > left_behind; echo started"],
        tree,
        "gate",
        env=env,
        timeout=30,
        log=left,
    )
    took = time.monotonic() - began
    assert code == 0, (code, left.read_text(encoding="utf-8"))
    assert took < HUNG_BOUND_SECONDS, took
    left_behind = int((tree / "left_behind").read_text(encoding="utf-8"))
    assert _gone_soon(left_behind), "a process the step started outlived it"


def test_a_step_that_ends_while_the_clock_runs_out_gives_its_own_exit(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    # One poll's sleep spans the whole timeout: the step ends inside it, and the clock runs out after (review 5ece4d4c2d2e).
    monkeypatch.setattr(sandbox, "POLL_SECONDS", 5.0, raising=False)
    tree = state / "trees" / "late"
    tree.mkdir(parents=True)
    log = state / "late.log"
    code = sandbox.run(
        ["sh", "-c", "sleep 0.2; echo done; exit 3"],
        tree,
        "gate",
        env={"PATH": sandbox.DEFAULT_PATH},
        timeout=1.0,
        log=log,
    )
    assert code == 3, (code, log.read_text(encoding="utf-8"))
    assert "hung" not in log.read_text(encoding="utf-8")
