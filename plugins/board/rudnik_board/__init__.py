"""The board: each box's card on the remote, and one page that shows every project, spec, box and seat.

The card (spec 100): once a minute a project, each box force-pushes `refs/rudnik/card/<box>-<id>`, a parentless
empty-tree commit whose message is one JSON object of codes and numbers: the box, its seats and their pauses, and each of
its features' step. Never a reason, a path or a tool's words: the codes are the core's fixed words (account.py).

The board (spec 101): `rudnik board` serves one page on the box, each project's plan, every spec's state, every box and
every seat, read from origin/main and the cards; `rudnik board --json` prints that snapshot once. It holds no truth of its
own and has no login: it listens on 127.0.0.1 only, so reach it through an SSH tunnel or a private network of your own.

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/board`.
"""

import argparse
import hashlib
import json
import math
import re
import secrets
import subprocess
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.resources import files
from pathlib import Path

from rudnik import cli, conf, feature, loop, order, plan, project, quota, role, take
from rudnik.ticks.beat import SILENT_AFTER_SECONDS
from rudnik.verbs.version import declared_version

from .account import card_of as _card
from .account import code, share
from .account import tables as _tables

CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ID_FILE = "card-id"
CARD_EVERY_SECONDS = 60
MACHINE_FIELDS = ("os", "cores", "ram_gb", "wsl")
GPU_WORDS = ("none", "render")
PORT = 8787
LOOPBACK = "127.0.0.1"
READ_EVERY_SECONDS = 5
BOXES = ("- [ ] ", "- [x] ")
SPEC_MARK = re.compile(r"\s*<!-- spec ([^>]*)-->")
TEXT = "text/plain; charset=utf-8"
READ_FAULTS = (cli.Refused, OSError, subprocess.SubprocessError, ValueError)


def tick(name: str) -> None:
    """Push this box's card for the project, unless one went out less than a minute ago; a failed push waits the minute."""
    folder = conf.state_dir() / "board"
    made = _card_id(folder / ID_FILE)
    stamp = folder / f"{name}.stamp"
    with conf.locked(stamp):
        now = time.time()
        if stamp.is_file() and now - stamp.stat().st_mtime < CARD_EVERY_SECONDS:
            return
        conf.write_atomic(stamp, "")
    card = {"box": loop.BOX, "id": made, "at": int(now), "kit": declared_version()}
    card |= {"machine": _machine(), "seats": _seats(now), "features": _features(name)}
    sha = _git(
        name,
        *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
        *("commit-tree", EMPTY_TREE, "-m", json.dumps(card)),
    )
    _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{CARDS}{card_name()}")
    share(name, CARDS, card, now)


def card_name() -> str:
    """This home's card, `<box>-<id>`: the ref name its tick pushes to."""
    return f"{loop.BOX}-{_card_id(conf.state_dir() / 'board' / ID_FILE)}"


def _card_id(path: Path) -> str:
    """This box's card id, eight hex made once in its state folder's board/, as the beat id is."""
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    with conf.locked(path):
        kept = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
        if kept:
            return kept
        made = secrets.token_hex(4)
        conf.write_atomic(path, made + "\n")
    return made


def _git(name: str, *args: str) -> str:
    done = project.git(name, *args)
    if done.returncode != 0:
        raise cli.Refused(f"board: no card for {name}: {done.stderr.strip()}")
    return done.stdout.strip()


def _machine() -> conf.Table:
    found = conf.found().get("machine")
    machine = found if conf.is_table(found) else {}
    shown: conf.Table = {field: machine.get(field) for field in MACHINE_FIELDS}
    gpu = machine.get("gpu")
    shown["gpu"] = (
        None if not isinstance(gpu, str) else gpu if gpu in GPU_WORDS else "nvidia"
    )
    return shown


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


def main(args: list[str]) -> int:
    """Serve the board on 127.0.0.1, or print its snapshot once with --json."""
    parser = argparse.ArgumentParser(prog="rudnik board")
    _ = parser.add_argument(
        "--json", action="store_true", help="print the snapshot once"
    )
    _ = parser.add_argument("--port", type=int, default=PORT)
    got = parser.parse_args(args, namespace=_Options())
    if got.json:
        print(json.dumps(snapshot({})))
        return 0
    try:
        server = HTTPServer((LOOPBACK, got.port), _handler(_Board()))
    except OSError as err:
        raise cli.Refused(
            f"board: cannot listen on {LOOPBACK}:{got.port}: {err}"
        ) from err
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
    return {"at": int(time.time()), "projects": entries}


