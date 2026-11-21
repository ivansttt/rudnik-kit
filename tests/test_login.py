"""A login that ends is renewed, or named (spec 015).

Each walk runs the kit's scripted `codex` (and `claude`) through `call.attempt` with `creds.box` and no sandbox, the
kit's home as the host's. `codex app-server` is a fake that speaks the app-server's messages: it answers the handshake
and, asked `account/read` with `refreshToken` true, rewrites the host's `auth.json` with an access token that ends in
ten days. Each start of it leaves its pid and every line it heard under cli/run, so the walk counts the servers, sees
that each one has exited, and reads what the kit sent.
"""

import base64
import json
import os
import shlex
import shutil
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import call, cli, conf, quota, role, seats, vendors

# Imported at the top, so the gate's load records name the modules this spec changes.
try:
    from rudnik import creds
except ImportError:
    creds = None
try:
    from rudnik import appserver
except ImportError:
    # Before the module exists the walk fails, not the file's collection.
    appserver = None

DAY = 24 * 60 * 60.0
LONG = 30
QUICK = 2.0
EXIT_GRACE = 3.0
LOGIN = ".codex/auth.json"
REFRESH = "sekrit-host-refresh-token"
# The fake server makes the renewed refresh token from two halves, so no file but the host's login ever holds it whole.
NEW_REFRESH_HEAD = "sekrit-renewed-"
NEW_REFRESH = NEW_REFRESH_HEAD + "refresh-token"
CLAUDE_TOKEN = "kit-claude-setup-token"
CLAUDE_ENDED = "echo 'API Error: 401 OAuth token has expired. Please obtain a new token.' >&2; exit 1"
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "DEEPSEEK",
    "KIMI",
    "MOONSHOT",
)
CONFIG = """sandbox = "none"

[limits.build]
minutes = 5

[roles]
build = ["claude", "codex"]
review = ["claude", "codex"]
plan = ["claude", "codex"]
"""

# The host's `codex app-server`: modes `renew`, `refuse` (answers, renews nothing) and `silent` (never answers).
_SERVER = """import base64, json, os, sys, time
LOGIN = {login!r}
RUN = {run!r}
MODE = {mode!r}
DAY = 24 * 60 * 60
os.makedirs(RUN, exist_ok=True)
me = os.getpid()
with open(os.path.join(RUN, f"{{me}}.pid"), "w") as out:
    out.write(str(me))
heard = open(os.path.join(RUN, f"{{me}}.heard"), "a")
mode = open(MODE).read().strip()


def say(message):
    sys.stdout.write(json.dumps(message) + "\\n")
    sys.stdout.flush()


def part(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def renew():
    with open(LOGIN) as f:
        data = json.load(f)
    ends = int(time.time() + 10 * DAY)
    access = ".".join([part(b'{{"alg":"RS256"}}'), part(json.dumps({{"exp": ends}}).encode()), part(b"sig")])
    data["tokens"]["access_token"] = access
    data["tokens"]["refresh_token"] = {head!r} + "refresh-token"
    data["last_refresh"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(LOGIN, "w") as f:
        json.dump(data, f)


for line in sys.stdin:
    heard.write(line)
    heard.flush()
    try:
        message = json.loads(line)
    except ValueError:
        continue
    if not isinstance(message, dict) or "id" not in message or mode == "silent":
        continue
    method, params = message.get("method"), message.get("params") or {{}}
    if method == "initialize":
        say({{"id": message["id"], "result": {{"userAgent": "codex_fake/1.0.0"}}}})
    elif method == "account/read":
        if mode == "renew" and params.get("refreshToken") is True:
            time.sleep(0.5)  # long enough that two calls at once overlap
            renew()
        if mode == "refuse":
            say({{"id": message["id"], "error": {{"code": -32603, "message": "the sign-in could not be renewed"}}}})
        else:
            account = {{"type": "chatgpt", "email": "kit@example.invalid", "planType": "pro"}}
            say({{"id": message["id"], "result": {{"account": account, "requiresOpenaiAuth": True}}}})
    else:
        say({{"id": message["id"], "error": {{"code": -32601, "message": "no such method"}}}})
while mode == "silent":
    time.sleep(60)
"""


