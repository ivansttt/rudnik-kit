"""`rudnik machine` prints the machine and its limits as TOML, writes nothing, and takes no arguments; and beyond the
locked walk, a file or tool that says something detection cannot read is no answer, never an exception."""

import ast
import importlib
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The sources this file tests. The gate's load record of a unit is the block of the last xdist worker to write it, and a
# module imported from a warm __pycache__ never opens its .py: so this file opens them at collection and in every test,
# and whichever worker's block stands names them (rule 4; .work/artifacts/CAUSE.md).
SOURCES = ("rudnik/verbs/machine.py", "rudnik/detect.py", "rudnik/conf.py")


def _read_sources() -> dict[str, str]:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in SOURCES}


SOURCE_TEXT = _read_sources()


@pytest.fixture(autouse=True)
def _sources_opened() -> dict[str, str]:
    return _read_sources()


def _rudnik() -> tuple[ModuleType, ModuleType, ModuleType]:
    """rudnik's cli, detect and the machine verb, imported while a test runs."""
    return (
        importlib.import_module("rudnik.cli"),
        importlib.import_module("rudnik.detect"),
        importlib.import_module("rudnik.verbs.machine"),
    )


# Calls that write a file or make a folder, by the name they are called with: the verb and its probe make none.
WRITERS = frozenset(
    {
        "open",
        "write_text",
        "write_bytes",
        "mkdir",
        "makedirs",
        "touch",
        "rename",
        "replace",
        "unlink",
        "rmtree",
        "copy",
        "write_atomic",
        "write_found",
        "state_dir",
        "config_dir",
    }
)


def _called_names(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            called = node.func
            if isinstance(called, ast.Attribute):
                names.add(called.attr)
            elif isinstance(called, ast.Name):
                names.add(called.id)
    return names


# The spec: the GPU probe answers "in 5 s", a runtime's `info` "in 10 s".
SPEC_GPU_SECONDS = 5
SPEC_RUNTIME_SECONDS = 10

BOX = {"os": "Ubuntu", "cores": 16, "ram_gb": 64, "gpu": "none", "runtime": "podman"}


def test_machine_prints_both_tables_as_toml_and_writes_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli, detect, _verb = _rudnik()
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    # The real probe reads the host; the verb is judged on what it prints from a machine it is handed.
    monkeypatch.setattr(detect, "machine", lambda: dict(BOX))

    assert cli.main(["machine"]) == 0

    printed = tomllib.loads(capsys.readouterr().out)
    assert printed["machine"] == BOX
    assert printed["limits"] == detect.limits(BOX)
    assert list(tmp_path.iterdir()) == []


def test_machine_refuses_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    cli, _detect, machine_verb = _rudnik()
    with pytest.raises(cli.Refused, match="machine takes no arguments"):
        machine_verb.main(["--all"])
    assert cli.main(["machine", "--all"]) == cli.EXIT_REFUSED
    assert "machine takes no arguments" in capsys.readouterr().err


def test_the_real_probe_creates_no_state_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli, _detect, _verb = _rudnik()
    # No stub: the verb probes this host, with a first run's missing state and config folders and no tools on PATH.
    state, config = tmp_path / "state" / "rudnik", tmp_path / "config" / "rudnik"
    monkeypatch.setenv("RUDNIK_STATE", str(state))
    monkeypatch.setenv("RUDNIK_CONFIG", str(config))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    assert cli.main(["machine"]) == 0

    printed = tomllib.loads(capsys.readouterr().out)
    assert printed["machine"]["runtime"] == "none"
    assert printed["machine"]["disk_free_gb"] >= 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("elapsed_seconds", "printed"),
    [(1, "host: {arch: amd64}"), (SPEC_RUNTIME_SECONDS, "ok"), (11, "late"), (1, "")],
)
@pytest.mark.parametrize(
    ("podman_status", "docker_status", "expected", "runtime_calls"),
    [
        (0, 0, "podman", ["podman"]),
        (1, 0, "docker", ["podman", "docker"]),
        (None, 0, "docker", ["podman", "docker"]),
        (1, 1, "none", ["podman", "docker"]),
        (None, None, "none", ["podman", "docker"]),
    ],
)
def test_a_runtime_answers_by_exit_0_and_output_inside_10_seconds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    elapsed_seconds: int,
    printed: str,
    podman_status: int | None,
    docker_status: int | None,
    expected: str,
    runtime_calls: list[str],
) -> None:
    _cli, detect, _verb = _rudnik()
    calls: list[str] = []
    statuses = {"podman": podman_status, "docker": docker_status}

    def answer(
        argv: tuple[str, ...], **options: object
    ) -> subprocess.CompletedProcess[bytes]:
        tool = argv[0]
        calls.append(tool)
        timeout = options["timeout"]
        assert isinstance(timeout, int)
        if tool == "nvidia-smi":
            assert timeout == SPEC_GPU_SECONDS
            raise subprocess.TimeoutExpired(argv, SPEC_GPU_SECONDS)
        assert argv == (tool, "info")
        assert timeout == SPEC_RUNTIME_SECONDS
        status = statuses[tool]
        if status is None:
            raise FileNotFoundError(tool)
        # Elapsed time is modelled at the system boundary, without sleeping.
        if elapsed_seconds > timeout:
            raise subprocess.TimeoutExpired(argv, timeout)
        return subprocess.CompletedProcess(
            argv, status, stdout=printed.encode(), stderr=b""
        )

    monkeypatch.setattr(detect.subprocess, "run", answer)
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    found = detect.machine(str(tmp_path))

    # A tool that hangs past its time or prints nothing is no tool: both runtimes are asked, neither answers.
    answers = elapsed_seconds <= SPEC_RUNTIME_SECONDS and printed != ""
    assert found["runtime"] == (expected if answers else "none")
    assert found["gpu"] == "none"
    assert calls == [
        "nvidia-smi",
        *(runtime_calls if answers else ["podman", "docker"]),
    ]


