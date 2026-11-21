"""`rudnik.order` keeps the bytes it was given: CRLF lines stay CRLF, and any path git can hold is committed."""

import importlib
import subprocess
from pathlib import Path

import pytest

# The locked walk's remote and clones, loaded the way it loads the kit.
_locked = importlib.import_module("test_order")
ORDER: str = _locked.ORDER
_box = _locked._box


def _show(env: dict[str, str], origin: Path, path: str) -> bytes:
    """The bytes of path on the remote's main."""
    return subprocess.run(
        ["git", "--git-dir", str(origin), "show", f"main:{path}"],
        env=env,
        capture_output=True,
        check=True,
    ).stdout


def test_a_crlf_order_keeps_its_carriage_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = importlib.import_module("rudnik.order")
    env, origin, a, _ = _box(
        tmp_path, monkeypatch, "# keep\r\n\r\n001-x ready\r\nnext 2\r\n"
    )
    held = order.claim()
    assert order.change(a, lambda o: o.take("001-x", "a", held), "a takes") is True
    assert order.change(a, lambda o: o.add("y"), "add y") is True
    assert _show(env, origin, ORDER) == (
        f"# keep\r\n\r\n001-x a building {held}\r\n002-y ready\r\nnext 3\r\n".encode()
    )
    assert order.read(a).held("001-x") == ("a", "building", held)


def test_a_path_with_a_newline_is_committed_as_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = importlib.import_module("rudnik.order")
    env, origin, a, _ = _box(tmp_path, monkeypatch, "001-x ready\nnext 2\n")
    path = "notes/a\nb.txt"
    assert order.commit(a, lambda _read: {path: "hello\r\n"}, "a note") is not None
    listed = subprocess.run(
        ["git", "--git-dir", str(origin), "ls-tree", "-r", "-z", "--name-only", "main"],
        env=env,
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    assert path.encode() in listed, listed
    assert b"notes/a" not in listed, listed
    assert _show(env, origin, path) == b"hello\r\n"
    with pytest.raises(ValueError, match="cannot hold the path"):
        order.commit(a, lambda _read: {"bad\0path": "x"}, "a bad note")
