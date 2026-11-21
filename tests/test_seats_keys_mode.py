"""Beyond the locked walks: keys.env is not read when any group or other bit is set (the spec's `mode & 0o077`)."""

import importlib
from pathlib import Path

import pytest

walk = importlib.import_module("test_seats")


@pytest.mark.parametrize(
    ("mode", "state"),
    [
        (0o600, "ready"),
        (0o400, "ready"),
        (0o610, "needs"),
        (0o620, "needs"),
        (0o601, "needs"),
        (0o640, "needs"),
        (0o604, "needs"),
    ],
)
def test_keys_env_is_not_read_when_any_group_or_other_bit_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: int, state: str
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    walk.fake_cli(Path(env["PATH"]), "claude", f"{walk.CLAUDE_VERSION} (Claude Code)")
    walk.write_private(
        conf.config_dir() / "keys.env",
        f"CLAUDE_CODE_OAUTH_TOKEN={walk.CLAUDE_TOKEN}\n",
        mode=mode,
    )
    claude = seats.found(env)["claude"]
    assert claude.state == state, (oct(mode), claude)
    assert ("chmod 600" in claude.need) is (state == "needs"), claude
    assert walk.CLAUDE_TOKEN not in repr(claude), oct(mode)
