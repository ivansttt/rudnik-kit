"""Web Push sending (spec 364): each alert to every kept subscription, encrypted as RFC 8291's aes128gcm and signed by
RFC 8292's VAPID ES256 JWT with the box's key pair, made on first need in the state folder's board/vapid.pem (0600)."""

import base64
import contextlib
import http.client
import json
import os
import socket
import struct
import sys
import threading
import time
from urllib.parse import SplitResult, urlsplit, urlunsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from rudnik import conf

from . import push

KEY_FILE = "vapid.pem"
TIMEOUT_SECONDS = 10
CLOSE_GRACE_SECONDS = 1
TTL_SECONDS = 86400
# One record holds the body a push service must take (RFC 8030); its JSON fits it less the salt, the sizes, the key,
# the delimiter and AES-GCM's tag.
RECORD_SIZE = 4096
PLAIN_MOST = RECORD_SIZE - 86 - 17
JWT_SECONDS = 12 * 3600
SUBJECT = "https://github.com/ivansttt/rudnik-kit"  # RFC 8292's contact; Apple refuses a JWT without one
GONE = (404, 410)  # the subscription is no more: dropped from push.json
CONNECTIONS = {"http": http.client.HTTPConnection, "https": http.client.HTTPSConnection}
Job = tuple[http.client.HTTPConnection, str, bytes, dict[str, str]]
Key = ec.EllipticCurvePrivateKey


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _raw(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def vapid() -> ec.EllipticCurvePrivateKey:
    """The box's VAPID P-256 key, made once and kept."""
    path = conf.state_dir() / "board" / KEY_FILE
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    with conf.locked(path):
        if not path.is_file():
            made = ec.generate_private_key(ec.SECP256R1()).private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            conf.write_atomic(path, made.decode("ascii"))
        key = serialization.load_pem_private_key(path.read_bytes(), None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    return key


def public_key() -> str:
    """The VAPID public key as a browser's applicationServerKey: the uncompressed point, base64url."""
    return _b64(_raw(vapid().public_key()))


def _jwt(key: ec.EllipticCurvePrivateKey, audience: str) -> str:
    head = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    claims = {"aud": audience, "exp": int(time.time()) + JWT_SECONDS, "sub": SUBJECT}
    signed = f"{head}.{_b64(json.dumps(claims).encode())}"
    r, s = decode_dss_signature(key.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{signed}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def _payload(title: str, body: str) -> bytes:
    """The JSON sw.js shows, the body cut (then the title) until it fits one record: a longer one a push service refuses."""
    payload = json.dumps({"title": title, "body": body}).encode()
    while (over := len(payload) - PLAIN_MOST) > 0:
        cut = min(over, len(body))
        body, title = body[: len(body) - cut], title[: max(0, len(title) - over + cut)]
        payload = json.dumps({"title": title, "body": body}).encode()
    return payload


def encrypt(payload: bytes, p256dh: str, auth: str) -> bytes:
    """payload as one aes128gcm record for the subscription's keys (RFC 8291 section 3.4)."""
    theirs = _unb64(p256dh)
    mine = ec.generate_private_key(ec.SECP256R1())
    ours = _raw(mine.public_key())
    shared = mine.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs)
    )
    info = b"WebPush: info\0" + theirs + ours
    ikm = HKDF(hashes.SHA256(), 32, _unb64(auth), info).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(ikm)
    sealed = AESGCM(cek).encrypt(nonce, payload + b"\2", None)
    return salt + struct.pack("!IB", RECORD_SIZE, len(ours)) + ours + sealed


def _job(url: SplitResult, sub: push.Subscription, key: Key, payload: bytes) -> Job:
    keys = sub.get("keys")
    held = keys if conf.is_table(keys) else {}
    sealed = encrypt(payload, str(held.get("p256dh")), str(held.get("auth")))
    signed = _jwt(key, f"{url.scheme}://{url.netloc}")
    headers = {"TTL": str(TTL_SECONDS), "Urgency": "high"}
    headers["Content-Encoding"] = "aes128gcm"
    headers["Content-Type"] = "application/octet-stream"
    headers["Authorization"] = f"vapid t={signed}, k={_b64(_raw(key.public_key()))}"
    connection = CONNECTIONS[url.scheme](url.netloc, timeout=TIMEOUT_SECONDS)
    target = urlunsplit(("", "", url.path or "/", url.query, ""))
    return connection, target, sealed, headers


def _posts(jobs: list[Job | str]) -> list[int | str]:
    """Each push service's status, or the name of what went wrong, all at once in TIMEOUT_SECONDS in all, however many
    phones: a socket's timeout bounds one read, not a service that trickles its answer, so the sockets are shut under the
    workers. A fault is named by its type alone: its text may quote the endpoint, a capability."""
    cancelled = threading.Event()
    said = [[job] if isinstance(job, str) else [] for job in jobs]

    def run(job: Job, out: list[int | str]) -> None:
        connection, target, sealed, headers = job
        try:
            connection.connect()
            # A worker still resolving the host at the deadline then sends nothing.
            if not cancelled.is_set():
                connection.request("POST", target, sealed, headers)
                out.append(connection.getresponse().status)
        except Exception as err:  # noqa: BLE001 - the caller's stderr line
            out.append(type(err).__name__)
        finally:
            connection.close()

    runs = [(job, out) for job, out in zip(jobs, said, strict=True) if not out]
    workers = [threading.Thread(target=run, args=each, daemon=True) for each in runs]
    for worker in workers:
        worker.start()
    deadline = time.monotonic() + TIMEOUT_SECONDS - CLOSE_GRACE_SECONDS
    for worker in workers:
        worker.join(max(0.0, deadline - time.monotonic()))
    cancelled.set()
    for job in jobs:
        if not isinstance(job, str) and (sock := job[0].sock) is not None:
            with contextlib.suppress(OSError):  # the worker closed it meanwhile
                sock.shutdown(socket.SHUT_RDWR)
    for worker in workers:
        worker.join(max(0.0, deadline + CLOSE_GRACE_SECONDS - time.monotonic()))
    return [out[0] if out else TimeoutError.__name__ for out in said]


def send(title: str, body: str) -> None:
    """The message to each kept subscription; never raises, so the tick that sent it by ntfy goes on."""
    try:
        _send(title, body)
    except Exception as err:  # noqa: BLE001 - named by its type alone, never the tick's trouble
        print(f"rudnik: push: {type(err).__name__}", file=sys.stderr)


def _send(title: str, body: str) -> None:
    subs = push.kept()
    if not subs:
        return
    key, payload = vapid(), _payload(title, body)
    hosts: list[str | None] = []
    jobs: list[Job | str] = []
    for sub in subs:
        hosts.append("?")
        try:
            url = urlsplit(str(sub.get("endpoint")))
            hosts[-1] = url.hostname
            jobs.append(_job(url, sub, key, payload))
        except Exception as err:  # noqa: BLE001 - one phone's trouble is its own line; the tick goes on
            jobs.append(type(err).__name__)
    said = _posts(jobs)
    for host, status in zip(hosts, said, strict=True):
        if not isinstance(status, int) or not (200 <= status < 300 or status in GONE):
            print(f"rudnik: push to {host}: {status}", file=sys.stderr)
    gone = [sub for sub, status in zip(subs, said, strict=True) if status in GONE]
    if gone:  # the push service says these are no more; one push.keep renewed meanwhile differs, and stays
        path = conf.state_dir() / "board" / push.FILE
        with conf.locked(path):
            left = [each for each in push.kept() if each not in gone]
            conf.write_atomic(path, json.dumps(left) + "\n")
