"""Spec 022's edges: RUDNIK_CHANGED is git's own listing, and a red quotes exactly what the check appended."""

import os
import subprocess
from pathlib import Path

from rudnik import gate

IDENTITY = ("-c", "user.name=gate-test", "-c", "user.email=gate-test@example.invalid")


def _git(work: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(work), *IDENTITY, *args],
        capture_output=True,
        check=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(work: Path, message: str) -> str:
    _ = _git(work, "add", "-A")
    _ = _git(work, "commit", "-q", "--allow-empty", "-m", message)
    return _git(work, "rev-parse", "HEAD")


def test_changed_is_git_s_quoted_listing_one_path_a_line(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    _ = _git(work, "init", "-q")
    _ = _git(work, "config", "core.quotePath", "false")
    _ = (work / "kept.txt").write_text("kept\n", encoding="utf-8")
    main = _commit(work, "main")
    _ = (work / "name\npart").write_text("a newline in its name\n", encoding="utf-8")
    raw = os.fsencode(work) + b"/odd-\xff.txt"
    with open(raw, "wb") as out:
        _ = out.write(b"a byte that is no UTF-8 in its name\n")
    (work / "kept.txt").unlink()
    merge = _commit(work, "the branch")

    listed = gate.changed(work / ".git", main, merge)

    assert listed.split("\n") == ['"name\\npart"', '"odd-\\377.txt"', "kept.txt"]


def test_red_quotes_what_the_check_appended_even_blank(tmp_path: Path) -> None:
    log = tmp_path / "gate.log"
    _ = log.write_bytes(b"an earlier run\n")
    start = log.stat().st_size
    with log.open("ab") as out:
        _ = out.write(b" \n")

    assert gate.red(log, start, 3) == "red  "


def test_red_quotes_the_last_forty_lines_blank_ones_counted(tmp_path: Path) -> None:
    log = tmp_path / "gate.log"
    lines = [f"line {n}" for n in range(50)] + ["", ""]
    _ = log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert gate.red(log, 0, 1) == "red " + "\n".join(lines[-gate.TAIL_LINES :])


def test_red_says_so_when_the_check_appended_nothing(tmp_path: Path) -> None:
    log = tmp_path / "gate.log"
    _ = log.write_bytes(b"an earlier run\n")

    assert (
        gate.red(log, log.stat().st_size, 3) == "red the check exited 3 with no output"
    )
