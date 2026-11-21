"""Each box publishes its card (spec 100) and the board shows the plan, every box and every seat (spec 101): the board
plug-in, installed from plugins/board as `uv tool install --with` would, ticked by the loop of two homes of the test kit that
share one remote. Both homes run in this process, so both answer to this machine's box name: the card's id, not its box,
tells them apart, as for two boxes that share a hostname (spec 033).

Home a holds a stopped feature and a paused seat, and its found table's gpu is the line nvidia-smi prints; home b holds one
building feature whose step's child runs (a sleeping process named as `rudnik step` is, so the loop adopts it and starts
nothing). A fake `claude` with a token is each home's one ready seat, a fresh reading noted for it so no probe runs. The
remote's main holds a PLAN.md and an order with a landed, a building, a stopped and a withdrawn spec; `rudnik board --json`
and the page, served on a free port in a thread, read them with the two cards."""

import contextlib
import hashlib
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, loop, order, plan, project, quota
from rudnik.verbs.version import declared_version

TICKS = "rudnik.ticks"
VERBS = "rudnik.verbs"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
SPEC = "007-a-feature-the-card-names"
OLD_CLAIM = "0ld0c1a1"
CLAIM = "c1a1m0a7"
ROUND = 2
LANDED = "005-a-plan-line-that-landed"
BUILDING = "006-a-plan-line-that-builds"
WITHDRAWN = "008-a-spec-the-owner-withdrew"
# Three ready lines (spec 196): a hold plug-in holds the bare one and the freed one (spec 187), and leaves the third.
HELD_READY = "009-a-ready-spec-a-plug-in-holds"
HELD_FREED = "010-a-freed-spec-a-plug-in-holds"
FREE_READY = "011-a-ready-spec-no-plug-in-holds"
HOLD_WHY = "kit-hold-words: the gpu is lent out"
HOLD_PLUGIN = f"HELD = {{{HELD_READY!r}, {HELD_FREED!r}}}\n\n\ndef hold(name, spec):\n    return {HOLD_WHY!r} if spec in HELD else None\n"
B_CLAIM = "b0b0c1a1"
B_STEP = "gated"
B_ROUND = 1
LANDED_LINE = "A line whose one spec landed"
BUILDING_LINE = "A line whose spec is building"
OPEN_LINE = "A line no spec is cut from yet"
PLAN_TEXT = (
    "# The plan\n\n"
    f"- [x] {LANDED_LINE} <!-- spec {LANDED} -->\n"
    f"- [ ] {BUILDING_LINE} <!-- spec {BUILDING} -->\n"
    f"- [ ] {OPEN_LINE}\n"
)
SERVER_SECONDS = 15
SEAT = "claude"
LEFT = 0.25
# The words a card never carries: a tool's output, a model's words, a stop's reason.
GPU_LINE = "NVIDIA GeForce RTX 4090, 24564 MiB"
PAUSE_WHY = "You've hit your usage limit kit-pause-words, resets 7pm (Europe/Belgrade)"
STOP_WHY = "the builder said kit-stop-words: tests/test_secret.py cannot pass"
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "KIMI_",
    "DEEPSEEK_",
    "MOONSHOT_",
    "GEMINI_",
    "GOOGLE_",
)
FAKE_CLAUDE = "#!/bin/sh\necho 'kit claude 1.0'\n"
# The account both homes log their claude seat in to (spec 170): a label the owner names, which never leaves the box.
ACCOUNT = "team@example.com"


