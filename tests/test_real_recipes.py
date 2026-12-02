"""The real suite's recipes (spec 040, spec 77), as the gate can walk them: `just real` runs tests/real/ with its own
bound, `just check` never runs it, named or not: it names what it left out in the kit's REFUSED line, says `just real` runs
it, and exits 1, the only exit on which the kit honours that line; the suite collects with no runtime.

A stub `python3` first on PATH notes each call (its bound and its arguments) and runs nothing (a `-c` line it hands the
real python), so no recipe here starts a test; only the collection runs the real python, with a PATH that holds no runtime."""

import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from rudnik import detect, reach

ROOT = Path(__file__).resolve().parents[1]
WALKS = {
    "tests/real/test_real.py::test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call",
    "tests/real/test_real.py::test_npm_and_python_dependencies_installed_with_the_network_are_there_for_a_check_without",
}
STUB = """#!/bin/sh
[ "$1" != -c ] || exec "$KIT_PYTHON" "$@"
{ echo "FLEET_UNIT_SECONDS=${FLEET_UNIT_SECONDS-unset}"; printf '%s\\n' "$@"; echo; } >> "$KIT_CALLS"
exit 0
"""
NAMING = (
    "FLEET_UNIT_SECONDS",
    "FLEET_ONLY",
    "RUDNIK_ONLY",
    "PYTEST_XDIST_AUTO_NUM_WORKERS",
    "RUDNIK_MACHINE_ROOT",
)


