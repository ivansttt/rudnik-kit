"""Spec 202: a plug-in whose distribution lives in a folder RUDNIK_PLUGINS_SKIP names is never asked, by any of the
core's four readers of entry points, which all read through one helper in rudnik/cli.py. tests/conftest.py names this
interpreter's site folders in it, so a plug-in installed in the venv never answers a walk, while a walk's own site folder
still does; kit.home carries it into every scratch environment.

The plug-ins are real distributions in two site folders, A and B, a module and a `<name>-0.1.dist-info` each."""

import os
import re
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

from rudnik import cli

SKIP = "RUDNIK_PLUGINS_SKIP"
LAUNCH = "import sys; from rudnik.cli import main; sys.exit(main(sys.argv[1:]))"
SIDES = ("a", "b")

MODULE = '''"""Say hello from site folder {side}."""


def main(args):
    print("hello from {side}")
    return 0


def tick(project_name):
    pass
'''


def _site(tmp: Path, side: str) -> Path:
    folder = (tmp / f"site-{side}").resolve()
    folder.mkdir()
    module = f"rudnik_skip_{side}_plugin"
    kit.package(
        folder,
        f"rudnik-skip-{side}",
        MODULE.format(side=side),
        {
            "rudnik.verbs": [f"hello-{side} = {module}"],
            "rudnik.ticks": [f"tick-{side} = {module}"],
        },
    )
    return folder


def _rudnik(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", LAUNCH, *args],
        env=env,
        cwd=env["HOME"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _listed(out: str) -> set[str]:
    return {line.split()[0] for line in out.splitlines() if line.split()}


def test_a_plug_in_in_a_skipped_folder_is_never_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_skip = os.environ.get(
        SKIP
    )  # the conftest's value, read before this walk sets its own
    site_a, site_b = (_site(tmp_path, side) for side in SIDES)
    python_path = os.pathsep.join(
        filter(
            None, [str(site_a), str(site_b), str(ROOT), os.environ.get("PYTHONPATH")]
        )
    )
    base = kit.home(tmp_path / "scratch") | {"PYTHONPATH": python_path}

    # A subprocess with A skipped: `rudnik` lists B's verb and not A's, and A's verb is an unknown one.
    skipped = base | {SKIP: str(site_a)}
    shown = _rudnik(skipped)
    assert shown.returncode == 0, shown
    listed = _listed(shown.stdout)
    assert "hello-a" not in listed, (
        f"a plug-in in a skipped folder is listed:\n{shown.stdout}"
    )
    assert "hello-b" in listed, shown.stdout
    asked = _rudnik(skipped, "hello-a")
    assert asked.returncode == cli.EXIT_REFUSED, asked
    assert "hello from a" not in asked.stdout, asked
    assert "no verb 'hello-a'" in asked.stderr, asked
    assert _rudnik(skipped, "hello-b").stdout.splitlines() == ["hello from b"]

    # With it empty, nothing is skipped: both are listed.
    shown = _rudnik(base | {SKIP: ""})
    assert shown.returncode == 0, shown
    assert {"hello-a", "hello-b"} <= _listed(shown.stdout), shown.stdout

    # In process, the ticks are read through the same skip: B's tick, not A's.
    for side in SIDES:
        monkeypatch.delitem(sys.modules, f"rudnik_skip_{side}_plugin", raising=False)
    monkeypatch.syspath_prepend(str(site_b))
    monkeypatch.syspath_prepend(str(site_a))
    monkeypatch.setenv(SKIP, str(site_a))
    ticks = {
        (cli.package(entry), entry.name) for entry in cli.plugins(cli.PLUGIN_TICKS)
    }
    assert ("rudnik-skip-b", "tick-b") in ticks, ticks
    assert ("rudnik-skip-a", "tick-a") not in ticks, ticks
    monkeypatch.setenv(SKIP, "")
    ticks = {
        (cli.package(entry), entry.name) for entry in cli.plugins(cli.PLUGIN_TICKS)
    }
    assert {("rudnik-skip-a", "tick-a"), ("rudnik-skip-b", "tick-b")} <= ticks, ticks

    # The conftest names this interpreter's purelib for the whole run, and kit.home carries that value over.
    assert run_skip, f"tests/conftest.py does not set {SKIP}"
    named = {Path(part).resolve() for part in run_skip.split(os.pathsep) if part}
    purelib = Path(sysconfig.get_paths()["purelib"]).resolve()
    assert purelib in named, (purelib, run_skip)
    monkeypatch.setenv(SKIP, run_skip)
    assert kit.home(tmp_path / "carried").get(SKIP) == run_skip

    # The core reads entry points in one place: the helper's one line in rudnik/cli.py.
    calls = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in sorted((ROOT / "rudnik").rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"entry_points\(", line)
    ]
    assert len(calls) == 1 and calls[0].startswith("rudnik/cli.py:"), calls


def test_a_skipped_folder_is_skipped_however_it_is_spelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site_a = _site(tmp_path, "a")
    (tmp_path / "link").symlink_to(site_a, target_is_directory=True)
    monkeypatch.delitem(sys.modules, "rudnik_skip_a_plugin", raising=False)
    monkeypatch.syspath_prepend(str(site_a))
    monkeypatch.chdir(tmp_path)

    def ticks() -> set[tuple[str, str]]:
        return {(cli.package(e), e.name) for e in cli.plugins(cli.PLUGIN_TICKS)}

    # A trailing slash, a relative path, a `..` and a symlink all name A's folder.
    for spelling in (
        f"{site_a}{os.sep}",
        "site-a",
        f"link{os.sep}..{os.sep}site-a",
        "link",
    ):
        monkeypatch.setenv(SKIP, spelling)
        assert ("rudnik-skip-a", "tick-a") not in ticks(), spelling

    # An empty part names no folder, not the working one: run from A itself, A still answers.
    monkeypatch.chdir(site_a)
    monkeypatch.setenv(SKIP, os.pathsep)
    assert ("rudnik-skip-a", "tick-a") in ticks()