class _Home:
    """One box: a kit home under tmp/<label> with a fake claude and its token, the shared remote added."""

    def __init__(
        self,
        tmp: Path,
        label: str,
        remote: Path,
        machine: conf.Table,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.tmp: Path = (tmp / label).resolve()
        self.monkeypatch: pytest.MonkeyPatch = monkeypatch
        self.env: dict[str, str] = {
            name: value
            for name, value in kit.home(self.tmp).items()
            if not name.startswith(VENDOR_PREFIXES)
        }
        self.env["CLAUDE_CODE_OAUTH_TOKEN"] = "kit-claude-token"
        fake = self.tmp / "bin" / "claude"
        _ = fake.write_text(FAKE_CLAUDE, encoding="utf-8")
        fake.chmod(0o755)
        self.name: str = remote.name.removesuffix(".git")
        with self.use():
            assert cli.main(["add", str(remote), "--yes"]) == 0
            conf.write_found({"machine": machine})
            quota.note(SEAT, LEFT, time.time() + 3600, "window")
            mine = conf.mine_path()
            kept = mine.read_text(encoding="utf-8") if mine.is_file() else ""
            conf.write_atomic(mine, f'{kept}\n[seats.{SEAT}]\naccount = "{ACCOUNT}"\n')

    @contextlib.contextmanager
    def use(self) -> Iterator[None]:
        """This home as the process's environment."""
        with self.monkeypatch.context() as patch:
            for name in list(os.environ):
                if name.startswith(("GIT_", "XDG_", "RUDNIK_", *VENDOR_PREFIXES)):
                    patch.delenv(name)
            for name, value in self.env.items():
                patch.setenv(name, value)
            yield

    def tick(self) -> None:
        """One loop tick of this home's project: its features, the takes, the core's ticks, then the plug-ins'."""
        with self.use():
            loop.tick(self.name)

    def state(self) -> Path:
        return Path(self.env["RUDNIK_STATE"])


def _git(remote: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "--git-dir", str(remote), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, (args, done.stderr)
    return done.stdout.strip()


def _refs(remote: Path) -> dict[str, str]:
    listed = _git(remote, "for-each-ref", "--format=%(refname) %(objectname)")
    return dict(line.split(" ", 1) for line in listed.splitlines())


def _table(item: object) -> conf.Table:
    """item as a JSON object, asserted one."""
    assert conf.is_table(item), item
    return item


def _tables(item: object) -> list[conf.Table]:
    """item as a JSON array of objects, asserted one."""
    assert isinstance(item, list), item
    return [_table(each) for each in item]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _card_of(home: _Home, cards: dict[str, str]) -> tuple[str, str]:
    """home's card ref and the id in it: `<box>-<id>`, the id eight hex its state folder's board/ keeps."""
    kept = home.state() / "board"
    assert kept.is_dir(), sorted(p.name for p in home.state().iterdir())
    texts = [
        path.read_text(encoding="utf-8", errors="replace")
        for path in kept.rglob("*")
        if path.is_file() and path.stat().st_size < 4096
    ]
    mine = [
        (ref, ref.removeprefix(f"{CARDS}{loop.BOX}-"))
        for ref in cards
        if any(ref.removeprefix(f"{CARDS}{loop.BOX}-") in text for text in texts)
    ]
    assert len(mine) == 1, (sorted(cards), texts)
    ref, made = mine[0]
    assert re.fullmatch(r"[0-9a-f]{8}", made), ref
    return ref, made


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])  # pyright: ignore[reportAny]


def _ask(
    port: int, method: str, path: str, headers: dict[str, str] | None = None
) -> tuple[int, dict[str, str], bytes]:
    """One request to the board on the loopback address: its status, its headers (names lowered) and its body."""
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=SERVER_SECONDS)
    try:
        link.request(method, path, headers=headers or {})
        answer = link.getresponse()
        body = answer.read()
        return (
            answer.status,
            {name.lower(): value for name, value in answer.getheaders()},
            body,
        )
    finally:
        link.close()


