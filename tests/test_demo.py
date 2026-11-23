"""`rudnik demo` makes a project with one feature to land: a bare remote beside it, added, its check the standard library's."""

import importlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import cli, conf, feature, project, sandbox

CHECK = "python3 -m unittest discover -s tests -q"
NINE = [
    ".claude/skills/rudnik-plan/SKILL.md",
    ".claude/skills/rudnik-spec/SKILL.md",
    ".rudnik.toml",
    "AGENTS.md",
    "PLAN.md",
    "README.md",
    "specs/ORDER.md",
    "tests/test_words.py",
    "words.py",
]
SPEC = "001-words-top"
CLAIM = "0a1b2c3d"
IDENTITY = "rudnik <rudnik@localhost>"
FAKE_MODELS = ("claude", "codex")


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _as_home(env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """env becomes this process's whole git, rudnik and identity environment."""
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")) or name == "EMAIL":
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def _demo(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, *args: str
) -> tuple[int, str]:
    """`rudnik demo <args>` in this process with nothing on stdin; its exit and everything it printed."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["demo", *args])
    said = capsys.readouterr()
    return code, said.out + said.err


def _files(folder: Path) -> dict[str, bytes | str]:
    """Every entry under folder, a file by its bytes, a link by its target, a folder by its mode."""
    seen: dict[str, bytes | str] = {}
    for entry in sorted(folder.rglob("*")):
        name = str(entry.relative_to(folder))
        if entry.is_symlink():
            seen[name] = "link " + os.readlink(entry)
        elif entry.is_dir():
            seen[name] = f"dir {entry.stat().st_mode:o}"
        else:
            seen[name] = entry.read_bytes()
    return seen


def _main_files(env: dict[str, str], bare: Path) -> dict[str, str]:
    names = _git(
        env, "--git-dir", str(bare), "ls-tree", "-r", "--name-only", "main"
    ).splitlines()
    return {
        name: _git(env, "--git-dir", str(bare), "show", f"main:{name}")
        for name in names
    }


def _no_pytest_python(tmp: Path) -> Path:
    """A folder holding sh and a python3 that sees no site-packages, so it cannot import pytest; nothing else."""
    folder = tmp / "no-pytest-bin"
    folder.mkdir()
    shell = shutil.which("sh")
    assert shell, "sh is on PATH"
    (folder / "sh").symlink_to(shell)
    python = folder / "python3"
    python.write_text(
        f'#!{shell}\nexec "{os.path.realpath(sys.executable)}" -S "$@"\n',
        encoding="utf-8",
    )
    python.chmod(0o755)
    assert shutil.which("pytest", path=str(folder)) is None
    tried = subprocess.run(
        [str(python), "-c", "import pytest"],
        env={"PATH": str(folder)},
        capture_output=True,
        check=False,
    )
    assert tried.returncode != 0, "the check's python must not import pytest"
    return folder


def _model_calls(tmp: Path) -> list[list[str]]:
    """Every call a fake model took but a `--version` probe, by its arguments."""
    calls = tmp / "calls"
    argvs = sorted(calls.rglob("*.argv")) if calls.exists() else []
    taken = [path.read_text(encoding="utf-8").splitlines() for path in argvs]
    return [argv for argv in taken if argv != ["--version"]]


def test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = kit.home(tmp_path)
    _as_home(env, monkeypatch)
    for name in FAKE_MODELS:
        _ = kit.model(tmp_path, name)
    conf.config_dir().mkdir(parents=True, exist_ok=True)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    folder = tmp_path / "d"
    bare = folder / "rudnik-demo.git"

    code, said = _demo(capsys, monkeypatch, str(folder))
    assert code == 0, said

    # Added as `rudnik-demo`, not as git's remote name; the standard library's check, no setup.
    assert "rudnik-demo" in project.projects() and "origin" not in project.projects()
    settings = project.settings("rudnik-demo")
    assert settings["check"] == CHECK, settings
    assert "setup" not in settings, settings

    # The bare remote's main holds the nine files; the plan has one open line; no file names pytest.
    files = _main_files(env, bare)
    assert sorted(files) == NINE, sorted(files)
    open_lines = [
        line
        for line in files["PLAN.md"].splitlines()
        if line.lstrip().startswith("- [ ]")
    ]
    assert len(open_lines) == 1 and "--top" in open_lines[0], files["PLAN.md"]
    assert "next 1" in files["specs/ORDER.md"].splitlines(), files["specs/ORDER.md"]
    assert "`rudnik-demo.git`" in files["README.md"], files["README.md"]
    for name, text in files.items():
        assert "pytest" not in text.lower(), (name, text)
    main_sha = project.git("rudnik-demo", "rev-parse", "origin/main").stdout.strip()
    assert main_sha == _git(env, "--git-dir", str(bare), "rev-parse", "main")

    # A feature started at main with an empty commit on its branch: the gate runs the check with no pytest anywhere.
    f = feature.start("rudnik-demo", SPEC, main_sha, CLAIM)
    hand = kit.clone(bare, tmp_path / "hand", env)
    _ = _git(env, "-C", str(hand), "commit", "-q", "--allow-empty", "-m", "nothing")
    head = _git(env, "-C", str(hand), "rev-parse", "HEAD")
    _ = _git(
        env, "-C", str(hand), "push", "-q", str(f.repo), f"{head}:refs/heads/{SPEC}"
    )
    bin_dir = _no_pytest_python(tmp_path)
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    real_spawn = sandbox._spawn  # pyright: ignore[reportPrivateUsage]
    spawned: list[list[str]] = []

    def spawn(
        line: list[str],
        cwd: Path | None,
        env: dict[str, str],
        timeout: float,
        log: Path,
    ) -> int:
        spawned.append(line)
        return real_spawn(line, cwd, {**env, "PATH": str(bin_dir)}, timeout, log)

    monkeypatch.setattr(sandbox, "_spawn", spawn)
    gate = importlib.import_module("rudnik.gate")
    line, record = gate.run(f)
    log = Path(f.work) / gate.LOG
    assert line == "green", (
        line,
        log.read_text(encoding="utf-8") if log.exists() else "",
    )
    assert record["verdict"] == "green", record
    assert any(CHECK in " ".join(cmd) for cmd in spawned), spawned

    # A second demo into the same folder is refused, and the folder is as it was.
    before = _files(folder)
    code, said = _demo(capsys, monkeypatch, str(folder))
    assert code == cli.EXIT_REFUSED, said
    assert _files(folder) == before
    assert _git(env, "--git-dir", str(bare), "rev-parse", "main") == main_sha

    assert _model_calls(tmp_path) == [], "the demo calls no model"


def test_demo_needs_no_git_identity_and_its_clone_checks_out_main(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = kit.home(tmp_path)
    for name in list(env):
        if name.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")) or name == "EMAIL":
            del env[name]
    global_config = tmp_path / "global.gitconfig"
    global_config.write_text(
        "[init]\n\tdefaultBranch = master\n[user]\n\tuseConfigOnly = true\n",
        encoding="utf-8",
    )
    config_bytes = global_config.read_bytes()
    env["GIT_CONFIG_GLOBAL"] = str(global_config)
    _as_home(env, monkeypatch)
    home = Path(env["HOME"])
    folder = tmp_path / "d"
    bare = folder / "rudnik-demo.git"

    code, said = _demo(capsys, monkeypatch, str(folder))
    assert code == 0, said

    assert _git(env, "-C", str(bare), "symbolic-ref", "HEAD") == "refs/heads/main"
    people = _git(
        env, "--git-dir", str(bare), "log", "--format=%an <%ae>|%cn <%ce>", "main"
    ).splitlines()
    assert people and set(people) == {f"{IDENTITY}|{IDENTITY}"}, people

    # The clone it tells the user to make checks out main with the nine files.
    remote = {f"{folder}/rudnik-demo.git", f"{folder.resolve()}/rudnik-demo.git"}
    assert "git clone" in said and any(r in said for r in remote), said
    copy = tmp_path / "c"
    _ = _git(env, "clone", "-q", str(bare), str(copy))
    assert _git(env, "-C", str(copy), "symbolic-ref", "--short", "HEAD") == "main"
    for name in NINE:
        assert (copy / name).is_file(), (name, sorted(_files(copy)))

    assert global_config.read_bytes() == config_bytes
    assert not (home / ".gitconfig").exists()
