"""The board: each box's card on the remote, and one page that shows every project, spec, box and seat.

The card (spec 100): once a minute a project, each box force-pushes `refs/rudnik/card/<box>-<id>`, a parentless
empty-tree commit whose message is one JSON object of codes and numbers: the box, its seats and their pauses, and each of
its features' step. Never a reason, a path or a tool's words: the codes are the core's fixed words (account.py).

The board (spec 101): `rudnik board` serves one page on the box, each project's plan, every spec's state, every box and
every seat, read from origin/main and the cards; `rudnik board --json` prints that snapshot once. It holds no truth of its
own, and its actions need the box's token, which only the page served from the box carries (spec 228). It answers a
request named for 127.0.0.1, localhost or a name under `[board] names` in config.toml (spec 313). Three ways reach it,
none on by default (spec 373): on 127.0.0.1 through an SSH tunnel; on a company network, where `[board] listen` serves
it also over https behind a login (spec 372, login.py) with the company's `cert` and `key`, or a cert made from the
company's `ca_cert` and `ca_key` (tls.py); and on a tailnet, by `tailscale serve` on the box.

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/board`.
"""

import argparse
import hashlib
import json
import math
import re
import secrets
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import TypeGuard
from urllib.parse import unquote

from rudnik import cli, conf, feature, order, plan, project, quota, role, stops, take
from rudnik.ticks.beat import SILENT_AFTER_SECONDS
from rudnik.verbs import doctor, hold, note, reject, retry, stop, withdraw
from rudnik.verbs.version import declared_version

from . import login, push, ship, tls, tools, webpush
from .account import card_of as _card
from .account import code, share
from .account import tables as _tables
from .looks import judge, looks
from .records import PREFIX, page
from .shots import shot, shots
from .tls import check as check

CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ID_FILE = "card-id"
TOKEN_FILE = "token"
CARD_EVERY_SECONDS = 60
MACHINE_FIELDS = ("os", "cores", "ram_gb", "wsl")
BOX_KEYS = ("box", "id", "at", "kit", "machine", "seats", "doctor", "paused", "landed")
GPU_WORDS = ("none", "render")
PORT = 8787
LOOPBACK = "127.0.0.1"
READ_EVERY_SECONDS = 5
BOXES = ("- [ ] ", "- [x] ")
SPEC_MARK = re.compile(r"\s*<!-- spec ([^>]*)-->")
TEXT = "text/plain; charset=utf-8"
PAGE = "text/html; charset=utf-8"
READ_FAULTS = (cli.Refused, OSError, subprocess.SubprocessError, ValueError)
BODY_MOST_BYTES = 4096
BODY_LENGTH = re.compile(r"0*([0-9]{1,4})")  # leading zeroes, then the value
BODY_FAULTS = (ValueError, RecursionError, TimeoutError)  # bad, too deep, too short
ACTIONS = {"/retry": (retry.main, "retried"), "/stop": (stop.main, "stopped")}
# The word verbs on a row (spec 256): the same functions as `rudnik note`, `withdraw` and `reject`, the words their args.
ACTIONS.update({"/note": (note.main, "noted"), "/reject": (reject.main, "sent back")})
ACTIONS.update({"/withdraw": (withdraw.main, "withdrawn")})
# A project held on every box, and the hold lifted (spec 278): `rudnik hold <project> [why...]` and `... --off`.
ACTIONS["/hold"] = (hold.main, "held")
ACTIONS["/unhold"] = (lambda args: hold.main([args[0], "--off"]), "lifted the hold on")
ANSWER = "/answer"  # the planner's question answered from the page (spec 240)
LOOK = "/look"  # a landed spec's **you:** box judged from the page (spec 269)
LOOK_BODY = b"the body is project, spec, box, yes (true or false) and words\n"
HINT = " Change the line above"  # where plan._comment's hint starts after the question (spec 240)
# A kept shot of a **you:** box, /shot/<project>/<spec>/<file> (spec 292).
SHOT = "/shot/"
SHOT_PARTS = 3  # project, spec and file
MANIFEST = "/manifest.webmanifest"  # the page as a web app a phone keeps on its home screen (spec 257)
ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'%3E%3Crect width='8' height='8' fill='%231565c0'/%3E%3C/svg%3E"
APP: dict[str, object] = {
    "name": "rudnik board",
    "short_name": "rudnik",
    "start_url": "/",
}
APP.update({"display": "standalone"})
APP.update({"background_color": "#fafafa", "theme_color": "#1565c0"})
APP.update({"icons": [{"src": ICON, "sizes": "any", "type": "image/svg+xml"}]})
WORKER = "/sw.js"  # the service worker (spec 322)
SUBSCRIBE = "/push/subscribe"  # a phone's push subscription (spec 322)


