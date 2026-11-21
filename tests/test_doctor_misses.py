"""`rudnik doctor` turns a check that cannot be done into that check's miss and proves every project (spec 031).

The walks reuse spec 031's locked box (tests/test_doctor.py): the kit's home, the fake podman and the scripted models.
"""

import importlib
import re
import shlex
from pathlib import Path

import pytest

from rudnik.verbs import doctor

box = importlib.import_module("test_doctor")

KEYS = f"CLAUDE_CODE_OAUTH_TOKEN={box.CLAUDE_TOKEN}\n"
# A proved remote takes two pushes: the probe branch made, then deleted.
PROBE_PUSHES = 2


def _no_version(tmp: Path) -> None:
    """tmp/bin/claude answers --version with words that hold no version, as a CLI's odd build may."""
    shim = tmp / "bin" / "claude"
    text = shim.read_text(encoding="utf-8")
    _ = shim.write_text(
        text.replace(shlex.quote(box.VERSIONS["claude"]), "'a build of its own'"),
        encoding="utf-8",
    )


def test_an_image_that_cannot_be_written_is_a_miss_and_doctor_goes_on(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, KEYS)
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    box._quiet(capsys, monkeypatch, "init", "--yes")
    _no_version(tmp)

    code, lines, said = box._doctor(capsys, monkeypatch, "--no-calls")
    checks = box._checks(lines)
    word, fix = checks.get("image", ("", ""))
    assert code == 1, said
    assert word == "MISS", said
    assert "printed no version" in fix, said
    # Without an image no sandbox is tried; every later check still has its line.
    assert "sandbox" not in checks, said
    assert {"disk", "families", "push"} <= checks.keys(), said
    assert lines[-1] == f"FAIL image: {fix}", said
    assert ("image", False, fix) in doctor.checks(calls=False)


def test_push_proves_every_project_though_the_first_refuses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, KEYS)
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    box._quiet(capsys, monkeypatch, "init", "--yes")
    (first, first_name), (second, second_name) = sorted(
        (box._project(tmp, capsys, monkeypatch) for _ in range(2)),
        key=lambda added: added[1],
    )
    _ = box._hook(first, "pre-receive", "echo 'kit-remote: refused' >&2\nexit 1")
    pushed = tmp / "pushed.log"
    cat = shlex.quote(str(box.TOOLS["cat"]))
    _ = box._hook(second, "post-receive", f"{cat} >> {shlex.quote(str(pushed))}")
    refs = {first: box._refs(first), second: box._refs(second)}

    code, lines, said = box._doctor(capsys, monkeypatch, "--no-calls")
    word, fix = box._checks(lines).get("push", ("", ""))
    assert code == 1, said
    assert word == "MISS", said
    assert f"tokens/{first_name}" in fix, said
    assert "ssh key" in fix.lower(), said
    assert second_name not in fix, said
    # The second project was proved all the same: its probe branch made, then deleted.
    log = pushed.read_text(encoding="utf-8") if pushed.exists() else ""
    probes = [line.split() for line in log.splitlines() if box.PROBE.search(line)]
    assert len(probes) == PROBE_PUSHES, (log, said)
    assert re.fullmatch(r"0+", probes[1][1]), (log, said)
    assert {remote: box._refs(remote) for remote in refs} == refs
