"""A model server is a family of its own (spec 249): one subscription and a local model are enough to land.

The walk stands on tests/test_doctor.py's box (the kit's home, the fake podman, Claude's token in keys.env and the
kit's scripted `claude`) and adds a model server: a ThreadingHTTPServer on 127.0.0.1 that lists three models on any
GET, an embedder first (ollama's `/api/tags` with each one's size, spec 378), and answers each POST with the next
scripted (status, text) in OpenAI's shape, keeping what was posted. `rudnik init --yes` finds it through OLLAMA_HOST,
`rudnik doctor` proves it, and a review of Claude's branch goes to it. The box reads as the HP mini-PC of spec 378
(12 cores, 31 GB), and the limits init writes keep the seat's held models out (spec 378).
"""

import importlib
import json
import socket
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import conf, detect, quota, review, role, seats

box = importlib.import_module("test_doctor")
walk = importlib.import_module("test_seats")

MODELS = ["nomic-embed-text:latest", "kit-small:1b", "kit-big:8b"]
SMALL, BIG = "kit-small:1b", "kit-big:8b"
CHAT = "/v1/chat/completions"
REVIEW_PROMPT = "Review this diff. Answer one JSON object."
SEATS_MOST = 400
GB = 1024**3
# ollama's /api/tags: each model's size in bytes (spec 378). kit-small is 8 GB and a byte, so it holds 9 + 5 GB.
SIZES = {"nomic-embed-text:latest": 274302450, SMALL: 8 * GB + 1, BIG: 17 * GB}
CORES, RAM_GB = 12, 31

Posted = list[tuple[str, dict[str, object]]]


def _server(replies: deque[tuple[int, str]], posted: Posted) -> ThreadingHTTPServer:
    """A model server on 127.0.0.1 in a daemon thread: GET lists MODELS, POST keeps its body and takes the next reply."""

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: object) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            _ = self.wfile.write(data)

        def do_GET(self) -> None:
            if self.path.rstrip("/") == "/api/tags":
                listed = [{"name": n, "model": n, "size": SIZES[n]} for n in MODELS]
                self._send(200, {"models": listed})
                return
            self._send(200, {"object": "list", "data": [{"id": n} for n in MODELS]})

        def do_POST(self) -> None:
            size = int(self.headers.get("Content-Length") or 0)
            body = cast("dict[str, object]", json.loads(self.rfile.read(size)))
            posted.append((self.path, body))
            status, text = replies.popleft() if replies else (500, "no reply left")
            if status == 200:
                answer = {"role": "assistant", "content": text}
                self._send(200, {"choices": [{"message": answer}]})
            else:
                self._send(status, {"error": {"message": text}})

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _dead_port() -> int:
    """A port on 127.0.0.1 nothing listens on: bound, then let go."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _local(table: conf.Table) -> conf.Table:
    """table's [seats.local], which must be a table."""
    listed = table.get("seats")
    local = listed.get("local") if conf.is_table(listed) else None
    assert conf.is_table(local), table
    return local


def _limits() -> tuple[object, object, object]:
    """found.toml's (slots, gate mem_gb, build mem_gb)."""
    limits = conf.found()["limits"]
    assert conf.is_table(limits), limits
    gate, build = limits["gate"], limits["build"]
    assert conf.is_table(gate) and conf.is_table(build), limits
    return limits["slots"], gate["mem_gb"], build["mem_gb"]