def tick(name: str) -> None:
    """Push this box's card for the project, unless one went out less than a minute ago; a failed push waits the minute."""
    folder = conf.state_dir() / "board"
    made = _made_once(folder / ID_FILE, 4)
    stamp = folder / f"{name}.stamp"
    with conf.locked(stamp):
        now = time.time()
        if stamp.is_file() and now - stamp.stat().st_mtime < CARD_EVERY_SECONDS:
            return
        conf.write_atomic(stamp, "")
    card: conf.Table = {
        "box": stops.BOX,
        "id": made,
        "at": int(now),
        "kit": declared_version(),
    }
    card |= {"machine": _machine(), "seats": _seats(now), "features": _features(name)}
    card["doctor"] = _doctor()
    # Until when this box takes nothing new (spec 260), else None.
    card["paused"] = take.paused()
    card["tools"] = tools.here()  # the CLIs' versions (spec 290)
    card["landed"] = _landed(name)
    sha = project.out(
        project.main(name),
        *("commit-tree", EMPTY_TREE, "-m", json.dumps(card)),
        env=project.IDENTITY,
    )
    _ = project.out(
        project.main(name),
        "push",
        "-q",
        "--force",
        "origin",
        f"{sha}:{CARDS}{card_name()}",
        env=project.env(name),
    )
    share(name, CARDS, card, now)
    # The step logs and stops follow the card, when `[board] logs` is true (spec 332).
    ship.ship(name, card_name())


def unset() -> str | None:
    """Doctor's line (spec 290): each tool this box runs older than another live box, and the command that levels it."""
    return tools.unset(_tables(snapshot({}).get("projects")))


def card_name() -> str:
    """This home's card, `<box>-<id>`: the ref name its tick pushes to."""
    return f"{stops.BOX}-{_made_once(conf.state_dir() / 'board' / ID_FILE, 4)}"


def _made_once(path: Path, size: int) -> str:
    """Size random bytes as hex, made once at path and kept: the card id (4) and the board's token (16), as the beat id."""
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    with conf.locked(path):
        kept = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
        if kept:
            return kept
        made = secrets.token_hex(size)
        conf.write_atomic(path, made + "\n")
    return made


def _machine() -> conf.Table:
    found = conf.found().get("machine")
    machine = found if conf.is_table(found) else {}
    shown: conf.Table = {field: machine.get(field) for field in MACHINE_FIELDS}
    gpu = machine.get("gpu")
    shown["gpu"] = (
        None if not isinstance(gpu, str) else gpu if gpu in GPU_WORDS else "nvidia"
    )
    return shown


def _doctor() -> conf.Table | None:
    """This box's last `rudnik doctor` verdict (spec 263): its first miss's code (None when it passed) and when; None
    when doctor never ran here or its file cannot be read."""
    try:
        said: object = json.loads((conf.state_dir() / doctor.VERDICT).read_bytes())
    except (OSError, ValueError):
        return None
    miss, at = (said.get("miss"), said.get("at")) if conf.is_table(said) else ("", None)
    ok = (miss is None or isinstance(miss, str)) and isinstance(at, int)
    return {"miss": miss, "at": at} if ok else None


def _landed(name: str) -> conf.Table | None:
    """This box's newest landing of the project, its spec and when, from its ledger; None before its first (spec 330)."""
    lands = [each for each in feature.records(name) if each["kind"] == "landed"]
    if not lands:
        return None
    at = datetime.fromisoformat(str(lands[-1]["at"])).timestamp()
    return {"spec": lands[-1]["spec"], "at": int(at)}


def _seconds(at: object) -> int | None:
    return int(at) if isinstance(at, (int, float)) else None


def _seats(now: float) -> list[conf.Table]:
    pauses, readings = quota.pauses(now), quota.readings(now)
    listed: list[conf.Table] = []
    for seat, row in role.seats_here(versions=False).items():
        until, kind, _ = pauses.get(seat, (None, None, None))
        reading = readings.get(seat)
        listed.append(
            {
                "name": seat,
                "family": row.get("family"),
                "state": "off" if row.get("use") is False else row.get("state"),
                "paused": kind,
                "until": _seconds(until),
                "left": None if reading is None else reading.left,
                "account": code(row),
            }
        )
    return listed


