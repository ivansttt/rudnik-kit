"""What a seat has left is measured (spec 032).

Each walk runs under the kit's home with PATH holding only the kit's bin, so no host CLI, login or key shows
through. `codex` there is a fake: `--version` answers, `app-server` speaks the app-server's three messages
(initialize, initialized, the request) and answers `account/rateLimits/read` with the windows its mode file
names, or never answers at all. Each start leaves its argv, its pid and every line it heard under cli/run.
`claude` is a fake that keeps the argv of each start; Kimi's and DeepSeek's seats run it, so it is on PATH.

Kimi's and DeepSeek's endpoints are one local HTTP server, reached through `[seats.<name>] probe_url` in
config.toml. It keeps every request it saw and answers each path with the body the walk set. The bodies are
the vendors' own shapes:
- Kimi's usages: `usage` (the long window) and `limits` (each a `window` and its `detail`), each detail with
  `limit`, `used` and `remaining` as strings and `resetTime` as an ISO time.
- DeepSeek's balance: `is_available` and `balance_infos`, each with `currency` and `total_balance` as a string.
"""

import json
import os
import sys
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import test_seats as walk

from rudnik import appserver, conf, quota, role, route

# Imported at the top, so the gate's load records name the modules this spec changes.
try:
    from rudnik import probe
except ImportError:
    # Before the module exists the walk fails, not the file's collection.
    probe = None
try:
    from rudnik.ticks import probe as probe_tick
except ImportError:
    probe_tick = None

QUICK = 2.0
HOUR = 60 * 60
DAY = 24 * HOUR
KIMI_KEY = "sekrit-kimi-key"
DEEPSEEK_KEY = "sekrit-deepseek-key"
CLAUDE_TOKEN = "sekrit-claude-token"
CLAUDE_STORE = "sekrit-claude-store"
KIMI_PATH = "/coding/v1/usages"
DEEPSEEK_PATH = "/user/balance"
PROXIES = ("http_proxy", "https_proxy", "all_proxy")

# The host's `codex`: its mode file is {"silent": bool, "limits": <the rateLimits snapshot>}.
_CODEX = """
import json, os, sys, time
os.makedirs(RUN, exist_ok=True)
me = os.getpid()
with open(os.path.join(RUN, f"{me}.argv"), "w") as out:
    json.dump(sys.argv[1:], out)
if sys.argv[1:] == ["--version"]:
    print("codex-cli 0.58.0")
    sys.exit(0)
if sys.argv[1:] != ["app-server"]:
    print("fake codex: this walk makes no model call", file=sys.stderr)
    sys.exit(1)
with open(MODE) as f:
    mode = json.load(f)
heard = open(os.path.join(RUN, f"{me}.heard"), "a")


def say(message):
    sys.stdout.write(json.dumps(message) + "\\n")
    sys.stdout.flush()


for line in sys.stdin:
    heard.write(line)
    heard.flush()
    try:
        message = json.loads(line)
    except ValueError:
        continue
    if not isinstance(message, dict) or "id" not in message or mode["silent"]:
        continue
    method = message.get("method")
    if method == "initialize":
        say({"id": message["id"], "result": {"userAgent": "codex_fake/0.58.0"}})
    elif method == "account/rateLimits/read":
        say({"id": message["id"], "result": {"rateLimits": mode["limits"]}})
    else:
        say({"id": message["id"], "error": {"code": -32601, "message": "no such method"}})
while mode["silent"]:
    time.sleep(60)
"""

# The CLI Claude's, Kimi's and DeepSeek's seats run: it keeps each start's argv, and answers only --version.
_CLAUDE = """
import json, os, sys
os.makedirs(RUN, exist_ok=True)
with open(os.path.join(RUN, f"{os.getpid()}.argv"), "w") as out:
    json.dump(sys.argv[1:], out)
if sys.argv[1:] == ["--version"]:
    print("2.0.0 (Claude Code)")
    sys.exit(0)
sys.exit(1)
"""


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _codex_limits(
    primary: float, secondary: float, resets: tuple[int, int]
) -> dict[str, object]:
    """account/rateLimits/read's snapshot: a five-hour window and a weekly one, used percent and reset epoch."""
    return {
        "primary": {
            "usedPercent": primary,
            "windowDurationMins": 300,
            "resetsAt": resets[0],
        },
        "secondary": {
            "usedPercent": secondary,
            "windowDurationMins": 10080,
            "resetsAt": resets[1],
        },
        "credits": None,
        "planType": "pro",
    }


