"""The order file is the state, and a push is the claim: `rudnik.order` walked over the kit's remote and two clones of it."""

import importlib
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

ORDER = "specs/ORDER.md"
COMMENT = "# built top to bottom; a line a spec"
HEX8 = re.compile(r"[0-9a-f]{8}")


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _box(tmp: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> tuple:
    """The kit's home as this process's environment, a remote whose main holds the order text, and two clones a and b."""
    kit = importlib.import_module("kit")
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    origin = Path(kit.remote(tmp, {ORDER: text}))
    a = kit.clone(origin, tmp / "a", env)
    b = kit.clone(origin, tmp / "b", env)
    return env, origin, a, b


def _remote(env: dict[str, str], origin: Path) -> tuple[str, str]:
    """The remote's main: its commit and its order file."""
    sha = _git(env, "--git-dir", str(origin), "rev-parse", "main")
    done = subprocess.run(
        ["git", "--git-dir", str(origin), "show", f"main:{ORDER}"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return sha, done.stdout


def test_two_boxes_take_one_spec_and_the_remote_lets_one_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = importlib.import_module("rudnik.order")
    env, origin, a, b = _box(
        tmp_path, monkeypatch, f"{COMMENT}\n001-x ready\n002-y ready\nnext 3\n"
    )
    claim_a, claim_b = order.claim(), order.claim()
    assert HEX8.fullmatch(claim_a) and HEX8.fullmatch(claim_b), (claim_a, claim_b)
    assert claim_a != claim_b

    # b fetched before its apply runs; a's take lands on the remote inside b's first call, before b pushes.
    seen: list = []
    a_won: list = []
    after_a: list = []

    def b_takes_x(o: object) -> None:
        seen.append(o.held("001-x"))
        o.take("001-x", "b", claim_b)
        if len(seen) == 1:
            a_won.append(
                order.change(
                    a, lambda oa: oa.take("001-x", "a", claim_a), "a takes 001-x"
                )
            )
            after_a.append(_remote(env, origin))

    assert order.change(b, b_takes_x, "b takes 001-x") is False
    assert a_won == [True]
    # b's push was refused as moved; it fetched, read a's line and took nothing: two calls, the second sees a.
    assert len(seen) == 2, seen
    assert seen[0] is None, seen
    assert tuple(seen[1]) == ("a", "building", claim_a), seen
    # b pushed nothing.
    assert _remote(env, origin) == after_a[0]
    assert (
        after_a[0][1] == f"{COMMENT}\n001-x a building {claim_a}\n002-y ready\nnext 3\n"
    )

    # b takes the next spec and gets it; the comment is kept byte for byte.
    claim_y = order.claim()
    assert HEX8.fullmatch(claim_y) and claim_y != claim_a
    assert (
        order.change(b, lambda o: o.take("002-y", "b", claim_y), "b takes 002-y")
        is True
    )
    _, text = _remote(env, origin)
    assert text == (
        f"{COMMENT}\n001-x a building {claim_a}\n002-y b building {claim_y}\nnext 3\n"
    ), text
    assert tuple(order.read(b).held("002-y")) == ("b", "building", claim_y)

    # add() numbers from the next line and raises it; nothing else moves.
    assert order.change(b, lambda o: o.add("new-thing"), "add new-thing") is True
    _, text = _remote(env, origin)
    lines = text.splitlines()
    assert lines[:3] == [
        COMMENT,
        f"001-x a building {claim_a}",
        f"002-y b building {claim_y}",
    ], lines
    assert "003-new-thing ready" in lines and "next 4" in lines, lines
    assert "next 3" not in lines and len(lines) == 5, lines
    assert list(order.read(b).specs()) == ["001-x", "002-y", "003-new-thing"]

    # A main that moves under every make: refused as moved each time, Busy after five calls, nothing of b's lands.
    makes: list = []

    def make_while_a_pushes(read: object) -> dict[str, str]:
        makes.append(read)
        _git(env, "-C", str(a), "fetch", "-q", "origin")
        _git(env, "-C", str(a), "reset", "-q", "--hard", "origin/main")
        _git(
            env,
            "-C",
            str(a),
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            f"a moves main {len(makes)}",
        )
        _git(env, "-C", str(a), "push", "-q", "origin", "HEAD:main")
        return {"notes/b.txt": "b was here\n"}

    with pytest.raises(order.Busy):
        order.commit(b, make_while_a_pushes, "b writes a note")
    assert len(makes) == 5, makes
    head, text = _remote(env, origin)
    assert head == _git(env, "-C", str(a), "rev-parse", "HEAD")
    assert "003-new-thing ready" in text.splitlines()
    missing = subprocess.run(
        ["git", "--git-dir", str(origin), "cat-file", "-e", "main:notes/b.txt"],
        env=env,
        capture_output=True,
        check=False,
    )
    assert missing.returncode != 0

    # A sibling's fetch or push in b holds b's lock (project.fetch): a commit's fetch waits for it, and so does its
    # push, which moves b's origin/main too, so no git in b fails on a ref lock. Nothing reaches the remote meanwhile.
    conf = importlib.import_module("rudnik.conf")
    before = _remote(env, origin)[0]
    made, held = threading.Event(), threading.Event()
    pushed: list = []

    def make_then_wait(read: object) -> dict[str, str]:
        made.set()
        assert held.wait(60)
        return {"notes/later.txt": "later\n"}

    later = threading.Thread(
        target=lambda: pushed.append(order.commit(b, make_then_wait, "b writes later"))
    )
    with conf.locked(b):
        later.start()
        later.join(2)
        assert later.is_alive() and not made.is_set()
    assert made.wait(60)
    with conf.locked(b):
        held.set()
        later.join(2)
        assert later.is_alive() and pushed == [], pushed
        assert _remote(env, origin)[0] == before
    later.join()
    head = _remote(env, origin)[0]
    assert pushed == [head], (pushed, head)
    assert _git(env, "-C", str(b), "rev-parse", "origin/main") == head


def test_a_change_without_the_lines_claim_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = importlib.import_module("rudnik.order")
    c1, c2 = order.claim(), order.claim()
    assert c1 != c2
    why = "the check could not run"
    # The first remote's file also holds a later ready spec above 001-x and one below it; step's file is shape with the line in it.
    shape = "002-y ready\n{}\n003-z ready\nnext 4\n"
    env, origin, a, _ = _box(tmp_path / "one", monkeypatch, shape.format("001-x ready"))

    def step(apply: object, line: str) -> None:
        assert order.change(a, apply, "a step") is True
        _, text = _remote(env, origin)
        assert text == shape.format(line), text

    # Box a holds 001-x under c1; each change it makes to the line with c1 gives the line the file shows.
    step(lambda o: o.take("001-x", "a", c1), f"001-x a building {c1}")
    step(lambda o: o.stop("001-x", why, c1), f"001-x a stopped {c1} {why}")
    assert tuple(order.read(a).held("001-x")) == ("a", "stopped", c1)
    step(lambda o: o.resume("001-x", c1), f"001-x a building {c1}")
    step(lambda o: o.release("001-x", c1), "001-x ready")
    assert order.read(a).held("001-x") is None
    step(lambda o: o.take("001-x", "a", c1), f"001-x a building {c1}")
    step(lambda o: o.land("001-x", "3fa84340be4b", c1), "001-x landed 3fa84340be4b")
    with pytest.raises(order.Lost):
        order.read(a).release("001-x", c1)

    # A reopen judges the landing it names: another sha raises Lost, its change returns False and pushes nothing.
    other = "0123456789ab"
    with pytest.raises(order.Lost):
        order.read(a).reopen("001-x", other)
    before = _remote(env, origin)
    assert order.change(a, lambda o: o.reopen("001-x", other), "reopen") is False
    assert _remote(env, origin) == before
    assert before[1] == shape.format("001-x landed 3fa84340be4b")

    # The very sha sends 001-x back to ready, just above the first ready line; every other line is as it was.
    shape = "{}\n002-y ready\n003-z ready\nnext 4\n"
    step(lambda o: o.reopen("001-x", "3fa84340be4b"), "001-x ready")
    assert order.read(a).specs()["001-x"] == ["ready"]
    # A line that is ready again is no landing to send back.
    before = _remote(env, origin)
    assert (
        order.change(a, lambda o: o.reopen("001-x", "3fa84340be4b"), "again") is False
    )
    assert _remote(env, origin) == before

    # A fresh remote: box a holds 001-x under c1, the claim is freed and box a itself takes it again under c2.
    shape = "{}\nnext 2\n"
    env, origin, a, _ = _box(tmp_path / "two", monkeypatch, "001-x ready\nnext 2\n")
    step(lambda o: o.take("001-x", "a", c1), f"001-x a building {c1}")
    step(lambda o: o.free({c1}), "001-x ready")
    step(lambda o: o.take("001-x", "a", c2), f"001-x a building {c2}")
    assert tuple(order.read(a).held("001-x")) == ("a", "building", c2)

    # c1 now shows nothing: each of the four raises Lost, its change returns False and pushes nothing.
    for refused in (
        lambda o: o.land("001-x", "3fa84340be4b", c1),
        lambda o: o.stop("001-x", why, c1),
        lambda o: o.resume("001-x", c1),
        lambda o: o.release("001-x", c1),
    ):
        with pytest.raises(order.Lost):
            refused(order.read(a))
        before = _remote(env, origin)
        assert order.change(a, refused, "a with the old claim") is False
        assert _remote(env, origin) == before
        assert before[1] == f"001-x a building {c2}\nnext 2\n"

    # Freeing a claim no line carries changes nothing; a stopped line is never freed.
    order.change(a, lambda o: o.free({c1}), "free c1 again")
    assert _remote(env, origin)[1] == f"001-x a building {c2}\nnext 2\n"
    step(lambda o: o.stop("001-x", why, c2), f"001-x a stopped {c2} {why}")
    order.change(a, lambda o: o.free({c2}), "free c2")
    assert _remote(env, origin)[1] == f"001-x a stopped {c2} {why}\nnext 2\n"

    # A fresh remote whose file holds two 001-x lines: the file is ambiguous, so a reopen is never guessed at.
    two = "001-x landed 3fa84340be4b\n001-x landed 0123456789ab\nnext 2\n"
    env, origin, a, _ = _box(tmp_path / "three", monkeypatch, two)
    with pytest.raises(order.Lost):
        order.read(a).reopen("001-x", "3fa84340be4b")
    before = _remote(env, origin)
    assert order.change(a, lambda o: o.reopen("001-x", "3fa84340be4b"), "x") is False
    assert _remote(env, origin) == before
    assert before[1] == two
