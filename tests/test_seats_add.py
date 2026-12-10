"""Several seats of one vendor: `rudnik seat add` names a second login of a vendor, and a build call moves to it when the
first runs out (spec 106). Walked with the workers plug-in installed from plugins/workers as `uv tool install --with` would,
the kit's scripted model as the one `claude` both seats run, and each seat's token carried into its call by the box.

A seat config.toml switches off is never read, probed or renewed (spec 143): walked with stand-ins `codex` and `claude`
that log each run, a Codex login whose every open is seen and every name looked up for a token or key, through init,
doctor, one loop tick, a direct quota probe and a direct call."""

import builtins
import importlib
import io
import json
import os
import shlex
import shutil
import sys
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import call, cli, conf, creds, image, loop, probe, quota, role, route, seats

FIRST_TOKEN = "kit-claude-first-token"
SECOND_TOKEN = "kit-claude-second-token"
SECOND_VAR = "CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2"
PROMPT = "Build the feature."
BUILT = "built the feature"
PROJECT = "p"
OFF = "off (config.toml)"
CLAUDE_TOKEN = "kit-claude-off-token"
CLAUDE_VAR = "CLAUDE_CODE_OAUTH_TOKEN"
DEEPSEEK_KEY = "kit-deepseek-key"
# Two rows the user lays over the vendor table that log in with Claude's token, one as a token seat, one as a key seat.
SHARERS = ("anthropic-team", "anthropic-metered")
SHARED = "".join(
    f'\n[vendors.{name}]\nfamily = "anthropic"\ncommand = ["claude"]\n\n'
    f'[vendors.{name}.login]\nkind = "{kind}"\nname = "CLAUDE_CODE_OAUTH_TOKEN"\nmake = "claude setup-token"\n'
    for name, kind in zip(SHARERS, ("token", "key"), strict=True)
)
# The host's `codex` beside rudnik-core: each run is one line of its arguments in a log; it answers --version, else fails.
CODEX_STANDIN = (
    "#!/bin/sh\n"
    "printf '%s\\n' \"$*\" >> {runs}\n"
    'if [ "$1" = "--version" ]; then echo "codex-cli 0.58.0"; exit 0; fi\n'
    "exit 1\n"
)
# The host's `claude`, which DeepSeek's key also runs through: the same log of runs, its own version.
CLAUDE_STANDIN = CODEX_STANDIN.replace("codex-cli 0.58.0", "2.1.37 (Claude Code)")


def _shim(tmp: Path, name: str, *answers: str) -> Path:
    """tmp/bin/<name>: answers --version itself (finding a seat spends no answer), else is the kit's model."""
    real = kit.model(tmp / "models", name, *answers)
    shim = tmp / "bin" / name
    shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return tmp / "models" / "calls" / name


