"""`rudnik init` routes the seats as config.toml sets them: a seat you switched off neither builds nor reviews."""

import importlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

walk = importlib.import_module("test_seats")

CLAUDE_TOKEN = "example-claude-token-0123456789"
CODEX_ACCESS = "example-codex-access-0123456789"
CODEX_REFRESH = "example-codex-refresh-0123456789"


def test_init_routes_by_the_seats_config_toml_switches_off(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    conf = importlib.import_module("rudnik.conf")
    bin_dir, home = Path(env["PATH"]), Path(env["HOME"])
    walk.fake_cli(bin_dir, "claude", "2.1.37 (Claude Code)")
    walk.write_private(
        conf.config_dir() / "keys.env", f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n"
    )
    walk.fake_cli(bin_dir, "codex", "codex-cli 0.58.0")
    walk.write_private(
        home / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    walk.write_private(conf.mine_path(), "[seats.codex]\nuse = false\n")
    before = conf.mine_path().read_bytes()

    with open(os.devnull, encoding="utf-8") as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        _ = capsys.readouterr()
        code = cli.main(["init", "--yes"])
    said = capsys.readouterr().out

    assert code == 0, said
    # Codex, switched off, is written to found.toml as off and nothing more (spec 143): it leaves one family.
    codex = conf.found()["seats"]["codex"]
    assert (codex["state"], codex["need"]) == ("needs", "off (config.toml)"), codex
    assert "build -> held" in said, said
    assert "review -> held" in said, said
    assert "review -> codex" not in said, said
    assert "build -> claude" not in said, said
    assert conf.mine_path().read_bytes() == before


def _seat_line(said: str, name: str) -> str:
    """The one line init says for the seat: it starts `<name>: `, and no `<name> needs:` line stands beside it."""
    lines = [line for line in said.splitlines() if line.startswith(f"{name}: ")]
    assert len(lines) == 1, said
    assert f"{name} needs:" not in said, said
    return lines[0]


def test_init_says_every_seats_answer_as_routing_uses_it_config_toml_included(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    conf = importlib.import_module("rudnik.conf")
    bin_dir = Path(env["PATH"])
    # A Claude subscription, a DeepSeek key, and a Codex CLI that is installed but was never logged in.
    walk.fake_cli(bin_dir, "claude", "2.1.37 (Claude Code)")
    walk.fake_cli(bin_dir, "codex", "codex-cli 0.58.0")
    walk.write_private(
        conf.config_dir() / "keys.env",
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={walk.DEEPSEEK_KEY}\n",
    )

    def init() -> tuple[str, dict[str, str]]:
        """What init --yes says, and its one line for each seat it found."""
        with open(os.devnull, encoding="utf-8") as stdin:
            monkeypatch.setattr(sys, "stdin", stdin)
            _ = capsys.readouterr()
            code = cli.main(["init", "--yes"])
        said = capsys.readouterr().out
        assert code == 0, said
        # found.toml opens with the one comment line that config.toml's values win over it.
        first = conf.found_path().read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("#") and "config.toml" in first and "win" in first, (
            first
        )
        found = conf.found()["seats"]
        assert {"claude", "codex", "deepseek"} <= set(found), found
        return said, {name: _seat_line(said, name) for name in found}

    # Nothing in config.toml: the subscription is on, the key off with the TOML that turns it on, Codex says how to log in.
    said, line = init()
    need = conf.found()["seats"]["codex"]["need"]
    assert conf.found()["seats"]["codex"]["state"] == "needs" and need, need
    assert line["claude"].startswith("claude: on"), said
    assert "config.toml" not in line["claude"], said
    assert line["deepseek"].startswith("deepseek: off"), said
    assert "billed by use" in line["deepseek"], said
    assert "[seats.deepseek] use = true" in line["deepseek"], said
    assert need in line["codex"], said
    assert "config.toml" not in line["codex"], said

    # config.toml switches the subscription and the unlogged CLI off and says yes to the key: found.toml still holds
    # the key's carried `use = false`, yet each line is the answer routing uses, naming config.toml as its source.
    walk.write_private(
        conf.mine_path(),
        "[seats.claude]\nuse = false\n\n[seats.codex]\nuse = false\n\n[seats.deepseek]\nuse = true\n",
    )
    said, line = init()
    assert conf.found()["seats"]["deepseek"]["use"] is False
    assert line["claude"] == "claude: off (config.toml)", said
    assert line["deepseek"].startswith("deepseek: on"), said
    assert "up to 50 calls a day" in line["deepseek"], said
    assert "(config.toml)" in line["deepseek"], said
    assert line["codex"] == "codex: off (config.toml)", said

    # config.toml's `use` that is neither true nor false leaves the subscription on, as routing takes it; and config.toml
    # that sets only the key's daily calls, over found.toml's carried yes, is named as the source of the number said.
    found = conf.found()
    found["seats"]["deepseek"].update({"use": True, "calls_day": 50})
    conf.write_found(found)
    walk.write_private(
        conf.mine_path(),
        '[seats.claude]\nuse = "true"\n\n[seats.deepseek]\ncalls_day = 12\n',
    )
    said, line = init()
    assert conf.found()["seats"]["deepseek"]["calls_day"] == 50
    assert "build -> claude" in said, said
    assert line["claude"].startswith("claude: on"), said
    assert line["deepseek"].startswith("deepseek: on"), said
    assert "up to 12 calls a day" in line["deepseek"], said
    assert "(config.toml)" in line["deepseek"], said
