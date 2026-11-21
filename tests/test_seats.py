"""Seats are found, not listed: each model account this box can use, and what each one still needs.

Both walks run under the kit's home with PATH holding only the kit's bin, so a real CLI or login on the
host never shows through, and every credential the walk writes is a made-up string it can look for.
"""

import dataclasses
import importlib
import json
import os
import re
import shutil
import stat
import sys
import time
from collections.abc import Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

# Host variables that name a model account or where one lives: none may reach the walk.
ACCOUNT_PREFIXES = (
    "ANTHROPIC_",
    "CLAUDE_",
    "CODEX_",
    "OPENAI_",
    "KIMI_",
    "MOONSHOT_",
    "DEEPSEEK_",
)

CLAUDE_VERSION = "2.1.37"
CODEX_VERSION = "0.58.0"
MINE_VERSION = "3.4.5"

# The walks set PATH to the kit's bin alone, so a fake that sleeps names sleep by its full path, found now.
SLEEP = shutil.which("sleep") or "/bin/sleep"

CLAUDE_TOKEN = "sk-" + "ant-oat01-kit-setup-token-0123456789"
DEEPSEEK_KEY = "sk-" + "kit-deepseek-key-0123456789"
CODEX_ACCESS = "kit-codex-access-token-0123456789"
CODEX_REFRESH = "kit-codex-refresh-token-0123456789"
CODEX_ID = "kit-codex-id-token-0123456789"
INTERACTIVE_ACCESS = "sk-" + "ant-oat01-kit-interactive-access-0123456789"
INTERACTIVE_REFRESH = "sk-" + "ant-ort01-kit-interactive-refresh-0123456789"
OPENAI_KEY = "sk-" + "proj-kit-openai-api-key-0123456789"


def field(seat: object, name: str) -> object:
    """A seat's field, whether found() gives a mapping or an object."""
    return seat[name] if isinstance(seat, Mapping) else getattr(seat, name)


def fake_cli(bin_dir: Path, name: str, says: str) -> Path:
    """bin_dir/<name>: answers --version with says, and refuses anything else (finding a seat never calls a model)."""
    cli = bin_dir / name
    cli.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then\n'
        f"    echo '{says}'\n"
        "    exit 0\n"
        "fi\n"
        'echo "fake: unexpected call: $*" >&2\n'
        "exit 2\n",
        encoding="utf-8",
    )
    cli.chmod(0o755)
    return cli