def _seat(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    _ = capsys.readouterr()
    code = cli.main(["seat", *args])
    said = capsys.readouterr()
    return code, said.out + said.err


def test_a_second_seat_of_one_vendor_takes_the_call_when_the_first_runs_out(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_", "CLAUDE_CODE_OAUTH_TOKEN")):
            monkeypatch.delenv(name)
    for name in ("KIMI_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    env = kit.home(tmp_path)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])

    site = tmp_path / "site"
    site.mkdir()
    _ = kit.plugin("workers", site, monkeypatch)

    # One `claude` both seats run: its first call answers the vendor's quota words, its second builds. Each call keeps
    # the token its environment held, so the walk sees which login each seat's call carried.
    seen = tmp_path / "seen"
    seen.mkdir()
    keep = 'printf %s "$CLAUDE_CODE_OAUTH_TOKEN" > {}'
    calls = _shim(
        tmp_path,
        "claude",
        f"{keep.format(shlex.quote(str(seen / '1')))}; echo 'Claude usage limit reached' >&2; exit 1",
        f"{keep.format(shlex.quote(str(seen / '2')))}; echo {shlex.quote(BUILT)}",
    )
    # Codex, a family that can review a build of Claude's: logged in, never called.
    codex_calls = _shim(tmp_path, "codex")
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True)
    codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')

    code, said = _seat(capsys, "add", "claude", "claude-2")
    assert code == 0, said
    # `add` keeps no copy of the role ranks (spec 385): no `[roles]` table, yet every role that ranks claude names
    # claude-2 right after it, and a later release's lists still reach the box.
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    assert "roles" not in mine, mine.get("roles")
    shipped = tomllib.loads(route.SHIPPED.read_text(encoding="utf-8"))
    ranks = route.load_ranks()
    for listed, names in shipped.items():
        if "claude" not in names:
            continue
        at = names.index("claude") + 1
        assert ranks[listed] == [*names[:at], "claude-2", *names[at:]], (
            listed,
            ranks[listed],
        )
    # A seat is not a vendor to add a seat of: the refusal names the vendor to use, and nothing is written.
    before = conf.mine_path().read_bytes()
    code, said = _seat(capsys, "add", "claude-2", "claude-3")
    assert code == 2, said
    assert "rudnik seat add claude " in said, said
    assert conf.mine_path().read_bytes() == before, "a refused add wrote config.toml"
    conf.write_atomic(
        seats.keys_path(),
        f"CLAUDE_CODE_OAUTH_TOKEN={FIRST_TOKEN}\n{SECOND_VAR}={SECOND_TOKEN}\n",
    )

    found = seats.found()
    for name in ("claude", "claude-2"):
        assert name in found, (name, sorted(found))
        assert found[name].family == "anthropic", (name, found[name])
        assert found[name].state == "ready", (name, found[name])

    # A build: Claude's first seat is spent, so its second seat builds, with its own token, and the first is paused.
    state = conf.state_dir().resolve()
    tree, homes = state / "trees" / "f", state / "features" / "f" / "homes"
    for folder in (tree, homes):
        folder.mkdir(parents=True)
    attempts: list[dict[str, object]] = []
    got = role.ask(
        "build",
        PROMPT,
        cwd=tree,
        box=creds.box(tree, "build", homes, "build"),
        record=attempts.append,
    )
    assert [(a["seat"], a["state"]) for a in attempts] == [
        ("claude", "quota"),
        ("claude-2", "ok"),
    ], (attempts, got)
    assert (got.state, got.seat, got.family) == ("ok", "claude-2", "anthropic"), got
    assert BUILT in got.text, got
    assert (seen / "1").read_text(encoding="utf-8") == FIRST_TOKEN
    assert (seen / "2").read_text(encoding="utf-8") == SECOND_TOKEN, (
        "claude-2's CLI did not see its own token as CLAUDE_CODE_OAUTH_TOKEN"
    )
    paused = quota.paused(time.time())
    assert "claude" in paused, paused
    assert "claude-2" not in paused, paused
    assert len(list(calls.glob("*.claim"))) == 2
    assert not list(codex_calls.glob("*.claim")), "the reviewer's family built"

    # A file login cannot be a second seat; a shipped vendor is not a seat the verb added, and nothing is written.
    code, said = _seat(capsys, "add", "codex", "codex-2")
    assert code == 2, said
    before = conf.mine_path().read_bytes()
    code, said = _seat(capsys, "remove", "claude")
    assert code == 2, said
    assert conf.mine_path().read_bytes() == before, "a refused remove wrote config.toml"

    # The seat it added comes out whole: its table, and its name from every role list.
    code, said = _seat(capsys, "remove", "claude-2")
    assert code == 0, said
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    assert "claude-2" not in mine.get("vendors", {}), mine
    for listed, names in mine.get("roles", {}).items():
        assert "claude-2" not in names, (listed, names)
    assert route.load_ranks() == {
        listed: list(names) for listed, names in shipped.items()
    }, "the ranks still name the removed seat"


# A walk's steps by name: the runs of the stand-in each made, the opens of the login and the names looked up, and what
# it printed.
Seen = dict[str, tuple[list[str], list[str], str]]


def _found(name: str) -> conf.Table:
    """Seat name's record in found.toml."""
    tables = conf.found()["seats"]
    assert conf.is_table(tables)
    record = tables[name]
    assert conf.is_table(record)
    return record


def _standin(bin_dir: Path, name: str, script: str, runs: Path) -> None:
    standin = bin_dir / name
    _ = standin.write_text(script.format(runs=shlex.quote(str(runs))), encoding="utf-8")
    standin.chmod(0o755)


def test_a_seat_config_toml_switches_off_is_never_run_or_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # git for the project's clone, env and sh for the call no sandbox wraps: the only host tools on PATH.
    tools = {name: shutil.which(name) for name in ("git", "env", "sh")}
    walk = importlib.import_module("test_seats")
    env = walk.enter_home(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    bin_dir, home = Path(env["PATH"]), Path(env["HOME"])
    for name, tool in tools.items():
        assert tool is not None, name
        (bin_dir / name).symlink_to(tool)
    codex_runs, claude_runs = tmp_path / "codex-runs", tmp_path / "claude-runs"
    _standin(bin_dir, "codex", CODEX_STANDIN, codex_runs)
    login = home / ".codex" / "auth.json"
    walk.write_private(
        login,
        json.dumps(
            {"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}
        ),
    )
    # A project the loop ticks: its clone under the state folder, of a remote with one commit.
    origin = kit.remote(tmp_path, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(origin, conf.state_dir() / PROJECT / "main", kit.home(tmp_path))

    # Every open of Codex's login, whichever way this process opens it, and every name a token or key is looked up by.
    seen_by: list[str] = []

    def watched(opener: Callable[..., object]) -> Callable[..., object]:
        def opening(file: object, *args: object, **kwargs: object) -> object:
            path = file if isinstance(file, str | bytes | os.PathLike) else None
            if path is not None and os.path.abspath(os.fsdecode(path)) == str(login):
                seen_by.append("login")
            return opener(file, *args, **kwargs)

        return opening

    monkeypatch.setattr(io, "open", watched(io.open))
    monkeypatch.setattr(builtins, "open", watched(builtins.open))
    monkeypatch.setattr(os, "open", watched(os.open))
    lookup = seats._lookup  # pyright: ignore[reportPrivateUsage]

    def looked_up(name: str, *args: object, **kwargs: object) -> str:
        seen_by.append(name)
        return lookup(name, *args, **kwargs)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(seats, "_lookup", looked_up)

    def ran(runs: Path) -> list[str]:
        return runs.read_text(encoding="utf-8").splitlines() if runs.exists() else []

    def init() -> None:
        assert cli.main(["init", "--yes"]) == 0, capsys.readouterr()

    def doctor() -> None:
        _ = cli.main(["doctor"])

    def tick() -> None:
        loop.tick(PROJECT)

    tree = tmp_path / "tree"
    tree.mkdir()
    got: list[call.Result] = []

    def attempt(seat: str) -> Callable[[], None]:
        def direct() -> None:
            row = seats.table()[seat]
            assert conf.is_table(row)
            models = row["models"]
            assert conf.is_table(models)
            model = str(models["review"])
            got.append(call.attempt(seat, row, model, "Say ok.", cwd=tree, timeout=30))

        return direct

    def walked(runs: Path, *steps: tuple[str, Callable[[], None]]) -> Seen:
        seen: Seen = {}
        for name, step in steps:
            before, heard = len(ran(runs)), len(seen_by)
            _ = capsys.readouterr()
            step()
            said = capsys.readouterr()
            seen[name] = (ran(runs)[before:], seen_by[heard:], said.out + said.err)
        return seen

    def codex_walk() -> Seen:
        return walked(
            codex_runs,
            ("init", init),
            ("doctor", doctor),
            ("tick", tick),
            ("probe", lambda: probe.left("codex") and None),
            ("attempt", attempt("codex")),
        )

    def refused_off(got: call.Result) -> None:
        assert (got.state, got.text, got.said, got.seconds, got.rc) == (
            "refused",
            "",
            OFF,
            0.0,
            None,
        ), got

    # Codex off: nothing runs `codex` or opens its login, a direct probe included, and the direct call stops at the door.
    conf.write_atomic(
        conf.mine_path(), 'sandbox = "none"\n\n[seats.codex]\nuse = false\n'
    )
    seen = codex_walk()
    for name, (runs_made, heard, said) in seen.items():
        assert (runs_made, heard.count("login")) == ([], 0), (name, runs_made, said)
    record = _found("codex")
    assert (record["state"], record["need"]) == ("needs", OFF), record
    assert seats.found()["codex"].version == seats.UNKNOWN_VERSION
    doctor_said = seen["doctor"][2]
    assert doctor_said.count(OFF) == 1, doctor_said
    told = [line for line in doctor_said.splitlines() if "seat-codex" in line]
    assert len(told) == 1 and OFF in told[0], doctor_said
    refused_off(got[-1])
    assert (ran(codex_runs), seen_by.count("login")) == ([], 0)

    # Codex on: every step reads its login and runs `codex` as it does today.
    conf.write_atomic(
        conf.mine_path(), 'sandbox = "none"\n\n[seats.codex]\nuse = true\n'
    )
    seen = codex_walk()
    for name, (runs_made, heard, said) in seen.items():
        assert runs_made and "login" in heard, (name, runs_made, heard, said)
    assert _found("codex")["state"] == "ready"
    assert "--version" in seen["init"][0], seen["init"]
    assert [r for r in seen["doctor"][0] if r.startswith("exec ")], seen["doctor"]
    assert "app-server" in seen["tick"][0], seen["tick"]
    assert "app-server" in seen["probe"][0], seen["probe"]
    assert [r for r in seen["attempt"][0] if r.startswith("exec ")], seen["attempt"]
    assert got[-1].state != "refused", got[-1]

    # Claude, the token seat: its stand-in on PATH, its token in a mode-600 keys.env beside DeepSeek's key.
    _standin(bin_dir, "claude", CLAUDE_STANDIN, claude_runs)
    walk.write_private(
        conf.config_dir() / "keys.env",
        f"{CLAUDE_VAR}={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
    )

    # What a direct lookup of Claude's token gave, and the variables a call's box carried into Claude's call (spec 145).
    tokens: list[str] = []
    carried: list[dict[str, str]] = []
    boxed_tree = conf.state_dir().resolve() / "trees" / "walk"
    homes = conf.state_dir().resolve() / "features" / "walk" / "homes"
    for folder in (boxed_tree, homes):
        folder.mkdir(parents=True, exist_ok=True)

    def secret() -> None:
        tokens.append(seats.secret(CLAUDE_VAR))

    def box() -> None:
        env: dict[str, str] = {}
        with creds.box(boxed_tree, "build", homes, "review")("claude") as wrap:
            _ = wrap(["claude"], env)
        carried.append(env)

    def claude_walk() -> Seen:
        return walked(
            claude_runs,
            ("init", init),
            ("doctor", doctor),
            ("tick", tick),
            ("attempt", attempt("claude")),
            ("secret", secret),
            ("box", box),
        )

    # Claude off: its token's name is never looked up and `claude` runs only `--version`, for DeepSeek, which is on and
    # runs through it (spec 376); DeepSeek is found ready from keys.env.
    conf.write_atomic(
        conf.mine_path(),
        'sandbox = "none"\n\n[seats.codex]\nuse = false\n\n[seats.claude]\nuse = false\n'
        + SHARED,
    )
    seen = claude_walk()
    for name, (runs_made, heard, said) in seen.items():
        assert (set(runs_made) - {"--version"}, heard.count(CLAUDE_VAR)) == (
            set(),
            0,
        ), (
            name,
            runs_made,
            heard,
            said,
        )
    record = _found("claude")
    assert (record["state"], record["need"]) == ("needs", OFF), record
    assert _found("deepseek")["state"] == "ready", _found("deepseek")
    found = seats.found()
    assert (found["claude"].version, found["deepseek"].version) == (
        seats.UNKNOWN_VERSION,
        "2.1.37",
    ), found
    assert (
        "RUN npm install -g @anthropic-ai/claude-code@2.1.37\n"
        in image.containerfile(found)
    )
    assert (
        "--version" in seen["init"][0] and "printed no version" not in seen["doctor"][2]
    ), seen
    refused_off(got[-1])
    assert (set(ran(claude_runs)) - {"--version"}, seen_by.count(CLAUDE_VAR)) == (
        set(),
        0,
    )
    # Neither a direct seats.secret nor a box entered past the door gives an off seat's token.
    assert (tokens[-1], carried[-1].get(CLAUDE_VAR)) == ("", None), (
        tokens,
        carried,
    )
    # A seat that logs in with the off seat's token is off with it: nothing looked that name up for it, and its door refuses.
    for name in SHARERS:
        record = _found(name)
        assert (record["state"], record["need"]) == ("needs", OFF), (name, record)
        stopped = creds.door(name, time.time())
        assert stopped is not None and stopped.state == "refused", (name, stopped)

    # Claude on: its token is looked up as today, and `claude` runs.
    conf.write_atomic(
        conf.mine_path(),
        'sandbox = "none"\n\n[seats.codex]\nuse = false\n\n[seats.claude]\nuse = true\n'
        + SHARED,
    )
    seen = claude_walk()
    for name in ("init", "doctor", "tick", "secret", "box"):
        assert CLAUDE_VAR in seen[name][1], (name, seen[name])
    assert tokens[-1] == CLAUDE_TOKEN, tokens
    assert carried[-1].get(CLAUDE_VAR) == CLAUDE_TOKEN, carried
    assert "--version" in seen["init"][0], seen["init"]
    assert seen["doctor"][0] and seen["attempt"][0], (seen["doctor"], seen["attempt"])
    assert _found("claude")["state"] == "ready", _found("claude")
    assert got[-1].state != "refused", got[-1]
    for name in SHARERS:
        assert _found(name)["state"] == "ready", (name, _found(name))
