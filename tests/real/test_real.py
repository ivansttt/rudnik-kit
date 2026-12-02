"""The real path, proven in real containers (spec 040): `just real` runs these with the box's podman or docker and the
network, and a box with no runtime fails them. `just check` always leaves them out: when a selection names them it names them,
says `just real` runs them, runs only the ordinary units and exits 1. The kit's own gate has neither.

The models are scripted (tests/real/kit.py); the image, the sandboxes, the credentials' homes, git and the loop are the
shipped ones."""

import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import (
    build,
    call,
    children,
    conf,
    creds,
    feature,
    gate,
    mounts,
    order,
    project,
    sandbox,
    seats,
)

LANDING_SECONDS = 600
STALL_SECONDS = 180
BUILD_SECONDS = 1500
LOGIN = "~/.one/login.json"
STALL_SPEC = """# The builder stalls

## Size: ~10 lines

## What
The kit's builder never answers a spec that holds the word stall.

## Acceptance
- [ ] `test_stall` passes.

## Files
- stall.txt
- tests/test_stall.py
"""

REQUIREMENTS = "six==1.16.0\n"
CHECK_ONLY = 'check = "python3 check.py"\n'
LOCK = {
    "name": "kit-deps",
    "version": "1.0.0",
    "lockfileVersion": 3,
    "requires": True,
    "packages": {
        "": {
            "name": "kit-deps",
            "version": "1.0.0",
            "dependencies": {"is-number": "7.0.0"},
        },
        "node_modules/is-number": {
            "version": "7.0.0",
            "resolved": "https://registry.npmjs.org/is-number/-/is-number-7.0.0.tgz",
            "integrity": "sha512-41Cifkg6e8TylSpdtTpeLVMqvSBEVzTttHvERD741+pnZ8ANv0004MRL43QKPDlK9cGvNp6NZWZUBlbGXYxxng==",
            "license": "MIT",
            "engines": {"node": ">=0.12.0"},
        },
    },
}
CHECK = """\"\"\"The kit's check: both packages are here, and neither registry can be reached.\"\"\"

import socket
import subprocess
import sys

import six

subprocess.run(["node", "-e", "require('is-number')"], check=True)
for host in ("registry.npmjs.org", "pypi.org", "files.pythonhosted.org"):
    try:
        socket.create_connection((host, 443), timeout=5).close()
    except OSError:
        continue
    print("the check reached", host)
    sys.exit(1)
print("six", six.__version__, "and is-number are here, and no registry is")
"""
PROJECT = {
    "package.json": json.dumps(
        {
            "name": "kit-deps",
            "version": "1.0.0",
            "private": True,
            "dependencies": {"is-number": "7.0.0"},
        }
    ),
    "package-lock.json": json.dumps(LOCK, indent=2),
    "requirements.txt": REQUIREMENTS,
    "check.py": CHECK,
    project.SETTINGS: CHECK_ONLY
    + 'setup = "npm ci && pip install -r requirements.txt"\n',
}
IMPORTS = "import six, subprocess; subprocess.run(['node', '-e', \"require('is-number')\"], check=True)"


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _logins_in(homes: Path) -> list[Path]:
    return [p for p in homes.rglob("login.json") if p.parent.name == ".one"]


def _login_paths() -> list[str]:
    """Every `~/` path a vendor names as a login."""
    paths: list[str] = []
    for row in seats.table().values():
        login = row.get("login") if conf.is_table(row) else None
        if conf.is_table(login):
            paths += [
                w for f in ("path", "refused") if isinstance(w := login.get(f), str)
            ]
    return paths


def _has_child(f: feature.Feature) -> bool:
    try:
        child = f.status.get("child")
    except (OSError, ValueError):
        return False
    return conf.is_table(child) and "pid" in child


def _log(f: feature.Feature, name: str = gate.LOG) -> str:
    return "\n".join(_lines(f.work / name)[-40:])


def _files(folder: Path) -> set[tuple[int, int]]:
    return {
        (s.st_dev, s.st_ino)
        for p in folder.rglob("*")
        if p.is_file() and not p.is_symlink()
        for s in [p.stat()]
    }


def _added(box: kit.Kit, files: dict[str, str]) -> tuple[feature.Feature, Path]:
    """A project of files, added, with a feature whose branch is an empty commit on its main; and its remote."""
    bare = box.remote(files)
    done = box.rudnik("add", str(bare), "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    name = bare.name.removesuffix(".git")
    project.fetch(name)
    main = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, "001-deps", main, order.claim())
    empty = box.git(
        "-C",
        str(f.repo),
        "commit-tree",
        f"{main}^{{tree}}",
        "-p",
        main,
        "-m",
        "nothing",
    ).strip()
    _ = box.git("-C", str(f.repo), "update-ref", f"refs/heads/{f.spec}", empty)
    return f, bare


