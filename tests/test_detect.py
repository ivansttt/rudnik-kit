"""The machine is detected and sets the limits: a tree of files and the kit's fake tools stand in for the box."""

import ast
import importlib
import os
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

# The verb, imported at the top as the spec asks, so the gate's load records name rudnik/verbs/machine.py.
try:
    from rudnik.verbs import machine as machine_verb
except ImportError:
    # Before the verb exists its tests fail one by one, not the whole file's collection.
    machine_verb = None

GPU_LINE = "NVIDIA GeForce RTX 4090, 24564 MiB"

# Every key `machine` gives, as the spec lists them.
MACHINE_KEYS = {
    "os",
    "version",
    "kernel",
    "wsl",
    "arch",
    "box",
    "cores",
    "ram_gb",
    "disk_free_gb",
    "gpu",
    "runtime",
}

TREE = {
    "etc/os-release": (
        'PRETTY_NAME="Ubuntu 24.04 LTS"\n'
        'NAME="Ubuntu"\n'
        'VERSION_ID="24.04"\n'
        'VERSION="24.04 LTS (Noble Numbat)"\n'
        "ID=ubuntu\n"
        "ID_LIKE=debian\n"
    ),
    "proc/version": (
        "Linux version 5.15.153.1-microsoft-standard-WSL2 (root@65c757a075e2) "
        "(gcc (GCC) 11.2.0, GNU ld (GNU Binutils) 2.37) #1 SMP Fri Mar 29 23:14:13 UTC 2024\n"
    ),
    # 16 GB of memory on the host...
    "proc/meminfo": "MemTotal:       16777216 kB\nMemFree:         8388608 kB\nMemAvailable:   12582912 kB\n",
    # ...cut to two CPUs and 8 GB by the cgroup.
    "sys/fs/cgroup/cpu.max": "200000 100000\n",
    "sys/fs/cgroup/memory.max": "8589934592\n",
}


def _tool(folder: Path, name: str, body: str) -> Path:
    """A fake tool in folder: a /bin/sh script of builtins alone, so it runs with nothing else on PATH."""
    tool = folder / name
    tool.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    tool.chmod(0o755)
    return tool


def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    kit = importlib.import_module("kit")
    env = kit.home(tmp_path)
    for name in ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    return env


