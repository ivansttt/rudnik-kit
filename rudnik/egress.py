"""A call's egress proxy, `python -m rudnik.egress PORT HOST...` (spec 208): a CONNECT to a listed host on port 443 is
passed both ways, any other request gets 403, an upstream not reached 502. It sees host names, never what TLS carries."""

import select
import signal
import socket
import socketserver
import sys
import threading
from concurrent.futures import Future
from contextlib import suppress

HTTPS_PORT = 443
CONNECT_SECONDS = 30.0
HEAD_SECONDS = 30.0
HEAD_LIMIT_BYTES = 16384
CHUNK_BYTES = 65536
END_OF_HEAD = b"\r\n\r\n"
PASSED = b"HTTP/1.1 200 Connection established\r\n\r\n"
CLOSING = b"Content-Length: 0\r\nConnection: close\r\n\r\n"
FORBIDDEN = b"HTTP/1.1 403 Forbidden\r\n" + CLOSING
UNREACHED = b"HTTP/1.1 502 Bad Gateway\r\n" + CLOSING


def connect(address: tuple[str, int]) -> socket.socket:
    return socket.create_connection(address, timeout=CONNECT_SECONDS)


def _reach(target: tuple[str, int]) -> socket.socket:
    """connect(target) within CONNECT_SECONDS in all, name lookup included; a late upstream closes when dropped."""
    reached: Future[socket.socket] = Future()

    def attempt() -> None:
        try:
            reached.set_result(connect(target))
        except OSError as err:
            reached.set_exception(err)

    threading.Thread(target=attempt, daemon=True).start()
    return reached.result(timeout=CONNECT_SECONDS)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], hosts: list[str]) -> None:
        self.hosts = frozenset(host.lower() for host in hosts)
        # Every tunnel also waits on `ending`, which reads as closed once the proxy has closed `end`.
        self.ending, self.end = socket.socketpair()
        super().__init__(address, _Handler)

    def server_close(self) -> None:
        super().server_close()  # ending the proxy ends the tunnels it still passes
        self.end.close()


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        proxy, client = self.server, self.request
        if not isinstance(proxy, _Server) or not isinstance(client, socket.socket):
            return
        client.settimeout(HEAD_SECONDS)
        with suppress(OSError):
            head, early = _head(client)
            target = _target(head, proxy.hosts)
            if target is None:
                client.sendall(FORBIDDEN)
                return
            try:
                upstream = _reach(target)
            except OSError:
                client.sendall(UNREACHED)
                return
            with upstream:
                client.sendall(PASSED)
                upstream.sendall(early)
                _pipe(client, upstream, proxy.ending)


def _head(client: socket.socket) -> tuple[bytes, bytes]:
    """The request's head, and any bytes the client sent after it; an over-long or cut head is read as none."""
    got = b""
    while END_OF_HEAD not in got and len(got) <= HEAD_LIMIT_BYTES:
        part = client.recv(CHUNK_BYTES)
        if not part:
            break
        got += part
    head, found, early = got.partition(END_OF_HEAD)
    return (head, early) if found else (b"", b"")


def _target(head: bytes, hosts: frozenset[str]) -> tuple[str, int] | None:
    """(host, 443) of a CONNECT to a listed host on 443, behind any zeros (no int(): its digit cap); else None."""
    words = head.split(b"\r\n", 1)[0].decode("latin-1").split()
    if len(words) != 3 or words[0] != "CONNECT":
        return None
    host, _, port = words[1].lower().rpartition(":")
    passes = port.lstrip("0") == str(HTTPS_PORT) and host in hosts
    return (host, HTTPS_PORT) if passes else None


def _pipe(one: socket.socket, other: socket.socket, ending: socket.socket) -> None:
    """Pass bytes both ways until either side closes or the proxy ends, even while a peer reads nothing."""
    peer = {one: other, other: one}
    while True:
        for side in select.select([one, other, ending], [], [])[0]:
            data = memoryview(side.recv(CHUNK_BYTES))
            if not data:
                return
            while data:
                if select.select([ending], [peer[side]], [])[0]:
                    return
                data = data[peer[side].send(data) :]


def main(argv: list[str]) -> None:
    port = argv[0].lstrip("0") if argv and argv[0].isascii() else ""
    if len(argv) < 2 or not port.isdigit() or len(port) > 5 or int(port) > 65535:
        raise SystemExit("usage: python -m rudnik.egress PORT HOST...")
    # SIGTERM ends it with its call, also as a container's PID 1, which ignores an unhandled SIGTERM.
    _ = signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with server(("", int(port)), argv[1:]) as proxy:
        proxy.serve_forever()


server = _Server  # the proxy bound to address, passing a CONNECT to hosts alone; not yet serving

if __name__ == "__main__":
    main(sys.argv[1:])