def enter_home(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The kit's home with PATH only its bin and no account variable, set in os.environ and returned as a dict."""
    kit = importlib.import_module("kit")
    env = {
        name: value
        for name, value in kit.home(tmp).items()
        if not name.startswith(ACCOUNT_PREFIXES)
    }
    env["PATH"] = str(Path(tmp).resolve() / "bin")
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        env.pop(name, None)
    sync(env, monkeypatch)
    return env


def sync(env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Make os.environ exactly env, so found() sees the same box through env= and through the process."""
    for name in list(os.environ):
        if name not in env:
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def write_private(path: Path, text: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def renamed(item: object, old: str, new: str) -> object:
    """item with old replaced by new in every string inside it."""
    if isinstance(item, str):
        return item.replace(old, new)
    if isinstance(item, dict):
        return {name: renamed(value, old, new) for name, value in item.items()}
    if isinstance(item, list):
        return [renamed(value, old, new) for value in item]
    return item


def test_seats_are_found_from_the_clis_and_keys_a_box_has(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = enter_home(tmp_path, monkeypatch)
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    bin_dir = Path(env["PATH"])
    home = Path(env["HOME"])
    claude_cli = fake_cli(bin_dir, "claude", f"{CLAUDE_VERSION} (Claude Code)")
    fake_cli(bin_dir, "codex", f"codex-cli {CODEX_VERSION}")

    # Two CLIs and no login: both are seats that need one, each need naming the command that makes it.
    found = seats.found(env)
    assert {"claude", "codex"} <= set(found), found
    assert "kimi" not in found and "deepseek" not in found, found
    for name, make in (("claude", "claude setup-token"), ("codex", "codex login")):
        assert field(found[name], "state") == "needs", found[name]
        need = str(field(found[name], "need"))
        assert make in need, need
        assert "\n" not in need, need

    # The setup token in a mode-600 keys.env and a ChatGPT sign-in with both tokens: both are ready.
    keys_env = conf.config_dir() / "keys.env"
    write_private(keys_env, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    write_private(
        home / ".codex" / "auth.json",
        json.dumps(
            {
                "OPENAI_API_KEY": None,
                "tokens": {
                    "id_token": CODEX_ID,
                    "access_token": CODEX_ACCESS,
                    "refresh_token": CODEX_REFRESH,
                    "account_id": "kit-account",
                },
                "last_refresh": "2026-11-12T09:00:00Z",
            }
        ),
    )
    found = seats.found(env)
    expected = {
        "claude": ("anthropic", CLAUDE_VERSION),
        "codex": ("openai", CODEX_VERSION),
    }
    for name, (family, version) in expected.items():
        seat = found[name]
        assert field(seat, "state") == "ready", seat
        assert field(seat, "family") == family, seat
        assert field(seat, "version") == version, seat
        assert field(seat, "via") == "cli", seat

    # A DeepSeek key in the environment is a metered seat reached by key; Kimi, with no key, is never listed.
    env["DEEPSEEK_API_KEY"] = DEEPSEEK_KEY
    sync(env, monkeypatch)
    found = seats.found(env)
    deepseek = found["deepseek"]
    assert field(deepseek, "state") == "ready", deepseek
    assert field(deepseek, "via") == "key", deepseek
    assert field(deepseek, "metered") is True, deepseek
    assert "kimi" not in found, found

    # The key runs through the claude CLI: without it the seat names that CLI.
    claude_cli.unlink()
    found = seats.found(env)
    assert field(found["deepseek"], "state") == "needs", found["deepseek"]
    assert "claude CLI" in str(field(found["deepseek"], "need")), found["deepseek"]
    assert "kimi" not in found, found
    fake_cli(bin_dir, "claude", f"{CLAUDE_VERSION} (Claude Code)")

    # A keys.env that others can read is not read: the token and key in it count for nothing, and the seat says chmod 600.
    del env["DEEPSEEK_API_KEY"]
    sync(env, monkeypatch)
    write_private(
        keys_env,
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
        mode=0o644,
    )
    found = seats.found(env)
    assert field(found["claude"], "state") == "needs", found["claude"]
    assert "chmod 600" in str(field(found["claude"], "need")), found["claude"]
    if "deepseek" in found:
        assert field(found["deepseek"], "state") == "needs", found["deepseek"]

    # Holding the claude token alone, the loose file is still not read, and no key seat is listed because of it.
    write_private(keys_env, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n", mode=0o644)
    found = seats.found(env)
    assert field(found["claude"], "state") == "needs", found["claude"]
    assert "chmod 600" in str(field(found["claude"], "need")), found["claude"]
    assert "kimi" not in found and "deepseek" not in found, found
    write_private(
        keys_env,
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
        mode=0o644,
    )

    # Made private again, the same file gives both the token and the key.
    keys_env.chmod(0o600)
    found = seats.found(env)
    assert field(found["claude"], "state") == "ready", found["claude"]
    assert field(found["deepseek"], "state") == "ready", found["deepseek"]
    assert field(found["deepseek"], "via") == "key", found["deepseek"]
    assert "kimi" not in found, found

    # A [vendors.mine] table in config.toml, with its binary on PATH, is a seat. The spec names no key for the
    # binary, so the user's table is Claude's shipped one with its binary renamed.
    mine_table = renamed(seats.table()["claude"], "claude", "mine")
    conf.mine_path().write_text(
        conf.dump({"vendors": {"mine": mine_table}}), encoding="utf-8"
    )
    assert "[vendors.mine]" in conf.mine_path().read_text(encoding="utf-8")
    assert "mine" in seats.table()
    fake_cli(bin_dir, "mine", f"mine {MINE_VERSION}")
    found = seats.found(env)
    assert "mine" in found, found
    assert {"claude", "codex", "deepseek"} <= set(found), found

    # A [vendors.bare] table with no family, its binary on PATH, is listed and needs, naming family; nothing raises.
    bare_table = renamed(seats.table()["claude"], "claude", "bare")
    assert isinstance(bare_table, dict)
    del bare_table["family"]
    conf.mine_path().write_text(
        conf.dump({"vendors": {"mine": mine_table, "bare": bare_table}}),
        encoding="utf-8",
    )
    fake_cli(bin_dir, "bare", "bare 1.0.0")
    found = seats.found(env)
    assert field(found["bare"], "state") == "needs", found["bare"]
    assert "family" in str(field(found["bare"], "need")), found["bare"]
    assert "mine" in found, found

    # `rudnik seats`: one line a seat, each beginning with its name, and no key or token anywhere in what it prints.
    capsys.readouterr()
    assert cli.main(["seats"]) == 0
    printed = capsys.readouterr()
    lines = [line for line in printed.out.splitlines() if line.strip()]
    assert sorted(line.split()[0] for line in lines) == sorted(found), printed.out
    for secret in (CLAUDE_TOKEN, DEEPSEEK_KEY, CODEX_ACCESS, CODEX_REFRESH, CODEX_ID):
        assert secret not in printed.out + printed.err, secret

    # DeepSeek publishes no fixed id, so its seat is unpinned and its line says so; Claude and Codex are pinned.
    assert field(found["deepseek"], "pinned") is False, found["deepseek"]
    assert field(found["claude"], "pinned") is True, found["claude"]
    assert field(found["codex"], "pinned") is True, found["codex"]
    by_name = {line.split()[0]: line for line in lines}
    assert "unpinned" in by_name["deepseek"], by_name["deepseek"]
    assert "unpinned" not in by_name["claude"], by_name["claude"]
    assert "unpinned" not in by_name["codex"], by_name["codex"]

    # No shipped model id is a floating `latest`: an alias would change the model under a recorded verdict.
    shipped = importlib.import_module("rudnik.vendors").load()
    assert {"claude", "codex", "kimi", "deepseek"} <= set(shipped), shipped
    assert shipped["deepseek"].get("pinned") is False, shipped["deepseek"]
    for name, vendor in shipped.items():
        models = vendor.get("models")
        assert isinstance(models, dict) and models, (name, models)
        for role, model_id in models.items():
            assert isinstance(model_id, str), (name, role, model_id)
            assert model_id != "latest", (name, role, model_id)
            assert not model_id.endswith("-latest"), (name, role, model_id)


def test_a_login_the_kit_cannot_carry_is_refused_with_the_command_that_makes_the_one_it_can(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = enter_home(tmp_path, monkeypatch)
    seats = importlib.import_module("rudnik.seats")
    cli = importlib.import_module("rudnik.cli")
    bin_dir = Path(env["PATH"])
    home = Path(env["HOME"])
    fake_cli(bin_dir, "claude", f"{CLAUDE_VERSION} (Claude Code)")
    fake_cli(bin_dir, "codex", f"codex-cli {CODEX_VERSION}")

    # An interactive Claude login and no setup token: refused, with the command and the file that make the one it can carry.
    credentials = home / ".claude" / ".credentials.json"
    write_private(
        credentials,
        json.dumps(
            {
                "claudeAiOauth": {
                    "accessToken": INTERACTIVE_ACCESS,
                    "refreshToken": INTERACTIVE_REFRESH,
                    "expiresAt": 1893456000000,
                    "scopes": ["user:inference"],
                }
            }
        ),
    )
    # A Codex login that is only an API key: refused, with the command that makes the ChatGPT sign-in.
    auth = home / ".codex" / "auth.json"
    write_private(auth, json.dumps({"OPENAI_API_KEY": OPENAI_KEY}))

    def fingerprint(path: Path) -> tuple[bytes, int, int]:
        info = path.stat()
        return path.read_bytes(), info.st_mtime_ns, stat.S_IMODE(info.st_mode)

    before = {path: fingerprint(path) for path in (credentials, auth)}

    found = seats.found(env)
    claude = found["claude"]
    assert field(claude, "state") == "needs", claude
    need = str(field(claude, "need"))
    assert "interactive" in need.lower(), need
    assert re.search(r"\bnot\b|n't", need), need
    assert "claude setup-token" in need, need
    assert "keys.env" in need, need
    assert "\n" not in need, need

    codex = found["codex"]
    assert field(codex, "state") == "needs", codex
    assert "codex login" in str(field(codex, "need")), codex

    capsys.readouterr()
    assert cli.main(["seats"]) == 0
    first = capsys.readouterr()
    assert fingerprint(auth) == before[auth], auth

    # A ChatGPT sign-in whose refresh token is empty is a copy made for a sandbox: no login to build on.
    write_private(
        auth,
        json.dumps(
            {
                "OPENAI_API_KEY": None,
                "tokens": {
                    "id_token": CODEX_ID,
                    "access_token": CODEX_ACCESS,
                    "refresh_token": "",
                    "account_id": "kit-account",
                },
                "last_refresh": "2026-11-12T09:00:00Z",
            }
        ),
    )
    before[auth] = fingerprint(auth)
    found = seats.found(env)
    codex = found["codex"]
    assert field(codex, "state") == "needs", codex
    assert "codex login" in str(field(codex, "need")), codex
    assert field(found["claude"], "state") == "needs", found["claude"]

    assert cli.main(["seats"]) == 0
    second = capsys.readouterr()

    # Neither refused file was changed, copied anywhere under the kit's home, or printed.
    for path, print_ in before.items():
        assert fingerprint(path) == print_, path
    secrets = (
        INTERACTIVE_ACCESS,
        INTERACTIVE_REFRESH,
        OPENAI_KEY,
        CODEX_ACCESS,
        CODEX_ID,
    )
    for path in tmp_path.rglob("*"):
        if path.is_file() and not path.is_symlink() and path not in before:
            data = path.read_bytes()
            for secret in secrets:
                assert secret.encode() not in data, (path, secret)
    printed = first.out + first.err + second.out + second.err
    for secret in secrets:
        assert secret not in printed, secret


def seat_values(seat: object) -> dict[str, object]:
    """Every value a seat holds, whatever kind of record found() gives."""
    if isinstance(seat, Mapping):
        return dict(seat)
    if dataclasses.is_dataclass(seat) and not isinstance(seat, type):
        return {
            item.name: getattr(seat, item.name) for item in dataclasses.fields(seat)
        }
    as_dict = getattr(seat, "_asdict", None)
    if callable(as_dict):
        return dict(as_dict())
    return dict(vars(seat))


def test_a_seat_is_judged_by_the_edges_not_by_a_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    started = time.monotonic()
    planted = {
        "process token": "sk-" + "ant-oat01-kit-process-token-0123456789",
        "process key": "sk-" + "kit-process-deepseek-0123456789",
        "process access": "kit-process-access-0123456789",
        "process refresh": "kit-process-refresh-0123456789",
        "file token": "sk-" + "ant-oat01-kit-file-token-0123456789",
        "env token": "sk-" + "ant-oat01-kit-env-token-0123456789",
        "quoted token": "sk-" + "ant-oat01-kit-quoted-token-0123456789",
        "commented kimi": "sk-" + "kit-commented-kimi-0123456789",
        "earlier kimi": "sk-" + "kit-earlier-kimi-0123456789",
        "access": "kit-edge-access-0123456789",
        "refresh": "kit-edge-refresh-0123456789",
        "broken access": "kit-broken-json-access-0123456789",
        "listed access": "kit-listed-json-access-0123456789",
        "listed refresh": "kit-listed-json-refresh-0123456789",
    }
    seen: list[dict[str, object]] = []

    def find(env: dict[str, str]) -> dict[str, object]:
        found = seats.found(env)
        seen.extend(seat_values(seat) for seat in found.values())
        return found

    def chatgpt_login(access: str, refresh: str) -> str:
        return json.dumps(
            {
                "OPENAI_API_KEY": None,
                "tokens": {
                    "id_token": "kit-id",
                    "access_token": access,
                    "refresh_token": refresh,
                    "account_id": "kit-account",
                },
                "last_refresh": "2026-11-12T09:00:00Z",
            }
        )

    # Two homes: the process's, with both CLIs, a ChatGPT sign-in, a token and a key; and env's, with a codex alone.
    env = enter_home(tmp_path / "env", monkeypatch)
    process = enter_home(tmp_path / "process", monkeypatch)
    for name in ("RUDNIK_CONFIG", "RUDNIK_STATE"):
        env[name] = process[name]
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    fake_cli(Path(process["PATH"]), "claude", "1.0.0 (Claude Code)")
    fake_cli(Path(process["PATH"]), "codex", "codex-cli 1.0.0")
    write_private(
        Path(process["HOME"]) / ".codex" / "auth.json",
        chatgpt_login(planted["process access"], planted["process refresh"]),
    )
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", planted["process token"])
    monkeypatch.setenv("DEEPSEEK_API_KEY", planted["process key"])
    env_bin = Path(env["PATH"])
    env_home = Path(env["HOME"])
    auth = env_home / ".codex" / "auth.json"
    fake_cli(env_bin, "codex", "codex-cli 2.2.2")

    # found(env) sees env's PATH, HOME and variables alone: one codex, env's version, no login in env's home.
    found = find(env)
    assert set(found) == {"codex"}, found
    assert field(found["codex"], "version") == "2.2.2", found["codex"]
    assert field(found["codex"], "state") == "needs", found["codex"]
    write_private(auth, chatgpt_login(planted["access"], planted["refresh"]))
    found = find(env)
    assert field(found["codex"], "state") == "ready", found["codex"]

    # From here the process is env, so `rudnik seats` sees the same box.
    sync(env, monkeypatch)
    fake_cli(env_bin, "claude", "2.1.37 (Claude Code)")

    # An empty token and a whitespace key are absent: claude needs its setup token, deepseek is not listed.
    env["CLAUDE_CODE_OAUTH_TOKEN"] = ""
    env["DEEPSEEK_API_KEY"] = " \t "
    sync(env, monkeypatch)
    found = find(env)
    assert field(found["claude"], "state") == "needs", found["claude"]
    assert "claude setup-token" in str(field(found["claude"], "need")), found["claude"]
    assert "deepseek" not in found, found

    # An empty environment token falls through to keys.env; a token in the environment wins over a different one there.
    keys_env = conf.config_dir() / "keys.env"
    write_private(keys_env, f"CLAUDE_CODE_OAUTH_TOKEN={planted['file token']}\n")
    found = find(env)
    assert field(found["claude"], "state") == "ready", found["claude"]
    env["CLAUDE_CODE_OAUTH_TOKEN"] = planted["env token"]
    sync(env, monkeypatch)
    found = find(env)
    assert field(found["claude"], "state") == "ready", found["claude"]
    del env["CLAUDE_CODE_OAUTH_TOKEN"]
    sync(env, monkeypatch)

    # keys.env: comments, blank and pairless lines are skipped, `export ` and the spaces and quotes round a value are
    # stripped, and a later line wins. A quoted blank is still blank, so deepseek and kimi are not listed.
    write_private(
        keys_env,
        f"# the kit's keys; KIMI_API_KEY={planted['commented kimi']}\n"
        "\n"
        "this line holds no pair\n"
        f'  export CLAUDE_CODE_OAUTH_TOKEN = "{planted["quoted token"]}"  \n'
        "DEEPSEEK_API_KEY='   '\n"
        f"KIMI_API_KEY={planted['earlier kimi']}\n"
        "KIMI_API_KEY=\n",
    )
    found = find(env)
    assert field(found["claude"], "state") == "ready", found["claude"]
    assert "deepseek" not in found, found
    assert "kimi" not in found, found

    # An auth.json that is not JSON, a JSON list or a folder is no login: codex needs `codex login`.
    bad_logins: list[str | None] = [
        '{"tokens": {"access_token": "' + planted["broken access"] + '", ',
        json.dumps(
            [
                json.loads(
                    chatgpt_login(planted["listed access"], planted["listed refresh"])
                )
            ]
        ),
        None,
    ]
    for bad in bad_logins:
        if auth.is_file():
            auth.unlink()
        if bad is None:
            auth.mkdir()
        else:
            write_private(auth, bad)
        found = find(env)
        assert field(found["codex"], "state") == "needs", (bad, found["codex"])
        assert "codex login" in str(field(found["codex"], "need")), (
            bad,
            found["codex"],
        )
    auth.rmdir()
    write_private(auth, chatgpt_login(planted["access"], planted["refresh"]))

    # A --version that outlives 5 s, or exits 1, gives version `?`, though each printed one; the seat is judged on its login.
    sleeper = env_bin / "claude"
    sleeper.write_text(
        f"#!/bin/sh\necho '9.9.9 (Claude Code)'\nexec {SLEEP} 30\n", encoding="utf-8"
    )
    sleeper.chmod(0o755)
    failing = env_bin / "codex"
    failing.write_text("#!/bin/sh\necho 'codex-cli 8.8.8'\nexit 1\n", encoding="utf-8")
    failing.chmod(0o755)
    found = find(env)
    for name in ("claude", "codex"):
        assert field(found[name], "version") == "?", found[name]
        assert field(found[name], "state") == "ready", found[name]

    # A --version that prints no version gives `?`; with no token claude still needs its setup token.
    fake_cli(env_bin, "claude", "Claude Code, build unknown")
    keys_env.unlink()
    found = find(env)
    assert field(found["claude"], "version") == "?", found["claude"]
    assert field(found["claude"], "state") == "needs", found["claude"]
    assert "claude setup-token" in str(field(found["claude"], "need")), found["claude"]

    # No planted token or key is in any seat it found, nor in what `rudnik seats` prints.
    capsys.readouterr()
    assert cli.main(["seats"]) == 0
    printed = capsys.readouterr()
    held = repr(seen)
    for what, secret in planted.items():
        assert secret not in held, what
        assert secret not in printed.out + printed.err, what
    assert time.monotonic() - started < 20, "the walk took 20 s or more"
