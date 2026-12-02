"""`rudnik status` shows every spec and every seat (spec 028): one walk over projects cloned from the kit's remotes,
features made the way the loop makes them, a pause and a reading written the way the kit writes them, and fake
`claude` and `codex` CLIs that answer `--version` and note any other call, so a status that spends a call is seen."""

import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_steps import VENDOR_PREFIXES  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, quota, stops

MINE = "upper-mine"
OTHER = "lower-mine"
OLD = "001-old-gear"
HALT = "002-jammed-hoist"
FINAL = "003-pushed-cart"
DRILL = "004-rock-drill"
NEXT = "005-next-shaft"
HALT_WHY = "no sensor on the hoist"
FINAL_WHY = "3 landings ended and left the landed record unwritten; the order already says landed"
CODEX_WHY = "usage limit reached for the week"
# A fake model CLI: finding a seat asks its version and spends nothing; any other run is a call, noted.
FAKE = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
mkdir -p {calls}
echo "$*" >> {calls}/{name}
exit 1
"""


def _home(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The kit's home as this process's environment, with no vendor's variable left."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_", *VENDOR_PREFIXES)):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return env


def _spec(files: str, depends: str = "") -> str:
    after = f"\n## Depends on\n- {depends}\n" if depends else ""
    return f"# a spec\n\n## Size: ~10 lines\n\n## Files\n- {files}\n{after}"


def _project(
    tmp: Path,
    env: dict[str, str],
    name: str,
    order_lines: list[str],
    specs: dict[str, str],
) -> str:
    """A remote whose main holds the order and the specs, cloned as the project's clone; origin/main's sha."""
    files = {
        ".rudnik.toml": 'check = "just check"\n',
        "justfile": "check:\n    echo ok\n",
        "specs/ORDER.md": "\n".join([*order_lines, "next 9", ""]),
        **{f"specs/{spec}.md": text for spec, text in specs.items()},
    }
    remote = kit.remote(tmp / name, files)
    _ = kit.clone(remote, conf.state_dir() / name / "main", env)
    done = subprocess.run(
        [
            "git",
            "-C",
            str(conf.state_dir() / name / "main"),
            "rev-parse",
            "origin/main",
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _stopped(project: str, spec: str, sha: str, claim: str, why: str) -> None:
    """A feature this box holds, stopped by stops.stop's shape in its status."""
    f = feature.start(project, spec, sha, claim)
    with f.hold() as status:
        status["round"] = 2
        status["authors"] = ["anthropic"]
        status["stopped"] = {
            "code": "blocked",
            "why": why,
            "round": 2,
            "claim": claim,
            "at": time.time() - 600,
        }


def _fake(tmp: Path, name: str) -> None:
    cli_path = tmp / "bin" / name
    _ = cli_path.write_text(
        FAKE.format(calls=tmp / "calls", name=name), encoding="utf-8"
    )
    cli_path.chmod(0o755)