def entry(name: str) -> conf.Table:
    # --prune drops a card ref the remote no longer has: the board shows only what the remote holds.
    with conf.locked(project.main(name)):
        main = "+refs/heads/main:refs/remotes/origin/main"
        _ = _git(name, "fetch", "-q", "--prune", "origin", main, f"+{CARDS}*:{CARDS}*")
    specs = order.read(project.main(name)).specs()
    withdrawn = {spec for spec, words in specs.items() if words == ["withdrawn"]}
    # No PLAN.md is a plan of no lines; a PLAN.md that cannot be read is a failed read, so the entry goes stale.
    planned = _git(name, "ls-tree", "--name-only", "origin/main", plan.PLAN)
    text = _git(name, "show", f"origin/main:{plan.PLAN}") if planned else ""
    listed = _git(name, "for-each-ref", "--format=%(contents:subject)", CARDS)
    cards = [card for card in map(_card, listed.splitlines()) if card is not None]
    cards.sort(key=lambda card: -(_seconds(card.get("at")) or 0))
    now = time.time()
    boxes = [_box(card, now, withdrawn) for card in cards]
    rows = [
        _row(name, spec, words, cards)
        for spec, words in specs.items()
        if spec not in withdrawn
    ]
    the_plan = [_line(row, specs) for row in text.splitlines() if row.startswith(BOXES)]
    head: conf.Table = {"project": name, "stale": False, "plan": the_plan}
    return head | {"specs": rows, "boxes": boxes}


def _box(card: conf.Table, now: float, withdrawn: set[str]) -> conf.Table:
    """A card as a box: a withdrawn spec is not the owner's to follow, so its feature is no row here either."""
    shown: conf.Table = {
        key: card.get(key) for key in ("box", "id", "kit", "machine", "seats")
    }
    held = _tables(card.get("features"))
    shown["features"] = [each for each in held if each.get("spec") not in withdrawn]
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
    return row | shown | {"at": card.get("at"), "held": why}


def _state(words: list[str], held: conf.Table, why: str | None) -> str:
    """A row's state word from its order line, its feature on the newest card that names it and a hold's reason."""
    if words[0] == "landed":
        return "done"
    if words[:2] in order.READY:
        return "not started" if why is None else "held"
    if words[1] == "stopped":
        return "not started" if held.get("stopped") == "by-hand" else "needs you"
    return "waiting" if held.get("wait") else "working"


def _line(line: str, specs: dict[str, list[str]]) -> conf.Table:
    """A plan box: its text without marks, its tick, the specs its marks name but withdrawn ones, how many landed."""
    marks = [str(found.group(1)) for found in SPEC_MARK.finditer(line)]
    marked = [name.strip() for mark in marks for name in mark.split(",")]
    named = [name for name in marked if name and specs.get(name) != ["withdrawn"]]
    landed = sum(1 for name in named if specs.get(name, [""])[0] == "landed")
    text = SPEC_MARK.sub("", line[len(BOXES[0]) :]).strip()
    done = line.startswith(BOXES[1])
    return {"text": text, "done": done, "specs": named, "landed": landed}


class _Board:
    """The snapshot as served, read again at most every READ_EVERY_SECONDS: the server answers one request at a time, so
    pages that ask together share one read."""

    def __init__(self) -> None:
        self.page: bytes = files(__package__).joinpath("page.html").read_bytes()
        self.last: dict[str, conf.Table] = {}
        self.body: bytes = b""
        self.etag: str = ""
        self.read_at: float = -math.inf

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


def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
    """GET / is the page, GET /board.json the snapshot (304 when its ETag is asked again), any other path 404, any
    other method 405."""

    class Page(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/":
                return self._send(200, board.page, "text/html; charset=utf-8")
            if self.path != "/board.json":
                return self._send(404, b"not found\n")
            board.read()
            if self.headers.get("If-None-Match") == board.etag:
                return self._send(304, b"")
            return self._send(200, board.body, "application/json")

        def __getattr__(self, name: str) -> Callable[[], None]:
            """Every do_<method> but GET: 405."""
            if not name.startswith("do_"):
                raise AttributeError(name)
            return lambda: self._send(405, b"method not allowed\n")

        def _send(self, status: int, body: bytes, kind: str = TEXT) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            if self.path == "/board.json" and status in (200, 304):
                self.send_header("ETag", board.etag)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            _ = self.wfile.write(body)

    return Page
