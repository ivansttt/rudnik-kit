"""`rudnik push [project]` with no spec file lands the commit checked out here through the gate, only while main
takes it (spec 250): walked over a project added from the kit's remote, its main moved by a second hand."""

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
from test_gate import JUSTFILE, Hands, _git, _project, _settings

from rudnik import cli, conf, gate, project, sandbox

# The sources this file tests, opened at collection and in every test: a module imported from a warm __pycache__
# never opens its .py, and the gate's load record names only what was opened (rule 4).
SOURCES = ("rudnik/verbs/push.py", "rudnik/gate.py")
README_LINES = 152  # what main holds before spec 250: the sentence joins a line


def _read_sources() -> dict[str, str]:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in SOURCES}


SOURCE_TEXT = _read_sources()


@pytest.fixture(autouse=True)
def _sources_opened() -> dict[str, str]:
    return _read_sources()


def test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_takes_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": _settings("! test -f fails.txt"),
        "specs/ORDER.md": "next 1\n",
        "line.txt": "one\n",
    }
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    # The venv a deps folder gets first costs seconds a run and is not what is judged here.
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    hands = Hands(env, remote, tmp_path, tmp_path / "unused")
    mine = kit.clone(remote, tmp_path / "mine", env)
    monkeypatch.chdir(mine)
    at = ["-C", str(mine)]

    def commit(changes: dict[str, str], reset: bool = False) -> str:
        if reset:
            _ = _git(env, *at, "reset", "-q", "--hard", "HEAD~1")
        for path, text in changes.items():
            file = mine / path
            file.parent.mkdir(parents=True, exist_ok=True)
            _ = file.write_text(text, encoding="utf-8")
        _ = _git(env, *at, "add", "-A")
        _ = _git(env, *at, "commit", "-q", "-m", "by hand")
        return _git(env, *at, "rev-parse", "HEAD")

    def push(*args: str) -> tuple[int, str, str]:
        _ = capsys.readouterr()
        code = cli.main(["push", *args])
        said = capsys.readouterr()
        rows = said.err.splitlines(keepends=True)
        return code, said.out, "".join(r for r in rows if "no sandbox" not in r)

    def main_at(*revs: str) -> list[str]:
        return _git(env, "--git-dir", str(remote), "rev-parse", *revs).splitlines()

    # 1. A green commit on main as it is lands as itself; pushed again, main holds it already.
    sha = commit({"code.txt": "mine\n"})
    assert push(name) == (0, f"{name}: main is now at {sha}\n", "")
    assert main_at("main") == [sha]
    assert push() == (0, f"{name}: main holds {sha[:12]} already\n", "")

    # 2. A red commit: the gate's line on stderr, nothing pushed.
    _ = commit({"fails.txt": "fails\n"})
    code, out, err = push(name)
    assert (code, out) == (cli.EXIT_REFUSED, ""), (code, out, err)
    assert all(word in err for word in ("the gate on", ": red", "nothing pushed")), err
    assert main_at("main") == [sha]

    # 3. A commit that changes specs/ goes through `rudnik push <file.md>`.
    _ = commit({"specs/001-by-hand.md": "# by hand\n"}, reset=True)
    code, out, err = push(name)
    assert code == cli.EXIT_REFUSED, (code, out, err)
    assert "changes specs/" in err and "<file.md>" in err, err
    assert main_at("main") == [sha]

    # 4. Main moved onto another file: the merge of main and the commit lands.
    theirs = hands.main({"other.txt": "theirs\n"})
    sha = commit({"code.txt": "mine again\n"}, reset=True)
    code, out, err = push(name)
    assert code == 0, (code, out, err)
    assert out == f"{name}: main is now at {main_at('main')[0]}\n", out
    assert main_at("main^1", "main^2") == [theirs, sha]

    # 5. Main moves while the gate runs: the push is refused as moved, made again on the new main, and not gated again.
    _ = _git(env, *at, "pull", "-q", "--no-rebase", "origin", "main")
    real, gated, moved = gate.check, list[str](), list[str]()

    def check(*args: object, **kwargs: object) -> str:
        gated.append(str(args[2]))
        line = real(*args, **kwargs)
        moved.append(hands.main({"during.txt": "during\n"}))
        return line

    monkeypatch.setattr(gate, "check", check)
    sha = commit({"code.txt": "third\n"})
    code, out, err = push(name)
    monkeypatch.setattr(gate, "check", real)
    assert code == 0, (code, out, err)
    assert gated == [sha], gated
    assert out == f"{name}: main is now at {main_at('main')[0]}\n", out
    assert main_at("main^1", "main^2") == [moved[0], sha]

    # 6. Main moved onto a file the commit changes: refused, pull first.
    _ = hands.main({"code.txt": "theirs\n"})
    before = main_at("main")
    _ = commit({"code.txt": "fourth\n"})
    code, out, err = push(name)
    assert code == cli.EXIT_REFUSED, (code, out, err)
    assert "main moved onto a file" in err and "pull" in err, err
    assert main_at("main") == before

    # 6b. Pulled with --rebase, stopped on the conflict: HEAD is main's tip, the work is in the open rebase. Refused,
    # not "main holds it already", and main is unchanged (spec 362).
    pulled = subprocess.run(
        ["git", *at, "pull", "-q", "--rebase", "origin", "main"],
        env=env,
        capture_output=True,
        check=False,
    )
    assert (
        pulled.returncode != 0 and _git(env, *at, "rev-parse", "HEAD") == before[0]
    ), pulled
    code, out, err = push(name)
    assert code == cli.EXIT_REFUSED, (code, out, err)
    assert f"{mine} has a rebase open: finish or abort it" in err, err
    assert main_at("main") == before
    _ = _git(env, *at, "rebase", "--abort")

    # 7. A folder that holds no clone is refused with git's words.
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir()
    monkeypatch.chdir(nowhere)
    code, out, err = push(name)
    assert code == cli.EXIT_REFUSED, (code, out, err)
    assert main_at("main") == before
    assert project.show(name, "code.txt") == "theirs\n"

    # The lock and the timeout are read, not walked: one push of a project at a time, a stalled git refused.
    pushed = _read_sources()["rudnik/verbs/push.py"]
    start = pushed.index("def _commit(")
    body = pushed[start : pushed.index("\ndef ", start)]
    assert "with conf.locked(folder):" in body, body
    assert "return _land(name, here, folder)" in body, body
    assert "except subprocess.TimeoutExpired" in body, body

    # README.md says it on the line it had, at the count main held.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(readme.splitlines()) == README_LINES, len(readme.splitlines())
    assert "`rudnik push` in your clone gates" in readme