def _serving(port: int, server: threading.Thread) -> None:
    """Wait until the board's server takes a connection on port; its thread ending first fails."""
    deadline = time.time() + SERVER_SECONDS
    while time.time() < deadline:
        assert server.is_alive(), "rudnik board returned instead of serving"
        with contextlib.suppress(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        time.sleep(0.1)
    raise AssertionError(f"rudnik board serves nothing on {port}")


def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    request: pytest.FixtureRequest,
) -> None:
    tmp = tmp_path.resolve()

    # The plug-in, installed from plugins/board: its `board` entry point is found in the ticks group.
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    found = [entry for entry in entry_points(group=TICKS) if entry.name == "board"]
    assert [(entry.value, entry.dist and entry.dist.name) for entry in found] == [
        ("rudnik_board", "rudnik-board")
    ]
    # ... and in the verbs group, the same module: `rudnik board`.
    verbs = [entry for entry in entry_points(group=VERBS) if entry.name == "board"]
    assert [(entry.value, entry.dist and entry.dist.name) for entry in verbs] == [
        ("rudnik_board", "rudnik-board")
    ]
    # A test hold plug-in beside it, holding two of the ready lines with one reason.
    assert (
        kit.package(
            site, "kit-hold", HOLD_PLUGIN, {cli.PLUGIN_HOLDS: ["kit = kit_hold"]}
        )
        == "kit_hold"
    )

    # One remote whose order holds a's feature, stopped under the claim a's newest take record carries, b's building one,
    # a landed spec and a withdrawn one; its plan marks a line with the landed spec, one with the building one, and one with none.
    remote = kit.remote(
        tmp,
        {
            "justfile": "check:\n    true\n",
            ".rudnik.toml": 'check = "true"\n',
            plan.PLAN: PLAN_TEXT,
            order.ORDER: (
                "next 12\n"
                f"{LANDED} landed {'5a' * 20}\n"
                f"{BUILDING} {loop.BOX} building {B_CLAIM}\n"
                f"{SPEC} {loop.BOX} stopped {CLAIM} {STOP_WHY}\n"
                f"{WITHDRAWN} withdrawn\n"
                f"{HELD_READY} ready\n"
                f"{HELD_FREED} ready freed 1\n"
                f"{FREE_READY} ready\n"
            ),
        },
    )
    a_machine: conf.Table = {
        "os": "Arch Linux",
        "version": "rolling",
        "wsl": False,
        "box": loop.BOX,
        "cores": 16,
        "ram_gb": 64,
        "disk_free_gb": 200,
        "gpu": GPU_LINE,
        "runtime": "podman",
    }
    b_machine: conf.Table = a_machine | {
        "os": "Fedora Linux",
        "cores": 8,
        "gpu": "render",
    }
    a = _Home(tmp, "a", remote, a_machine, monkeypatch)
    b = _Home(tmp, "b", remote, b_machine, monkeypatch)
    until = int(time.time()) + 3 * 3600
    with a.use():
        sha = project.git(a.name, "rev-parse", "origin/main").stdout.strip()
        held = feature.start(a.name, SPEC, sha, CLAIM)
        feature.log(a.name, SPEC, "take", claim=OLD_CLAIM)
        feature.log(a.name, SPEC, "take", claim=CLAIM)
        with held.hold() as status:
            status.update(
                step="building",
                round=ROUND,
                stopped={
                    "code": "blocked",
                    "why": STOP_WHY,
                    "round": ROUND,
                    "claim": CLAIM,
                    "at": time.time(),
                },
            )
        quota.pause(SEAT, "quota", PAUSE_WHY, time.time(), until=until)
    # b's building feature, its gated step's child running: a process whose command line ends as `rudnik step`'s does.
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(120)",
            "step",
            b.name,
            BUILDING,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    request.addfinalizer(child.wait)
    request.addfinalizer(child.kill)
    with b.use():
        sha = project.git(b.name, "rev-parse", "origin/main").stdout.strip()
        held = feature.start(b.name, BUILDING, sha, B_CLAIM)
        with held.hold() as status:
            status.update(step=B_STEP, round=B_ROUND, child={"pid": child.pid})
    started = time.time()

    # A tick of each home: two card refs on the remote, each an empty-tree commit with no parent.
    a.tick()
    b.tick()
    refs = _refs(remote)
    cards = {ref: sha for ref, sha in refs.items() if ref.startswith(CARDS)}
    assert len(cards) == 2, sorted(refs)
    a_ref, a_id = _card_of(a, cards)
    b_ref, b_id = _card_of(b, cards)
    assert a_id != b_id
    bodies: dict[str, str] = {}
    for ref in (a_ref, b_ref):
        assert _git(remote, "rev-parse", f"{ref}^{{tree}}") == EMPTY_TREE, ref
        assert _git(remote, "log", "-1", "--format=%P", ref) == "", ref
        bodies[ref] = _git(remote, "log", "-1", "--format=%B", ref)
    a_card = _table(json.loads(bodies[a_ref]))  # pyright: ignore[reportAny]
    b_card = _table(json.loads(bodies[b_ref]))  # pyright: ignore[reportAny]

    # What each card says of its box.
    for card, made, gpu, machine in (
        (a_card, a_id, "nvidia", a_machine),
        (b_card, b_id, "render", b_machine),
    ):
        assert card.get("box") == loop.BOX and card.get("id") == made, card
        assert card.get("kit") == declared_version(), card
        at = card.get("at")
        assert isinstance(at, int) and started - 5 <= at <= time.time() + 5, card
        shown = _table(card.get("machine"))
        assert shown.get("gpu") == gpu, shown
        for field in ("os", "cores", "ram_gb", "wsl"):
            assert shown.get(field) == machine[field], (field, shown)

    # The seats: a's paused one with its kind, its until and its share left; b's same seat unpaused.
    def seat(card: conf.Table) -> conf.Table:
        listed = _tables(card.get("seats"))
        named = [each for each in listed if each.get("name") == SEAT]
        assert len(named) == 1, listed
        return named[0]

    a_seat, b_seat = seat(a_card), seat(b_card)
    assert a_seat.get("family") == "anthropic" and a_seat.get("state") == "ready", (
        a_seat
    )
    assert a_seat.get("paused") == "quota" and a_seat.get("until") == until, a_seat
    assert a_seat.get("left") == LEFT, a_seat
    assert b_seat.get("paused") is None and b_seat.get("until") is None, b_seat

    # The account (spec 170): a code bound to the seat's family, never the label, the same on both cards. b's tick read
    # a's card after its own went out, so b now holds a's pause of the seat: its until, the quota kind, none of a's words.
    code = hashlib.sha256(f"anthropic\0{ACCOUNT}".encode()).hexdigest()[:12]
    label_only = hashlib.sha256(ACCOUNT.encode()).hexdigest()[:12]
    assert a_seat.get("account") == code != label_only, a_seat
    assert b_seat.get("account") == code, b_seat
    with b.use():
        shared = quota.pauses(time.time())
    assert SEAT in shared, shared
    b_until, b_kind, b_why = shared[SEAT]
    assert b_kind == "quota" and abs(b_until - until) <= 1, shared
    assert PAUSE_WHY not in b_why and "kit-pause-words" not in b_why, b_why

    # The features: a's one, its step, round and codes, and the claim of its newest take, the one its order line carries.
    line = order.Order(_git(remote, "show", f"main:{order.ORDER}")).specs()[SPEC]
    assert line[:3] == [loop.BOX, "stopped", CLAIM], line
    a_features = _tables(a_card.get("features"))
    assert len(a_features) == 1, a_card
    entry = a_features[0]
    expected = {
        "spec": SPEC,
        "claim": line[2],
        "step": "building",
        "round": ROUND,
        "wait": None,
        "until": None,
        "stopped": "blocked",
    }
    assert {key: entry.get(key) for key in expected} == expected, entry
    b_features = _tables(b_card.get("features"))
    assert [
        (each.get("spec"), each.get("step"), each.get("wait")) for each in b_features
    ] == [(BUILDING, B_STEP, None)], b_card

    # No card carries a tool's words, a model's words, a reason or a path.
    for ref, body in bodies.items():
        for words in (
            PAUSE_WHY,
            STOP_WHY,
            GPU_LINE,
            ACCOUNT,
            "kit-pause-words",
            "kit-stop-words",
            "RTX",
            str(tmp),
        ):
            assert words not in body, (ref, words, body)

    # A second tick of each home within the minute pushes nothing: a second later, so a card pushed again is a new commit.
    time.sleep(1.1)
    a.tick()
    b.tick()
    assert time.time() - started < 60
    assert _refs(remote) == refs

    # The snapshot: `rudnik board --json` prints one object and exits 0, the project read from origin/main and its cards.
    _ = capsys.readouterr()
    with a.use():
        assert cli.main(["board", "--json"]) == 0
    printed = capsys.readouterr().out
    snapshot = _table(json.loads(printed))  # pyright: ignore[reportAny]
    assert "at" in snapshot, snapshot
    entries = _tables(snapshot.get("projects"))
    assert [(each.get("project"), each.get("stale")) for each in entries] == [
        (a.name, False)
    ], entries
    board = entries[0]

    # The plan: each box line, its marks taken out; the landed line 1 of its 1 spec, the unmarked one no spec and 0.
    lines = _tables(board.get("plan"))
    assert len(lines) == 3, lines
    for each in lines:
        assert "<!--" not in str(each.get("text")), each
    shown = {
        words: each
        for each in lines
        for words in (LANDED_LINE, BUILDING_LINE, OPEN_LINE)
        if words in str(each.get("text"))
    }
    assert sorted(shown) == sorted((LANDED_LINE, BUILDING_LINE, OPEN_LINE)), lines
    share = {
        words: (each.get("done"), each.get("specs"), each.get("landed"))
        for words, each in shown.items()
    }
    assert share == {
        LANDED_LINE: (True, [LANDED], 1),
        BUILDING_LINE: (False, [BUILDING], 0),
        OPEN_LINE: (False, [], 0),
    }, lines

    # The specs: the order's lines in file order but the withdrawn one; the building row has its step from b's card.
    rows = {str(each.get("spec")): each for each in _tables(board.get("specs"))}
    assert list(rows) == [LANDED, BUILDING, SPEC, HELD_READY, HELD_FREED, FREE_READY], (
        rows
    )
    assert rows[LANDED].get("state") == "done", rows[LANDED]
    building = rows[BUILDING]
    assert (
        building.get("state"),
        building.get("box"),
        building.get("step"),
        building.get("round"),
    ) == ("working", loop.BOX, B_STEP, B_ROUND), building
    assert rows[SPEC].get("state") == "needs you", rows[SPEC]
    # The ready lines (spec 196): both held ones, bare and freed, are "held" with the plug-in's reason and no box; the
    # unheld one is still "not started". Every row carries `held`, None but on a held line.
    for name, state in (
        (HELD_READY, "held"),
        (HELD_FREED, "held"),
        (FREE_READY, "not started"),
    ):
        assert (rows[name].get("state"), rows[name].get("box")) == (state, None), rows[
            name
        ]
    held_by = {name: row.get("held", "no key") for name, row in rows.items()}
    assert held_by == {
        name: f"kit-hold: {HOLD_WHY}" if name in (HELD_READY, HELD_FREED) else None
        for name in rows
    }, held_by

    # The boxes: both cards, each with its machine, its features and its seats; a's seat paused.
    boxes = _tables(board.get("boxes"))
    assert len(boxes) == 2, boxes
    by_os = {str(_table(each.get("machine")).get("os")): each for each in boxes}
    assert sorted(by_os) == ["Arch Linux", "Fedora Linux"], boxes
    for each in boxes:
        assert each.get("box") == loop.BOX and each.get("silent") is False, each
        assert each.get("kit") == declared_version(), each
    assert seat(by_os["Arch Linux"]).get("paused") == "quota", by_os["Arch Linux"]
    assert seat(by_os["Fedora Linux"]).get("paused") is None, by_os["Fedora Linux"]
    assert [
        each.get("spec") for each in _tables(by_os["Fedora Linux"].get("features"))
    ] == [BUILDING], by_os["Fedora Linux"]

    # `rudnik show` from b: a's stopped feature by its box, step, round and stop code from a's card, the card's age and
    # where to follow its log, never the stop's words; the landed spec is its state alone (spec 165).
    _ = capsys.readouterr()
    with b.use():
        assert cli.main(["show", SPEC]) == 0
    shown_out = capsys.readouterr()
    text = shown_out.out
    assert text.startswith(f"{b.name}/{SPEC}  needs you"), shown_out
    for words in (
        f"on {loop.BOX}",
        f"step building round {ROUND}",
        "stopped blocked",
        "card ",
        "s old",
        f"log: on {loop.BOX}, rudnik logs {b.name}/{SPEC}",
    ):
        assert words in text, (words, shown_out)
    for words in (STOP_WHY, "kit-stop-words"):
        assert words not in shown_out.out + shown_out.err, (words, shown_out)
    with b.use():
        assert cli.main(["show", LANDED]) == 0
    shown_out = capsys.readouterr()
    assert shown_out.out.startswith(f"{b.name}/{LANDED}  done"), shown_out
    assert "log:" not in shown_out.out, shown_out

    # `rudnik logs` on b, which holds the building feature: no step log yet (its child was adopted, none was started),
    # then the last 40 lines of the one b writes.
    with b.use():
        step_log = feature.Feature(b.name, BUILDING).work / loop.STEP_LOG
        assert not step_log.exists(), step_log
        assert cli.main(["logs", f"{b.name}/{BUILDING}"]) == 0
        shown_out = capsys.readouterr()
        assert "no step log yet" in shown_out.out, shown_out
        lines_written = [f"kit-step-line {n}" for n in range(1, 46)]
        _ = step_log.write_text("\n".join(lines_written) + "\n", encoding="utf-8")
        assert cli.main(["logs", BUILDING]) == 0
    printed_lines = capsys.readouterr().out.splitlines()
    assert "kit-step-line 45" in printed_lines, printed_lines
    assert "kit-step-line 6" in printed_lines, printed_lines
    assert "kit-step-line 5" not in printed_lines, printed_lines
    # ... and on a, which holds no such feature: exit 1, the holder named from the order.
    with a.use():
        assert cli.main(["logs", BUILDING]) == 1
    shown_out = capsys.readouterr()
    said = shown_out.out + shown_out.err
    assert f"this box holds no {a.name}/{BUILDING}" in said, shown_out
    assert f"held on {loop.BOX}" in said, shown_out

    # Bounded growth: the two verbs stay small; the board's module and its page together grow by 12 lines at most (spec 196).
    board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
    for module, most in (("show.py", 69), ("logs.py", 69)):
        size = (board_pkg / module).read_bytes().count(b"\n")
        assert size <= most, (module, size)
    sizes = [
        (board_pkg / each).read_bytes().count(b"\n")
        for each in ("__init__.py", "page.html")
    ]
    assert sum(sizes) <= 319 + 69 + 12, sizes

    # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
    # snapshot with an ETag, and 304 when asked again with it; any other method is 405.
    port = _free_port()
    with a.use():
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(port, server)
        code, headers, body = _ask(port, "GET", "/")
        assert code == 200, (code, body[:200])
        assert headers.get("content-type", "").startswith("text/html"), headers
        assert any(tag in body.lower() for tag in (b"<!doctype html", b"<html")), body[
            :200
        ]
        # The page has a colour for the held state, and its spec row reads a row's `held` reason as "held by <reason>".
        assert b"s-held" in body and b"--held" in body, body[:400]
        spec_row = re.search(
            rb"specRow\b(.*?)\n(?:const|function|let) ", body, re.DOTALL
        )
        assert spec_row and b".held" in spec_row[1] and b"held by" in spec_row[1], (
            spec_row
        )
        code, headers, body = _ask(port, "GET", "/board.json")
        assert code == 200, (code, body[:200])
        etag = headers.get("etag")
        assert etag, headers
        served = _table(json.loads(body))  # pyright: ignore[reportAny]
        assert [each.get("project") for each in _tables(served.get("projects"))] == [
            a.name
        ], served
        code, _, body = _ask(port, "GET", "/board.json", {"If-None-Match": etag})
        assert code == 304 and body == b"", (code, body[:200])
        code, _, _ = _ask(port, "POST", "/")
        assert code == 405, code

    # The race (spec 170): a worker here pauses the seat while b's tick reads the cards, till after a's until. The card's
    # older pause never shortens it: b reads its own pauses after the fetch, just before it compares.
    later = until + 3600
    local_why = "kit-local-pause-words, resets later"
    real_git = project.git
    raced: list[bool] = []

    def git_racing(name: str, *args: str) -> subprocess.CompletedProcess[str]:
        done = real_git(name, *args)
        if "fetch" in args and any(CARDS in each for each in args) and not raced:
            raced.append(True)
            quota.pause(SEAT, "quota", local_why, time.time(), until=later)
        return done

    with b.use():
        quota.pause(SEAT, "quota", local_why, time.time(), until=time.time() + 60)
    (b.state() / "board" / f"{b.name}.stamp").unlink()
    with monkeypatch.context() as patch:
        patch.setattr(project, "git", git_racing)
        b.tick()
    assert raced, "b's tick fetched no cards"
    with b.use():
        kept = quota.pauses(time.time())
    assert SEAT in kept and kept[SEAT][1] == "quota", kept
    assert abs(kept[SEAT][0] - later) <= 1, (kept, until, later)