def _code(status: conf.Table, name: str) -> conf.Table:
    held = status.get(name)
    return held if conf.is_table(held) else {}


def _features(name: str) -> list[conf.Table]:
    """Each feature of the project on this box: its step and codes, and the claim of its newest take record."""
    claims: dict[str, str] = {}
    for record in feature.records(name):
        claim = record.get("claim")
        if record["kind"] == "take" and isinstance(claim, str):
            claims[str(record["spec"])] = claim
    listed: list[conf.Table] = []
    for held in feature.features(name):
        status = held.status
        wait = _code(status, "wait")
        listed.append(
            {
                "spec": held.spec,
                "claim": claims.get(held.spec),
                "step": status.get("step"),
                "round": status.get("round"),
                "wait": wait.get("code"),
                "until": _seconds(wait.get("until")),
                "stopped": _code(status, "stopped").get("code"),
            }
        )
    return listed


class _Options(argparse.Namespace):
    json: bool = False
    port: int = PORT
    once: Callable[[], str | None] | None = (
        None  # login.pair or login.forget (spec 372)
    )


def main(args: list[str]) -> int:
    """Serve the board on 127.0.0.1, or print its snapshot once with --json."""
    parser = argparse.ArgumentParser(prog="rudnik board")
    _ = parser.add_argument("--json", action="store_true", help="print the snapshot")
    _ = parser.add_argument("--port", type=int, default=PORT)
    for flag, once in (("--pair", login.pair), ("--forget", login.forget)):
        _ = parser.add_argument(flag, dest="once", action="store_const", const=once)
    got = parser.parse_args(args, namespace=_Options())
    if got.json or got.once:
        print((got.once() if got.once else json.dumps(snapshot({}))) or "forgotten")
        return 0
    try:
        if serving := tls.serving():  # checked before anything listens
            secure = ThreadingHTTPServer(serving[0], _handler(_Board(), secure=True))
            # a thread a client; server side, each accepted socket shakes hands on its first read, under the timeout
            secure.socket = serving[1].wrap_socket(secure.socket, True, False)
            threading.Thread(target=secure.serve_forever, daemon=True).start()
        server = HTTPServer((LOOPBACK, got.port), _handler(_Board()))
    except OSError as err:
        raise cli.Refused(f"board: cannot listen: {err}") from err
    with server:
        server.serve_forever()
    return 0


def snapshot(last: dict[str, conf.Table]) -> conf.Table:
    """Every project's entry; one whose fetch or read fails is its last entry, or an empty one, marked stale."""
    entries: list[conf.Table] = []
    for name in project.projects():
        try:
            entries.append(entry(name))
        except READ_FAULTS:
            empty: conf.Table = {"project": name, "plan": [], "specs": [], "boxes": []}
            entries.append(last.get(name, empty) | {"stale": True})
    tools.mark(entries)  # a box behind another of any project (spec 290)
    return {"at": int(time.time()), "projects": entries}


def entry(name: str) -> conf.Table:
    # --prune drops a card ref the remote no longer has: the board shows only what the remote holds.
    with conf.locked(project.main(name)):
        main = "+refs/heads/main:refs/remotes/origin/main"
        _ = project.out(
            project.main(name),
            "fetch",
            "-q",
            "--prune",
            "origin",
            main,
            f"+{CARDS}*:{CARDS}*",
            env=project.env(name),
        )
    lines = order.read(project.main(name))
    specs = lines.specs()
    withdrawn = {spec for spec, words in specs.items() if words == ["withdrawn"]}
    # No PLAN.md is a plan of no lines; a PLAN.md that cannot be read is a failed read, so the entry goes stale.
    planned = project.out(
        project.main(name), "ls-tree", "--name-only", "origin/main", plan.PLAN
    )
    text = (
        project.out(project.main(name), "show", f"origin/main:{plan.PLAN}")
        if planned
        else ""
    )
    listed = project.out(
        project.main(name), "for-each-ref", "--format=%(contents:subject)", CARDS
    )
    cards = [card for card in map(_card, listed.splitlines()) if card is not None]
    cards.sort(key=lambda card: -(_seconds(card.get("at")) or 0))
    now = time.time()
    boxes = [_box(card, now, withdrawn) for card in cards]
    rows = [
        _row(name, spec, words, cards)
        for spec, words in specs.items()
        if spec not in withdrawn
    ]
    paired = pairwise([*text.splitlines(), ""])
    boxed = [(row, under) for row, under in paired if row.startswith(BOXES)]
    the_plan = [_line(row, specs, under) for row, under in boxed]
    head: conf.Table = {"project": name, "stale": False, "plan": the_plan}
    head["hold"] = lines.holding()
    shown = [
        row | ({"shots": kept} if (kept := shots(name, row["spec"])) else {})
        for row in looks(name, specs)
    ]
    return head | {"specs": rows, "boxes": boxes, "looks": shown}


