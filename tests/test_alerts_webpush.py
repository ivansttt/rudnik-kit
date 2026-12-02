"""Each alert also goes as a Web Push (spec 364): plugins/alerts and plugins/board installed as `uv tool install --with`
would, the alerts tick sending a stop to a local ntfy stand-in and to a local push service stand-in that checks the VAPID
JWT with the key the board's page serves and decrypts the aes128gcm body with the phone's own keys, as a browser would."""

import base64
import importlib
import json
import os
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

from rudnik import conf, feature


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _raw(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def test_an_alert_reaches_each_kept_phone_by_web_push_and_a_gone_one_is_dropped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("RUDNIK_NO_ALERTS")
    for name in (
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    site = tmp_path / "site"
    site.mkdir()
    alerts = importlib.import_module(kit.plugin("alerts", site, monkeypatch))
    board = importlib.import_module(kit.plugin("board", site, monkeypatch))
    push = importlib.import_module("rudnik_board.push")
    monkeypatch.setattr(
        alerts.fleet, "cards", lambda name: ([], "")
    )  # no fleet: the queue alone

    got: dict[str, list[tuple[dict[str, str], bytes]]] = {}
    answers = {"/topic": 200, "/phone": 201, "/gone": 410}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            got.setdefault(self.path, []).append(
                ({k.lower(): v for k, v in self.headers.items()}, body)
            )
            self.send_response(answers[self.path])
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        conf.config_dir()
        project = "kit-pushed"
        (conf.state_dir() / project).mkdir()
        conf.mine_path().write_text(
            conf.dump({"alerts": {"url": origin + "/topic"}}), encoding="utf-8"
        )
        # Two phones subscribed as a browser does: a P-256 key pair and a 16-byte auth secret each.
        phones = {
            path: (ec.generate_private_key(ec.SECP256R1()), os.urandom(16))
            for path in ("/phone", "/gone")
        }
        for path, (key, auth) in phones.items():
            push.keep(
                {
                    "endpoint": origin + path,
                    "keys": {"p256dh": _b64(_raw(key)), "auth": _b64(auth)},
                }
            )

        # The board's page carries the public key a browser subscribes with; it is made once, kept 0600.
        page = board._Board().page.decode("utf-8")
        served = page.split('name="rudnik-vapid" content="')[1].split('"')[0]
        assert "applicationServerKey" in page and len(_unb64(served)) == 65, served
        pem = conf.state_dir() / "board" / "vapid.pem"
        assert pem.stat().st_mode & 0o777 == 0o600

        alerts.tick(project)  # a first tick starts at the ledger's end
        feature.log(project, "7-a-pushed-spec", "stop", code="blocked", why="", round=1)
        alerts.tick(project)
        title = f"{project}: 7-a-pushed-spec stopped (blocked)"
        assert [headers["title"] for headers, _ in got["/topic"]] == [
            title
        ]  # ntfy as before

        # The push service checks the VAPID JWT against the served key and the phone decrypts the alert.
        assert len(got["/phone"]) == len(got["/gone"]) == 1, got
        headers, sealed = got["/phone"][0]
        assert headers["content-encoding"] == "aes128gcm" and int(headers["ttl"]) > 0, (
            headers
        )
        scheme, _, params = headers["authorization"].partition(" ")
        fields = dict(part.strip().split("=", 1) for part in params.split(","))
        assert scheme == "vapid" and fields["k"] == served, headers
        head, claims, signature = fields["t"].split(".")
        server_key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), _unb64(served)
        )
        r, s = (
            int.from_bytes(_unb64(signature)[:32], "big"),
            int.from_bytes(_unb64(signature)[32:], "big"),
        )
        server_key.verify(
            encode_dss_signature(r, s),
            f"{head}.{claims}".encode(),
            ec.ECDSA(hashes.SHA256()),
        )
        said = json.loads(_unb64(claims))
        assert json.loads(_unb64(head))["alg"] == "ES256" and said["aud"] == origin, (
            said
        )
        assert time.time() < said["exp"] <= time.time() + 86400 and said[
            "sub"
        ].startswith(("mailto:", "https:")), said

        key, auth = phones["/phone"]
        salt, size, length = sealed[:16], *struct.unpack("!IB", sealed[16:21])
        theirs, cipher = sealed[21 : 21 + length], sealed[21 + length :]
        assert size >= len(cipher) and length == 65, (size, length)
        shared = key.exchange(
            ec.ECDH(),
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs),
        )
        ikm = HKDF(
            hashes.SHA256(), 32, auth, b"WebPush: info\0" + _raw(key) + theirs
        ).derive(shared)
        cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(
            ikm
        )
        nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(
            ikm
        )
        plain = AESGCM(cek).decrypt(nonce, cipher, None)
        assert plain.endswith(b"\2") and json.loads(plain[:-1])["title"] == title, plain

        # The push service said 410 for the other phone: it is dropped; nothing failed the tick.
        assert [each["endpoint"] for each in push.kept()] == [origin + "/phone"]
        assert "rudnik: push" not in capsys.readouterr().err
    finally:
        server.shutdown()
        server.server_close()


def test_a_phone_whose_name_never_resolves_by_the_deadline_is_named_by_its_fault_type(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    site = tmp_path / "site"
    site.mkdir()
    kit.plugin("board", site, monkeypatch)
    push = importlib.import_module("rudnik_board.push")
    webpush = importlib.import_module("rudnik_board.webpush")
    conf.config_dir()
    key = ec.generate_private_key(ec.SECP256R1())
    endpoint = "https://push.example.invalid/send/example-token"
    keys = {"p256dh": _b64(_raw(key)), "auth": _b64(os.urandom(16))}
    push.keep({"endpoint": endpoint, "keys": keys})
    # The endpoint's name resolves only after the (shortened) deadline, as a stalled resolver does.
    resolved = threading.Event()
    monkeypatch.setattr(webpush, "TIMEOUT_SECONDS", 2)
    monkeypatch.setattr(
        webpush.http.client.HTTPConnection, "connect", lambda _: resolved.wait(5)
    )
    started = time.monotonic()
    webpush.send("a title", "a body")
    resolved.set()
    assert time.monotonic() - started < 4
    err = capsys.readouterr().err
    assert "rudnik: push to push.example.invalid: TimeoutError" in err, err
    assert "example-token" not in err, err
