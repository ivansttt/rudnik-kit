"""The alerts plug-in sends a stop once (spec 114): installed from plugins/alerts as `uv tool install --with` would, its
tick run by the core's `loop.tick` and its verb by `rudnik`, sending to a local HTTP server that records each request."""

import importlib
import json
import os
import pkgutil
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

from rudnik import cli, conf, feature, loop, stops, ticks
from rudnik.verbs.version import declared_version

OFF = "RUDNIK_NO_ALERTS"
QUIET = "kit-quiet"
LOUD = "kit-loud"
QUESTION = "Should the ledger keep the private plan of zebra-orchard?"
BEARER_NAME = "KIT_ALERTS_BEARER"
BEARER_VALUE = "kit-bearer-value-4711"
TOPIC = "/kit-topic"
ELSEWHERE = "/kit-elsewhere"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
BEHIND = "0.0.9"
DRIFT_SECONDS = 7200
PROXIES = (
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
)


@dataclass
class Request:
    method: str
    path: str
    title: str | None
    headers: dict[str, str]
    body: str
    raw: bytes


class Phone:
    """A local ntfy stand-in: every request it gets, whole, and the status it answers with (a 3xx points elsewhere)."""

    def __init__(self) -> None:
        self.got: list[Request] = []
        self.status = 200
        phone = self

        class Handler(BaseHTTPRequestHandler):
            def _any(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size) if size else b""
                headers = {k.lower(): v for k, v in self.headers.items()}
                head = (self.requestline + "\n" + str(self.headers)).encode(
                    "latin-1", "replace"
                )
                phone.got.append(
                    Request(
                        self.command,
                        self.path,
                        headers.get("title"),
                        headers,
                        body.decode("utf-8", "replace").rstrip("\n"),
                        head + body,
                    )
                )
                status = phone.status if self.path == TOPIC else 200
                self.send_response(status)
                if 300 <= status < 400:
                    self.send_header("Location", phone.base + ELSEWHERE)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            do_POST = do_PUT = do_GET = _any

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.url = self.base + TOPIC
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def take(self) -> list[Request]:
        """The requests since the last take."""
        got, self.got[:] = list(self.got), []
        return got

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _numbers(kit_word: str) -> tuple[int, ...]:
    found = re.match(r"\d+(\.\d+)*", kit_word)
    return tuple(int(n) for n in found.group(0).split(".")) if found else ()


def _back(node: object, made: str, now: float, inside: bool) -> int:
    """Move every time near now in the part of the fleet state that names the card id made two hours and a minute back;
    how many moved."""
    moved = 0
    if isinstance(node, dict):
        inside = inside or any(
            made in str(key) or (isinstance(v, str) and made in v)
            for key, v in node.items()
        )
        for key, value in node.items():
            if inside and type(value) in (int, float) and now - 3600 < value < now + 60:
                node[key], moved = value - DRIFT_SECONDS - 60, moved + 1
            else:
                moved += _back(value, made, now, inside)
    elif isinstance(node, list):
        inside = inside or any(isinstance(v, str) and made in v for v in node)
        for at, value in enumerate(node):
            if inside and type(value) in (int, float) and now - 3600 < value < now + 60:
                node[at], moved = value - DRIFT_SECONDS - 60, moved + 1
            else:
                moved += _back(value, made, now, inside)
    return moved