def test_a_box_never_takes_back_its_own_pause_from_its_own_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 170's review: a box's own card is no other box's. Alone on the remote, its seat on an account and paused, it
    # pushes its card; a worker here lifts the pause while the tick reads the cards. The card's pause never comes back.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    with home.use():
        quota.pause(SEAT, "quota", PAUSE_WHY, time.time(), until=time.time() + 3600)
    pause_file = home.state() / "quota" / f"{SEAT}.pause.json"
    real_git = project.git
    lifted: list[bool] = []

    def git_lifting(name: str, *args: str) -> subprocess.CompletedProcess[str]:
        done = real_git(name, *args)
        if "fetch" in args and any(CARDS in each for each in args) and not lifted:
            lifted.append(True)
            pause_file.unlink()
        return done

    with monkeypatch.context() as patch:
        patch.setattr(project, "git", git_lifting)
        home.tick()
    assert lifted, "the tick fetched no cards"
    cards = [ref for ref in _refs(remote) if ref.startswith(CARDS)]
    assert len(cards) == 1, cards
    card = _table(json.loads(_git(remote, "log", "-1", "--format=%B", cards[0])))  # pyright: ignore[reportAny]
    seat = next(each for each in _tables(card.get("seats")) if each.get("name") == SEAT)
    assert seat.get("paused") == "quota", seat
    assert seat.get("account"), seat
    with home.use():
        assert SEAT not in quota.pauses(time.time())