def _kimi_usages(weekly: int, hourly: int, resets: tuple[float, float]) -> bytes:
    """Kimi's usages: the weekly window under `usage`, the five-hour window under `limits`, of 100 each."""

    def detail(used: int, at: float) -> dict[str, str]:
        return {
            "limit": "100",
            "used": str(used),
            "remaining": str(100 - used),
            "resetTime": _iso(at),
        }

    return json.dumps(
        {
            "usage": detail(weekly, resets[0]),
            "limits": [
                {
                    "window": {"duration": 300, "timeUnit": "TIME_UNIT_MINUTE"},
                    "detail": detail(hourly, resets[1]),
                }
            ],
        }
    ).encode()


def _deepseek_balance(available: bool, total: str) -> bytes:
    info = {
        "currency": "CNY",
        "total_balance": total,
        "granted_balance": "0.00",
        "topped_up_balance": total,
    }
    return json.dumps({"is_available": available, "balance_infos": [info]}).encode()


class Endpoints:
    """A local HTTP server standing in for the vendors' endpoints: it answers each path as set and keeps every request."""

    def __init__(self) -> None:
        self.answers: dict[str, tuple[int, bytes]] = {}
        self.headers: dict[str, dict[str, str]] = {}  # a path's own answer headers
        self.heard: list[dict[str, object]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size) if size else b""
                where = self.path.split("?", 1)[0]
                outer.heard.append(
                    {
                        "method": self.command,
                        "path": where,
                        "headers": {
                            name.lower(): value for name, value in self.headers.items()
                        },
                        "body": body.decode("utf-8", "replace"),
                    }
                )
                status, answer = outer.answers.get(
                    where, (404, b'{"error": "no such path"}')
                )
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(answer)))
                for name, value in outer.headers.get(where, {}).items():
                    self.send_header(name, value)
                self.end_headers()
                _ = self.wfile.write(answer)

            do_GET = _serve
            do_POST = _serve

            def log_message(self, format: str, *args: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}{path}"

    def seen(self, path: str) -> list[dict[str, object]]:
        return [request for request in self.heard if request["path"] == path]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Box:
    """The kit's home: a fake `codex` signed in, a fake `claude`, the keys asked for, and the endpoints."""

    def __init__(
        self, tmp: Path, monkeypatch: pytest.MonkeyPatch, *, keys: dict[str, str]
    ) -> None:
        self.tmp = tmp.resolve()
        env = walk.enter_home(self.tmp, monkeypatch)
        for name in PROXIES:
            monkeypatch.delenv(name, raising=False)
            monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
        for name, value in keys.items():
            monkeypatch.setenv(name, value)
        home = Path(env["HOME"])
        login = home / ".codex" / "auth.json"
        login.parent.mkdir(parents=True)
        tokens = {
            "access_token": "kit-codex-access",
            "refresh_token": "kit-codex-refresh",
        }
        login.write_text(json.dumps({"tokens": tokens}), encoding="utf-8")
        store = home / ".claude" / ".credentials.json"
        store.parent.mkdir(parents=True)
        store.write_text(
            json.dumps({"claudeAiOauth": {"accessToken": CLAUDE_STORE}}),
            encoding="utf-8",
        )
        self.mode_file = self.tmp / "cli" / "codex.mode"
        self.mode_file.parent.mkdir(parents=True)
        self.runs = {name: self.tmp / "cli" / name for name in ("codex", "claude")}
        self._install("codex", _CODEX)
        self._install("claude", _CLAUDE)
        self.endpoints = Endpoints()

    def _install(self, name: str, body: str) -> None:
        cli = self.tmp / "bin" / name
        head = f"#!{sys.executable}\nRUN = {str(self.runs[name])!r}\nMODE = {str(self.mode_file)!r}\n"
        _ = cli.write_text(head + body, encoding="utf-8")
        cli.chmod(0o755)

    def codex(
        self, *, silent: bool = False, limits: dict[str, object] | None = None
    ) -> None:
        self.mode_file.write_text(
            json.dumps({"silent": silent, "limits": limits or {}}), encoding="utf-8"
        )

    def config(self, text: str) -> None:
        conf.write_atomic(conf.mine_path(), text)

    def starts(self, name: str) -> list[tuple[int, list[str]]]:
        """Every start of the fake name so far: its pid and its arguments."""
        run = self.runs[name]
        if not run.exists():
            return []
        return [
            (
                int(path.name.removesuffix(".argv")),
                json.loads(path.read_text(encoding="utf-8")),
            )
            for path in sorted(run.glob("*.argv"))
        ]

    def servers(self) -> list[int]:
        """The pid of each `codex app-server` started so far."""
        return [pid for pid, argv in self.starts("codex") if argv == ["app-server"]]

    def heard(self, pid: int) -> list[dict[str, object]]:
        path = self.runs["codex"] / f"{pid}.heard"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def calls(self, name: str) -> list[list[str]]:
        """The starts of name that were more than a --version."""
        return [argv for _, argv in self.starts(name) if argv != ["--version"]]