def test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with kit.Kit() as box:
        box.use(monkeypatch)
        done = box.rudnik("init", "--yes")
        assert done.returncode == 0, done.stdout + done.stderr

        # The default image, built from its base; the doctor passes on it.
        done = box.rudnik("image", timeout=BUILD_SECONDS)
        assert done.returncode == 0, done.stdout + done.stderr
        found = conf.found()
        tag = found.get("image")
        assert (
            isinstance(tag, str) and found.get("image_from") == mounts.DEFAULT_BASE
        ), found
        image = box.image_id(tag)
        done = box.rudnik("doctor", timeout=900)
        assert "PASS" in done.stdout.splitlines(), done.stdout + done.stderr

        # The demo, ticked until its plan line is: `one` cuts and builds it, `two` reviews it, it lands. The gate's
        # log is kept by a second name the moment it is there, so the landing that removes the feature cannot take it.
        done = box.rudnik("demo", str(box.root / "demo"))
        assert done.returncode == 0, done.stdout + done.stderr
        bare = box.root / "demo" / "rudnik-demo.git"
        kept = box.root / "gate.log"
        stop = threading.Event()

        def keep() -> None:
            while not stop.wait(0.1):
                for log in box.state.glob(f"rudnik-demo/features/*/work/{gate.LOG}"):
                    if not kept.exists():
                        with contextlib.suppress(OSError):
                            os.link(log, kept)

        keeper = threading.Thread(target=keep, daemon=True)
        keeper.start()
        deadline = time.monotonic() + LANDING_SECONDS
        try:
            while not any(
                line.startswith("- [x] ")
                for line in box.show(bare, "main:PLAN.md").splitlines()
            ):
                assert time.monotonic() < deadline, box.story()
                box.tick()
                time.sleep(1)
        finally:
            stop.set()
            keeper.join()

        messages = [
            m.strip()
            for m in box.git(
                "--git-dir", str(bare), "log", "--format=%B%x00", "main"
            ).split("\0")
        ]
        lands = [m for m in messages if m.startswith("Land ")]
        assert len(lands) == 1, messages
        assert re.findall(r"^Built-By: (.*)$", lands[0], re.MULTILINE) == [
            "one-model"
        ], lands
        assert re.findall(r"^Reviewed-By: (.*)$", lands[0], re.MULTILINE) == [
            "two-model"
        ], lands
        assert "--top" in box.show(bare, "main:words.py")
        # The word reached the test file only through `one`'s home in its container.
        assert (
            f"# seen {box.word}"
            in box.show(bare, "main:tests/test_words_top.py").splitlines()
        )

        # The demo's own check ran in the default image, in a container the runtime reports has no network.
        assert re.search(
            r"^OK\b",
            kept.read_text(encoding="utf-8") if kept.exists() else "",
            re.MULTILINE,
        ), box.story()
        checks = sorted(box.inspected.glob("*.json"))
        assert checks, "the runtime was never asked about the check's container"
        for path in checks:
            seen = kit.first(path.read_text(encoding="utf-8"))
            host = seen.get("HostConfig")
            network = host.get("NetworkMode") if conf.is_table(host) else None
            assert network == "none", (path.name, host)
            assert str(seen.get("Image")).removeprefix("sha256:") == image, (
                path.name,
                seen.get("Image"),
                image,
            )
        no_pytest = 'python3 -c "import json" || exit 9; command -v pytest && exit 0; python3 -c "import pytest" 2>/dev/null && exit 0; exit 1'
        probe = box.runtime(
            "run", "--rm", "--network", "none", tag, "sh", "-c", no_pytest
        )
        assert probe.returncode == 1, (
            "the default image holds pytest, or no python3",
            probe.stdout,
            probe.stderr,
        )

        # Nothing outlives the landing: no container, no login under the state; the user's own login as it was.
        assert box.containers() == []
        logins = _login_paths()
        assert LOGIN in logins, logins
        assert box.logins_under_state(logins) == []
        assert box.login.read_bytes() == box.login_bytes

        # A call cut off by its clock: nothing of it runs once attempt returns, and its home keeps no login.
        tree, homes = box.state / "stall" / "tree", box.state / "stall" / "homes"
        tree.mkdir(parents=True)
        homes.mkdir()
        row = seats.table()["one"]
        assert conf.is_table(row)
        got = call.attempt(
            "one",
            row,
            "one-model",
            "stall",
            cwd=tree,
            timeout=5,
            box=creds.box(tree, "build", homes, "build"),
        )
        assert got.state == "timeout", got
        assert box.containers() == []
        alive = _lines(tree / "alive")
        assert alive and set(alive) == {box.word}, alive
        time.sleep(3)
        assert len(_lines(tree / "alive")) == len(alive)
        assert _logins_in(homes) == []

        # A builder that never answers, its child started by a tick, ended by children.end: nothing of it goes on.
        named: list[str] = []

        def stall(read: Callable[[str], str | None]) -> dict[str, str]:
            lines = order.Order(read(order.ORDER) or "")
            named.append(lines.add("stall"))
            return {order.ORDER: lines.text(), f"specs/{named[-1]}.md": STALL_SPEC}

        box.push(bare, stall, "a spec whose builder never answers")
        f = feature.Feature("rudnik-demo", named[-1])
        deadline = time.monotonic() + STALL_SECONDS
        while True:
            assert time.monotonic() < deadline, (
                "the stalled builder was never seen running",
                box.story(),
            )
            if not _has_child(f):
                box.tick()
            before = len(_lines(f.tree / "alive"))
            time.sleep(1)
            if (
                before
                and len(_lines(f.tree / "alive")) > before
                and box.running_on(f.tree)
            ):
                break
        children.end(f, f.status.get("child"))
        assert box.containers() == []
        count = len(_lines(f.tree / "alive"))
        time.sleep(3)
        assert len(_lines(f.tree / "alive")) == count
        assert _logins_in(f.homes) == []


