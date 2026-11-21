"""`rudnik demo` under a hostile git: a user repository in GIT_DIR, global ignore rules and failing hooks."""

import io
import os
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

from rudnik import cli
from rudnik.verbs import demo


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _state(env: dict[str, str], repo: Path) -> tuple[str, str, bytes]:
    """The user repository's HEAD, every ref and object it holds, and its index's bytes."""
    head = _git(env, "-C", str(repo), "symbolic-ref", "HEAD")
    refs = _git(env, "-C", str(repo), "for-each-ref")
    objects = _git(env, "-C", str(repo), "count-objects", "-v")
    return head, refs + objects, (repo / ".git" / "index").read_bytes()


def test_demo_touches_no_repository_git_is_pointed_at_and_keeps_every_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = kit.home(tmp_path)
    user = tmp_path / "mine"
    _ = _git(env, "init", "-q", "-b", "trunk", str(user))
    _ = (user / "notes.txt").write_text("mine\n", encoding="utf-8")
    _ = _git(env, "-C", str(user), "add", "notes.txt")
    _ = _git(env, "-C", str(user), "commit", "-q", "-m", "mine")
    _ = _git(env, "-C", str(user), "switch", "-q", "-c", "feature")
    before = _state(env, user)

    ignore = tmp_path / "ignore"
    _ = ignore.write_text("*.py\n*.md\n*.toml\n", encoding="utf-8")
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for hook in ("pre-commit", "commit-msg", "pre-push"):
        _ = (hooks / hook).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (hooks / hook).chmod(0o755)
    global_config = tmp_path / "global.gitconfig"
    _ = global_config.write_text(
        f"[core]\n\texcludesFile = {ignore}\n\thooksPath = {hooks}\n",
        encoding="utf-8",
    )
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_DIR", str(user / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(user))
    monkeypatch.setenv("GIT_INDEX_FILE", str(user / ".git" / "index"))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    folder = tmp_path / "d"
    bare = folder / demo.BARE

    code = cli.main(["demo", str(folder)])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err

    assert _state(env, user) == before
    names = _git(
        env, "--git-dir", str(bare), "ls-tree", "-r", "--name-only", "main"
    ).splitlines()
    assert sorted(names) == sorted(demo.FILES), names
    for name, text in demo.FILES.items():
        shown = subprocess.run(
            ["git", "--git-dir", str(bare), "show", f"main:{name}"],
            env=env,
            capture_output=True,
            check=True,
        )
        assert shown.stdout == text.encode(), name
