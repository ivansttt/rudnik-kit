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
import datetime
import hashlib
import http.client
import importlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import types
from collections.abc import Callable, Iterator
from importlib.metadata import entry_points
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, loop, order, plan, project, quota, stops
from rudnik.verbs import doctor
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
LOOKED = "012-a-landed-spec-with-two-looks"
LOOK_ONE = "**you:** the page at 375 px: does it read as one calm page?"
LOOK_TWO = "**you:** the board on a phone: can you tell which box is unfit?"
LOOKED_TEXT = "# Two looks\n\n## Acceptance\n- [x] a machine box\n" + (
    f"- [ ] {LOOK_ONE}\n- [ ] **you:** the board on a phone: can you tell\n  which box is unfit?\n\n## Files\n- x\n"
)
HOLD_WHY = "kit-hold-words: the gpu is lent out"
HOLD_PLUGIN = f"HELD = {{{HELD_READY!r}, {HELD_FREED!r}}}\n\n\ndef hold(name, spec):\n    return {HOLD_WHY!r} if spec in HELD else None\n"
B_CLAIM = "b0b0c1a1"
B_STEP = "gated"
B_ROUND = 1
LANDED_LINE = "A line whose one spec landed"
BUILDING_LINE = "A line whose spec is building"
OPEN_LINE = "A line no spec is cut from yet"
# The line the planner asked one question about (spec 240), and the question with its options.
ASKED_LINE = "A line the planner asked about"
ASKED_QUESTION = "Which store keeps the data?"
ASKED_OPTIONS = ("sqlite", "plain files")
PLAN_TEXT = (
    "# The plan\n\n"
    f"- [x] {LANDED_LINE} <!-- spec {LANDED} -->\n"
    f"- [ ] {BUILDING_LINE} <!-- spec {BUILDING} -->\n"
    f"- [ ] {OPEN_LINE}\n"
)
SERVER_SECONDS = 15
# `rudnik <args>` in a child Python (spec 373), as tests/test_workers.py's stand-in runs it.
RUDNIK = "import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))"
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
# The company network's name for the board (spec 372): a reserved .test one, as spec 313's.
CORP = "board.corp.test"
DAY_SECONDS = 86400
# Spec 373: the board's other names, one an address (RFC 5737's TEST-NET-1); the company CA's name, and the longest leaf
# Apple's platforms accept.
CORP_IP = "192.0.2.7"
CORP_TOO = "b.corp.test"
CA_NAME = "Corp Test Issuing CA"
LEAF_MOST_DAYS = 397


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
        (ref, ref.removeprefix(f"{CARDS}{stops.BOX}-"))
        for ref in cards
        if any(ref.removeprefix(f"{CARDS}{stops.BOX}-") in text for text in texts)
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
    port: int,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, dict[str, str], bytes]:
    """One request to the board on the loopback address, body sent with it: its status, its headers (names lowered) and
    its body. A `Host` in headers is sent in place of the loopback one."""
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=SERVER_SECONDS)
    try:
        link.request(method, path, body=body, headers=headers or {})
        answer = link.getresponse()
        body = answer.read()
        return (
            answer.status,
            {name.lower(): value for name, value in answer.getheaders()},
            body,
        )
    finally:
        link.close()


def _cert(
    folder: Path, name: str, days_left: int, password: bytes | None = None
) -> tuple[Path, Path]:
    """A self-signed cert for name, its SAN, that ends days_left days from now, and its key, as PEM files in folder."""
    folder.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.UTC)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    made = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=30))
        .not_valid_after(now + datetime.timedelta(days=days_left))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    cert, kept = folder / "cert.pem", folder / "key.pem"
    _ = cert.write_bytes(made.public_bytes(serialization.Encoding.PEM))
    sealed = (
        serialization.BestAvailableEncryption(password)
        if password
        else serialization.NoEncryption()
    )
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, sealed
    )
    _ = kept.write_bytes(pem)
    kept.chmod(0o600)
    return cert, kept


def _board_table(listen: int, cert: Path | None, key: Path | None) -> str:
    """config.toml's `[board]` table: listen on the loopback address's port listen, cert and key when given, CORP named."""
    lines = [
        "[board]",
        f'listen = "127.0.0.1:{listen}"',
        f"names = [{json.dumps(CORP)}]",
    ]
    lines += [f"cert = {json.dumps(str(cert))}"] if cert else []
    lines += [f"key = {json.dumps(str(key))}"] if key else []
    return "\n".join(lines) + "\n"