def test_a_stop_reaches_the_phone_once_and_a_wait_never(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")) and name not in env:
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for name in PROXIES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv(BEARER_NAME, BEARER_VALUE)

    # The plug-in, installed from plugins/alerts: a tick and a verb, both named alerts, of rudnik-alerts.
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("alerts", site, monkeypatch) == "rudnik_alerts"
    for group in (cli.PLUGIN_TICKS, cli.PLUGIN_VERBS):
        found = [entry for entry in entry_points(group=group) if entry.name == "alerts"]
        assert [(entry.value, entry.dist and entry.dist.name) for entry in found] == [
            ("rudnik_alerts", "rudnik-alerts")
        ], group

    # Only the plug-in ticks: no project moves and the core's own ticks do nothing.
    monkeypatch.setattr(loop, "_move", lambda name: None)
    for info in pkgutil.iter_modules(ticks.__path__):
        module = importlib.import_module(f"{ticks.__name__}.{info.name}")
        monkeypatch.setattr(module, "tick", lambda name: None)

    phone = Phone()
    try:
        conf.config_dir()
        for project in (QUIET, LOUD):
            (conf.state_dir() / project).mkdir()
        conf.mine_path().write_text(
            conf.dump({"alerts": {"url": phone.url, "token": BEARER_NAME}}),
            encoding="utf-8",
        )
        whys: list[str] = []

        def log(project: str, spec: str, kind: str, **fields: object) -> None:
            if "why" in fields:
                fields["why"] = (
                    f"{fields['why']}private why {len(whys)} of /home/<name>/secret-{len(whys)}"
                )
                whys.append(str(fields["why"]))
            feature.log(project, spec, kind, **fields)

        everything: list[Request] = []

        def tick(project: str) -> list[Request]:
            loop.tick(project)
            err = capsys.readouterr().err
            assert f"rudnik: {project}: tick" not in err, err
            got = phone.take()
            everything.extend(got)
            return got

        # Alerts off: a tick with a new stop and `rudnik alerts --test` reach no request.
        monkeypatch.setenv(OFF, "1")
        tick(QUIET)
        log(QUIET, "3-a-quiet-spec", "stop", code="no-commit", why="", round=1)
        assert tick(QUIET) == []
        assert cli.main(["alerts", "--test"]) == 1
        said = capsys.readouterr()
        assert len((said.out + said.err).strip().splitlines()) == 1, said
        assert phone.take() == []

        # Alerts on: the first tick on a fresh state sends nothing for what the ledger already holds.
        monkeypatch.delenv(OFF)
        log(LOUD, "1-an-old-spec", "stop", code="no-commit", why="", round=3)
        log(LOUD, "", "cut", specs=[], question="an old question of the planner")
        assert tick(LOUD) == []
        assert (conf.state_path() / LOUD / "alerts" / "state.json").is_file()

        # A new no-commit stop: one message, its title the project, spec and code, its body the retry line. A stop of the
        # machine wants a box mended, not the owner: it comes at priority low (spec 166 replaces 114's high here).
        log(LOUD, "7-a-new-spec", "stop", code="no-commit", why="", round=2)
        (sent,) = tick(LOUD)
        assert (sent.method, sent.path) == ("POST", TOPIC), sent
        assert sent.title == f"{LOUD}: 7-a-new-spec stopped (no-commit)", sent
        assert sent.headers.get("priority") == "low", sent
        assert sent.headers.get("tags") == "rudnik", sent
        assert sent.headers.get("authorization") == f"Bearer {BEARER_VALUE}", sent
        assert sent.body == "rudnik retry 7-a-new-spec", sent

        # A wait, a landing, a review and a by-hand stop: nothing.
        log(LOUD, "7-a-new-spec", "wait", code="remote", why="", until=None)
        log(
            LOUD,
            "5-a-landed-spec",
            "landed",
            commit="0" * 40,
            claim="c",
            rounds=1,
            authors=["one"],
            reviewer="two",
            waited=0,
        )
        log(
            LOUD,
            "5-a-landed-spec",
            "review",
            verdict="clean",
            blocking=0,
            model="m",
            family="f",
        )
        log(LOUD, "6-a-hand-spec", "stop", code="by-hand", why="", round=1)
        assert tick(LOUD) == []

        # A cut with a question: one message, and the question's words stay on the box.
        log(LOUD, "", "cut", specs=[], question=QUESTION)
        (asked,) = tick(LOUD)
        assert asked.title == f"{LOUD}: the planner asks a question", asked
        assert asked.body == "rudnik status", asked
        assert asked.headers.get("priority") == "high", asked
        assert b"zebra-orchard" not in asked.raw, asked

        # The server answers 500: the round stops at the first message and both stay queued; once it answers 200 the next
        # tick sends them, oldest first, and the tick after sends nothing again.
        phone.status = 500
        log(LOUD, "8-a-refused-spec", "stop", code="blocked", why="", round=1)
        log(LOUD, "9-a-later-spec", "stop", code="rounds", why="", round=4)
        refused = tick(LOUD)
        assert [r.title for r in refused] == [
            f"{LOUD}: 8-a-refused-spec stopped (blocked)"
        ], refused
        phone.status = 200
        assert [(r.title, r.headers.get("priority")) for r in tick(LOUD)] == [
            (f"{LOUD}: 8-a-refused-spec stopped (blocked)", "high"),
            (f"{LOUD}: 9-a-later-spec stopped (rounds)", "high"),
        ]
        assert tick(LOUD) == []

        # The server answers 302 to another path: the redirect is not followed, so the other path gets no request and
        # nothing after the 302 carries the token; the message stays queued, is sent once the topic answers 200, then never.
        phone.status = 302
        log(LOUD, "10-a-moved-spec", "stop", code="no-review", why="", round=1)
        moved = f"{LOUD}: 10-a-moved-spec stopped (no-review)"
        redirected = tick(LOUD)
        assert [(r.path, r.title) for r in redirected] == [(TOPIC, moved)], (
            "the redirect was followed",
            redirected,
        )
        assert redirected[0].headers.get("authorization") == f"Bearer {BEARER_VALUE}"
        phone.status = 200
        delivered = tick(LOUD)
        assert [(r.path, r.title) for r in delivered] == [(TOPIC, moved)], delivered
        assert delivered[0].headers.get("priority") == "low", delivered
        assert tick(LOUD) == []

        # A queue written before spec 166 holds bare [title, body] pairs: the next tick sends such a pair, at priority high.
        state = conf.state_path() / LOUD / "alerts" / "state.json"
        before = json.loads(state.read_text(encoding="utf-8"))
        old = [
            f"{LOUD}: 2-an-old-queued-spec stopped (no-verdict)",
            "rudnik retry 2-an-old-queued-spec",
        ]
        state.write_text(
            json.dumps({"cursor": before["cursor"], "queue": [old]}) + "\n",
            encoding="utf-8",
        )
        assert [(r.title, r.body, r.headers.get("priority")) for r in tick(LOUD)] == [
            (*old, "high")
        ]
        assert tick(LOUD) == []

        def verb() -> list[str]:
            """What bare `rudnik alerts` prints, line by line."""
            cli.main(["alerts"])
            out = capsys.readouterr()
            return (out.out + out.err).strip().splitlines()

        # A stop past a wait's clock (spec 185) is sent once, like every stop; its why never leaves the box.
        log(LOUD, "11-a-waited-spec", "stop", code="waited", why="remote: ", round=1)
        assert whys[-1].startswith("remote: ")
        waited = [r.title for r in tick(LOUD)]
        assert waited == [f"{LOUD}: 11-a-waited-spec stopped (waited)"], waited
        assert tick(LOUD) == []
        # The stop queued while alerts were off goes now, so only LOUD's queue counts below.
        quiet = [r.title for r in tick(QUIET)]
        assert quiet == [f"{QUIET}: 3-a-quiet-spec stopped (no-commit)"], quiet

        # A dead webhook (spec 189): three ticks not taken with a message queued, then bare `rudnik alerts` names it and
        # a fourth tick makes no request. A new stop and the server well again: the next tick sends both, oldest first.
        phone.status = 500
        log(LOUD, "12-a-dead-spec", "stop", code="blocked", why="", round=1)
        dead = f"{LOUD}: 12-a-dead-spec stopped (blocked)"
        for _ in range(3):
            assert [r.title for r in tick(LOUD)] == [dead]
        named = verb()
        assert len(named) == 1 and named[0].endswith("alerts: unsent 1"), named
        assert tick(LOUD) == [], "a dead webhook is sent to again"
        log(LOUD, "13-a-revived-spec", "stop", code="rounds", why="", round=4)
        phone.status = 200
        assert [r.title for r in tick(LOUD)] == [
            dead,
            f"{LOUD}: 13-a-revived-spec stopped (rounds)",
        ]
        assert tick(LOUD) == []
        named = verb()
        assert len(named) == 1 and named[0].endswith("alerts: 0 queued"), named

        # `rudnik alerts --test` with alerts on: one message, taken, exit 0.
        assert cli.main(["alerts", "--test"]) == 0
        capsys.readouterr()
        (test,) = phone.take()
        everything.append(test)
        assert "rudnik: a test message" in (test.title, test.body), test
        assert test.headers.get("priority") == "high", test

        # Bounded growth: the plug-in grows by at most 15 lines over main's 155 (spec 189), 6 for unset() (spec 219) and 6
        # for Web Push (spec 364);
        # rudnik/ only by the grants of its module budget.
        plugin = HERE.parent / "plugins" / "alerts" / "rudnik_alerts" / "__init__.py"
        assert len(plugin.read_text(encoding="utf-8").splitlines()) <= 182, plugin

        # The fleet (spec 169): the board installed beside alerts, a project with a remote. A first tick pushes this home's
        # card (alerts ticks before the board) and, alone and live, sends nothing.
        assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
        remote = kit.remote(
            tmp_path,
            {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'},
        )
        assert cli.main(["add", str(remote), "--yes"]) == 0
        capsys.readouterr()
        fleet = remote.name.removesuffix(".git")
        assert tick(fleet) == []
        newest = declared_version()
        assert _numbers(newest) > _numbers(BEHIND), newest

        def push(box: str, made: str, ago: int, kit_word: str = newest) -> None:
            """A card on the remote as the board's tick writes it: `<box>-<id>`, an empty-tree commit of one JSON object."""
            card = {
                "box": box,
                "id": made,
                "at": int(time.time()) - ago,
                "kit": kit_word,
            }
            card |= {"machine": {}, "seats": [], "features": []}
            bare = ["git", "--git-dir", str(remote)]
            made_sha = subprocess.run(
                [*bare, "commit-tree", EMPTY_TREE, "-m", json.dumps(card)],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            subprocess.run(
                [*bare, "update-ref", f"{CARDS}{box}-{made}", made_sha], check=True
            )

        def said(got: list[Request]) -> list[tuple[str | None, str | None]]:
            return [(r.title, r.headers.get("priority")) for r in got]

        # Both sort after this home's `<box>-<id>`: a card ten minutes old, and a live one on a kit behind this home's.
        mute, old = f"{stops.BOX}-mute", f"{stops.BOX}-old"
        push(mute, "22222222", 600)
        push(old, "33333333", 0, BEHIND)
        assert said(tick(fleet)) == [(f"{fleet}: {mute} is silent", "high")]
        assert tick(fleet) == []

        # The drifting card first seen two hours back: one low message for it.
        state_file = conf.state_path() / fleet / "alerts" / "state.json"
        state = json.loads(state_file.read_text(encoding="utf-8"))
        assert _back(state.get("fleet"), "33333333", time.time(), False) > 0, state
        state_file.write_text(json.dumps(state), encoding="utf-8")
        assert said(tick(fleet)) == [
            (f"{fleet}: {old} runs {BEHIND}, the newest is {newest}", "low")
        ]

        # The silent card fresh again: one low `is back`. The drifting card gone silent: its `is silent`, no `runs`.
        push(mute, "22222222", 0)
        assert said(tick(fleet)) == [(f"{fleet}: {mute} is back", "low")]
        push(old, "33333333", 600, BEHIND)
        assert said(tick(fleet)) == [(f"{fleet}: {old} is silent", "high")]

        # A live card that sorts before this home's sends from now on: a new silent card sends nothing from here.
        push(stops.BOX, "00000000", 0)
        push(f"{stops.BOX}-gone", "44444444", 600)
        assert tick(fleet) == []
        assert tick(fleet) == []

        # No request ever went elsewhere or held a record's why.
        assert whys and everything
        assert [r for r in everything if r.path != TOPIC] == []
        for request in everything:
            for why in whys:
                assert why.encode() not in request.raw, (why, request)
            assert b"secret-" not in request.raw, request
    finally:
        phone.close()


def test_a_returning_sender_tells_again_and_a_refused_stop_leaves_the_fleet_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 169, the review's two cases: a box that is the sender again sends what still stands once more, and a stop the
    phone refuses still leaves the fleet's alarms tried after the queue's round. The phone and the board's read are
    stand-ins at the plug-in's edge."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(OFF)
    site = tmp_path / "site"
    site.mkdir()
    alerts = importlib.import_module(kit.plugin("alerts", site, monkeypatch))
    conf.config_dir()
    project = "kit-fleet"
    (conf.state_dir() / project).mkdir()
    conf.mine_path().write_text(
        conf.dump({"alerts": {"url": "http://127.0.0.1:9/kit-topic"}}), encoding="utf-8"
    )
    newest = declared_version()
    cards: dict[str, bool] = {"b-1": False, "z-9": True}  # card: silent
    taking = [True]
    tried: list[str] = []

    def read(name: str) -> tuple[list[dict[str, object]], str]:
        boxes: list[dict[str, object]] = [
            {
                "box": card.split("-")[0],
                "id": card.split("-")[1],
                "kit": newest,
                "silent": silent,
            }
            for card, silent in cards.items()
        ]
        return boxes, "b-1"

    def post(title: str, body: str, priority: str = "high") -> bool:
        tried.append(title)
        return taking[0]

    def tick() -> list[str]:
        alerts.tick(project)
        said, tried[:] = list(tried), []
        return said

    monkeypatch.setattr(alerts.fleet, "cards", read)
    monkeypatch.setattr(alerts, "post", post)

    # b-1 sends z's silence; a-0 sorts first and takes over; once a-0 is silent too, b-1 tells of both.
    assert tick() == [f"{project}: z is silent"]
    cards["a-0"] = False
    assert tick() == []
    cards["a-0"] = True
    assert sorted(tick()) == [f"{project}: a is silent", f"{project}: z is silent"]

    # The phone refuses a stop: the round stops, yet the new silent card is judged and tried after it; once the phone
    # takes messages again, the stop and the silence go out.
    feature.log(project, "7-a-refused-spec", "stop", code="blocked", why="", round=1)
    cards["x-3"] = True
    taking[0] = False
    stop = f"{project}: 7-a-refused-spec stopped (blocked)"
    assert tick() == [stop, f"{project}: x is silent"]
    taking[0] = True
    assert tick() == [stop, f"{project}: x is silent"]
    assert tick() == []


def test_a_stop_refused_a_third_time_holds_the_fleets_alarms_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 203, the review of 189: the send that makes `fails` 3 holds the webhook at once, so the fleet's alarm due in the
    same tick is not sent; nothing goes out till a new stop is queued, then the queue and the alarm go, oldest first. The
    phone and the board's read are stand-ins at the plug-in's edge."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(OFF)
    site = tmp_path / "site"
    site.mkdir()
    alerts = importlib.import_module(kit.plugin("alerts", site, monkeypatch))
    conf.config_dir()
    project = "kit-held"
    (conf.state_dir() / project).mkdir()
    conf.mine_path().write_text(
        conf.dump({"alerts": {"url": "http://127.0.0.1:9/kit-topic"}}), encoding="utf-8"
    )
    newest = declared_version()
    cards: dict[str, bool] = {"b-1": False}  # card: silent; b-1 is the sender
    taking = [False]
    tried: list[str] = []

    def read(name: str) -> tuple[list[dict[str, object]], str]:
        boxes: list[dict[str, object]] = [
            {
                "box": card.split("-")[0],
                "id": card.split("-")[1],
                "kit": newest,
                "silent": silent,
            }
            for card, silent in cards.items()
        ]
        return boxes, "b-1"

    def post(title: str, body: str, priority: str = "high") -> bool:
        tried.append(title)
        return taking[0]

    def tick() -> list[str]:
        alerts.tick(project)
        said, tried[:] = list(tried), []
        return said

    def verb() -> str:
        assert alerts.main([]) == 0
        return capsys.readouterr().out.strip()

    monkeypatch.setattr(alerts.fleet, "cards", read)
    monkeypatch.setattr(alerts, "post", post)

    # A first tick starts at the ledger's end; then two refusals of a queued stop: fails is 2, and no fleet alarm is due.
    assert tick() == []
    feature.log(project, "8-a-held-spec", "stop", code="blocked", why="", round=1)
    stop = f"{project}: 8-a-held-spec stopped (blocked)"
    assert tick() == [stop]
    assert tick() == [stop]
    assert verb() == "rudnik alerts: 1 queued"

    # z falls silent; the third refusal makes fails 3 and the webhook is held within the same tick: no alarm is tried.
    cards["z-9"] = True
    assert tick() == [stop]
    assert verb() == "rudnik alerts: unsent 1"
    assert tick() == []
    taking[0] = True
    assert tick() == []  # a taking webhook is still held: no new message is queued

    # A new stop clears the hold: both stops go out oldest first, then the silence held back.
    feature.log(project, "9-a-fresh-spec", "stop", code="blocked", why="", round=1)
    fresh = f"{project}: 9-a-fresh-spec stopped (blocked)"
    assert tick() == [stop, fresh, f"{project}: z is silent"]
    assert tick() == []
    assert verb() == "rudnik alerts: 0 queued"