def _files(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(path.relative_to(folder)): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(folder.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }


def _status(capsys: pytest.CaptureFixture[str], *args: str) -> list[str]:
    _ = capsys.readouterr()
    code = cli.main(["status", *args])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    assert "Traceback" not in said.out + said.err, said.out + said.err
    return said.out.splitlines()


def _line(lines: list[str], *words: str, without: str = "") -> tuple[int, str]:
    """The first line holding every word (and not `without`), with its index."""
    for index, line in enumerate(lines):
        if all(word in line for word in words) and not (without and without in line):
            return index, line
    raise AssertionError(f"no line holds {words!r}:\n" + "\n".join(lines))


def _clock(moment: float) -> tuple[str, str]:
    """HH:MM of a moment, local and UTC: either is the time a line may name."""
    return (
        datetime.fromtimestamp(moment, UTC).astimezone().strftime("%H:%M"),
        datetime.fromtimestamp(moment, UTC).strftime("%H:%M"),
    )


def test_status_puts_the_users_stops_first_and_explains_every_wait(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _home(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True)
    _ = codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )
    _fake(tmp_path, "claude")
    _fake(tmp_path, "codex")

    box = stops.BOX
    specs = {
        OLD: _spec("src/gear.py"),
        HALT: _spec("src/hoist.py"),
        FINAL: _spec("src/cart.py"),
        DRILL: _spec("src/drill.py"),
        NEXT: _spec("src/shaft.py", depends=DRILL),
    }
    order_lines = [
        f"{OLD} landed 1111111",
        f"{HALT} {box} stopped a0000002 {HALT_WHY}",
        f"{FINAL} landed 3333333",
        f"{DRILL} {box} building a0000004",
        f"{NEXT} ready",
    ]
    sha = _project(tmp_path, env, MINE, order_lines, specs)
    _stopped(MINE, HALT, sha, "a0000002", HALT_WHY)
    pushed = feature.start(MINE, FINAL, sha, "a0000003")
    with pushed.hold() as status:
        status.update(
            step="landing",
            round=1,
            finishing=3,
            head=sha,
            authors=["anthropic"],
            stopped=FINAL_WHY,
        )
    drill = feature.start(MINE, DRILL, sha, "a0000004")
    with drill.hold() as status:
        status.update(step="gated", round=1, head=sha, authors=["anthropic"])

    now = time.time()
    back = float(int(now // 60 + 180) * 60)  # three hours on, on the minute
    quota.pause("codex", "quota", CODEX_WHY, now, until=back)
    quota.note("claude", 0.62, now + 2 * quota.DAY, "window")
    clocks = _clock(back)

    # Without --fetch: the board, and nothing written, nothing called.
    before = _files(conf.state_path())
    lines = _status(capsys)
    assert _files(conf.state_path()) == before, "status wrote under the state folder"
    assert not (tmp_path / "calls").exists(), "a model was called"

    halt_at, halt = _line(lines, HALT)
    assert HALT_WHY in halt and f"rudnik retry {HALT}" in halt, halt
    others = [_line(lines, name)[0] for name in (OLD, FINAL, DRILL, NEXT)]
    assert halt_at < min(others), "\n".join(lines)
    final_at, final = _line(lines, FINAL, "local finalization stopped")
    assert "landed; local finalization stopped" in final, final
    assert (
        "left the landed record unwritten" in final and f"rudnik retry {FINAL}" in final
    ), final
    assert final_at < min(_line(lines, name)[0] for name in (OLD, DRILL, NEXT)), (
        "\n".join(lines)
    )

    _, building = _line(lines, DRILL, without=NEXT)
    assert (
        "gated" in building and "round 1" in building and "codex" in building.lower()
    ), building
    assert any(clock in building for clock in clocks), (clocks, building)
    _, ready = _line(lines, NEXT)
    assert DRILL in ready, ready

    _, codex_seat = _line(lines, "paused until")
    assert "codex" in codex_seat.lower() and CODEX_WHY in codex_seat, codex_seat
    _, claude_seat = _line(lines, "62 % left")
    assert "claude" in claude_seat.lower(), claude_seat
    _, review = _line(lines, "review ->")
    assert "codex" in review.lower() and any(clock in review for clock in clocks), (
        clocks,
        review,
    )
    assert "claude" not in review.lower(), review

    # The loop lands the pushed feature while status reads: listed, then its folder gone before its status is read.
    listed = feature.features
    status_of = feature.Feature.status.fget
    assert status_of is not None

    def features_then_gone(name: str) -> list[feature.Feature]:
        found = listed(name)
        shutil.rmtree(pushed.folder, ignore_errors=True)
        return found

    def gone_then_read(f: feature.Feature) -> feature.Status:
        if f.spec == FINAL:
            shutil.rmtree(f.folder, ignore_errors=True)
        return cast("feature.Status", status_of(f))

    with monkeypatch.context() as race:
        race.setattr(feature, "features", features_then_gone)
        race.setattr(feature.Feature, "status", property(gone_then_read))
        raced = _status(capsys)
    assert not pushed.folder.exists()
    _, shown = _line(raced, FINAL)
    assert "landed" in shown and "local finalization" not in "\n".join(raced), (
        "\n".join(raced)
    )
    kept = [
        line
        for line in lines
        if FINAL not in line
        and any(
            word in line for word in (HALT, DRILL, NEXT, "->", "paused until", "% left")
        )
    ]
    assert kept and all(line in raced for line in kept), (
        "\n".join(lines),
        "\n".join(raced),
    )
    assert OLD in "\n".join(raced)

    # A second project holds the stopped spec's name: the bare name would be refused, so the line names the project.
    other_sha = _project(
        tmp_path,
        env,
        OTHER,
        [f"{HALT} {box} stopped a00000b2 the other hoist jammed"],
        {HALT: _spec("src/hoist.py")},
    )
    _stopped(OTHER, HALT, other_sha, "a00000b2", "the other hoist jammed")
    both = "\n".join(_status(capsys))
    assert f"rudnik retry {MINE}/{HALT}" in both, both
    assert f"rudnik retry {HALT}" not in both, both

    # A project `rudnik add` did not finish (spec 230): its clone is held, its main has no specs/ORDER.md. The board
    # still shows every other project, and the unset one's line names the command that finishes it.
    remote = kit.remote(
        tmp_path / "unset",
        {".rudnik.toml": 'check = "just check"\n', "justfile": "check:\n    echo ok\n"},
    )
    _ = kit.clone(remote, conf.state_dir() / "unset" / "main", env)
    board = _status(capsys)
    said = "\n".join(board)
    unset = [line for line in board if line.startswith("unset: not set up:")]
    assert len(unset) == 1, said
    assert all(
        word in unset[0] for word in ("specs/ORDER.md", "--yes", "says what main needs")
    ), unset[0]
    assert str(remote) not in said, said
    assert f"rudnik retry {MINE}/{HALT}" in said, said
    assert [line for line in board if line.startswith(f"{OTHER}: ")], said
    mine = _status(capsys, MINE)
    assert not [line for line in mine if line.startswith("unset:")], "\n".join(mine)

    # One family left: before anything else, nothing can land, and the cheapest second family to add.
    (tmp_path / "bin" / "codex").unlink()
    codex_login.unlink()
    held = _status(capsys, MINE)
    assert held and held[0].startswith("held:"), "\n".join(held)
    assert "deepseek" in held[0].lower() and "DEEPSEEK_API_KEY" in held[0], held[0]
    assert not (tmp_path / "calls").exists(), "a model was called"

    # No Claude token: the seat line says what it lacks as `rudnik seats` does, never "needs no token".
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
    tokenless = _status(capsys)
    _ = _line(tokenless, "seat claude", "no token:")
    assert not [line for line in tokenless if "needs no" in line], "\n".join(tokenless)