def _box(card: conf.Table, now: float, withdrawn: set[str]) -> conf.Table:
    """A card as a box: a withdrawn spec is not the owner's to follow, so its feature is no row here either."""
    shown: conf.Table = {key: card.get(key) for key in BOX_KEYS}
    held = _tables(card.get("features"))
    shown["features"] = [each for each in held if each.get("spec") not in withdrawn]
    shown["tools"] = tools.shown(card.get("tools"))
    shown["silent"] = now - (_seconds(card.get("at")) or 0) > SILENT_AFTER_SECONDS
    return shown


def _row(name: str, spec: str, words: list[str], cards: list[conf.Table]) -> conf.Table:
    """A spec's row: its state word, the box holding it and, from that box's newest card that names it, its step, round
    and codes and the card's `at` (spec 165); each None when no card names it. A ready line a plug-in holds is "held",
    with the plug-in's reason in `held` (spec 196)."""
    ready = words[:2] in order.READY
    box = words[0] if len(words) >= order.HELD_WORDS and not ready else None
    boxed = [card for card in cards if card.get("box") == box]
    named = ((card, each) for card in boxed for each in _tables(card.get("features")))
    none: tuple[conf.Table, conf.Table] = ({}, {})
    card, held = next((pair for pair in named if pair[1].get("spec") == spec), none)
    why = take.held(name, spec) if ready else None
    shown = {
        key: held.get(key) for key in ("step", "round", "wait", "until", "stopped")
    }
    row = {"spec": spec, "state": _state(words, held, why), "box": box}
    row |= shown | {"at": card.get("at"), "held": why}
    return row | _act(row)


def _act(row: conf.Table) -> conf.Table:
    """A row's actions (specs 228, 256): stop or note what runs, whatever its card says; retry what needs you or was
    stopped; withdraw a line that reads ready or stopped; reject a landed one."""
    if row["state"] in ("working", "waiting"):
        return {"acts": ["stop", "note"]}
    if row["state"] == "done":
        return {"acts": ["reject"]}
    again = row["state"] == "needs you" or row.get("stopped") == "by-hand"
    return {"acts": ["retry", "withdraw"] if again else ["withdraw"]}


def _state(words: list[str], held: conf.Table, why: str | None) -> str:
    """A row's state word from its order line, its feature on the newest card that names it and a hold's reason."""
    if words[0] == "landed":
        return "done"
    if words[:2] in order.READY:
        return "not started" if why is None else "held"
    if words[1] == "stopped":
        return "not started" if held.get("stopped") == "by-hand" else "needs you"
    return "waiting" if held.get("wait") else "working"


def _text(line: str) -> str:
    return SPEC_MARK.sub("", line[len(BOXES[0]) :]).strip()


def _asks(line: str, under: str) -> str | None:
    """The planner's question and its options under an open box (spec 240), without the comment's marks and hint."""
    if not (line.startswith(BOXES[0]) and under.startswith(plan.ASKS)):
        return None
    return under[len(plan.ASKS) :].split(HINT, 1)[0].strip()


def answer(name: str, text: str, asks: str, said: str) -> None:
    """Write said into the one open plan line reading text with asks under it, and drop the comment (spec 240)."""
    words = " ".join(said.split())
    if name not in project.projects():
        raise cli.Refused(f"{name}: no such project")
    if not words or "<!--" in words or "-->" in words:
        raise cli.Refused(f"{name}: an answer is words without <!-- or -->")

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        lines = (read(plan.PLAN) or "").splitlines(keepends=True)
        found = [
            i
            for i, (line, under) in enumerate(pairwise([*lines, ""]))
            if _text(line) == text and _asks(line, under) == asks
        ]
        none = f"{name}: no open plan line {text!r} has that question under it"
        many = f"{name}: {len(found)} open plan lines read {text!r} with that question; answer in PLAN.md"
        if len(found) != 1:
            raise cli.Refused(many if found else none)
        i = found[0]
        ending = lines[i][len(lines[i].rstrip("\r\n")) :]
        lines[i : i + 2] = [f"{BOXES[0]}{text} (answer: {words}){ending}"]
        return {plan.PLAN: "".join(lines)}

    message = f"plan: the answer to {text}"
    _ = order.commit(project.main(name), make, message, project.env(name))