def test_a_machine_is_read_from_its_files_and_its_tools(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The machine read from a tree and fake tools (box 1), then printed by `rudnik machine` (box 3:
    test_rudnik_machine_prints_its_tables_and_writes_no_file, walked here so the boxes share one test)."""
    env = _home(tmp_path, monkeypatch)
    # PATH holds this folder and nothing else: no real nvidia-smi, podman or docker on the box can answer.
    tools = tmp_path / "tools"
    tools.mkdir()
    monkeypatch.setenv("PATH", str(tools))

    tree = tmp_path / "root"
    for name, text in TREE.items():
        file = tree / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    nvidia = _tool(tools, "nvidia-smi", f"printf '%s\\n' '{GPU_LINE}'")
    podman = _tool(tools, "podman", "echo 'host: {arch: amd64}'\nexit 0")

    detect = importlib.import_module("rudnik.detect")
    found = detect.machine(str(tree))

    assert found["os"] == "Ubuntu"
    assert found["version"] == "24.04"
    assert "5.15.153.1-microsoft-standard-WSL2" in str(found["kernel"])
    assert found["wsl"] is True
    assert type(found["cores"]) is int and 1 <= found["cores"] <= 2
    assert type(found["ram_gb"]) is int and found["ram_gb"] == 8
    assert found["gpu"] == GPU_LINE
    assert found["runtime"] == "podman"
    assert type(found["disk_free_gb"]) is int and found["disk_free_gb"] >= 0

    # With the fakes removed there is no GPU and no runtime: the tree has no dev/dri/renderD*.
    nvidia.unlink()
    podman.unlink()
    bare = detect.machine(str(tree))
    assert bare["gpu"] == "none"
    assert bare["runtime"] == "none"
    assert bare["wsl"] is True
    assert bare["ram_gb"] == 8

    # An nvidia-smi that fails is no GPU tool; a render node in the tree is the next answer.
    _tool(tools, "nvidia-smi", "echo 'NVIDIA-SMI has failed'\nexit 1")
    render = tree / "dev" / "dri" / "renderD128"
    render.parent.mkdir(parents=True)
    render.write_text("", encoding="utf-8")
    assert detect.machine(str(tree))["gpu"] == "render"

    # A tree with no files at all is a machine still: nothing raises, and nothing names Microsoft.
    empty = tmp_path / "empty"
    empty.mkdir()
    nothing = detect.machine(str(empty))
    assert nothing["wsl"] is False

    # A Mac (spec 277): platform.system() says Darwin, and the tree is not read. Its cores and memory are the container VM's:
    # podman machine's from `podman info --format`, else Docker Desktop's from `docker info --format`, else the Mac's own
    # (os.cpu_count() and `sysctl -n hw.memsize`). Its os is macOS at sw_vers's version; it has no GPU a container gets.
    _tool(tools, "sw_vers", "echo 15.1")
    _tool(tools, "sysctl", "echo 34359738368")
    podman = _tool(
        tools,
        "podman",
        'case "$*" in *--format*) echo "4 8589934592" ;; *) echo host ;; esac',
    )
    with monkeypatch.context() as patch:
        patch.setattr(detect.platform, "system", lambda: "Darwin")
        mac = detect.machine(str(tree))
        assert set(mac) == MACHINE_KEYS, mac
        assert (mac["os"], mac["version"], mac["wsl"], mac["gpu"]) == (
            "macOS",
            "15.1",
            False,
            "none",
        )
        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == ("podman", 4, 8), mac
        podman.unlink()
        _tool(
            tools,
            "docker",
            'case "$*" in *--format*) echo "6 17179869184" ;; *) echo host ;; esac',
        )
        mac = detect.machine(str(tree))
        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == ("docker", 6, 16), mac
        (tools / "docker").unlink()
        mac = detect.machine(str(tree))
        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == (
            "none",
            os.cpu_count() or 1,
            32,
        ), mac

    # On a Mac whose runtime is podman, doctor asks no Linux fix of its subordinate ids or cgroups: the VM holds them.
    doctor = importlib.import_module("rudnik.verbs.doctor")
    conf = importlib.import_module("rudnik.conf")
    conf.found_path().parent.mkdir(parents=True, exist_ok=True)
    conf.found_path().write_text(
        '[machine]\nos = "macOS"\nruntime = "podman"\n', encoding="utf-8"
    )
    for proof in (doctor._subids, doctor._cgroup):  # pyright: ignore[reportPrivateUsage]
        assert doctor._podman(proof) == (True, doctor.MAC_VM), proof  # pyright: ignore[reportPrivateUsage]
    conf.found_path().write_text(
        '[machine]\nos = "Ubuntu"\nruntime = "podman"\n', encoding="utf-8"
    )
    assert doctor._podman(lambda: (False, "kit-linux-fix")) == (False, "kit-linux-fix")  # pyright: ignore[reportPrivateUsage]
    conf.found_path().unlink()

    # `rudnik machine`, under the kit's home and its PATH, on this box: both tables as TOML, and no file written.
    monkeypatch.setenv("PATH", env["PATH"])
    cli = importlib.import_module("rudnik.cli")
    capsys.readouterr()
    assert cli.main(["machine"]) == 0
    printed = tomllib.loads(capsys.readouterr().out)
    assert set(printed) == {"machine", "limits"}
    assert MACHINE_KEYS <= set(printed["machine"])
    assert printed["limits"] == detect.limits(printed["machine"])

    for folder in (env["RUDNIK_CONFIG"], env["RUDNIK_STATE"]):
        written = [str(path) for path in Path(folder).rglob("*") if not path.is_dir()]
        assert written == [], written

    assert cli.main(["machine", "x"]) == cli.EXIT_REFUSED == 2

    # The verb's module as this file imported it (box 4, test_the_machine_verb_is_loaded_by_its_test, walked here
    # so the boxes share one test): main([]) prints both tables, and an argument is refused as cli.Refused.
    assert machine_verb is not None, (
        "rudnik.verbs.machine did not import at this file's top"
    )
    assert machine_verb.main([]) == 0
    direct = tomllib.loads(capsys.readouterr().out)
    assert {"machine", "limits"} <= set(direct), direct
    with pytest.raises(cli.Refused):
        machine_verb.main(["x"])

    # Its main is `main(args: list[str]) -> int`, as the version verb's is: read from the verb's own source file.
    # Opening the .py (box 5) puts rudnik/verbs/machine.py in the gate's load records even when its .pyc is cached.
    source = ast.parse(Path(machine_verb.__file__).read_text(encoding="utf-8"))
    mains = [
        node
        for node in source.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    ]
    assert len(mains) == 1, mains
    params = mains[0].args.args
    assert len(params) == 1 and params[0].annotation is not None
    assert ast.unparse(params[0].annotation) == "list[str]"
    assert mains[0].returns is not None and ast.unparse(mains[0].returns) == "int"


def test_limits_follow_the_machines_of_the_design_table() -> None:
    detect = importlib.import_module("rudnik.detect")

    def row(
        cores: int, ram_gb: int, build_seats: int
    ) -> tuple[int, int, int, int, int]:
        limits = detect.limits(
            {"cores": cores, "ram_gb": ram_gb}, build_seats=build_seats
        )
        gate, build = limits["gate"], limits["build"]
        return (
            limits["slots"],
            gate["mem_gb"],
            gate["cpus"],
            build["mem_gb"],
            build["cpus"],
        )

    # slots, gate memory, gate cores, build memory, build cores: the three columns of the design's table.
    assert row(4, 8, 1) == (1, 2, 2, 4, 4)
    assert row(16, 64, 2) == (4, 16, 8, 8, 4)
    assert row(32, 128, 4) == (8, 16, 16, 8, 4)
    # One build seat caps the slots at 2 on the biggest box.
    assert row(32, 128, 1)[0] == 2