def _ca(folder: Path, rsa_key: bool) -> tuple[Path, Path]:
    """A company CA named CA_NAME, good for ten years, an RSA or an EC key: its cert and its unencrypted key (0600), PEM
    files in folder."""
    folder.mkdir(parents=True, exist_ok=True)
    key = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        if rsa_key
        else ec.generate_private_key(ec.SECP256R1())
    )
    now = datetime.datetime.now(datetime.UTC)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CA_NAME)])
    usage = x509.KeyUsage(
        digital_signature=True,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=True,
        crl_sign=True,
        encipher_only=False,
        decipher_only=False,
    )
    made = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(usage, critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    cert, kept = folder / "ca.pem", folder / "ca-key.pem"
    _ = cert.write_bytes(made.public_bytes(serialization.Encoding.PEM))
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    _ = kept.write_bytes(pem)
    kept.chmod(0o600)
    return cert, kept


def _ca_table(listen: int, ca_cert: Path, ca_key: Path, names: list[str]) -> str:
    """config.toml's `[board]` table: listen on the loopback address's port listen, its cert made from ca_cert and ca_key
    for names."""
    lines = [
        "[board]",
        f'listen = "127.0.0.1:{listen}"',
        f"names = {json.dumps(names)}",
        f"ca_cert = {json.dumps(str(ca_cert))}",
        f"ca_key = {json.dumps(str(ca_key))}",
    ]
    return "\n".join(lines) + "\n"


def _trusting(ca_cert: Path) -> ssl.SSLContext:
    """A client that trusts ca_cert and nothing else, and checks the name. A phone wants no authority key identifier,
    so neither does this client (OpenSSL's strict mode, on in Python 3.13's default context, does)."""
    client = ssl.create_default_context(cafile=str(ca_cert))
    client.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return client


def _leaf(listen: int, client: ssl.SSLContext, name: str) -> x509.Certificate:
    """The leaf the board's https listener serves for name, after client completed a handshake that verified it."""
    raw = socket.create_connection(("127.0.0.1", listen), timeout=SERVER_SECONDS)
    with client.wrap_socket(raw, server_hostname=name) as link:
        der = link.getpeercert(binary_form=True)
    assert der, name
    return x509.load_der_x509_certificate(der)


def _named(leaf: x509.Certificate) -> tuple[set[str], set[str]]:
    """The leaf's SAN DNS names and its SAN addresses."""
    sans = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return set(sans.get_values_for_type(x509.DNSName)), {
        str(each) for each in sans.get_values_for_type(x509.IPAddress)
    }


def _ask_tls(
    port: int,
    trusted: ssl.SSLContext,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, dict[str, str], bytes]:
    """One request to the board's https listener on the loopback address, its TLS for server_hostname CORP under trusted
    and its Host CORP: its status, its headers (names lowered) and its body."""
    link = http.client.HTTPConnection(CORP, port, timeout=SERVER_SECONDS)
    raw = socket.create_connection(("127.0.0.1", port), timeout=SERVER_SECONDS)
    link.sock = trusted.wrap_socket(raw, server_hostname=CORP)
    try:
        link.request(method, path, body=body, headers=headers or {})
        answer = link.getresponse()
        body = answer.read()
        return (
            answer.status,
            {name.lower(): value for name, value in answer.getheaders()},
            body,
        )
    finally:
        link.close()


def _listening(port: int) -> bool:
    """Whether anything takes a connection on the loopback address's port."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        return False
    return True


def _into(done: list[int], args: list[str]) -> None:
    """`rudnik <args>`, its exit code kept in done."""
    done.append(cli.main(args))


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
                f"{BUILDING} {stops.BOX} building {B_CLAIM}\n"
                f"{SPEC} {stops.BOX} stopped {CLAIM} {STOP_WHY}\n"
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
        "box": stops.BOX,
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

    # Doctor keeps its verdict (spec 263): on a, a run whose image check misses. A state folder that cannot take the
    # verdict changes nothing of doctor's own and leaves no file; the real write then keeps the miss's code and when.
    def doctor_checks(calls: bool) -> Iterator[tuple[str, bool, str]]:
        return iter([("python", True, "3"), ("image", False, "kit-doctor-words")])

    def disk_full(path: Path, text: str, mode: int = 0o600) -> None:
        raise OSError("disk full")

    with a.use(), monkeypatch.context() as patch:
        patch.setattr(doctor, "_checks", doctor_checks)
        with monkeypatch.context() as full:
            full.setattr(conf, "write_atomic", disk_full)
            assert cli.main(["doctor", "--no-calls"]) == 1
            assert not (conf.state_dir() / doctor.VERDICT).exists()
        assert cli.main(["doctor", "--no-calls"]) == 1

    # A tick of each home: two card refs on the remote, each an empty-tree commit with no parent. a ticks paused for 30
    # minutes (spec 260), its pause ended before b's tick: its card keeps the until it was pushed with.
    with a.use():
        assert cli.main(["pause", "30"]) == 0
    a.tick()
    with a.use():
        assert cli.main(["pause", "--off"]) == 0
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
        assert card.get("box") == stops.BOX and card.get("id") == made, card
        assert card.get("kit") == declared_version(), card
        at = card.get("at")
        assert isinstance(at, int) and started - 5 <= at <= time.time() + 5, card
        shown = _table(card.get("machine"))
        assert shown.get("gpu") == gpu, shown
        for field in ("os", "cores", "ram_gb", "wsl"):
            assert shown.get(field) == machine[field], (field, shown)

    # Each card's last doctor verdict (spec 263): a's first miss by its code and when, never doctor's words; b's none.
    a_doctor = _table(a_card.get("doctor"))
    assert a_doctor.get("miss") == "image", a_doctor
    doctor_at = a_doctor.get("at")
    assert isinstance(doctor_at, int), a_doctor
    assert started - 5 <= doctor_at <= time.time() + 5, a_doctor
    assert "doctor" in b_card and b_card["doctor"] is None, b_card
    assert "kit-doctor-words" not in bodies[a_ref], bodies[a_ref]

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
    assert line[:3] == [stops.BOX, "stopped", CLAIM], line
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
    ) == ("working", stops.BOX, B_STEP, B_ROUND), building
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
        assert each.get("box") == stops.BOX and each.get("silent") is False, each
        assert each.get("kit") == declared_version(), each
    assert seat(by_os["Arch Linux"]).get("paused") == "quota", by_os["Arch Linux"]
    assert seat(by_os["Fedora Linux"]).get("paused") is None, by_os["Fedora Linux"]
    assert [
        each.get("spec") for each in _tables(by_os["Fedora Linux"].get("features"))
    ] == [BUILDING], by_os["Fedora Linux"]
    # Which box is unfit (spec 263): the box whose doctor missed carries the miss's code; the other, none.
    assert _table(by_os["Arch Linux"].get("doctor")).get("miss") == "image", by_os[
        "Arch Linux"
    ]
    assert "doctor" in by_os["Fedora Linux"], by_os["Fedora Linux"]
    assert by_os["Fedora Linux"]["doctor"] is None, by_os["Fedora Linux"]
    # A paused box says so (spec 260): a's until, 30 minutes after it paused, from its card; b, never paused, None.
    a_paused = by_os["Arch Linux"].get("paused")
    assert isinstance(a_paused, float), by_os["Arch Linux"]
    assert started + 29 * 60 <= a_paused <= started + 31 * 60, (a_paused, started)
    assert "paused" in by_os["Fedora Linux"], by_os["Fedora Linux"]
    assert by_os["Fedora Linux"]["paused"] is None, by_os["Fedora Linux"]

    # `rudnik show` from b: a's stopped feature by its box, step, round and stop code from a's card, the card's age and
    # where to follow its log, never the stop's words; the landed spec is its state alone (spec 165).
    _ = capsys.readouterr()
    with b.use():
        assert cli.main(["show", SPEC]) == 0
    shown_out = capsys.readouterr()
    text = shown_out.out
    assert text.startswith(f"{b.name}/{SPEC}  needs you"), shown_out
    for words in (
        f"on {stops.BOX}",
        f"step building round {ROUND}",
        "stopped blocked",
        "card ",
        "s old",
        f"log: on {stops.BOX}, rudnik logs {b.name}/{SPEC}",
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
    assert f"held on {stops.BOX}" in said, shown_out

    # Bounded growth: the two verbs stay small; the board's module and its page together grow by 12 lines at most (spec 196),
    # and by 55 more for the board's retry and stop and the token they carry (spec 228), by 70 more for the answer to
    # the planner's question (spec 240), by 20 more for a row's note, withdraw and reject (spec 256), and by 20 more for
    # the web app manifest and the phone's layout (spec 257), and by 20 more for a box's last doctor verdict (spec 263),
    # and by 4 more for a paused box on its card (spec 260), and by 20 more for the owner's looks, whose own module
    # looks.py holds 90 lines at most (spec 269), and by 10 more for a project's hold and its lifting (spec 278), and by
    # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290), and by
    # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292), and by 10 more for
    # the names config.toml lets the board answer to (spec 313), and by 13 more for the service worker and a phone's
    # push subscription, whose module push.py holds 45 lines at most (spec 322), and by 15 more for a box's newest
    # landing on its card, which `rudnik health`'s module health.py reads in 95 lines at most (spec 330). logs.py grows
    # to 80 lines for the lines its holder ships, and ship.py, which ships them, holds 80 at most (spec 332). By 8 more
    # for the page's VAPID key and its phone alerts button, whose Web Push module webpush.py holds 200 at most (spec 364).
    # By 45 more for the https listener on a company network, whose login module login.py holds 90 at most (spec 372).
    board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
    for module, most in (
        ("show.py", 69),
        ("logs.py", 80),
        ("looks.py", 90),
        ("shots.py", 45),
        ("push.py", 45),
        ("health.py", 95),
        ("ship.py", 80),
        ("webpush.py", 200),
        ("login.py", 90),
    ):
        size = (board_pkg / module).read_bytes().count(b"\n")
        assert size <= most, (module, size)
    # Spec 263's lines under rudnik/ are granted by a file of its own (spec 262): one line, 10 at most.
    grant = (HERE / "grants" / "263-the-board-says-which-box-is-unfit.txt").read_text(
        encoding="utf-8"
    )
    granted = re.fullmatch(
        r"rudnik \+([1-9][0-9]*) a box's last doctor verdict on its board card\n", grant
    )
    assert granted and int(granted[1]) <= 10, grant
    sizes = [
        (board_pkg / each).read_bytes().count(b"\n")
        for each in ("__init__.py", "page.html")
    ]
    most = 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10
    assert sum(sizes) <= most + 13 + 15 + 8 + 45, sizes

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
        # A box's card draws its pause (spec 260): until when it takes nothing new.
        box_fn = re.search(
            rb"function box\b(.*?)\n(?:const|function|let) ", body, re.DOTALL
        )
        assert box_fn and b"b.paused" in box_fn[1], box_fn
        assert b"takes nothing new until" in box_fn[1], box_fn
        # A phone keeps the page (spec 257): it links its web app manifest, and its style stacks the boxes on a narrow
        # screen and wraps long names; the manifest is JSON with its own content type, the page as a standalone app.
        assert b'rel="manifest" href="/manifest.webmanifest"' in body, body[:400]
        assert (
            b"@media (max-width: 600px)" in body and b"overflow-wrap: anywhere" in body
        )
        code, headers, app = _ask(port, "GET", "/manifest.webmanifest")
        assert code == 200, (code, app[:200])
        assert headers.get("content-type") == "application/manifest+json", headers
        manifest = _table(json.loads(app))  # pyright: ignore[reportAny]
        assert manifest.get("start_url") == "/", manifest
        assert manifest.get("display") == "standalone", manifest
        assert manifest.get("name") == "rudnik board", manifest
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

        # The actions (spec 228): the box's token, 32 hex made once in its state folder's board/, is in the page it serves.
        token = (a.state() / "board" / "token").read_text(encoding="utf-8").strip()
        assert re.fullmatch(r"[0-9a-f]{32}", token), token
        code, _, body = _ask(port, "GET", "/")
        assert code == 200 and token.encode() in body, (code, body[:400])

        def line_now() -> list[str]:
            """SPEC's order line on the remote's main, as the owner's other boxes read it."""
            return order.Order(_git(remote, "show", f"main:{order.ORDER}")).specs()[
                SPEC
            ]

        def spec_row() -> conf.Table:
            """SPEC's row in the board.json the page reads now."""
            code, _, body = _ask(port, "GET", "/board.json")
            assert code == 200, (code, body[:200])
            served = _table(json.loads(body))  # pyright: ignore[reportAny]
            served_rows = _tables(_tables(served.get("projects"))[0].get("specs"))
            return next(each for each in served_rows if each.get("spec") == SPEC)

        def act(
            verb: str,
            key: str | None,
            host: str | None = None,
            name: str | None = None,
            words: object = None,
        ) -> tuple[int, bytes]:
            """POST /<verb> for a's SPEC (or name) as the page sends it, key its X-Rudnik-Token and host its Host when given;
            words the body's `words` when not None (spec 256)."""
            sent = {"Content-Type": "application/json"}
            sent |= {"X-Rudnik-Token": key} if key is not None else {}
            sent |= {"Host": host} if host is not None else {}
            spec = f"{a.name}/{SPEC}" if name is None else name
            fields: dict[str, object] = {"spec": spec}
            fields |= {"words": words} if words is not None else {}
            wanted = json.dumps(fields).encode("utf-8")
            code, _, said = _ask(port, "POST", f"/{verb}", sent, wanted)
            return code, said

        # The stopped feature's row offers retry and withdraw, its acts decided in Python (specs 228, 256).
        row = spec_row()
        assert (row.get("state"), row.get("acts")) == (
            "needs you",
            ["retry", "withdraw"],
        ), row
        # A POST with no token, with the token from a page on another name, or with an empty spec, is refused and does
        # nothing.
        code, said = act("retry", None)
        assert code == 403, (code, said)
        code, said = act("retry", token, f"board.example:{port}")
        assert code == 403, (code, said)
        code, said = act("retry", token, name="")
        assert code == 400, (code, said)
        assert line_now()[:3] == [stops.BOX, "stopped", CLAIM], line_now()
        # The retry with the token: the same lift `rudnik retry` makes, the line building again under its claim, and the
        # next /board.json read afresh, the row working and offering stop.
        code, said = act("retry", token)
        assert code == 200, (code, said)
        assert line_now()[:3] == [stops.BOX, "building", CLAIM], line_now()
        lifted = feature.Feature(a.name, SPEC).status
        assert "stopped" not in lifted and lifted.get("step") == "building", lifted
        row = spec_row()
        assert (row.get("state"), row.get("acts")) == ("working", ["stop", "note"]), row
        # A second retry is refused as the verb refuses it: 409 with its words. The stop with the token stops it again.
        code, said = act("retry", token)
        assert code == 409 and b"is not stopped" in said, (code, said)
        code, said = act("stop", token)
        assert code == 200, (code, said)
        assert line_now()[:3] == [stops.BOX, "stopped", CLAIM], line_now()

        # The planner's question (spec 240): another clone commits a line with the question plan.py writes under it, two
        # spaces trailing the box line.
        asker = kit.clone(remote, tmp / "asker", dict(os.environ))
        question = plan._comment(ASKED_QUESTION, list(ASKED_OPTIONS))  # pyright: ignore[reportPrivateUsage]

        def asked(read: Callable[[str], str | None]) -> dict[str, str]:
            return {
                plan.PLAN: f"{read(plan.PLAN) or ''}- [ ] {ASKED_LINE}  \n{question}\n"
            }

        assert order.commit(asker, asked, "plan: a line the planner asked about")
        # The board shows the question on that one line, without the comment's marks or its hint; no other line asks.
        code, _, body = _ask(port, "GET", "/board.json")
        assert code == 200, (code, body[:200])
        served = _table(json.loads(body))  # pyright: ignore[reportAny]
        lines = _tables(_tables(served.get("projects"))[0].get("plan"))
        mine = [each for each in lines if each.get("text") == ASKED_LINE]
        assert len(mine) == 1 and mine[0].get("done") is False, lines
        shown = mine[0].get("asks")
        assert isinstance(shown, str), mine
        assert ASKED_QUESTION in shown and "(a) sqlite" in shown, shown
        assert "Change the line above" not in shown and "-->" not in shown, shown
        others = [each for each in lines if each is not mine[0]]
        assert others and all(
            "asks" in each and each["asks"] is None for each in others
        ), lines

        def answer(key: str | None, **changed: str | None) -> tuple[int, bytes]:
            """POST /answer for the asked line as the page sends it, key its X-Rudnik-Token; changed replaces a field of
            the body, None leaving it out."""
            sent = {"Content-Type": "application/json"}
            sent |= {"X-Rudnik-Token": key} if key is not None else {}
            fields: dict[str, str | None] = {
                "spec": a.name,
                "line": ASKED_LINE,
                "asks": shown,
                "answer": "plain files",
            }
            wanted = {
                field: value
                for field, value in (fields | changed).items()
                if value is not None
            }
            code, _, said = _ask(
                port, "POST", "/answer", sent, json.dumps(wanted).encode("utf-8")
            )
            return code, said

        # Refused, and main never moves: no token, an empty answer, no question, a spec mark for an answer, a line with
        # no question under it, and a question the line does not have under it.
        before = _git(remote, "rev-parse", "main")
        for key, changed, wanted_code in (
            (None, {}, 403),
            (token, {"answer": ""}, 400),
            (token, {"asks": None}, 400),
            (token, {"answer": f"<!-- spec {LANDED} -->"}, 409),
            (token, {"line": OPEN_LINE}, 409),
            (token, {"asks": "Which store? (a) redis"}, 409),
        ):
            code, said = answer(key, **changed)
            assert code == wanted_code, (changed, code, said)
            assert _git(remote, "rev-parse", "main") == before, (changed, said)
        # The answer: the line takes it as the comment asks, the comment goes, the other lines stay; a second is refused.
        code, said = answer(token)
        assert code == 200, (code, said)
        answered = _git(remote, "show", f"main:{plan.PLAN}")
        assert f"- [ ] {ASKED_LINE} (answer: plain files)" in answered.splitlines(), (
            answered
        )
        assert (
            plan.ASKS not in answered and f"- [ ] {OPEN_LINE}" in answered.splitlines()
        ), answered
        code, said = answer(token)
        assert code == 409, (code, said)

        # The word verbs on a row (spec 256): each row offers the verbs its line takes.
        def rows_now() -> dict[str, conf.Table]:
            """The one project's spec rows in the board.json the page reads now, by spec."""
            code, _, body = _ask(port, "GET", "/board.json")
            assert code == 200, (code, body[:200])
            served = _table(json.loads(body))  # pyright: ignore[reportAny]
            served_rows = _tables(_tables(served.get("projects"))[0].get("specs"))
            return {str(each.get("spec")): each for each in served_rows}

        def line_of(spec: str) -> list[str]:
            """spec's order line on the remote's main, as line_now reads SPEC's."""
            return order.Order(_git(remote, "show", f"main:{order.ORDER}")).specs()[
                spec
            ]

        offered = {spec: row.get("acts") for spec, row in rows_now().items()}
        assert offered == {
            LANDED: ["reject"],
            BUILDING: ["stop", "note"],
            SPEC: ["retry", "withdraw"],
            HELD_READY: ["withdraw"],
            HELD_FREED: ["withdraw"],
            FREE_READY: ["withdraw"],
        }, offered
        # Refused, and main never moves: words that are no string, a note with no words, a withdraw of a landed line, a
        # reject's note with no spec file to carry it, and a reject of a line that is not landed.
        before = _git(remote, "rev-parse", "main")
        for verb, spec, words, wanted_code, wanted_said in (
            ("note", BUILDING, 5, 400, b"words"),
            ("note", BUILDING, "", 409, b"note takes a spec"),
            ("withdraw", LANDED, "late", 409, b"neither ready nor stopped"),
            ("reject", LANDED, "it drops a line", 409, b"to carry the note"),
            ("reject", FREE_READY, "", 409, b"is not landed"),
        ):
            code, said = act(verb, token, name=f"{a.name}/{spec}", words=words)
            assert code == wanted_code and wanted_said in said, (verb, spec, code, said)
            assert _git(remote, "rev-parse", "main") == before, (verb, spec, said)
        # The note: BUILDING is held under b's claim, so it travels on the line, noted, as `rudnik note` sends it (spec 245).
        code, said = act(
            "note", token, name=f"{a.name}/{BUILDING}", words="keep the  old parser"
        )
        assert code == 200, (code, said)
        assert line_of(BUILDING) == [
            stops.BOX,
            "noted",
            B_CLAIM,
            "keep",
            "the",
            "old",
            "parser",
        ], line_of(BUILDING)
        # The withdraw: the line reads withdrawn, main's subject carries why, and the row is gone from the board.
        code, said = act(
            "withdraw", token, name=f"{a.name}/{FREE_READY}", words="not wanted"
        )
        assert code == 200, (code, said)
        assert line_of(FREE_READY) == ["withdrawn"], line_of(FREE_READY)
        subject = _git(remote, "log", "-1", "--format=%s", "main")
        assert subject == f"{FREE_READY} withdrawn on {stops.BOX}: not wanted", subject
        assert FREE_READY not in rows_now(), rows_now()
        # A landed spec with two open **you:** boxes, the second over two lines, comes from another clone (spec 269).

        def looked(read: Callable[[str], str | None]) -> dict[str, str]:
            text = (read(order.ORDER) or "").rstrip("\n")
            lines = f"{text}\n{LOOKED} landed {'6b' * 20}\n"
            return {f"specs/{LOOKED}.md": LOOKED_TEXT, order.ORDER: lines}

        assert order.commit(asker, looked, f"{LOOKED}: a landed spec with two looks")
        # Spec 292: shots the looks judge kept on this box for it, as an untrusted run left them: a PNG, a link out, a text.
        with a.use():
            kept = conf.state_dir() / a.name / "looks" / LOOKED / ".rudnik-looks"
        kept.mkdir(parents=True)
        _ = (kept / "thing-375.png").write_bytes(b"\x89PNG a shot")
        _ = (kept / "notes.txt").write_text("not a shot\n", encoding="utf-8")
        (kept / "leak.png").symlink_to(remote / "HEAD")
        # The reject, no words: the landed line is ready again, its row not started and offering withdraw.
        code, said = act("reject", token, name=f"{a.name}/{LANDED}")
        assert code == 200, (code, said)
        assert line_of(LANDED) == ["ready"], line_of(LANDED)
        sent_back = rows_now()[LANDED]
        assert (sent_back.get("state"), sent_back.get("acts")) == (
            "not started",
            ["withdraw"],
        ), sent_back

        # The owner's looks (spec 269): each open **you:** box of a landed spec, read from origin/main, in the box's text.
        def looks_now() -> object:
            """The one project's looks in the board.json the page reads now."""
            code, _, body = _ask(port, "GET", "/board.json")
            assert code == 200, (code, body[:200])
            served = _table(json.loads(body))  # pyright: ignore[reportAny]
            return _tables(served.get("projects"))[0].get("looks")

        shots = {"shots": ["thing-375.png"]}
        assert looks_now() == [
            {"spec": LOOKED, "box": LOOK_ONE} | shots,
            {"spec": LOOKED, "box": LOOK_TWO} | shots,
        ], looks_now()
        # The shot is served as a PNG; the link, the text, a name that leaves the folder and a project not here are not.
        code, headers, body = _ask(
            port, "GET", f"/shot/{a.name}/{LOOKED}/thing-375.png"
        )
        assert (code, headers.get("content-type"), body) == (
            200,
            "image/png",
            b"\x89PNG a shot",
        )
        for path in (
            f"/shot/{a.name}/{LOOKED}/leak.png",
            f"/shot/{a.name}/{LOOKED}/notes.txt",
            f"/shot/{a.name}/{LOOKED}/..%2F..%2F..%2Fthing-375.png",
            f"/shot/{a.name}/..%2F{LOOKED}/thing-375.png",
            f"/shot/no-such-project/{LOOKED}/thing-375.png",
        ):
            code, _, body = _ask(port, "GET", path)
            assert code == 404, (path, code, body)

        def look(key: str | None, **changed: object) -> tuple[int, bytes]:
            """POST /look for LOOKED's first box as the page sends it, key its X-Rudnik-Token; changed replaces a field of
            the body, None leaving it out."""
            sent = {"Content-Type": "application/json"}
            sent |= {"X-Rudnik-Token": key} if key is not None else {}
            fields: dict[str, object] = {
                "project": a.name,
                "spec": LOOKED,
                "box": LOOK_ONE,
                "yes": True,
                "words": "reads well",
            }
            wanted = {
                field: value
                for field, value in (fields | changed).items()
                if value is not None
            }
            code, _, said = _ask(
                port, "POST", "/look", sent, json.dumps(wanted).encode("utf-8")
            )
            return code, said

        # Refused, and main never moves: no token, a yes that is no boolean, no box, a no without words, a box the spec
        # does not have, and a spec that is not landed.
        before = _git(remote, "rev-parse", "main")
        for key, changed, wanted_code in (
            (None, {}, 403),
            (token, {"yes": "yes"}, 400),
            (token, {"box": None}, 400),
            (token, {"yes": False, "words": " "}, 409),
            (token, {"box": "**you:** a box the spec does not have"}, 409),
            (token, {"spec": FREE_READY}, 409),
        ):
            code, said = look(key, **changed)
            assert code == wanted_code, (changed, code, said)
            assert _git(remote, "rev-parse", "main") == before, (changed, said)
        # The yes: main's spec file ticks the box with the owner's word under it; the box is asked no more, a second refused.
        code, said = look(token)
        assert code == 200, (code, said)
        judged = _git(remote, "show", f"main:specs/{LOOKED}.md")
        assert (
            f"- [x] {LOOK_ONE}\n  yes: reads well\n- [ ] **you:** the board" in judged
        ), judged
        assert looks_now() == [{"spec": LOOKED, "box": LOOK_TWO} | shots], looks_now()
        code, said = look(token)
        assert code == 409, (code, said)
        # The no: `rudnik reject` with the words and the box in its note; the line is ready, and nothing is left to judge.
        code, said = look(token, box=LOOK_TWO, yes=False, words="the red  is faint")
        assert code == 200, (code, said)
        assert line_of(LOOKED) == ["ready"], line_of(LOOKED)
        judged = _git(remote, "show", f"main:specs/{LOOKED}.md")
        assert judged.endswith(
            "## Sent back by hand\n\nthe red is faint (no to: the board on a phone: can you tell which box is unfit?)"
        ), judged
        assert looks_now() == [], looks_now()

        # A project held on every box, and the hold lifted (spec 278): `rudnik hold`'s own main through the token POST.
        def project_now() -> conf.Table:
            """The one project's table in the board.json the page reads now."""
            code, _, body = _ask(port, "GET", "/board.json")
            assert code == 200, (code, body[:200])
            served = _table(json.loads(body))  # pyright: ignore[reportAny]
            return _tables(served.get("projects"))[0]

        def order_head() -> str:
            """The first line of the order on the remote's main."""
            return _git(remote, "show", f"main:{order.ORDER}").splitlines()[0]

        unheld = project_now()
        assert "hold" in unheld and unheld["hold"] is None, unheld
        # A project `rudnik status` does not list is refused as `rudnik hold` refuses it, and main never moves.
        before = _git(remote, "rev-parse", "main")
        code, said = act("hold", token, name="not-a-project", words="late")
        assert code == 409, (code, said)
        assert _git(remote, "rev-parse", "main") == before, said
        # The hold: its why split at white space and joined with one space, the order's first line on main; the page
        # reads it, and the ready row reads as held by it.
        code, said = act("hold", token, name=a.name, words="the release\n  goes out")
        assert code == 200, (code, said)
        assert order_head() == "hold the release goes out", order_head()
        assert project_now()["hold"] == "the release goes out", project_now()
        held_row = rows_now()[LANDED]
        assert held_row.get("held") == "the project's hold: the release goes out", (
            held_row
        )
        # The unhold: the hold line goes from main, and the page reads the project as not held.
        code, said = act("unhold", token, name=a.name)
        assert code == 200, (code, said)
        assert not order_head().startswith("hold"), order_head()
        lifted_now = project_now()
        assert "hold" in lifted_now and lifted_now["hold"] is None, lifted_now
        # The page asks the question with the line's own words and posts the reply to /answer; each row shows a button
        # per verb it takes, and posts the spec with the words its prompt asked for (spec 256).
        code, _, body = _ask(port, "GET", "/")
        assert code == 200, (code, body[:200])
        assert all(
            part in body
            for part in (
                b'"/answer"',
                b'"/shot/"',
                b"asks: line.asks",
                b"prompt(line.asks)",
                b"row.acts",
                b"{ spec, words }",
                b"health(b.doctor)",
                b" unfit",
                b'act("unhold", p.project)',
                b"p.hold === undefined ? []",
            )
        ), body[-2000:]
        # ... and lists the owner's looks under the project, each with a yes and a no posted to /look (spec 269).
        assert b'"/look"' in body and b"Yours to judge" in body, body[-2000:]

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


def test_the_page_holds_a_project_with_a_why_no_white_space_makes_printable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 278's review: a why from the page lands as one printable line, so the page never meets `rudnik hold`'s
    # printable-line refusal. U+0001 is no white space, yet it parts words as white space does.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    port = _free_port()
    with home.use():
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(port, server)
        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()
        sent = {"Content-Type": "application/json", "X-Rudnik-Token": token}
        wanted = json.dumps({"spec": home.name, "words": "release\u0001now"})
        code, _, said = _ask(port, "POST", "/hold", sent, wanted.encode("utf-8"))
    assert code == 200, (code, said)
    head = _git(remote, "show", f"main:{order.ORDER}").splitlines()[0]
    assert head == "hold release now", head


def test_the_board_answers_a_name_config_toml_lists_and_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 313: `tailscale serve` hands the board a request named for the box's tailnet name. A name under `[board] names`
    # in config.toml is answered as 127.0.0.1 is, page and token actions alike; any other name is still refused. The
    # listed name is a reserved .test one: the privacy check refuses a literal tailnet name in the repository.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    port = _free_port()
    with home.use():
        mine = conf.mine_path()
        kept = mine.read_text(encoding="utf-8")
        conf.write_atomic(mine, f'{kept}\n[board]\nnames = ["box.tail.test"]\n')
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(port, server)
        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()
        listed, other = {"Host": "box.tail.test"}, {"Host": f"board.example:{port}"}
        code, _, page = _ask(port, "GET", "/", listed)
        assert code == 200 and token.encode() in page, (code, page[:200])
        code, _, said = _ask(port, "GET", "/", other)
        assert code == 403, (code, said)
        sent = {"Content-Type": "application/json", "X-Rudnik-Token": token}
        wanted = json.dumps({"spec": home.name, "words": "release now"}).encode("utf-8")
        code, _, said = _ask(port, "POST", "/hold", sent | other, wanted)
        assert code == 403, (code, said)
        code, _, said = _ask(port, "POST", "/hold", sent | listed, wanted)
    assert code == 200, (code, said)
    head = _git(remote, "show", f"main:{order.ORDER}").splitlines()[0]
    assert head == "hold release now", head


def test_the_board_serves_https_on_its_listen_address_only_after_a_login(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Spec 372: `[board] listen` makes `rudnik board` also serve https there, with the cert and key config.toml names,
    # beside the plain loopback page. On it, a request without a session cookie is sent to /login (GET /) or refused
    # (401); `rudnik board --pair` prints a code good for one login and five tries, which buys a Secure, HttpOnly,
    # SameSite=Strict cookie; the server drops a session 400 days old itself, and `--forget` drops them all.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    cert, key = _cert(tmp / "pki", CORP, 30)
    trusted = ssl.create_default_context(cafile=str(cert))
    port, listen = _free_port(), _free_port()
    with home.use():
        mine = conf.mine_path()
        kept = mine.read_text(encoding="utf-8")
        conf.write_atomic(mine, f"{kept}\n{_board_table(listen, cert, key)}")
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(port, server)
        _serving(listen, server)
        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()

        def pair() -> str:
            _ = capsys.readouterr()
            assert cli.main(["board", "--pair"]) == 0
            printed = capsys.readouterr().out
            assert len(printed.splitlines()) == 1 and len(printed.split()) == 4, printed
            return printed.strip()

        def login(code: str) -> tuple[int, dict[str, str], bytes]:
            sent = json.dumps({"code": code}).encode("utf-8")
            kind = {"Content-Type": "application/json"}
            return _ask_tls(listen, trusted, "POST", "/login", kind, sent)

        def session(code: str) -> str:
            got, headers, said = login(code)
            assert got == 303, (got, said)
            flags = {
                part.strip().lower()
                for part in headers.get("set-cookie", "").split(";")
            }
            assert {"secure", "httponly", "samesite=strict"} <= flags, headers
            cookie = headers["set-cookie"].split(";")[0].strip()
            assert (
                cookie.startswith("rudnik_session=") and cookie != "rudnik_session="
            ), cookie
            return cookie

        def sent_to_login(cookie: str | None) -> bool:
            asked = {"Cookie": cookie} if cookie else {}
            got, headers, said = _ask_tls(listen, trusted, "GET", "/", asked)
            if got == 200:
                return False
            assert got == 303, (got, said[:200])
            return urlsplit(headers.get("location", "")).path == "/login"

        # No cookie: the page sends to /login, the snapshot is refused, the manifest and the login page are open.
        assert sent_to_login(None)
        code, _, said = _ask_tls(listen, trusted, "GET", "/board.json")
        assert code == 401, (code, said[:200])
        code, _, said = _ask_tls(listen, trusted, "GET", "/manifest.webmanifest")
        assert code == 200 and json.loads(said)["start_url"] == "/", (code, said)
        code, _, said = _ask_tls(listen, trusted, "GET", "/login")
        assert code == 200, (code, said[:200])
        # Five wrong codes spend the right one.
        right = pair()
        for wrong in ("no such words here", "no such words here", "a b c d", "x", ""):
            code, _, said = login(wrong)
            assert code == 403, (wrong, code, said)
        code, _, said = login(right)
        assert code == 403, (code, said)
        # A new code buys a session cookie, which opens the page with the token and a tokened action.
        cookie = session(pair())
        code, _, page = _ask_tls(listen, trusted, "GET", "/", {"Cookie": cookie})
        assert code == 200 and token.encode() in page, (code, page[:200])
        sent = {
            "Content-Type": "application/json",
            "X-Rudnik-Token": token,
            "Cookie": cookie,
        }
        wanted = json.dumps({"spec": home.name, "words": "release now"}).encode("utf-8")
        code, _, said = _ask_tls(listen, trusted, "POST", "/hold", sent, wanted)
        assert code == 200, (code, said)
        # The server ages the session itself: made 401 days ago, the same cookie is sent to /login.
        sessions = home.state() / "board" / "sessions.json"
        text = sessions.read_text(encoding="utf-8")
        assert cookie.partition("=")[2] not in text, text
        now, moved = time.time(), list[float]()

        def aged(item: object) -> object:
            if isinstance(item, dict):
                return {name: aged(value) for name, value in item.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            if isinstance(item, list):
                return [aged(value) for value in item]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            if isinstance(item, bool) or not isinstance(item, int | float):
                return item
            if not now - 3600 < item <= now + 60:
                return item
            moved.append(item)
            return type(item)(item - 401 * DAY_SECONDS)

        loaded: object = json.loads(text)  # pyright: ignore[reportAny]
        conf.write_atomic(sessions, json.dumps(aged(loaded)))
        assert len(moved) == 1, text
        assert sent_to_login(cookie)
        # A new login, then `--forget`: the new cookie is sent to /login again.
        cookie = session(pair())
        assert not sent_to_login(cookie)
        assert cli.main(["board", "--forget"]) == 0
        assert sent_to_login(cookie)
        # The https listener never serves plain http; the loopback page still needs no cookie.
        try:
            code, _, said = _ask(listen, "GET", "/", {"Host": CORP})
        except (http.client.HTTPException, OSError):
            code = None
        assert code != 200, code
        code, _, page = _ask(port, "GET", "/")
        assert code == 200 and token.encode() in page, (code, page[:200])


def test_the_board_refuses_a_listen_without_a_cert_that_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Spec 372: `[board] listen` without a cert and key that load, name every `[board] names` entry and have not ended is
    # refused before anything listens: exit 2 and one line on stderr. An encrypted key fails to load; it never prompts.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    cases: dict[str, tuple[Path | None, Path | None]] = {
        "no cert": (None, None),
        "a cert for another name": _cert(tmp / "other", "other.corp.test", 30),
        "an expired cert": _cert(tmp / "expired", CORP, -1),
        "an encrypted key": _cert(tmp / "sealed", CORP, 30, b"pw"),
    }
    with home.use():
        mine = conf.mine_path()
        kept = mine.read_text(encoding="utf-8")
        for case, (cert, key) in cases.items():
            port, listen = _free_port(), _free_port()
            conf.write_atomic(mine, f"{kept}\n{_board_table(listen, cert, key)}")
            _ = capsys.readouterr()
            done: list[int] = []
            start = threading.Thread(
                target=_into,
                args=(done, ["board", "--port", str(port)]),
                daemon=True,
            )
            start.start()
            start.join(SERVER_SECONDS)
            said = capsys.readouterr().err
            assert not start.is_alive(), (case, "rudnik board started", said)
            assert done == [2], (case, done, said)
            assert len(said.strip().splitlines()) == 1, (case, said)
            assert not _listening(listen) and not _listening(port), case


def test_the_board_makes_its_cert_from_a_company_ca_and_a_phone_chain_verifies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 373: `[board] ca_cert` and `ca_key` stand in for `cert` and `key`: `rudnik board` checks the CA, then makes
    # an EC leaf for `[board] names` (an address an IP SAN), serverAuth, ca=False, at most 397 days, kept in the state
    # folder's board/tls 0600 and served with the CA behind it. A restart makes a new leaf when the names or the CA
    # changed; a CA key others can read, or a key that is not the CA's, is refused before anything listens. Doctor's
    # `plugin-board-check` reaches the listener for each name: ok naming the first, or the one fix.
    # `rudnik board` runs as a child process, as the service runs it, so a restart is a real stop and a start.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    paths = [str(site), str(kit.PLUGINS / "board"), str(ROOT)]
    python_path = os.pathsep.join(
        [*paths, *filter(None, [os.environ.get("PYTHONPATH")])]
    )
    env = home.env | {"PYTHONPATH": python_path}
    started: list[subprocess.Popen[bytes]] = []
    ca_cert, ca_key = _ca(tmp / "ca-one", rsa_key=True)
    other_cert, other_key = _ca(
        tmp / "ca-two", rsa_key=False
    )  # the same subject, another key
    listen = _free_port()
    names = [CORP, CORP_IP]

    def start(cert: Path, key: Path, named: list[str]) -> tuple[int | None, str]:
        """config.toml's [board] set to cert, key and named, then `rudnik board`: None once it serves https on
        listen, else its exit code; and what it wrote to stderr."""
        with home.use():
            mine = conf.mine_path()
            kept = mine.read_text(encoding="utf-8").split("\n[board]\n")[0]
            conf.write_atomic(mine, f"{kept}\n{_ca_table(listen, cert, key, named)}")
        err = tmp / f"board-{len(started)}.err"
        with err.open("wb") as sink:
            child = subprocess.Popen(
                [sys.executable, "-c", RUDNIK, "board", "--port", str(_free_port())],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=sink,
            )
        started.append(child)
        deadline = time.time() + SERVER_SECONDS
        while time.time() < deadline:
            if child.poll() is not None:
                return child.returncode, err.read_text(encoding="utf-8")
            if _listening(listen):
                return None, err.read_text(encoding="utf-8")
            time.sleep(0.1)
        raise AssertionError(f"rudnik board neither serves on {listen} nor ends")

    def stop() -> None:
        for child in started:
            child.kill()
            _ = child.wait(SERVER_SECONDS)
        deadline = time.time() + SERVER_SECONDS
        while _listening(listen) and time.time() < deadline:
            time.sleep(0.1)
        assert not _listening(listen), listen

    def board_check() -> list[tuple[str, bool, str]]:
        with home.use():
            return [c for c in doctor._plugins() if c[0] == "plugin-board-check"]  # pyright: ignore[reportPrivateUsage]

    try:
        # It serves: a client that trusts only the CA completes a handshake for the name, and for the address.
        code, said = start(ca_cert, ca_key, names)
        assert code is None, (code, said)
        leaf = _leaf(listen, _trusting(ca_cert), CORP)
        assert _leaf(listen, _trusting(ca_cert), CORP_IP) == leaf
        assert _named(leaf) == ({CORP}, {CORP_IP}), _named(leaf)
        used = leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        assert ExtendedKeyUsageOID.SERVER_AUTH in list(used), used
        limits = leaf.extensions.get_extension_for_class(x509.BasicConstraints).value
        assert not limits.ca, limits
        lifetime = leaf.not_valid_after_utc - leaf.not_valid_before_utc
        assert lifetime <= datetime.timedelta(days=LEAF_MOST_DAYS), lifetime
        made = home.state() / "board" / "tls" / "key.pem"
        assert made.is_file() and made.stat().st_mode & 0o777 == 0o600, made

        # A name added: the restart serves a new leaf naming all three.
        stop()
        names = [CORP, CORP_IP, CORP_TOO]
        code, said = start(ca_cert, ca_key, names)
        assert code is None, (code, said)
        leaf = _leaf(listen, _trusting(ca_cert), CORP_TOO)
        assert _named(leaf) == ({CORP, CORP_TOO}, {CORP_IP}), _named(leaf)

        # The CA replaced by a second one of the same name: the restart's leaf verifies under the second CA alone.
        stop()
        code, said = start(other_cert, other_key, names)
        assert code is None, (code, said)
        leaf = _leaf(listen, _trusting(other_cert), CORP)
        assert _named(leaf) == ({CORP, CORP_TOO}, {CORP_IP}), _named(leaf)

        # Doctor reaches the listener for each name: ok, naming the first; with the board stopped, the one fix.
        checked = board_check()
        assert len(checked) == 1 and checked[0][1], checked
        assert CORP in checked[0][2], checked
        stop()
        checked = board_check()
        assert len(checked) == 1 and not checked[0][1], checked
        assert "rudnik service install" in checked[0][2], checked

        # A CA key others can read: exit 2, and the one line gives the chmod that fixes it.
        other_key.chmod(0o644)
        code, said = start(other_cert, other_key, names)
        assert code == 2 and len(said.strip().splitlines()) == 1, (code, said)
        assert "chmod 600" in said, said
        other_key.chmod(0o600)
        # A key that is not the CA's: exit 2 with one line, and nothing listens.
        code, said = start(ca_cert, other_key, names)
        assert code == 2 and len(said.strip().splitlines()) == 1, (code, said)
        assert not _listening(listen), listen
    finally:
        for child in started:
            child.kill()
            _ = child.wait(SERVER_SECONDS)


def test_the_leaf_made_from_a_company_ca_holds_its_first_name_as_cn_however_long(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 374 (373's review, c2999ce5d712): the leaf's subject CN is the first `[board] names` entry, a valid DNS name
    # past 64 characters too; and a restart with the same names in another order makes a leaf whose CN is the new first.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    ca_cert, ca_key = _ca(tmp / "ca", rsa_key=False)
    long_name = (
        "a" * 63 + "." + CORP.partition(".")[2]
    )  # a 63-character label: 73 in all

    def served(names: list[str]) -> x509.Certificate:
        """`rudnik board` started anew with [board] names set to names: the leaf it serves for the first, verified."""
        port, listen = _free_port(), _free_port()
        mine = conf.mine_path()
        kept = mine.read_text(encoding="utf-8").split("\n[board]\n")[0]
        conf.write_atomic(mine, f"{kept}\n{_ca_table(listen, ca_cert, ca_key, names)}")
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(listen, server)
        return _leaf(listen, _trusting(ca_cert), names[0])

    def common(leaf: x509.Certificate) -> list[str]:
        return [
            str(each.value)
            for each in leaf.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        ]

    with home.use():
        leaf = served([long_name, CORP])
        assert _named(leaf) == ({long_name, CORP}, set()), _named(leaf)
        assert common(leaf) == [long_name], leaf.subject
        # The same names, the other first: the restart's leaf names CORP as its CN.
        leaf = served([CORP, long_name])
        assert _named(leaf) == ({long_name, CORP}, set()), _named(leaf)
        assert common(leaf) == [CORP], leaf.subject


def test_a_login_neither_restores_a_replaced_code_nor_outlives_a_forget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Spec 372's review: a failed login that read the code before a new `--pair` must not write the old one back; a
    # login under way when `--forget` runs must not leave a live session; a code JSON decodes to a lone surrogate is a
    # failed try, never a crash.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    with home.use():
        login = importlib.import_module("rudnik_board.login")
        read = login._read  # pyright: ignore[reportAny]
        reading, go = threading.Event(), threading.Event()

        def paused(name: str) -> object:
            got: object = read(name)  # pyright: ignore[reportAny]
            if name == "pair.json" and threading.current_thread().name == "late":
                reading.set()
                assert go.wait(SERVER_SECONDS)
            return got

        monkeypatch.setattr(login, "_read", paused)

        def raced(code: str, other: list[str]) -> list[object]:
            """login(code) in a thread paused after it reads the code, while `rudnik board <other>` runs."""
            done: list[object] = []
            late = threading.Thread(
                target=lambda: done.append(login.login(code)), name="late", daemon=True
            )
            late.start()
            assert reading.wait(SERVER_SECONDS)
            _ = capsys.readouterr()
            ran: list[int] = []
            rival = threading.Thread(target=_into, args=(ran, other), daemon=True)
            rival.start()
            time.sleep(0.5)
            go.set()
            late.join(SERVER_SECONDS)
            rival.join(SERVER_SECONDS)
            reading.clear()
            go.clear()
            assert ran == [0], ran
            return done

        def pair() -> str:
            _ = capsys.readouterr()
            assert cli.main(["board", "--pair"]) == 0
            return capsys.readouterr().out.strip()

        # A wrong try in flight while `--pair` replaces the code: the new code still logs in.
        _ = pair()
        assert raced("no such words here", ["board", "--pair"]) == [None]
        fresh = capsys.readouterr().out.strip()
        assert len(fresh.split()) == 4, fresh
        made = login.login(fresh)
        assert isinstance(made, str) and made.startswith("rudnik_session="), made
        # A right login in flight while `--forget` runs: its session is not live after.
        done = raced(pair(), ["board", "--forget"])
        assert len(done) == 1 and isinstance(done[0], str), done
        assert not login.valid(done[0].split(";")[0]), done
        # A lone surrogate, as JSON's "\\ud800" decodes, is one failed try.
        _ = pair()
        assert login.login(json.loads('"\\ud800"')) is None
        assert (
            json.loads((home.state() / "board" / "pair.json").read_text())["tries"] == 1
        )


def test_the_board_serves_its_service_worker_and_keeps_a_phones_push_subscription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 322: the page registers /sw.js, which shows a push as a notification; a tokened POST /push/subscribe keeps
    # the browser's subscription in the state folder's board/push.json, one per endpoint, and refuses what is not one.
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    port = _free_port()
    phone = {
        "endpoint": "https://push.example/send/one",
        "keys": {"p256dh": "BPk", "auth": "au"},
    }
    other = {
        "endpoint": "https://push.example/send/two",
        "keys": {"p256dh": "BQk", "auth": "av"},
    }
    renewed = phone | {"keys": {"p256dh": "BRk", "auth": "aw"}}
    with home.use():
        server = threading.Thread(
            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
        )
        server.start()
        _serving(port, server)
        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()
        code, _, page = _ask(port, "GET", "/")
        assert code == 200 and b'serviceWorker.register("/sw.js")' in page, code
        code, headers, worker = _ask(port, "GET", "/sw.js")
        assert code == 200, (code, worker)
        assert headers.get("content-type") == "text/javascript", headers
        assert b'addEventListener("push"' in worker and b"showNotification" in worker
        assert b'addEventListener("notificationclick"' in worker, worker
        sent = {"Content-Type": "application/json", "X-Rudnik-Token": token}
        kept = home.state() / "board" / "push.json"
        code, _, said = _ask(
            port, "POST", "/push/subscribe", body=json.dumps(phone).encode()
        )
        assert code == 403 and not kept.exists(), (code, said)
        for bad in (
            phone | {"endpoint": "http://push.example/send/one"},
            phone | {"keys": {"p256dh": "BPk"}},
            {"spec": home.name},
        ):
            code, _, said = _ask(
                port, "POST", "/push/subscribe", sent, json.dumps(bad).encode()
            )
            assert code == 400 and not kept.exists(), (bad, code, said)
        for each in (phone, other, renewed):
            code, _, said = _ask(
                port, "POST", "/push/subscribe", sent, json.dumps(each).encode()
            )
            assert (code, said) == (200, b"subscribed\n"), (code, said)
    assert json.loads(kept.read_bytes()) == [other, renewed]
    assert kept.stat().st_mode & 0o777 == 0o600, oct(kept.stat().st_mode)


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
    # between two reads, and the character prints whole, not as replacement marks (spec 165). The walk stands in for the
    # follow's own pause alone: a thread an earlier walk left in this worker, sleeping meanwhile, sleeps for real, and
    # neither takes the child's bytes nor the owner's interrupt from the follow (spec 352).
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    the_order = f"next 9\n{BUILDING} {stops.BOX} building {B_CLAIM}\n"
    remote = kit.remote(tmp, {"justfile": "check:\n    true\n", order.ORDER: the_order})
    home = _Home(tmp, "a", remote, {"os": "Arch Linux", "box": stops.BOX}, monkeypatch)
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
        # The follow's own `time`, its sleep the stand-in; time.sleep itself is every thread's (spec 352).
        logs = importlib.import_module("rudnik_board.logs")
        monkeypatch.setattr(logs, "time", types.SimpleNamespace(sleep=appended))
        slept: list[int] = []

        def sleeps() -> None:
            for n in range(3):
                time.sleep(0.01)
                slept.append(n)

        left = threading.Thread(target=sleeps, daemon=True)
        left.start()
        _ = capsys.readouterr()
        assert cli.main(["logs", "-f", BUILDING]) == 0
        left.join(5)
    assert slept == [0, 1, 2], (
        "a thread beside the follow lost its sleep to the walk's stand-in"
    )
    shown_out = capsys.readouterr()
    assert shown_out.out == "before\nsplit € after\n", shown_out