def _pytest(
    tmp: Path, recipe: str, status: int, **named: str
) -> tuple[list[tuple[str, list[str]]], str]:
    """Each `python3 -m pytest` the recipe makes, under the stub that passes: (its FLEET_UNIT_SECONDS, its arguments after
    `-m pytest`), at most one and none for a selection of real units alone; and what the recipe printed. The recipe exits status."""
    stub = tmp / "stub"
    stub.mkdir(exist_ok=True)
    _ = (stub / "python3").write_text(STUB, encoding="utf-8")
    (stub / "python3").chmod(0o755)
    calls = tmp / f"calls-{recipe}-{len(list(tmp.iterdir()))}"
    env = {k: v for k, v in os.environ.items() if k not in NAMING}
    env.update(
        named,
        KIT_CALLS=str(calls),
        KIT_PYTHON=sys.executable,
        PATH=os.pathsep.join([str(stub), os.environ.get("PATH", "")]),
    )
    done = subprocess.run(
        ["just", recipe],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == status, (recipe, named, done.stdout, done.stderr)
    runs = (
        [
            run.splitlines()
            for run in calls.read_text(encoding="utf-8").split("\n\n")
            if run.strip()
        ]
        if calls.exists()
        else []
    )
    found = [
        (bound.split("=", 1)[1], args[2:])
        for bound, *args in runs
        if args[:2] == ["-m", "pytest"]
    ]
    assert len(found) <= 1, (recipe, named, runs)
    return found, done.stdout + done.stderr


def _units(args: list[str]) -> list[str]:
    return [arg for arg in args if arg.startswith("tests")]


OMITTED = "FLEET_ONLY names no shard this tree can run:"


def _omission(output: str) -> list[list[str]]:
    """What check said it left out: for each line in the fleet's own words, the units it names as they were given (the kit
    matches them so), in its order; and for each other line saying `just real` runs them, an empty list."""
    said = []
    for line in output.splitlines():
        if OMITTED in line:
            said.append(line.split(OMITTED, 1)[1].split())
        elif "just real" in line:
            said.append([])
    return said


def _left_out(*units: str) -> list[list[str]]:
    """The two lines check prints when it leaves real units out: one naming them all, one saying `just real` runs them."""
    return sorted([list(units), []])


def _ignores_real(args: list[str]) -> bool:
    return any(arg.rstrip("/") == "--ignore=tests/real" for arg in args)


def test_just_real_runs_the_real_suite_and_check_leaves_it_out(tmp_path: Path) -> None:
    # `just real`: pytest on tests/real with its own bound, thirty minutes a test.
    [(bound, args)], _ = _pytest(tmp_path, "real", 0)
    assert bound == "1800", args
    assert [unit.rstrip("/") for unit in _units(args)] == ["tests/real"], args
    assert not [arg for arg in args if arg.startswith("--ignore")], args

    # `just check` with no unit named: everything but tests/real, at the conftest's 60, nothing to say, and green.
    [(bound, args)], said = _pytest(tmp_path, "check", 0)
    assert bound == "unset", args
    assert _ignores_real(args), args
    assert _omission(said) == [], said

    # Its workers: half the cores this process may run on, at least one (the affinity set, which OMP_NUM_THREADS does not
    # narrow), so each unit's loop, its children and its fakes have a core to run on; the gate's own share, when it names one.
    # A machine folder with no cgroup in it keeps this box's own cpu.max out (spec 351).
    machine = tmp_path / "machine"
    machine.mkdir()
    bare = {"RUDNIK_MACHINE_ROOT": str(machine)}
    half = str(max(1, len(os.sched_getaffinity(0)) // 2))
    for named, workers in (
        (bare, half),
        ({**bare, "OMP_NUM_THREADS": "1"}, half),
        ({**bare, "PYTEST_XDIST_AUTO_NUM_WORKERS": "3"}, "auto"),
        # No folder named: this box's own root, as detect counts its cores.
        ({}, str(max(1, detect.cores(Path("/")) // 2))),
    ):
        [(_, args)], _ = _pytest(tmp_path, "check", 0, **named)
        assert args[args.index("-n") + 1] == workers, (named, workers, args)

    # In a container its cgroup caps them (spec 351): half the fewer of the affinity set and cpu.max's quota over its period,
    # as rudnik's detect reads it, at least one; `max` is no cap.
    cgroup = machine / "sys" / "fs" / "cgroup"
    cgroup.mkdir(parents=True)
    affinity = len(os.sched_getaffinity(0))
    for limit, workers in (
        ("400000 100000\n", str(max(1, min(affinity, 4) // 2))),
        ("50000 100000\n", "1"),
        ("max 100000\n", half),
    ):
        _ = (cgroup / "cpu.max").write_text(limit, encoding="utf-8")
        [(_, args)], _ = _pytest(tmp_path, "check", 0, **bare)
        assert args[args.index("-n") + 1] == workers, (limit, workers, args)

    # Real units alone, under either name, as a directory, with a trailing slash or as a node: no pytest at all, no fallback to
    # the whole suite, two lines however many units (one naming them all in the order given, one saying `just real` runs them)
    # and exit 1, so the kit counts them not run instead of passed or dropped.
    node = min(WALKS)
    for named, left in (
        ({"FLEET_ONLY": "tests/real"}, ["tests/real"]),
        ({"RUDNIK_ONLY": "tests/real/"}, ["tests/real/"]),
        (
            {"FLEET_ONLY": f"tests/real/test_real.py {node}"},
            ["tests/real/test_real.py", node],
        ),
        ({"RUDNIK_ONLY": f"{node} tests/real/"}, [node, "tests/real/"]),
        # RUDNIK_ONLY comes before FLEET_ONLY: its real units are all there is, FLEET_ONLY is not run instead.
        (
            {
                "RUDNIK_ONLY": f"tests/real/test_real.py {node}",
                "FLEET_ONLY": "tests/test_spec.py",
            },
            ["tests/real/test_real.py", node],
        ),
    ):
        runs, said = _pytest(tmp_path, "check", 1, **named)
        assert runs == [], (named, runs)
        assert sorted(_omission(said)) == _left_out(*left), (named, said)

    # A mixed selection: the ordinary units alone, in the order named, still with the ignore, the same two lines once, and exit 1
    # though the ordinary units passed: the kit drops the refused units and runs again only what did not pass.
    # tests/test_real_recipes.py is ordinary: only paths under tests/real are left out.
    ordinary = [
        "tests/test_spec.py",
        "tests/test_real_recipes.py",
        "tests/test_sandbox.py::test_x",
    ]
    for variable in ("FLEET_ONLY", "RUDNIK_ONLY"):
        mixed = [ordinary[0], node, ordinary[1], "tests/real/", ordinary[2]]
        [(bound, args)], said = _pytest(
            tmp_path, "check", 1, **{variable: " ".join(mixed)}
        )
        assert bound == "unset", (variable, args)
        assert _units(args) == ordinary, (variable, args)
        assert _ignores_real(args), (variable, args)
        assert sorted(_omission(said)) == _left_out(node, "tests/real/"), (
            variable,
            said,
        )

    # Ordinary units alone, under either name, run in the order named, with the ignore and nothing to say, and are green as
    # on main. RUDNIK_ONLY's ordinary units win over FLEET_ONLY's real one, which is not run and not reported.
    for named in (
        {"FLEET_ONLY": " ".join(ordinary)},
        {"RUDNIK_ONLY": " ".join(ordinary)},
        {"RUDNIK_ONLY": " ".join(ordinary), "FLEET_ONLY": "tests/real"},
    ):
        [(bound, args)], said = _pytest(tmp_path, "check", 0, **named)
        assert bound == "unset", (named, args)
        assert _units(args) == ordinary, (named, args)
        assert _ignores_real(args), (named, args)
        assert _omission(said) == [], (named, said)

    # Naming `tests` keeps the ignore, so it cannot collect a real test; nothing named is real, so nothing to say.
    [(bound, args)], said = _pytest(tmp_path, "check", 0, FLEET_ONLY="tests")
    assert bound == "unset", args
    assert _units(args) == ["tests"], args
    assert _ignores_real(args), args
    assert _omission(said) == [], said

    # The real suite collects anywhere: exactly its two walks, with no runtime on PATH.
    empty = tmp_path / "no-runtime"
    empty.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in NAMING}
    env["PATH"] = str(empty)
    listed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/real/test_real.py",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert listed.returncode == 0, listed.stdout + listed.stderr
    ids = [line.strip() for line in listed.stdout.splitlines() if "::" in line]
    assert sorted(ids) == sorted(WALKS), listed.stdout

    # What the gate can prove of a suite it never runs (spec 233): the real kit's scripted vendors each name a host that
    # `reach.hosts` keeps, so doctor's `_hosts` proof passes them. tests/real/kit.py loads under its own name, not tests/kit.py's.
    found = importlib.util.spec_from_file_location(
        "real_kit", ROOT / "tests" / "real" / "kit.py"
    )
    assert found is not None and found.loader is not None
    real_kit = importlib.util.module_from_spec(found)
    found.loader.exec_module(real_kit)
    for name in ("one", "two"):
        table = real_kit._vendor(name, f"kit-{name}", name == "one", "true", {})  # pyright: ignore[reportAny]
        assert reach.hosts({name: table}, name) == [f"{name}.example.com"], (
            name,
            table,
        )


DEPENDENCY_WALK = "tests/real/test_real.py::test_npm_and_python_dependencies_installed_with_the_network_are_there_for_a_check_without"
# A runtime that answers nothing, noting each call in a file it names itself: the kit hands rudnik no variable of the host's.
REFUSING = """#!/bin/sh
printf '%s\\n' "$*" >> {asked}
echo "no runtime here" >&2
exit 125
"""


def _faulty_check(
    *, whole: bool = False, tell: bool = True, times: int = 1, status: int = 1
) -> str:
    """A check recipe that leaves the real units out as spec 77 says, but for one fault: a real-only selection runs the whole
    suite, the `just real` line is missing, the ordinary units run more than once, or the refusal exits other than 1."""
    ordinary = "[[ ${#run[@]} -gt 0 ]] || " + ("true" if whole else "continue")
    lines = [
        "check:",
        "    #!/usr/bin/env bash",
        "    set -euo pipefail -f",
        "    units=(${RUDNIK_ONLY:-${FLEET_ONLY:-}})",
        "    run=(); real=()",
        '    for unit in "${units[@]}"; do case $unit in tests/real*) real+=("$unit") ;; *) run+=("$unit") ;; esac; done',
        '    if [[ ${#real[@]} -eq 0 ]]; then exec python3 -m pytest -x -q --ignore=tests/real "${run[@]}"; fi',
        '    echo "FLEET_ONLY names no shard this tree can run: ${real[*]}"',
        *(
            ["    echo 'check leaves tests/real out: `just real` runs it'"]
            if tell
            else []
        ),
        f"    for _ in {' '.join(['x'] * times)}; do",
        f"        {ordinary}",
        '        python3 -m pytest -x -q --ignore=tests/real "${run[@]}" || true',
        "    done",
        f"    exit {status}",
        "",
    ]
    return "\n".join(lines)


def _walk(tmp: Path, root: Path) -> tuple[subprocess.CompletedProcess[str], str]:
    """The dependency walk run from root as `just real` runs it, with a fresh home, on a box whose podman and docker refuse
    every call; and what the walk asked of them, in order (nothing when it stopped before it reached a runtime)."""
    run = tmp / f"walk-{len(list(tmp.iterdir()))}"
    (run / "bin").mkdir(parents=True)
    asked = run / "asked"
    for name in ("podman", "docker"):
        _ = (run / "bin" / name).write_text(
            REFUSING.format(asked=shlex.quote(str(asked))), encoding="utf-8"
        )
        (run / "bin" / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in (*NAMING, "PYTEST_ADDOPTS")}
    env.update(
        HOME=str(run / "home"),
        XDG_CACHE_HOME=str(run / "cache"),
        FLEET_UNIT_SECONDS="1800",
        PATH=os.pathsep.join([str(run / "bin"), os.environ.get("PATH", "")]),
    )
    (run / "home").mkdir()
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-x",
            "-q",
            "-p",
            "no:cacheprovider",
            DEPENDENCY_WALK,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    return done, asked.read_text(encoding="utf-8") if asked.exists() else ""


def test_the_dependency_walk_probes_check_as_it_now_refuses_and_still_fails_with_no_runtime(
    tmp_path: Path,
) -> None:
    # The walk's own recipe probes, on this tree's `just check`: real-only and mixed both exit 1, and the walk takes that as
    # right, so it goes past them to its first runtime call (no runtime is asked anything before); with none there it fails.
    done, asked = _walk(tmp_path, ROOT)
    said = done.stdout[-4000:] + done.stderr[-2000:]
    assert asked, (
        "the walk stopped before it reached a runtime: its probes refuse this tree's check",
        said,
    )
    assert done.returncode == 1, ("a missing runtime is not a pass", said)
    assert "1 failed" in done.stdout, said

    # The same walk on a copy of the tree whose check has one fault: its probes stop it before it reaches a runtime.
    tree = tmp_path / "tree"
    (tree / "tests").mkdir(parents=True)
    _ = shutil.copytree(
        ROOT / "tests" / "real",
        tree / "tests" / "real",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    _ = shutil.copy(ROOT / "tests" / "conftest.py", tree / "tests" / "conftest.py")
    for name in ("rudnik", "pyproject.toml"):
        (tree / name).symlink_to(ROOT / name)
    faults = {
        # Real units alone run the whole suite, with the ignore: the recorder's log grows though the lines and exit are right.
        "real-only runs the whole suite": _faulty_check(whole=True),
        "no `just real` line": _faulty_check(tell=False),
        "the ordinary unit runs twice": _faulty_check(times=2),
        "the refusal exits 0": _faulty_check(status=0),
    }
    for fault, recipe in faults.items():
        _ = (tree / "justfile").write_text(recipe, encoding="utf-8")
        done, asked = _walk(tmp_path, tree)
        said = done.stdout[-4000:] + done.stderr[-2000:]
        assert done.returncode == 1, (fault, said)
        assert not asked, (
            fault,
            "the walk's probes let this check through",
            asked,
            said,
        )