def test_a_model_server_init_finds_is_the_second_family_that_reviews_claudes_branch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={box.CLAUDE_TOKEN}\n")
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    # The box is spec 378's HP mini-PC: detect.machine reads 12 cores and 31 GB.
    read = detect.machine
    monkeypatch.setattr(
        detect,
        "machine",
        lambda root="/": {**read(root), "cores": CORES, "ram_gb": RAM_GB},
    )

    # No server answers: init writes no local seat, and Claude alone is one family, so doctor misses `families`.
    # Nothing is held: one writer gives 2 slots, a 7 GB gate and 8 GB builds.
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_dead_port()}")
    box._quiet(capsys, monkeypatch, "init", "--yes")
    assert "local" not in role.seats_here(versions=False)
    assert _limits() == (2, 7, 8), conf.found()["limits"]
    code, lines, said = box._doctor(capsys, monkeypatch)
    assert code == 1, said
    assert box._checks(lines).get("families", ("", ""))[0] == "MISS", said

    replies = deque([(200, "ok"), (200, '{"findings": []}'), (429, "slow down")])
    posted: Posted = []
    server = _server(replies, posted)
    try:
        port = int(server.server_address[1])
        url = f"http://127.0.0.1:{port}/v1"

        # The server answers at OLLAMA_HOST: init writes it as the seat `local`, its first model that is no embedder.
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{port}")
        box._quiet(capsys, monkeypatch, "init", "--yes")
        local = _local(conf.found())
        assert local["url"] == url, local
        assert local["model"] == SMALL, local
        assert local["state"] == "ready", local
        assert local["family"] == "local", local
        assert local["writes"] is False, local
        # kit-small holds 9 + 5 = 14 GB, so the limits are a 17 GB box's: 1 slot, a 4 GB gate, an 8 GB build.
        assert _limits() == (1, 4, 8), conf.found()["limits"]

        # doctor proves it with its one tiny call, posted as JSON-only chat, and Claude now has a reviewer.
        code, lines, said = box._doctor(capsys, monkeypatch)
        assert "ok seat-local: kit-small:1b answered" in lines, said
        assert "ok families: claude builds, local reviews" in lines, said
        chats = [body for path, body in posted if path == CHAT]
        assert len(chats) == 1 and len(posted) == 1, (posted, said)
        proof = chats[0]
        assert proof["model"] == SMALL, proof
        assert proof["messages"] == [{"role": "user", "content": box.PROMPT}], proof
        assert proof["stream"] is False, proof
        assert proof["response_format"] == {"type": "json_object"}, proof

        # A review of Claude's branch goes to the model server, and its one JSON object is the answer.
        tree = tmp / "tree"
        tree.mkdir()
        got = role.ask(
            "review",
            REVIEW_PROMPT,
            cwd=tree,
            authors=("anthropic",),
            check=review.check,
        )
        assert got.state == "ok", got
        assert (got.seat, got.family, got.model) == ("local", "local", SMALL), got
        assert got.answer == {"findings": []}, got
        assert len(posted) == 2, posted
        path, asked = posted[1]
        assert path == CHAT, posted
        messages = cast("list[dict[str, object]]", asked["messages"])
        assert any(REVIEW_PROMPT in str(m.get("content")) for m in messages), asked

        # The server says 429: the seat is paused like any outage, and no other family is left to review.
        again = role.ask(
            "review",
            REVIEW_PROMPT,
            cwd=tree,
            authors=("anthropic",),
            check=review.check,
        )
        assert again.state == "wait", again
        assert "local" in quota.paused(time.time()), quota.paused(time.time())

        # What the user sets in config.toml wins over what init found, key by key, and found.toml keeps the find.
        mine = conf.mine_path()
        mine.parent.mkdir(parents=True, exist_ok=True)
        _ = mine.write_text(f'[seats.local]\nmodel = "{BIG}"\n', encoding="utf-8")
        box._quiet(capsys, monkeypatch, "init", "--yes")
        assert _local(conf.found())["model"] == SMALL, conf.found()
        assert _local({"seats": seats.table()})["model"] == BIG, seats.table()
        here = role.seats_here(versions=False)
        assert here["local"]["model"] == BIG, here.get("local")
        # The limits keep the seat as routing sees it: kit-big holds 17 + 5 = 22 GB, leaving 9.
        assert _limits() == (1, 2, 5), conf.found()["limits"]

        # kit-small as kit-big's verifier is held too: 36 GB, more than the box has, so the floors stand and doctor's
        # seat-local misses before its call, naming the GB held.
        _ = mine.write_text(
            f'[seats.local]\nmodel = "{BIG}"\nverifier = "{SMALL}"\n',
            encoding="utf-8",
        )
        box._quiet(capsys, monkeypatch, "init", "--yes")
        assert _limits() == (1, 2, 2), conf.found()["limits"]
        # The 429's minute-long pause ends, as its time passing would end it.
        (conf.state_path() / "quota" / "local.pause.json").unlink(missing_ok=True)
        assert "local" not in quota.paused(time.time())
        asked = len(posted)
        code, lines, said = box._doctor(capsys, monkeypatch)
        assert code == 1, said
        state, text = box._checks(lines).get("seat-local", ("", ""))
        assert state == "MISS", said
        assert "36 GB" in text and str(RAM_GB) in text, said
        assert len(posted) == asked, (posted, said)

        # Only a url in config.toml, nothing found: the seat is listed, and needs a model, naming the two lines.
        conf.found_path().unlink()
        monkeypatch.delenv("OLLAMA_HOST")
        _ = mine.write_text(f'[seats.local]\nurl = "{url}/"\n', encoding="utf-8")
        here = role.seats_here(versions=False)
        assert "local" in here, here
        assert here["local"]["state"] == "needs", here["local"]
        assert "no model: set url = " in str(here["local"]["need"]), here["local"]
    finally:
        server.shutdown()
        server.server_close()

    # seats.py stays small.
    seats_lines = (ROOT / "rudnik" / "seats.py").read_bytes().count(b"\n")
    assert seats_lines <= SEATS_MOST, seats_lines


def test_a_paused_local_seat_whose_models_overcommit_the_box_still_misses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A saved pause does not hide held models that leave the box under detect.LEAST_GB (spec 378's review)."""
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={box.CLAUDE_TOKEN}\n")
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    read = detect.machine
    monkeypatch.setattr(
        detect,
        "machine",
        lambda root="/": {**read(root), "cores": CORES, "ram_gb": RAM_GB},
    )
    posted: Posted = []
    server = _server(deque(), posted)
    try:
        monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{server.server_address[1]}")
        mine = conf.mine_path()
        mine.parent.mkdir(parents=True, exist_ok=True)
        _ = mine.write_text(
            f'[seats.local]\nmodel = "{BIG}"\nverifier = "{SMALL}"\n',
            encoding="utf-8",
        )
        box._quiet(capsys, monkeypatch, "init", "--yes")
        now = time.time()
        quota.pause("local", "quota", "HTTP 429: slow down", now, now + 3600)
        assert "local" in quota.paused(now), quota.paused(now)
        # Not "paused until": the 36 GB held is the line, and no call is posted.
        code, lines, said = box._doctor(capsys, monkeypatch)
        checked = box._checks(lines)
        assert (code, checked["seat-local"][0]) == (1, "MISS"), said
        assert "36 GB" in checked["seat-local"][1], said
        assert posted == [], posted
    finally:
        server.shutdown()
        server.server_close()
