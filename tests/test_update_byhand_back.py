"""A switched kit that started and then misbehaves is put back by hand: `rudnik update --back` (spec 314). A rejected tag
is taken out of rejected by hand: `rudnik update --again <tag>` (spec 349).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's switch is
the plug-in's `update` tick in a process whose sys.argv is `rudnik run`, os.execv stubbed as in tests/test_update_back.py. The
switched kit then runs: the stand-in `rudnik` dist-info, the carried plug-in's and the version's pyproject.toml name the
v0.2.0 tree the switch installed from, as `uv tool install` of that tree would leave them."""

import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    EXTRA,
    PROVED,
    RED_LINE,
    Box,
    mentioned,
)
from test_update_switch import withs  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli
from rudnik.verbs import version

PROJECT = "demo"
NOTHING = "update: nothing to put back"


def test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_running_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[str] = []
    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
    main = box.state / PROJECT / "main"
    main.mkdir(parents=True)
    _ = box.git(main, "init", "-q")

    def back() -> tuple[int, str]:
        """`rudnik update --back` by hand: its exit and what it printed."""
        _ = capsys.readouterr()
        with box.use():
            code = cli.main(["update", "--back"])
        said = capsys.readouterr()
        return code, said.out + said.err

    # Nothing was switched: refused, nothing installed, nothing rejected or logged.
    code, said = back()
    assert code == 2 and NOTHING in said, said
    assert stand.uv_calls() == [] and box.rejected() == [] and box.log() == [], said

    # v0.2.0 proved by hand, the loop's tick switches to it and leaves the v0.1.0 tree.
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
    then = (box.updates / "stamp").stat().st_mtime - 3660
    os.utime(box.updates / "stamp", (then, then))
    _ = capsys.readouterr()
    with box.use():
        found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
        found[0].load().tick(PROJECT)
    said = capsys.readouterr().out
    assert "-> v0.2.0" in said and len(execs) == 1, said
    old = (box.updates / "v0.1.0" / "tree").resolve()
    new = (box.updates / "v0.2.0" / "tree").resolve()
    assert old.is_dir() and new.is_dir(), said

    # The switched kit runs: installed from the v0.2.0 tree with its carried plug-in.
    site = box.tmp / "site"
    Box._direct_url(site / "rudnik-0.1.0.dist-info", new)  # pyright: ignore[reportPrivateUsage]
    Box._direct_url(site / "rudnik_extra-0.1.dist-info", new / EXTRA)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", new / "pyproject.toml")

    # With the tree of the release it switched from gone, it is refused as well.
    old.rename(old.with_name("gone"))
    code, said = back()
    assert code == 2 and NOTHING in said, said
    old.with_name("gone").rename(old)

    # A tree with a file the switch did not leave is refused as the switch refuses it, and nothing is installed.
    (old / "stray.py").write_text("print('edited')\n", encoding="utf-8")
    calls = len(stand.uv_calls())
    code, said = back()
    refused = f"update: put back refused: the tree of v0.1.0 {old} has local changes"
    assert code == 2 and refused in said and len(stand.uv_calls()) == calls, said
    (old / "stray.py").unlink()

    # A put-back whose install fails is refused with why, and rejects and logs nothing.
    lines = len(box.log())
    stand.fail("tool", "install")
    code, said = back()
    assert (
        code == 2 and "update: put back failed: uv: kit-fails tool install" in said
    ), said
    assert box.rejected() == [] and len(box.log()) == lines, box.log()
    (stand.folder / "fails").unlink()

    # An append cut short leaves a last line that is not JSON and has no newline: it is skipped, and the put-back's entry
    # starts a line of its own after it.
    path = box.updates / "log.jsonl"
    with open(path, "a", encoding="utf-8") as log:
        _ = log.write('{"at": "2026-12-01T03:')
    lines += 1

    # By hand, v0.1.0 is put back from its tree with the carried plug-in, v0.2.0 rejected and the put-back logged as back.sh does.
    calls = len(stand.uv_calls())
    code, said = back()
    assert code == 0, said
    assert (
        "v0.1.0 put back" in said and "systemctl --user restart rudnik.service" in said
    ), said
    (install,) = stand.uv_calls()[calls:]
    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
    assert old in mentioned(install) and withs(install) == {old / EXTRA}, install
    assert new not in mentioned(install), install
    assert box.rejected() == ["v0.2.0"], box.rejected()
    text = path.read_text(encoding="utf-8").splitlines()
    assert len(text) == lines + 1, text
    entry = json.loads(text[-1])
    assert (entry["result"], entry["from"], entry["to"]) == (
        "put-back",
        "0.1.0",
        "v0.2.0",
    ), entry
    assert len(execs) == 1, execs
    # The switch and this put-back each restarted a running board; the refused and failed passes did not (spec 316).
    board = ["--user try-restart rudnik-board.service"] * 2
    assert stand.systemctl_runs() == board, stand.systemctl_runs()

    # The last move in the log is now that put-back: a second --back finds no switch to put back, installs nothing, rejects nothing.
    calls = len(stand.uv_calls())
    code, said = back()
    assert code == 2 and NOTHING in said, said
    assert len(stand.uv_calls()) == calls and box.rejected() == ["v0.2.0"], said
    assert len(path.read_text(encoding="utf-8").splitlines()) == lines + 1


