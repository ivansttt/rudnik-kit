"""Configuration is what was found and what you set: two files in the user's home, one lock, one TOML writer."""

import importlib
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

# One process: take the lock on argv[1], read the number there, wait so a race would show, write it back one higher.
BUMP = """
import sys, time
from pathlib import Path
from rudnik import conf
path = Path(sys.argv[1])
with conf.locked(path):
    number = int(path.read_text())
    time.sleep(0.05)
    path.write_text(str(number + 1))
"""

# One process: take the lock on argv[1], say so in argv[2], then hold it until killed.
HOLD = """
import sys, time
from pathlib import Path
from rudnik import conf
with conf.locked(Path(sys.argv[1])):
    Path(sys.argv[2]).write_text("in")
    time.sleep(600)
"""


def test_what_you_set_wins_over_what_was_found_and_a_broken_file_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kit = importlib.import_module("kit")
    env = kit.home(tmp_path)
    for name in ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")

    # `rudnik config` before `rudnik init`: nothing is set, it says so, and no bare `yours:` line ends it.
    capsys.readouterr()
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    assert "nothing set yet" in out, out
    assert not [
        line for line in out.splitlines() if line.strip().startswith("yours:")
    ], out

    # write_found(d) then load() gives d back, and found.toml is the user's alone (600).
    found = {"limits": {"slots": 4, "gate": {"cpus": 8}}, "machine": {"cores": 16}}
    conf.write_found(found)
    assert conf.load() == found
    homes = (Path(env["RUDNIK_CONFIG"]), Path(env["RUDNIK_STATE"]))
    found_files = [
        p for home in homes if home.exists() for p in home.rglob("found.toml")
    ]
    assert len(found_files) == 1, found_files
    found_toml = found_files[0]
    assert stat.S_IMODE(found_toml.stat().st_mode) == 0o600, oct(
        found_toml.stat().st_mode
    )
    found_bytes = found_toml.read_bytes()

    # config.toml sets one key: it wins, the tables merge around it, and found.toml is not rewritten.
    config_toml = conf.config_dir() / "config.toml"
    config_toml.write_text("[limits]\nslots = 2\n", encoding="utf-8")
    effective = conf.load()
    assert effective["limits"]["slots"] == 2, effective
    assert effective["limits"]["gate"]["cpus"] == 8, effective
    assert effective["machine"]["cores"] == 16, effective
    assert found_toml.read_bytes() == found_bytes

    # `rudnik config` names both files and ends by naming what is yours.
    capsys.readouterr()
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    assert str(found_toml) in out, out
    assert str(config_toml) in out, out
    lines = [line for line in out.splitlines() if line.strip()]
    assert lines[-1].strip() == "yours: limits.slots", out

    # dump writes TOML or refuses: a value TOML has no word for is a TypeError.
    with pytest.raises(TypeError):
        conf.dump({"a": object()})

    # Eight processes bump one number inside locked(path): none of the bumps is lost.
    run_env = {
        **env,
        "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")])),
    }
    counter = conf.state_dir() / "counter"
    counter.write_text("0")
    bumps = [
        subprocess.Popen(
            [sys.executable, "-c", BUMP, str(counter)],
            env=run_env,
            cwd=tmp_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(8)
    ]
    for bump in bumps:
        _, err = bump.communicate(timeout=30)
        assert bump.returncode == 0, err.decode()
    assert counter.read_text().strip() == "8"

    # A process killed while it holds the lock does not block the next one.
    inside = tmp_path / "inside"
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(counter), str(inside)],
        env=run_env,
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 20
        while not inside.exists():
            assert holder.poll() is None, holder.communicate()[1].decode()
            assert time.monotonic() < deadline, "the holder never took the lock"
            time.sleep(0.02)
    finally:
        holder.send_signal(signal.SIGKILL)
        holder.wait(timeout=10)
    after = subprocess.run(
        [sys.executable, "-c", BUMP, str(counter)],
        env=run_env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert after.returncode == 0, after.stderr
    assert counter.read_text().strip() == "9"

    # A config.toml that is not TOML: `rudnik config` exits 2 with one line that names the file.
    config_toml.write_text("[limits\nslots = \n", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["config"]) == 2
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and "config.toml" in err[0], err


# Lines pyproject.toml and rudnik/verbs/config.py had when spec 162's build started.
PYPROJECT_LINES_BEFORE = 41
CONFIG_VERB_LINES_BEFORE = 15
REPOSITORY = "https://github.com/ivansttt/rudnik-kit"
CLASSIFIERS = {
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Intended Audience :: Developers",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Topic :: Software Development :: Build Tools",
}


def test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout() -> (
    None
):
    # The package page: pyproject.toml names the repository and its issues, the words a search finds and the
    # classifiers; hatchling writes [project.urls] Repository into the wheel's METADATA as `Project-URL: Repository, ...`.
    pyproject = ROOT / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    urls = project["project"].get("urls", {})
    assert urls.get("Repository") == REPOSITORY, urls
    assert urls.get("Issues") == f"{REPOSITORY}/issues", urls
    keywords = set(project["project"].get("keywords", []))
    assert {"llm", "coding-agents", "ci", "git"} <= keywords, keywords
    classifiers = set(project["project"].get("classifiers", []))
    assert CLASSIFIERS <= classifiers, classifiers
    lint = project.get("tool", {}).get("ruff", {}).get("lint", {})
    assert "per-file-ignores" not in lint, lint

    # A contributor's first ruff run, with the ruff the sandbox has, is green on code they did not touch.
    ruff = shutil.which("ruff")
    assert ruff, "no ruff on PATH"
    for args in (
        ["check", "--no-cache", "."],
        ["format", "--no-cache", "--check", "."],
    ):
        done = subprocess.run(
            [ruff, *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=50,
        )
        assert done.returncode == 0, (args, done.stdout, done.stderr)

    # Formatting joined no split credential-shaped literal: the repository still passes its own privacy check.
    done = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "privacy.py")],
        cwd=ROOT,
        env=dict(os.environ),
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )
    assert done.returncode == 0, done.stdout + done.stderr

    # Bounded growth.
    pyproject_lines = len(pyproject.read_text(encoding="utf-8").splitlines())
    assert pyproject_lines <= PYPROJECT_LINES_BEFORE + 6, pyproject_lines
    verb = ROOT / "rudnik" / "verbs" / "config.py"
    verb_lines = len(verb.read_text(encoding="utf-8").splitlines())
    assert verb_lines <= CONFIG_VERB_LINES_BEFORE + 3, verb_lines


def test_specs_stay_out_of_ruff() -> None:
    # Specs are prose whose fences are never run: no ruff version formats or lints them.
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ruff = pyproject.get("tool", {}).get("ruff", {})
    assert "specs" in ruff.get("extend-exclude", []), ruff