def test_npm_and_python_dependencies_installed_with_the_network_are_there_for_a_check_without(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `just real` gives this suite its own bound. `just check` keeps 60, never hands pytest a unit under tests/real/, names
    # the real units a selection holds, says `just real` runs them and exits 1 (spec 77).
    assert os.environ.get("FLEET_UNIT_SECONDS") == "1800", (
        "`just real` runs this suite with FLEET_UNIT_SECONDS=1800"
    )
    with kit.Kit() as box:
        door, caught = box.python_door()
        refusal = "FLEET_ONLY names no shard this tree can run: tests/real/test_real.py"
        for only, ordinary in (
            ("tests/real/test_real.py", []),
            ("tests/real/test_real.py tests/test_cli.py", [["tests/test_cli.py"]]),
        ):
            before = caught.read_text(encoding="utf-8") if caught.exists() else ""
            env = {
                k: v
                for k, v in box.host.items()
                if k not in ("FLEET_UNIT_SECONDS", "RUDNIK_ONLY")
            }
            env.update(
                FLEET_ONLY=only,
                PATH=os.pathsep.join([str(door), box.host.get("PATH", "")]),
            )
            done = subprocess.run(
                ["just", "check"],
                cwd=kit.ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            said = (only, done.stdout + done.stderr)
            # The refusal: the kit reads its line only on exit 1, though the recording python3 exits 0.
            assert done.returncode == 1, said
            lines = done.stdout.splitlines()
            assert lines.count(refusal) == 1, said
            assert sum("`just real`" in line for line in lines) == 1, said
            after = caught.read_text(encoding="utf-8") if caught.exists() else ""
            assert after.startswith(before), (only, before, after)
            # Real units alone invoke no pytest, not even an empty selection that would run the whole suite.
            runs = [
                run.splitlines()
                for run in after[len(before) :].split("\n\n")
                if run.strip()
            ]
            units = [
                [arg for arg in args if arg.startswith("tests")] for _, *args in runs
            ]
            assert units == ordinary, (only, runs)
            for bound, *args in runs:
                assert bound in ("FLEET_UNIT_SECONDS=", "FLEET_UNIT_SECONDS=60"), (
                    bound,
                    args,
                )
                given = " ".join(args)
                assert re.search(r"--ignore[= ]tests/real/?( |$)", given), args
                assert not re.search(
                    r"(^| )tests/real", re.sub(r"--ignore[= ]tests/real/?", "", given)
                ), args

        box.use(monkeypatch)
        for args in (("init", "--yes"), ("image",)):
            done = box.rudnik(*args, timeout=BUILD_SECONDS)
            assert done.returncode == 0, done.stdout + done.stderr

        # The gate sets up with the network and checks without it; its download cache is kept.
        with_setup, bare = _added(box, PROJECT)
        line, _ = gate.run(with_setup)
        assert line == "green", (line, _log(with_setup), _log(with_setup, "setup.log"))
        pip = with_setup.deps / "gate" / "pip"
        first = {p.relative_to(pip) for p in pip.rglob("*") if p.is_file()}
        assert first, "the gate's setup downloaded nothing into deps/gate/pip"

        # With no setup the packages are not there: the image does not hold them by accident.
        without, _ = _added(box, {**PROJECT, project.SETTINGS: CHECK_ONLY})
        line, _ = gate.run(without)
        assert line.split(" ", 1)[0] == "red", (line, _log(without))

        # The builder's tree is set up into its own deps, which share no file with the gate's.
        build.give(with_setup)
        assert (
            build.setup(with_setup, with_setup.tree, with_setup.deps / "build") is None
        ), _log(with_setup, "setup.log")
        imports = sandbox.run(
            ["python3", "-c", IMPORTS],
            with_setup.tree,
            "build",
            timeout=300,
            log=with_setup.work / "imports.log",
            deps=with_setup.deps / "build",
        )
        assert imports == 0, _log(with_setup, "imports.log")
        built, gated = (
            _files(with_setup.deps / "build"),
            _files(with_setup.deps / "gate"),
        )
        assert built and gated and not built & gated

        # What the first gate installed is gone by the next: main drops six and the check is red; with six back, green.
        box.push(bare, lambda _read: {"requirements.txt": ""}, "main drops six")
        line, _ = gate.run(with_setup)
        assert line.split(" ", 1)[0] == "red", (line, _log(with_setup))
        box.push(bare, lambda _read: {"requirements.txt": REQUIREMENTS}, "six is back")
        line, _ = gate.run(with_setup)
        assert line == "green", (line, _log(with_setup))
        assert first <= {p.relative_to(pip) for p in pip.rglob("*") if p.is_file()}