def test_by_hand_again_takes_a_rejected_tag_out_and_the_next_pass_proves_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand

    def again(tag: str) -> tuple[int, str]:
        """`rudnik update --again <tag>` by hand: its exit and what it printed."""
        _ = capsys.readouterr()
        with box.use():
            code = cli.main(["update", "--again", tag])
        said = capsys.readouterr()
        return code, said.out + said.err

    # A red proof rejects v0.2.0; the file also holds other tags, one with trailing blanks, and v0.2.0 a proved marker as a
    # tag rejected at its switch or put back keeps.
    stand.doctor("red")
    code, said = box.update(capsys)
    assert code == 0 and f"update: v0.2.0 rejected: {RED_LINE}" in said, said
    path = box.updates / "rejected"
    rest = b"v0.1.5\nv0.0.3  \n"
    _ = path.write_bytes(b"v0.1.5\n" + path.read_bytes() + b"v0.0.3  \n")
    _ = (box.updates / "v0.2.0" / "proved").write_text("tests\n", encoding="utf-8")
    stamp, lines = (box.updates / "stamp").stat().st_mtime_ns, len(box.log())

    # A tag that is not a release tag is refused on one line; one not rejected is said so. Neither changes the file.
    code, said = again("0.2.0")
    assert (
        code == 2
        and "rudnik: --again takes a release tag such as v0.2.13, got '0.2.0'" in said
    ), said
    code, said = again("v0.2.9")
    assert code == 0 and "update: v0.2.9 is not rejected" in said, said
    assert path.read_bytes() == b"v0.1.5\nv0.2.0\nv0.0.3  \n", path.read_bytes()

    # v0.2.0's line alone is taken out, its proved marker deleted; nothing is logged or stamped, and a second time it is not rejected.
    code, said = again("v0.2.0")
    assert (
        code == 0
        and "update: v0.2.0 taken out of rejected; the next pass proves it again"
        in said
    ), said
    assert path.read_bytes() == rest, path.read_bytes()
    assert not (box.updates / "v0.2.0" / "proved").exists()
    assert (box.updates / "stamp").stat().st_mtime_ns == stamp and len(
        box.log()
    ) == lines
    code, said = again("v0.2.0")
    assert code == 0 and "update: v0.2.0 is not rejected" in said, said

    # The next pass proves v0.2.0 again through its doctor and tests, and it is proved.
    stand.doctor("green")
    runs = len(stand.doctor_runs())
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    assert len(stand.doctor_runs()) == runs + 1 and path.read_bytes() == rest
    assert (box.updates / "v0.2.0" / "proved").is_file()


def test_by_hand_again_keeps_a_line_with_a_vertical_tab_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    box.updates.mkdir(parents=True, exist_ok=True)
    path = box.updates / "rejected"
    # A hand-edited line holds characters str.splitlines takes for line ends (\v, \f, \r, \x85, \u2028); a line ends at \n alone.
    other = "v0.1.5\x0b v0.2.0\x0c\r\x85\u2028 v0.2.0\n".encode("utf-8")
    _ = path.write_bytes(other + b"v0.2.0\nv0.0.3")
    with box.use():
        code = cli.main(["update", "--again", "v0.2.0"])
    said = capsys.readouterr().out
    assert code == 0, said
    assert "update: v0.2.0 taken out of rejected" in said, said
    assert path.read_bytes() == other + b"v0.0.3", path.read_bytes()
