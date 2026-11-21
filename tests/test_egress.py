"""A call's egress proxy passes HTTPS to its listed hosts and refuses all else (spec 208). No test reaches the internet."""

import ast
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ask(port: int, head: bytes) -> tuple[socket.socket, bytes]:
    """A client connection to the proxy, and the status head it answered to `head`."""
    client = socket.create_connection(("127.0.0.1", port), timeout=10)
    client.sendall(head)
    got = b""
    while b"\r\n\r\n" not in got:
        part = client.recv(4096)
        if not part:
            break
        got += part
    return client, got.partition(b"\r\n\r\n")[0]


def _status(port: int, head: bytes) -> bytes:
    client, answer = _ask(port, head)
    client.close()
    return answer.split(b"\r\n", 1)[0]


def _refused(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        return True
    return False


@contextmanager
def _echo() -> Iterator[tuple[int, list[str]]]:
    """A local upstream that answers each connection with b"up:" plus what it got, until the client ends."""
    seen: list[str] = []
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def serve() -> None:
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                seen.append("accepted")
                while data := conn.recv(4096):
                    conn.sendall(b"up:" + data)

    threading.Thread(target=serve, daemon=True).start()
    try:
        yield listener.getsockname()[1], seen
    finally:
        listener.close()


def test_the_proxy_passes_https_to_a_listed_host_and_refuses_all_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from rudnik import egress

    with _echo() as (up_port, seen):
        asked: list[tuple[str, int]] = []
        to = {"port": up_port}

        def connect(address: tuple[str, int]) -> socket.socket:
            asked.append(address)
            return socket.create_connection(("127.0.0.1", to["port"]), timeout=5)

        monkeypatch.setattr(egress, "connect", connect)
        proxy = egress.server(("127.0.0.1", 0), ["api.anthropic.com"])
        port = proxy.server_address[1]
        serving = threading.Thread(target=proxy.serve_forever, daemon=True)
        serving.start()
        try:
            # A CONNECT to the listed host on 443 is passed, and bytes go through both ways.
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            with client:
                assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
                client.sendall(b"hello")
                assert client.recv(4096) == b"up:hello"
                client.sendall(b"again")
                assert client.recv(4096) == b"up:again"
            assert asked == [("api.anthropic.com", 443)]

            # Names are compared without case.
            client, answer = _ask(
                port, b"CONNECT API.Anthropic.COM:443 HTTP/1.1\r\n\r\n"
            )
            with client:
                assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
                client.sendall(b"x")
                assert client.recv(4096) == b"up:x"

            # A host off the list, a listed host off 443, and any plain request get 403, and nothing goes upstream.
            asked.clear()
            accepted = len(seen)
            for head in [
                b"CONNECT example.com:443 HTTP/1.1\r\n\r\n",
                b"CONNECT api.anthropic.com:22 HTTP/1.1\r\n\r\n",
                b"GET http://api.anthropic.com/ HTTP/1.1\r\nHost: api.anthropic.com\r\n\r\n",
            ]:
                assert _status(port, head).split()[1] == b"403", head
            assert asked == []
            assert len(seen) == accepted

            # An upstream that refuses gives 502 and a closed client; the proxy serves the next request.
            to["port"] = _free_port()
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            with client:
                assert answer.split(b"\r\n", 1)[0].split()[1] == b"502", answer
                assert client.recv(4096) == b""
            to["port"] = up_port
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            with client:
                assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
                client.sendall(b"back")
                assert client.recv(4096) == b"up:back"
        finally:
            proxy.shutdown()
            proxy.server_close()
            serving.join(timeout=10)

        # Ending the proxy closes its listening port.
        assert not serving.is_alive()
        assert _refused(port)


def test_the_proxy_is_one_stdlib_module_run_with_its_port_and_hosts_and_its_growth_is_granted() -> (
    None
):
    # One module, the standard library alone.
    source = ROOT / "rudnik" / "egress.py"
    imported = set()
    for node in ast.walk(ast.parse(source.read_bytes())):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module, ast.dump(node)
            imported.add(node.module.split(".")[0])
    assert imported and imported <= set(sys.stdlib_module_names), imported

    # `python -m rudnik.egress PORT HOST...` serves on PORT until its call ends it.
    port = _free_port()
    run = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "rudnik.egress",
            str(port),
            "api.anthropic.com",
            "github.com",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 15
        while _refused(port):
            assert run.poll() is None, run.stderr.read() if run.stderr else b""
            assert time.monotonic() < deadline, "the proxy never listened on its PORT"
            time.sleep(0.1)
        for head in [
            b"CONNECT example.com:443 HTTP/1.1\r\n\r\n",
            b"CONNECT github.com:22 HTTP/1.1\r\n\r\n",
            b"CONNECT api.anthropic.com:8443 HTTP/1.1\r\n\r\n",
        ]:
            assert _status(port, head).split()[1] == b"403", head
        assert run.poll() is None
    finally:
        run.terminate()
        try:
            run.wait(timeout=10)
        except subprocess.TimeoutExpired:
            run.kill()
            run.wait()
    assert _refused(port)

    # The budget grants the module's measured size, among the unbroken grant lines above the bound, found by name.
    budget = (ROOT / "tests" / "test_module_budget.py").read_text(encoding="utf-8")
    assert budget.count("\nRUDNIK_LINES_BEFORE_143 = ") == 1, budget[-400:]
    above = budget.partition("\nRUDNIK_LINES_BEFORE_143 = ")[0].splitlines()
    comments = [line.startswith("#") for line in reversed(above)] + [False]
    grants = above[len(above) - comments.index(False) :]
    assert (
        "# spec 208's ## Size, 20 Nov 2026, a call's egress proxy, 122 lines in the 180 archive (208): +130."
        in grants
    ), grants


@contextmanager
def _serving(
    monkeypatch: pytest.MonkeyPatch, up_port: int
) -> Iterator[tuple[int, object]]:
    """The proxy for ["api.anthropic.com"] serving on a local port, its upstream connect pointed at up_port."""
    from rudnik import egress

    monkeypatch.setattr(
        egress,
        "connect",
        lambda _address: socket.create_connection(("127.0.0.1", up_port), timeout=5),
    )
    proxy = egress.server(("127.0.0.1", 0), ["api.anthropic.com"])
    serving = threading.Thread(target=proxy.serve_forever, daemon=True)
    serving.start()
    try:
        yield proxy.server_address[1], proxy
    finally:
        proxy.shutdown()
        proxy.server_close()
        serving.join(timeout=10)


def test_an_upstream_not_reached_within_the_bound_in_all_gets_502(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A name lookup that hangs is inside the bound too, not only each address's connect (review 734b5d4a8c53).
    from rudnik import egress

    hung = threading.Event()

    def connect(_address: tuple[str, int]) -> socket.socket:
        _ = hung.wait(timeout=30)
        raise OSError("the lookup hung")

    with _echo() as (up_port, _seen), _serving(monkeypatch, up_port) as (port, _):
        monkeypatch.setattr(egress, "connect", connect)
        monkeypatch.setattr(egress, "CONNECT_SECONDS", 0.5)
        try:
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            with client:
                assert answer.split(b"\r\n", 1)[0].split()[1] == b"502", answer
                assert client.recv(4096) == b""
        finally:
            hung.set()


def test_an_idle_tunnel_stays_open_until_a_side_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No idle bound cuts a tunnel neither side has closed (review 7260b38b1af3); the old bound is set short, if any.
    from rudnik import egress

    monkeypatch.setattr(egress, "IDLE_SECONDS", 0.2, raising=False)
    with _echo() as (up_port, _seen), _serving(monkeypatch, up_port) as (port, _):
        client, answer = _ask(port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n")
        with client:
            assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
            time.sleep(0.6)  # idle past the old bound; only time passing shows it
            client.sendall(b"later")
            assert client.recv(4096) == b"up:later"


def test_ending_the_proxy_ends_its_open_tunnels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A tunnel does not outlive the proxy that passes it (review 0752fa6c4384).
    with _echo() as (up_port, _seen):
        with _serving(monkeypatch, up_port) as (port, _):
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            client.sendall(b"open")
            assert client.recv(4096) == b"up:open"
        with client:
            assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
            assert client.recv(4096) == b""


def test_port_443_written_with_leading_zeros_is_still_443(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The port is a number, not the text "443" (review 6b10a8c1750b).
    with _echo() as (up_port, _seen), _serving(monkeypatch, up_port) as (port, _):
        client, answer = _ask(port, b"CONNECT api.anthropic.com:0443 HTTP/1.1\r\n\r\n")
        with client:
            assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
            client.sendall(b"zero")
            assert client.recv(4096) == b"up:zero"


def test_ending_the_proxy_ends_a_tunnel_whose_upstream_stopped_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A tunnel stuck sending to a peer that reads nothing ends with the proxy too (review 50c747448e9c).
    with socket.create_server(("127.0.0.1", 0)) as silent:
        with _serving(monkeypatch, silent.getsockname()[1]) as (port, _):
            client, answer = _ask(
                port, b"CONNECT api.anthropic.com:443 HTTP/1.1\r\n\r\n"
            )
            held, _ = silent.accept()
            client.settimeout(0.5)
            with pytest.raises(TimeoutError):
                for _ in range(10_000):  # until every buffer on the way is full
                    client.sendall(b"x" * 65536)
        with client, held:
            assert answer.split(b"\r\n", 1)[0].split()[1] == b"200", answer
            client.settimeout(3)
            try:
                tail = client.recv(4096)
            except ConnectionResetError:
                tail = b""
            assert tail == b""


def test_a_port_isdigit_passes_but_int_refuses_never_crashes_the_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # isdigit() is no guard for int() (review 6f3ff7c1720c): 443 behind 5000 zeros is over int()'s digit limit yet
    # still 443, and a superscript digit is isdigit() but no number; neither ends in an uncaught ValueError.
    from rudnik import egress

    zeros = b"0" * 5000 + b"443"
    with _echo() as (up_port, _seen), _serving(monkeypatch, up_port) as (port, _):
        client, answer = _ask(
            port, b"CONNECT api.anthropic.com:" + zeros + b" HTTP/1.1\r\n\r\n"
        )
        with client:
            assert answer.split(b"\r\n", 1)[0].split()[1:2] == [b"200"], answer
            client.sendall(b"long")
            assert client.recv(4096) == b"up:long"
        superscript = "CONNECT api.anthropic.com:44³ HTTP/1.1\r\n\r\n"
        status = _status(port, superscript.encode("latin-1"))
        assert status.split()[1:2] == [b"403"], status
    with pytest.raises(SystemExit, match="usage"):
        egress.main(["80²", "api.anthropic.com"])


def test_a_zero_padded_port_past_the_range_gets_the_usage_not_a_crash() -> None:
    # The flaw of review 6f3ff7c1720c on main()'s PORT: zeros past int()'s digit limit hide a port out of range.
    from rudnik import egress

    for port in ("0" * 5000 + "65536", "0" * 5000):
        with pytest.raises(
            SystemExit, match=r"^usage: python -m rudnik\.egress PORT HOST\.\.\.$"
        ):
            egress.main([port, "api.anthropic.com"])