def test_logs_follow_keeps_a_character_split_across_reads_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # `rudnik logs -f` on the box that holds the feature: its step log ends mid-character, the child appends the rest
    # between two reads, and the character prints whole, not as replacement marks (spec 165).
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    the_order = f"next 9\n{BUILDING} {loop.BOX} building {B_CLAIM}\n"
    remote = kit.remote(tmp, {"justfile": "check:\n    true\n", order.ORDER: the_order})
    home = _Home(tmp, "a", remote, {"os": "Arch Linux", "box": loop.BOX}, monkeypatch)
    rest = [b"\x82\xac after\n"]

    def appended(_: float) -> None:
        """The child writes the character's last bytes at the first wait; the owner interrupts at the next."""
        if not rest:
            raise KeyboardInterrupt
        with step_log.open("ab") as log:
            _ = log.write(rest.pop())

    with home.use():
        sha = project.git(home.name, "rev-parse", "origin/main").stdout.strip()
        step_log = feature.start(home.name, BUILDING, sha, B_CLAIM).work / loop.STEP_LOG
        _ = step_log.write_bytes(b"before\nsplit \xe2")
        monkeypatch.setattr(time, "sleep", appended)
        _ = capsys.readouterr()
        assert cli.main(["logs", "-f", BUILDING]) == 0
    shown_out = capsys.readouterr()
    assert shown_out.out == "before\nsplit € after\n", shown_out
