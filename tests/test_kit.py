"""The test kit: a scratch home, a bare remote and a scripted model CLI, one line each, all under the test's own folder."""

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _under(path: str | Path, root: Path) -> bool:
    return Path(path).resolve().is_relative_to(root.resolve())


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def test_the_kit_gives_a_home_a_remote_and_a_model_that_answers_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = importlib.import_module("kit")

    # The "real" home for this walk is a decoy outside the kit's folder: anything the helpers leak to $HOME lands here.
    real_home = tmp_path / "real-home"
    real_home.mkdir()
    monkeypatch.setenv("HOME", str(real_home))
    for name in (
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    tmp = tmp_path / "scratch"
    tmp.mkdir()

    # home(tmp): every path it names is under tmp, tmp/bin leads PATH, git is hermetic and never prompts.
    env = kit.home(tmp)
    for name in ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        assert _under(env[name], tmp), (name, env[name])
    assert Path(env["PATH"].split(os.pathsep)[0]).resolve() == (tmp / "bin").resolve()
    assert env["GIT_CONFIG_GLOBAL"] == "/dev/null"
    assert env["GIT_TERMINAL_PROMPT"] == "0"

    # remote(tmp, files) is a bare repository under tmp; a clone of it holds the files.
    origin = Path(kit.remote(tmp, {"a.txt": "one\n"}))
    assert _under(origin, tmp)
    assert _git(env, "-C", str(origin), "rev-parse", "--is-bare-repository") == "true"
    work = tmp / "work"
    kit.clone(origin, work, env)
    assert (work / "a.txt").read_text() == "one\n"

    # A commit made with the kit's author and pushed from the clone is on the remote's main.
    (work / "b.txt").write_text("two\n")
    _git(env, "-C", str(work), "add", "b.txt")
    _git(env, "-C", str(work), "commit", "-q", "-m", "second")
    _git(env, "-C", str(work), "push", "-q", "origin", "HEAD:main")
    head = _git(env, "-C", str(work), "rev-parse", "HEAD")
    assert _git(env, "-C", str(origin), "rev-parse", "main") == head
    assert _git(env, "-C", str(origin), "show", "main:b.txt") == "two"

    # model(tmp, name, *answers): tmp/bin/<name> on the home's PATH, each call the next answer, prompt on stdin.
    kit.model(tmp, "claude", "cat; echo first", "echo words >&2; exit 1")
    assert os.access(tmp / "bin" / "claude", os.X_OK)

    def call(prompt: str, *argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["claude", *argv],
            input=prompt,
            env=env,
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    first = call("review this diff\n", "-p", "--alpha")
    assert (first.returncode, first.stdout) == (0, "review this diff\nfirst\n"), first

    second = call("fix the finding\n", "-p", "--beta")
    assert second.returncode == 1, second
    assert "words" in second.stderr, second

    # Both prompts and both argument lists are kept, numbered in call order.
    calls = tmp / "calls" / "claude"
    prompts = sorted(calls.glob("*.prompt"), key=lambda p: int(p.stem))
    assert [p.read_text() for p in prompts[:2]] == [
        "review this diff\n",
        "fix the finding\n",
    ], prompts
    argvs = [p.with_suffix(".argv").read_text() for p in prompts[:2]]
    assert "--alpha" in argvs[0] and "--beta" not in argvs[0], argvs
    assert "--beta" in argvs[1] and "--alpha" not in argvs[1], argvs

    # A call past the last answer exits 97 and says so.
    third = call("anything left?\n", "-p")
    assert third.returncode == 97, third
    assert "kit: no answer left" in third.stdout + third.stderr, third

    # Nothing reached the real home.
    assert sorted(real_home.rglob("*")) == []