def _all_exited(pids: list[int]) -> None:
    for pid in pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def _secrets_absent(texts: list[str], secrets: tuple[str, ...], where: str) -> None:
    for secret in secrets:
        assert all(secret not in text for text in texts), f"{where} holds {secret}"


def test_a_reading_comes_from_the_vendors_own_cli_or_api_and_a_failure_is_unknown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert probe is not None, "rudnik/probe.py does not exist"
    box = Box(
        tmp_path,
        monkeypatch,
        keys={
            "KIMI_API_KEY": KIMI_KEY,
            "DEEPSEEK_API_KEY": DEEPSEEK_KEY,
            "CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN,
        },
    )
    web = box.endpoints
    results: list[object] = []
    try:
        config = (
            f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n\n"
            f"[seats.deepseek]\nprobe_url = {json.dumps(web.url(DEEPSEEK_PATH))}\n"
        )
        box.config(config + "use = true\n")
        now = int(time.time())

        # Codex, through the host's own `codex app-server`: 80 % and 35 % used, so 0.2 left until the first reset.
        codex_resets = (now + 2 * HOUR, now + 5 * DAY)
        box.codex(limits=_codex_limits(80, 35, codex_resets))
        got = probe.left("codex")
        results.append(got)
        assert got is not None, "a codex that answers its limits gave no reading"
        assert got["left"] == pytest.approx(0.2)
        assert got["resets"] == codex_resets[0]
        assert got["unit"] == "window"
        assert got["money"] is None
        servers = box.servers()
        assert len(servers) == 1, (
            "the reading did not start the host's `codex app-server` once"
        )
        _all_exited(servers)
        methods = [message.get("method") for message in box.heard(servers[0])]
        assert methods == ["initialize", "initialized", "account/rateLimits/read"]
        assert box.calls("codex") == [["app-server"]], "the reading made a model call"

        # A server that never answers: unknown, within the probe's clock, and the server is ended.
        real_ask = appserver.ask

        def quick(method: str, params: object = None, *, timeout: float = 20) -> object:
            return real_ask(method, params, timeout=min(timeout, QUICK))

        box.codex(silent=True)
        with monkeypatch.context() as patch:
            patch.setattr(appserver, "ask", quick)
            started = time.monotonic()
            got = probe.left("codex")
            took = time.monotonic() - started
        results.append(got)
        assert got is None, "a server that never answered gave a reading"
        assert took < QUICK + 2 * appserver.EXIT_GRACE_SECONDS + 4, (
            f"the silent server held the probe {took:.1f} s"
        )
        assert len(box.servers()) == 2
        _all_exited(box.servers())

        # Kimi, through `[seats.kimi] probe_url`, the key as bearer token: 0.1 and 0.6 used, so 0.4 left.
        kimi_resets = (now + 4 * DAY, now + 3 * HOUR)
        web.answers[KIMI_PATH] = (200, _kimi_usages(10, 60, kimi_resets))
        got = probe.left("kimi")
        results.append(got)
        assert got is not None, "Kimi's usages gave no reading"
        assert got["left"] == pytest.approx(0.4)
        assert got["resets"] == pytest.approx(kimi_resets[1], abs=1)
        assert got["unit"] == "window"
        asked = web.seen(KIMI_PATH)
        assert len(asked) == 1, "the reading did not ask Kimi's endpoint once"
        headers = asked[0]["headers"]
        assert isinstance(headers, dict)
        assert headers.get("authorization") == f"Bearer {KIMI_KEY}"

        # DeepSeek, through `[seats.deepseek] probe_url` with its yes: a balance is money, not a window.
        web.answers[DEEPSEEK_PATH] = (200, _deepseek_balance(True, "110.50"))
        got = probe.left("deepseek")
        results.append(got)
        assert got is not None, "DeepSeek's balance gave no reading"
        assert got["unit"] == "money"
        assert got["money"] == pytest.approx(110.5)
        assert got["left"] is None
        web.answers[DEEPSEEK_PATH] = (200, _deepseek_balance(False, "0.00"))
        got = probe.left("deepseek")
        results.append(got)
        assert got is not None, "an unavailable DeepSeek account gave no reading"
        assert got["left"] == 0
        web.answers[DEEPSEEK_PATH] = (
            200,
            b"<html>the balance is somewhere else</html>",
        )
        got = probe.left("deepseek")
        results.append(got)
        assert got is None, "an answer off its shape gave a reading"
        assert len(web.seen(DEEPSEEK_PATH)) == 3

        # Claude has no reader: unknown, with no process, no request and no read of its token.
        requests, servers_before = len(web.heard), len(box.servers())
        got = probe.left("claude")
        results.append(got)
        assert got is None, "a Claude subscription seat gave a reading"
        assert len(web.heard) == requests, "a request was made for Claude"
        assert len(box.servers()) == servers_before, "a server was started for Claude"
        assert box.calls("claude") == [], "the claude CLI was run for a reading"

        # A DeepSeek key with no yes is not probed: unknown, and the server sees nothing.
        box.config(config + "use = false\n")
        requests = len(web.heard)
        got = probe.left("deepseek")
        results.append(got)
        assert got is None, "a DeepSeek key with no yes gave a reading"
        assert len(web.heard) == requests, (
            "a DeepSeek key with no yes was shown to its endpoint"
        )
    finally:
        web.close()

    # Claude's token went nowhere; no key is in a result or a log.
    sent = [json.dumps(request) for request in web.heard]
    sent += [json.dumps(box.heard(pid)) for pid in box.servers()]
    _secrets_absent(sent, (CLAUDE_TOKEN, CLAUDE_STORE), "what the kit sent")
    printed = capsys.readouterr()
    keys = (KIMI_KEY, DEEPSEEK_KEY, CLAUDE_TOKEN, CLAUDE_STORE)
    _secrets_absent([repr(got) for got in results], keys, "a reading")
    _secrets_absent([printed.out, printed.err, caplog.text], keys, "a log")


