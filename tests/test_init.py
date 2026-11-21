"""`rudnik init` shows the machine, the limits, the seats and who does each job, asks once, and writes found.toml on yes.

The walk runs under the kit's home with PATH holding only the kit's bin (test_seats.enter_home), so no host CLI, login
or container runtime shows through. An answer typed at the question comes from a real terminal (a pty), since a stdin
that is not a terminal is refused without --yes.
"""

import importlib
import json
import os
import pty
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

walk = importlib.import_module("test_seats")

# The verb this file tests, opened while the test runs so the gate's load record names it even from a warm __pycache__.
SOURCE = ROOT / "rudnik" / "verbs" / "init.py"

CLAUDE_TOKEN = "sk-" + "ant-oat01-kit-init-setup-token-0123456789"
CODEX_ACCESS = "kit-init-codex-access-token-0123456789"
CODEX_REFRESH = "kit-init-codex-refresh-token-0123456789"


def _init(
    cli: ModuleType,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
    typed: str | None = None,
) -> tuple[int, str]:
    """`rudnik init <args>` in this process; typed goes in at a terminal, else stdin is /dev/null. Its code and output."""
    master: int | None = None
    if typed is None:
        stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 -- closed below
    else:
        master, slave = pty.openpty()
        os.write(master, typed.encode())
        stdin = os.fdopen(slave, "r", encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", stdin)
    _ = capsys.readouterr()
    try:
        code = cli.main(["init", *args])
    finally:
        stdin.close()
        if master is not None:
            os.close(master)
    said = capsys.readouterr()
    return code, said.out + said.err


def test_init_shows_what_it_found_asks_once_and_writes_only_on_yes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    conf = importlib.import_module("rudnik.conf")
    detect = importlib.import_module("rudnik.detect")
    route = importlib.import_module("rudnik.route")
    bin_dir = Path(env["PATH"])
    home = Path(env["HOME"])
    found_path, mine_path = conf.found_path(), conf.mine_path()
    keys = conf.config_dir() / "keys.env"

    # A ready `claude` and nothing else: its CLI and a setup token in keys.env.
    walk.fake_cli(bin_dir, "claude", "2.1.37 (Claude Code)")
    walk.write_private(keys, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    machine = detect.machine()
    # The line spec 45 gives a box whose one family is Anthropic's, as init must print it.
    one_family = route.why_none(
        "build",
        {"claude": {"family": "anthropic", "writes": True, "state": "ready"}},
        route.load_ranks(),
    )
    assert one_family is not None
    held_reason = one_family[1]

    # `n` at the question: the whole found table and the held route are shown, and nothing is written.
    _, said = _init(cli, capsys, monkeypatch, typed="n\n")
    assert "Use this configuration? [Y/n]" in said, said
    assert str(machine["box"]) in said, said
    assert str(machine["kernel"]) in said, said
    assert "slots" in said.lower(), said
    assert "claude" in said and "anthropic" in said, said
    assert "build -> held" in said, said
    assert "review -> held" in said, said
    assert held_reason in said, said
    assert any(
        "DEEPSEEK_API_KEY" in line and "family" in line for line in said.splitlines()
    ), said
    assert "config.toml" in said, said
    assert not found_path.exists()
    assert not mine_path.exists()

    # --yes: found.toml holds the machine, the limits a ready writer gives it, and the seat; config.toml is never made.
    code, said = _init(cli, capsys, monkeypatch, "--yes")
    assert code == 0, said
    assert "next: rudnik doctor" in said, said
    assert str(found_path) in said and str(mine_path) in said, said
    assert found_path.is_file(), said
    assert not mine_path.exists()
    assert CLAUDE_TOKEN not in found_path.read_text(encoding="utf-8")
    assert CLAUDE_TOKEN not in said
    loaded = conf.load()
    assert loaded["machine"]["box"] == machine["box"], loaded
    assert loaded["limits"] == detect.limits(loaded["machine"], 1), loaded
    assert loaded["seats"]["claude"]["family"] == "anthropic", loaded
    assert loaded["seats"]["claude"]["state"] == "ready", loaded

    # A ready `codex` joins: Claude builds, Codex reviews, nothing is held, and the new seat shows as a change.
    walk.fake_cli(bin_dir, "codex", "codex-cli 0.58.0")
    walk.write_private(
        home / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    code, said = _init(cli, capsys, monkeypatch, "--yes")
    assert code == 0, said
    assert "build -> claude" in said, said
    assert "review -> codex" in said, said
    assert not any("-> held" in line for line in said.splitlines()), said
    assert held_reason not in said, said
    assert any("seats.codex" in line and "->" in line for line in said.splitlines()), (
        said
    )
    assert conf.load()["seats"]["codex"]["family"] == "openai"

    # An interactive Claude login and no token: the screen names the command that makes the login the kit uses.
    keys.unlink()
    walk.write_private(home / ".claude" / ".credentials.json", '{"claudeAiOauth": {}}')
    _, said = _init(cli, capsys, monkeypatch, typed="n\n")
    assert "claude setup-token" in said, said

    # What you set in config.toml is never rewritten, and still wins over what was found.
    walk.write_private(mine_path, "[limits]\nslots = 1\n")
    before = mine_path.read_bytes()
    code, said = _init(cli, capsys, monkeypatch, "--yes")
    assert code == 0, said
    assert mine_path.read_bytes() == before
    assert conf.load()["limits"]["slots"] == 1

    # No terminal and no --yes: refused, naming the flag, and found.toml is left as it was.
    found_before = found_path.read_bytes()
    code, said = _init(cli, capsys, monkeypatch)
    assert code == 2, said
    assert "--yes" in said, said
    assert found_path.read_bytes() == found_before
    assert SOURCE.read_text(encoding="utf-8")