def _line(line: str, specs: dict[str, list[str]], under: str = "") -> conf.Table:
    """A plan box: its text without marks, its tick, the specs its marks name but withdrawn ones, how many landed, asks."""
    marks = [str(found.group(1)) for found in SPEC_MARK.finditer(line)]
    marked = [name.strip() for mark in marks for name in mark.split(",")]
    named = [name for name in marked if name and specs.get(name) != ["withdrawn"]]
    landed = sum(1 for name in named if specs.get(name, [""])[0] == "landed")
    done = line.startswith(BOXES[1])
    text = _text(line)
    shown: conf.Table = {"text": text, "done": done, "specs": named, "landed": landed}
    return shown | {"asks": _asks(line, under)}


class _Board:
    """The snapshot as served, read again at most every READ_EVERY_SECONDS: the server answers one request at a time, so
    pages that ask together share one read."""

    def __init__(self) -> None:
        made = _made_once(conf.state_dir() / "board" / TOKEN_FILE, 16)
        self.token: bytes = made.encode("ascii")
        page = files(__package__).joinpath("page.html").read_bytes()
        page = page.replace(b"RUDNIK_VAPID", webpush.public_key().encode("ascii"))
        self.page: bytes = page.replace(b"RUDNIK_TOKEN", self.token)
        self.worker: bytes = files(__package__).joinpath("sw.js").read_bytes()
        self.last: dict[str, conf.Table] = {}
        self.body: bytes = b""
        self.etag: str = ""
        self.read_at: float = -math.inf
        self.names: tuple[str, ...] = (LOOPBACK, "localhost", *tls.names())

    def read(self) -> None:
        if time.monotonic() - self.read_at < READ_EVERY_SECONDS:
            return
        board = snapshot(self.last)
        entries = _tables(board["projects"])
        self.last = {str(each["project"]): each for each in entries}
        self.body = json.dumps(board).encode("utf-8")
        unstamped = json.dumps(entries, sort_keys=True).encode("utf-8")
        self.etag = f'"{hashlib.sha256(unstamped).hexdigest()[:32]}"'
        self.read_at = time.monotonic()


def _said(value: object) -> TypeGuard[str]:
    """A body field the page sends: a non-empty string without NUL."""
    return isinstance(value, str) and value != "" and "\0" not in value