def test_a_seat_under_its_reserve_is_out_until_its_window_resets_after_a_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
    web = box.endpoints
    try:
        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
        now = int(time.time())
        codex_resets = (now + HOUR, now + 3 * DAY)
        box.codex(limits=_codex_limits(90, 50, codex_resets))
        web.answers[KIMI_PATH] = (
            200,
            _kimi_usages(20, 10, (now + 4 * DAY, now + 2 * HOUR)),
        )

        here = role.seats_here()
        assert {
            name for name, seat in here.items() if seat.get("state") == "ready"
        } == {"codex", "kimi"}
        ranks = route.load_ranks()
        unread = route.choices("review", here, ranks, paused=quota.paused(time.time()))
        assert [choice.seat for choice in unread][:2] == ["codex", "kimi"], (
            "with no reading Codex reviews first"
        )

        # One tick reads both ready seats and keeps Codex's window: 10 % left, until its first reset.
        probe_tick.tick("demo")
        assert len(box.servers()) == 1, (
            "the tick did not read Codex once through its app-server"
        )
        _all_exited(box.servers())
        assert len(web.seen(KIMI_PATH)) == 1, "the tick did not read Kimi once"
        stamp = time.time()
        readings = quota.readings(stamp)
        assert "codex" in readings, "the tick kept no reading of Codex"
        kept = readings["codex"]
        assert kept.left == pytest.approx(0.1)
        assert kept.resets == codex_resets[0]
        assert kept.unit == "window"

        # Under its reserve, the seat is paused until that window resets and routing leaves it out (spec 319).
        held = quota.paused(stamp)
        assert "codex" in held, "a seat under its reserve was not paused"
        assert held["codex"] == (codex_resets[0], probe_tick.LOW), held
        assert "kimi" not in held, held
        left = {name: reading.left for name, reading in readings.items()}
        picked = route.choices(
            "review", role.seats_here(), ranks, paused=held, left=left
        )
        assert [choice.seat for choice in picked][:1] == ["kimi"], picked
        assert "codex" not in [choice.seat for choice in picked], picked

        # A second tick within ten minutes starts no reader.
        probe_tick.tick("demo")
        assert len(box.servers()) == 1, (
            "a second tick read Codex again within ten minutes"
        )
        assert len(web.seen(KIMI_PATH)) == 1, (
            "a second tick read Kimi again within ten minutes"
        )
    finally:
        web.close()
    for path in conf.state_dir().rglob("*"):
        if path.is_file():
            assert KIMI_KEY.encode() not in path.read_bytes(), (
                f"{path} holds Kimi's key"
            )


