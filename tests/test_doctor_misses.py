"""`rudnik doctor` turns a check that cannot be done into that check's miss and proves every project (spec 031).

The walks reuse spec 031's locked box (tests/test_doctor.py): the kit's home, the fake podman and the scripted models.

Spec 219: a tick plug-in's `unset()` line is doctor's ok check `plugin-<name>`; alerts with no [alerts] url says the
lines to add, as valid TOML, and once they are added it says nothing.
"""

import importlib
import re
import shlex
import shutil
import tomllib
from pathlib import Path

import pytest

from rudnik import conf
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
    # Spec 219: alerts is installed and not muted, and config.toml has no [alerts] url.
    (tmp / "site").mkdir()
    assert box.kit.plugin("alerts", tmp / "site", monkeypatch) == "rudnik_alerts"
    monkeypatch.delenv("RUDNIK_NO_ALERTS", raising=False)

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

    # The unset url is an ok line naming the TOML lines to add and the file they go in, never `[alerts] url = ...`.
    word, unset = checks.get("plugin-alerts", ("", ""))
    assert word == "ok", said
    for needle in ("[alerts]", 'url = "https://ntfy.sh/', str(conf.mine_path())):
        assert needle in unset, (needle, said)
    assert "[alerts] url =" not in unset, said
    # The lines added as it says, the file is still TOML and the line is gone.
    mine = conf.mine_path()
    before = mine.read_text(encoding="utf-8") if mine.exists() else ""
    _ = mine.write_text(
        before + '[alerts]\nurl = "https://alerts.example.com/t"\n', encoding="utf-8"
    )
    with mine.open("rb") as f:
        _ = tomllib.load(f)
    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-alerts"] == []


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


def test_an_analyser_this_box_cannot_run_is_named_by_doctor_and_nothing_once_each_is_found(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Spec 272: the analysers judge only notes a tool it cannot find to the reviewer, so doctor names each one not on PATH as
    an ok line `plugin-analysers`; once every table's command is found the line is gone."""
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, KEYS)
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    box._quiet(capsys, monkeypatch, "init", "--yes")
    (tmp / "site").mkdir()
    assert box.kit.plugin("analysers", tmp / "site", monkeypatch) == "rudnik_analysers"
    shipped = tomllib.loads(
        (box.ROOT / "plugins/analysers/rudnik_analysers/tools.toml").read_text("utf-8")
    )
    here = tmp / "bin" / "analyser-here"
    _ = here.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    here.chmod(0o755)
    mine = conf.mine_path()
    before = mine.read_text(encoding="utf-8") if mine.exists() else ""

    def tables(pmd: str) -> str:
        rows = [(name, "analyser-here") for name in shipped if name != "pmd"]
        return "".join(
            f'[analysers.{name}]\ncommand = ["{word}", "{{files}}"]\n'
            for name, word in [*rows, ("pmd", pmd)]
        )

    _ = mine.write_text(before + tables("analyser-not-here"), encoding="utf-8")
    _, lines, said = box._doctor(capsys, monkeypatch, "--no-calls")
    word, line = box._checks(lines).get("plugin-analysers", ("", ""))
    assert word == "ok", said
    assert line == (
        "not on PATH, so never run: analyser-not-here; the README's analysers line says how to get each"
    ), said
    _ = mine.write_text(before + tables("analyser-here"), encoding="utf-8")
    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []

    # Spec 280: once the box has a project, only a table whose files it holds at origin/main counts: pmd reads Java, so a
    # project of Python alone is not told of it; a project whose tree cannot be read names every table; once main holds a
    # Java file, pmd is named.
    _ = mine.write_text(before + tables("analyser-not-here"), encoding="utf-8")
    named = [
        (
            "plugin-analysers",
            True,
            "not on PATH, so never run: analyser-not-here; the README's analysers line says how to get each",
        )
    ]
    env = box.kit.home(tmp)
    origin = box.kit.remote(tmp, {"app.py": "x = 1\n", "README.md": "shop\n"})
    clone = box.kit.clone(origin, conf.state_dir() / "shop" / "main", env)
    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
    fresh = conf.state_dir() / "fresh" / "main"
    # A clone with no origin/main: its ls-tree fails.
    box.kit._git(env, "init", "-q", str(fresh))
    assert [
        c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"
    ] == named
    shutil.rmtree(fresh.parent)
    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
    _ = (clone / "src").mkdir()
    _ = (clone / "src" / "App.java").write_text("class App {}\n", encoding="utf-8")
    for words in (
        ["add", "-A"],
        ["commit", "-qm", "java"],
        ["push", "-q", "origin", "HEAD:main"],
    ):
        box.kit._git(env, "-C", str(clone), *words)
    assert [
        c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"
    ] == named