def _handler(board: _Board, secure: bool = False) -> type[BaseHTTPRequestHandler]:
    """GET / is the page, GET /manifest.webmanifest its web app (spec 257), GET /sw.js its service worker (spec 322),
    GET /feature/<project>/<spec> a feature's records (spec 282), GET /board.json the snapshot (304 when its ETag is
    asked again), any other path 404; POST /retry, /stop, /note, /withdraw and /reject with the token run the verb
    (specs 228, 256), /answer the answer (spec 240), /look a look (spec 269), /push/subscribe keeps a phone's push
    subscription (spec 322); else 405. A Host not local: 403. On the https listener, a login first (spec 372)."""

    class Page(BaseHTTPRequestHandler):
        timeout = 5  # seconds: a body shorter than its length cannot hold the one-request server

        def do_GET(self) -> None:
            if not self._local():
                return self._send(403, b"forbidden\n")
            if self.path == "/":
                return self._send(200, board.page, PAGE)
            if self.path.startswith(PREFIX):
                found = page(self.path)
                if found is None:
                    return self._send(404, b"no such project\n")
                return self._send(200, found, PAGE)
            if self.path == MANIFEST:
                return self._send(
                    200, json.dumps(APP).encode("utf-8"), "application/manifest+json"
                )
            if self.path == WORKER:
                return self._send(200, board.worker, "text/javascript")
            if self.path.startswith(SHOT):
                parts = [unquote(p) for p in self.path.removeprefix(SHOT).split("/")]
                found = shot(*parts) if len(parts) == SHOT_PARTS else None
                if found is not None:
                    return self._send(200, found, "image/png")
            if self.path != "/board.json":
                return self._send(404, b"not found\n")
            board.read()
            if self.headers.get("If-None-Match") == board.etag:
                return self._send(304, b"")
            return self._send(200, board.body, "application/json")

        def do_POST(self) -> None:
            if self._local() and self.path not in (*ACTIONS, ANSWER, LOOK, SUBSCRIBE):
                return self._send(405, b"method not allowed\n")
            sent = self.headers.get("X-Rudnik-Token", "").encode("utf-8")
            if not (self._local() and secrets.compare_digest(sent, board.token)):
                return self._send(403, b"forbidden\n")
            if self.path == ANSWER:
                return self._answer()
            if self.path == LOOK:
                return self._look()
            if self.path == SUBSCRIBE:
                if (sub := push.subscription(self._sent())) is None:
                    return self._send(400, b"the body is a push subscription\n")
                return self._done(lambda: push.keep(sub), "subscribed")
            if (args := self._args()) is None:
                return self._send(
                    400, b'the body is {"spec": "<project>/<spec>", "words": "..."}\n'
                )
            verb, done = ACTIONS[self.path]
            if self.path == "/hold":  # unprintables part words as spaces do (spec 278)
                why = "".join(c if c.isprintable() else " " for c in " ".join(args[1:]))
                args = [args[0], *why.split()]
            return self._done(lambda: verb(args), f"{done} {args[0]}")

        def _done(self, job: Callable[[], object], said: str) -> None:
            try:
                _ = job()
            except cli.Refused as err:
                return self._send(409, f"{err}\n".encode())
            board.read_at = -math.inf
            return self._send(200, f"{said}\n".encode())

        def _local(self) -> bool:
            return self.headers.get("Host", "").split(":")[0] in board.names

        def parse_request(self) -> bool:
            return super().parse_request() and not (self._local() and self._gated())

        def _gated(self) -> bool:
            """On the https listener: the login, and a request without a live session sent to it or refused."""
            asked = (self.command, self.path)
            if not secure or asked in (("GET", MANIFEST), ("GET", WORKER)):
                return False
            if asked == ("GET", "/login"):
                self._send(200, login.PAGE, PAGE)
            elif asked == ("POST", "/login"):
                if made := login.login(self._sent().get("code")):
                    self._send(303, b"", Location="/", Set_Cookie=made)
                else:
                    self._send(403, b"no such code\n")
            elif login.valid(self.headers.get("Cookie", "")):
                return False
            elif asked == ("GET", "/"):
                self._send(303, b"", Location="/login")
            else:
                self._send(401, b"log in first\n")
            return True

        def _answer(self) -> None:
            sent = self._sent()
            keys = ("spec", "line", "asks", "answer")
            said = [each for key in keys if _said(each := sent.get(key))]
            if len(said) != len(keys):
                return self._send(400, b"the body is spec, line, asks and answer\n")
            return self._done(lambda: answer(*said), "answered")

        def _look(self) -> None:
            sent, keys = self._sent(), ("project", "spec", "box")
            said = [each for key in keys if _said(each := sent.get(key))]
            yes, words = sent.get("yes"), sent.get("words", "")
            if (
                len(said) != len(keys)
                or not isinstance(yes, bool)
                or not isinstance(words, str)
                or "\0" in words
            ):
                return self._send(400, LOOK_BODY)
            name, spec, box = said
            return self._done(lambda: judge(name, spec, box, yes, words), "judged")

        def _sent(self) -> dict[str, object]:
            sized = BODY_LENGTH.fullmatch(self.headers.get("Content-Length", ""))
            if not sized or int(sized[1]) > BODY_MOST_BYTES:
                return {}
            try:
                sent: object = json.loads(self.rfile.read(int(sized[1])))  # pyright: ignore[reportAny]
            except BODY_FAULTS:
                return {}
            return sent if isinstance(sent, dict) else {}  # pyright: ignore[reportUnknownVariableType]

        def _args(self) -> list[str] | None:
            """The verb's args: the body's spec, then its words, when given, split at white space (spec 256)."""
            sent = self._sent()
            spec, words = sent.get("spec"), sent.get("words", "")
            if not _said(spec) or not isinstance(words, str) or "\0" in words:
                return None
            return [spec, *words.split()]

        def __getattr__(self, name: str) -> Callable[[], None]:
            """Every do_<method> but GET and POST: 405, or 403 from a Host not local."""
            if not name.startswith("do_"):
                raise AttributeError(name)
            return lambda: self._send(405 if self._local() else 403, b"not allowed\n")

        def _send(self, status: int, body: bytes, kind: str = TEXT, **h: str) -> None:
            self.send_response(status)
            for name, value in {"Content_Type": kind, **h}.items():
                self.send_header(name.replace("_", "-"), value)
            if self.path == "/board.json" and status in (200, 304):
                self.send_header("ETag", board.etag)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            _ = self.wfile.write(body)

    return Page