def test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
    web = box.endpoints
    try:
        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
        now = int(time.time())
        codex_resets = (now + HOUR, now + 3 * DAY)
        # Codex's five hours are spent, its week is not: the window with least left counts.
        box.codex(limits=_codex_limits(100, 50, codex_resets))
        web.answers[KIMI_PATH] = (
            200,
            _kimi_usages(20, 10, (now + 4 * DAY, now + 2 * HOUR)),
        )
        probe_tick.tick("demo")
        _all_exited(box.servers())
        stamp = time.time()
        held = quota.paused(stamp)
        assert "codex" in held, "a spent Codex seat was not paused"
        assert held["codex"][0] == codex_resets[0], held
        assert "kimi" not in held, held

        # Paused, the spent seat is not tried in any role, though it is the first ranked reviewer.
        ranks = route.load_ranks()
        for job in ("build", "review", "plan"):
            picked = route.choices(job, role.seats_here(), ranks, paused=held)
            assert "codex" not in [choice.seat for choice in picked], (job, picked)

        # Its window reset, the pause is gone and the seat is tried again.
        assert "codex" not in quota.paused(codex_resets[0] + 1)

        # A seat with some left is noted and not paused (unchanged).
        assert quota.readings(stamp)["kimi"].left == pytest.approx(0.8)

        # Past it, the app-server gives no window: unread, Codex is out while a reading would live (spec 347). The kit's
        # home sets RUDNIK_NO_CLAUDE_USAGE, under which no Codex seat is held unread; this box has no Claude token.
        monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
        box.codex(limits={})
        later = codex_resets[0] + 1
        monkeypatch.setattr(time, "time", lambda: later)
        probe_tick.tick("demo")
        _all_exited(box.servers())
        assert len(box.servers()) == 2, "the tick did not ask Codex's app-server"
        unread = quota.paused(later).get("codex")
        assert unread is not None, (
            "a Codex seat the probe could not read was not paused"
        )
        assert unread[1] == probe_tick.UNREAD, unread
        assert later < unread[0] <= later + quota.READING_LIFETIME, unread

        # A box with no `codex` has no Codex seat: a tick starts and pauses nothing for it.
        (box.tmp / "bin" / "codex").unlink()
        gone = unread[0] + 1
        monkeypatch.setattr(time, "time", lambda: gone)
        assert "codex" not in role.seats_here()
        probe_tick.tick("demo")
        assert len(box.servers()) == 2, "a box with no codex started its app-server"
        assert "codex" not in quota.paused(gone), "a box with no codex paused it"
    finally:
        web.close()


def test_a_spent_seat_is_out_until_its_last_spent_window_and_its_reading_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
    web = box.endpoints
    try:
        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
        now = int(time.time())
        codex_resets = (now + HOUR, now + 3 * DAY)
        # Both of Codex's windows are spent: it is out until the later one resets, not the first.
        box.codex(limits=_codex_limits(100, 100, codex_resets))
        # Kimi's five hours read spent with a reset already past: it is out while that reading lives.
        web.answers[KIMI_PATH] = (
            200,
            _kimi_usages(20, 100, (now + 4 * DAY, now - 60)),
        )
        probe_tick.tick("demo")
        _all_exited(box.servers())
        held = quota.paused(time.time())
        assert held["codex"][0] == codex_resets[1], held
        assert "kimi" in held, "a spent reading with its reset past paused nothing"
        assert now + quota.READING_LIFETIME <= held["kimi"][0], held
        assert held["kimi"][0] < now + quota.READING_LIFETIME + HOUR, held
    finally:
        web.close()


def test_a_spent_seat_stays_paused_while_a_slow_probe_reading_lives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
    assert probe is not None, "rudnik/probe.py does not exist"
    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
    web = box.endpoints
    try:
        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
        now = int(time.time())
        clock = [float(now)]
        monkeypatch.setattr(time, "time", lambda: clock[0])
        # The probe takes a minute and reads Kimi spent, its reset already past.
        web.answers[KIMI_PATH] = (
            200,
            _kimi_usages(20, 100, (now + 4 * DAY, now - HOUR)),
        )
        reading = probe.reading

        def slow(seat: str, row: dict[str, object]) -> object:
            got = reading(seat, row)
            clock[0] += 60
            return got

        monkeypatch.setattr(probe, "reading", slow)
        probe_tick.tick("demo")
        noted = quota.readings(clock[0])["kimi"].noted
        # Just before its reading ends, the seat is still paused.
        last = noted + quota.READING_LIFETIME - 1
        assert "kimi" in quota.readings(last), "the reading ended early"
        assert "kimi" in quota.paused(last), (
            "a spent seat was unpaused while its reading lived"
        )
    finally:
        web.close()