def test_no_path_of_the_verb_or_its_probe_calls_a_writer() -> None:
    # The run above measures "writes no file" on the paths this host takes; the source shows it for every path
    # (a GPU, a runtime, a cgroup this box lacks), read from the files themselves.
    for name in ("rudnik/verbs/machine.py", "rudnik/detect.py"):
        assert _called_names(SOURCE_TEXT[name]) & WRITERS == set(), name


# Beyond the locked walk: what detection cannot read is no answer, never an exception.
NUMBERS = ("cores", "ram_gb", "disk_free_gb")


def _tool(folder: Path, name: str, body: str) -> None:
    tool = folder / name
    tool.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    tool.chmod(0o755)


@pytest.fixture
def tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    return folder


@pytest.mark.parametrize(
    "meminfo", ["MemTotal:\n", "MemTotal: lots kB\n", "MemTotal: ²³ kB\n"]
)
def test_undecodable_files_and_bad_numbers_are_unknown(
    tmp_path: Path, tools: Path, meminfo: str
) -> None:
    tree = tmp_path / "root"
    files = {
        "etc/os-release": b"\x80\x81NAME=\xff\n",
        "proc/version": b"Linux version \xfe\xff Microsoft\n",
        "proc/meminfo": meminfo.encode(),
        "sys/fs/cgroup/cpu.max": "² 100000\n".encode(),
        "sys/fs/cgroup/memory.max": b"\xff\n",
    }
    for name, raw in files.items():
        file = tree / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(raw)
    detect = importlib.import_module("rudnik.detect")

    found = detect.machine(str(tree))

    assert found["os"] == "unknown"
    assert found["version"] == "unknown"
    assert found["kernel"] == "unknown"
    assert found["wsl"] is False
    assert found["ram_gb"] == 0
    # A cpu.max that is not two whole numbers cuts nothing.
    assert found["cores"] == max(1, len(os.sched_getaffinity(0)))
    assert all(type(found[name]) is int for name in NUMBERS)


def test_a_tool_that_prints_bytes_outside_utf8_still_answered(
    tmp_path: Path, tools: Path
) -> None:
    _tool(tools, "nvidia-smi", r"printf 'GeForce \377, 8192 MiB\n'")
    _tool(tools, "podman", r"printf '\377\376\n'")
    detect = importlib.import_module("rudnik.detect")

    found = detect.machine(str(tmp_path))

    assert found["gpu"] == "GeForce �, 8192 MiB"
    assert found["runtime"] == "podman"


def test_a_disk_that_cannot_be_measured_has_no_free_space(
    tmp_path: Path, tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: object) -> object:
        raise PermissionError(path)

    detect = importlib.import_module("rudnik.detect")
    monkeypatch.setattr(detect.shutil, "disk_usage", refuse)

    found = detect.machine(str(tmp_path))

    assert found["disk_free_gb"] == 0