class Box:
    """The kit's home as the host's, a fake `codex` (and `claude`), and the folders a call runs in."""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp.resolve()
        env = kit.home(self.tmp)
        for name in list(os.environ):
            if name.startswith(VENDOR_PREFIXES):
                monkeypatch.delenv(name)
        for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
            monkeypatch.setenv(name, env[name])
        conf.write_atomic(conf.mine_path(), CONFIG)
        self.login = Path(env["HOME"]) / LOGIN
        self.login.parent.mkdir(parents=True)
        state = conf.state_dir().resolve()
        self.tree = state / "trees" / "f"
        self.homes = state / "features" / "f" / "homes"
        for folder in (self.tree, self.homes):
            folder.mkdir(parents=True)
        self.seen = self.tmp / "seen"
        self.run = self.tmp / "cli" / "run"
        self.mode_file = self.tmp / "cli" / "mode"
        server = self.tmp / "cli" / "server.py"
        server.parent.mkdir(parents=True)
        _ = server.write_text(
            _SERVER.format(
                login=str(self.login),
                run=str(self.run),
                mode=str(self.mode_file),
                head=NEW_REFRESH_HEAD,
            ),
            encoding="utf-8",
        )
        self.mode("renew")
        answers = [self._answer(f"codex-{n}") for n in range(1, 13)]
        self._fake(
            "codex",
            f'"app-server") exec {shlex.quote(sys.executable)} {shlex.quote(str(server))} ;;',
            *answers,
        )

    def _answer(self, label: str) -> str:
        """A call of the fake model: keep the login file its home held, then say fine."""
        out = shlex.quote(str(self.seen / label))
        return (
            f'mkdir -p {out}; if [ -f "$HOME/{LOGIN}" ]; then cp "$HOME/{LOGIN}" {out}/login; fi; '
            "printf fine"
        )

    def _fake(self, name: str, case: str, *answers: str) -> None:
        """bin/<name>: answers --version itself, runs `case`, else is the kit's model."""
        models = self.tmp / "models"
        shutil.rmtree(models / "calls" / name, ignore_errors=True)
        real = kit.model(models, name, *answers)
        shim = self.tmp / "bin" / name
        _ = shim.write_text(
            "#!/bin/sh\n"
            'case "$1" in\n'
            '"--version") echo "1.0.0"; exit 0 ;;\n'
            f"{case}\n"
            "esac\n"
            f'exec {shlex.quote(str(real))} "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)

    def claude(self, *answers: str) -> None:
        self._fake("claude", "", *answers)

    def mode(self, mode: str) -> None:
        _ = self.mode_file.write_text(mode, encoding="utf-8")

    def write_login(self, access: str, refresh: str = REFRESH) -> None:
        login = {
            "OPENAI_API_KEY": None,
            "tokens": {
                "id_token": "kit-codex-id",
                "access_token": access,
                "refresh_token": refresh,
                "account_id": "account-1",
            },
            "last_refresh": "2026-11-01T00:00:00Z",
        }
        _ = self.login.write_text(json.dumps(login), encoding="utf-8")
        self.login.chmod(0o600)

    def host_tokens(self) -> dict[str, str]:
        data = cast("dict[str, dict[str, str]]", json.loads(self.login.read_text()))
        return data["tokens"]

    def calls(self, name: str) -> int:
        return len(list((self.tmp / "models" / "calls" / name).glob("*.claim")))

    def carried(self, n: int) -> dict[str, str]:
        """The tokens the n-th codex call found in its home."""
        path = self.seen / f"codex-{n}" / "login"
        assert path.exists(), f"codex call {n} found no login in its home"
        data = cast("dict[str, dict[str, str]]", json.loads(path.read_text()))
        return data["tokens"]

    def servers(self) -> list[int]:
        return (
            sorted(int(p.stem) for p in self.run.glob("*.pid"))
            if self.run.exists()
            else []
        )

    def heard(self) -> list[dict[str, object]]:
        """Every message the kit sent any server."""
        sent: list[dict[str, object]] = []
        for path in sorted(self.run.glob("*.heard")) if self.run.exists() else []:
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    item: object = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    sent.append(cast("dict[str, object]", item))
        return sent

    def attempt(self, role_name: str = "build") -> call.Result:
        assert creds is not None, "rudnik/creds.py does not exist"
        row = dict(vendors.load()["codex"])
        model = cast("dict[str, str]", row["models"])[role_name]
        kind = "build" if role_name == "build" else "read"
        box = creds.box(self.tree, kind, self.homes, role_name)
        return call.attempt(
            "codex",
            row,
            model,
            f"Do the {role_name}.",
            cwd=self.tree,
            timeout=LONG,
            box=box,
        )


def _part(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _token(payload: bytes) -> str:
    return ".".join([_part(b'{"alg":"RS256"}'), _part(payload), _part(b"sig")])


def _ends_in(days: float) -> str:
    return _token(json.dumps({"exp": int(time.time() + days * DAY)}).encode())


def _gone(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return True
    return stat.rsplit(")", 1)[1].split()[0] in ("Z", "X")


def _all_exited(pids: list[int]) -> None:
    deadline = time.monotonic() + EXIT_GRACE
    while not all(_gone(pid) for pid in pids) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert all(_gone(pid) for pid in pids), f"a server outlived its renewal: {pids}"


def _renewals(sent: list[dict[str, object]]) -> int:
    asked = 0
    for message in sent:
        params = message.get("params")
        if message.get("method") == "account/read" and isinstance(params, dict):
            asked += cast("dict[str, object]", params).get("refreshToken") is True
    return asked


def _door() -> None:
    assert creds is not None, "rudnik/creds.py does not exist"
    door = cast(
        "Callable[[str, float], call.Result | None] | None",
        getattr(creds, "door", None),
    )
    assert door is not None, "creds.door does not exist"
    assert door in call.before, "creds.door is not one of call.before"


def _rudnik(capsys: pytest.CaptureFixture[str], *args: str) -> str:
    _ = capsys.readouterr()
    code = cli.main(list(args))
    said = capsys.readouterr()
    assert code == 0, said
    return said.out + said.err


def _line(said: str, seat: str) -> str:
    lines = [line for line in said.splitlines() if line.startswith(f"{seat} ")]
    assert len(lines) == 1, said
    return lines[0]


def _keys(item: object) -> set[str]:
    if isinstance(item, dict):
        table = cast("dict[str, object]", item)
        return set(table).union(*(_keys(value) for value in table.values()))
    if isinstance(item, list):
        return set().union(*(_keys(value) for value in cast("list[object]", item)))
    return set()


def test_a_codex_login_near_its_end_is_renewed_by_the_hosts_cli_before_the_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    box = Box(tmp_path, monkeypatch)
    _door()
    results: list[call.Result] = []

    # Two days left: the host's CLI renews the login before the call, and the call carries the new one in.
    box.write_login(_ends_in(2))
    got = box.attempt()
    results.append(got)
    assert got.state == "ok", got
    assert len(box.servers()) == 1, (
        "the renewal did not start the host's `codex app-server` once"
    )
    assert _renewals(box.heard()) == 1, box.heard()
    _all_exited(box.servers())
    renewed = box.host_tokens()
    assert renewed["refresh_token"] == NEW_REFRESH, "the fake server did not renew"
    carried = box.carried(1)
    assert carried["access_token"] == renewed["access_token"], (
        "the call ran on the login from before its renewal"
    )
    assert not carried.get("refresh_token"), "the sandbox's copy holds a refresh token"
    assert creds is not None
    ends = creds.expires("codex")
    assert ends is not None and ends > time.time() + 9 * DAY, ends

    # Nine days left: nothing is renewed, and no server starts.
    box.write_login(_ends_in(9))
    nine = box.host_tokens()["access_token"]
    got = box.attempt()
    results.append(got)
    assert got.state == "ok", got
    assert len(box.servers()) == 1, "a login with nine days left was renewed"
    assert box.carried(2)["access_token"] == nine

    # Two calls at once start one renewal; both run on the new login.
    box.write_login(_ends_in(2))
    with ThreadPoolExecutor(max_workers=2) as pool:
        pair = list(pool.map(lambda _: box.attempt("review"), range(2)))
    results.extend(pair)
    assert [got.state for got in pair] == ["ok", "ok"], pair
    assert len(box.servers()) == 2, "two calls at once started more than one renewal"
    _all_exited(box.servers())
    new = box.host_tokens()["access_token"]
    assert [box.carried(n)["access_token"] for n in (3, 4)] == [new, new]

    # A server that never answers, with two days left: the call runs on the old token, and the next call asks again.
    assert appserver is not None, "rudnik/appserver.py does not exist"
    real_ask = appserver.ask

    def quick(method: str, params: object = None, *, timeout: float = 20) -> object:
        return real_ask(method, params, timeout=min(timeout, QUICK))

    box.mode("silent")
    box.write_login(_ends_in(2))
    host = box.login.read_bytes()
    old = box.host_tokens()["access_token"]
    with monkeypatch.context() as patch:
        patch.setattr(appserver, "ask", quick)
        for n in (5, 6):
            got = box.attempt()
            results.append(got)
            assert got.state == "ok", got
            assert len(box.servers()) == n - 2, f"call {n} did not ask the server again"
            _all_exited(box.servers())
            assert box.carried(n)["access_token"] == old
    assert box.login.read_bytes() == host, "a renewal that failed changed the login"
    assert box.calls("codex") == 6

    # The refresh token appears in no log, no result and no file but the host's own.
    printed = capsys.readouterr()
    for secret in (REFRESH, NEW_REFRESH):
        assert all(secret not in str(message) for message in box.heard()), (
            "the kit sent a refresh token"
        )
        assert all(secret not in repr(got) for got in results), (
            "a result holds a refresh token"
        )
        assert secret not in printed.out + printed.err + caplog.text, (
            "a log holds a refresh token"
        )
        for root, _, files in os.walk(tmp_path):
            for name in files:
                where = Path(root) / name
                if where == box.login or where.is_symlink():
                    continue
                assert secret.encode() not in where.read_bytes(), (
                    f"{where} holds a refresh token"
                )


UNKNOWN = {
    "opaque": "opaque",
    "two parts": f"{_part(b'{}')}.{_part(json.dumps({'exp': 1}).encode())}",
    "a payload that is not JSON": _token(b"not json at all"),
    "no exp": _token(json.dumps({"sub": "kit"}).encode()),
    "an exp that is a word": _token(json.dumps({"exp": "soon"}).encode()),
    "an exp that is a bool": _token(json.dumps({"exp": True}).encode()),
}


def test_a_login_whose_end_is_unknown_runs_and_one_that_ended_is_named(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    box = Box(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", CLAUDE_TOKEN)
    box.claude(CLAUDE_ENDED)
    _door()
    assert creds is not None
    assert creds.expires("claude") is None, "a token seat's end is not known"

    # An end the kit cannot read is unknown: no renewal, no stop, and the call runs as it did.
    for n, (label, access) in enumerate(UNKNOWN.items(), start=1):
        box.write_login(access)
        host = box.login.read_bytes()
        assert creds.expires("codex") is None, label
        got = box.attempt()
        assert got.state == "ok", (label, got)
        assert box.calls("codex") == n, label
        assert box.carried(n)["access_token"] == access, label
        assert box.servers() == [], f"{label}: a server was started"
        assert box.login.read_bytes() == host, label
        assert "login ends" not in _rudnik(capsys, "seats"), label

    # The end is shown, not stored: `rudnik seats` names a short Codex login, and init writes no end.
    box.write_login(_ends_in(2))
    said = _rudnik(capsys, "seats")
    assert "login ends in 2 days" in _line(said, "codex"), said
    assert "login ends" not in _line(said, "claude"), said
    _ = _rudnik(capsys, "init", "--yes")
    found = conf.found_path()
    assert found.is_file()
    assert "expires" not in _keys(conf.found()), found.read_text(encoding="utf-8")
    assert box.servers() == [], "showing or storing the seats renewed a login"

    # A Codex login past its end that the host's CLI cannot renew: the call ends `login`, naming the command.
    box.mode("refuse")
    box.write_login(_ends_in(-1))
    calls = box.calls("codex")
    got = box.attempt()
    assert got.state == "login", got
    assert box.calls("codex") == calls, "the model started on an ended login"
    assert "codex login" in got.said, got.said
    assert len(box.servers()) == 1, "an ended login was not offered to the host's CLI"
    _all_exited(box.servers())
    codex = seats.found()["codex"]
    assert (codex.state, codex.need) == ("ready", ""), codex

    # A Claude token that ended arrives as Claude's words: the seat is paused naming its command, and the role moves on.
    box.mode("renew")
    box.write_login(_ends_in(30))
    claude = seats.found()["claude"]
    assert (claude.state, claude.need) == ("ready", ""), claude
    got_role = role.ask("review", "Review the branch.", cwd=box.tree)
    assert box.calls("claude") == 1
    assert (got_role.seat, got_role.state) == ("codex", "ok"), got_role
    held = quota.paused(time.time())
    assert "claude" in held, held
    why = held["claude"][1]
    assert "claude setup-token" in why and "keys.env" in why, why
    assert CLAUDE_TOKEN not in why
