"""The size measure of a build round (spec 021) read on real `git diff --numstat -z` output."""

import os
import subprocess
from pathlib import Path

import pytest

from rudnik import build, feature

THIRTY = "".join(f"line {n}\n" for n in range(1, 31))
# src/new.py is the one file the branch adds outside tests: its two lines are all that counts.
NEW_SOURCE_LINES = 2
FIVE = "".join(f"line {n}\n" for n in range(1, 6))
SPEC = "950-a-spec-of-one-line"
# A file name git keeps as bytes and writes raw under -z: \xff is no UTF-8.
NOT_UTF8 = os.fsdecode(b"\xff.py")
IDENTITY = ("-c", "user.name=Kit Builder", "-c", "user.email=builder@example.invalid")


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *IDENTITY, *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _write(repo: Path, path: str, text: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    _ = target.write_text(text, encoding="utf-8")


def test_a_rename_adds_nothing_and_a_test_path_git_would_quote_counts_for_nothing(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    _ = _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _write(repo, "src/engine.py", THIRTY)
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-q", "-m", "main")
    _ = _git(repo, "checkout", "-q", "-b", "feature")
    _ = _git(repo, "mv", "src/engine.py", "src/motor.py")
    _write(repo, "tests/é.py", THIRTY)
    _write(repo, "src/new.py", "one\ntwo\n")
    _ = (repo / "logo.bin").write_bytes(b"\0\1\2\0")
    _ = _git(repo, "add", "-A")
    _ = _git(repo, "commit", "-q", "-m", "feature")

    numstat = _git(repo, "diff", "--numstat", "-z", "main...feature")

    assert build.added_outside_tests(numstat) == NEW_SOURCE_LINES


def test_no_change_adds_nothing() -> None:
    assert build.added_outside_tests("") == 0


def _branch_adding(work: Path, branch: str, path: str) -> str:
    """A branch off main whose one commit adds FIVE lines at path; its head."""
    _ = _git(work, "checkout", "-q", "-b", branch, "main")
    _write(work, path, FIVE)
    _ = _git(work, "add", "-A")
    _ = _git(work, "commit", "-q", "-m", branch)
    return _git(work, "rev-parse", "HEAD").strip()


def test_a_file_name_that_is_no_utf8_is_measured_and_never_raised_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    f = feature.Feature("kit", SPEC)
    f.work.mkdir(parents=True)
    work = tmp_path / "work"
    _ = _git(tmp_path, "init", "-q", "-b", "main", str(work))
    _write(work, f"specs/{SPEC}.md", f"# {SPEC}\n\n## Size: ~1 lines\n")
    _ = _git(work, "add", "-A")
    _ = _git(work, "commit", "-q", "-m", "main")
    source = _branch_adding(work, "source", f"src/{NOT_UTF8}")
    test = _branch_adding(work, "test", f"tests/{NOT_UTF8}")
    _ = _git(tmp_path, "init", "-q", "--bare", str(f.repo))
    _ = _git(work, "push", "-q", str(f.repo), "main", "source", "test")

    big = build.too_big(f, source)

    assert big == "again too big: 5 lines added outside tests, over twice the spec's ~1"
    assert build.too_big(f, test) is None
