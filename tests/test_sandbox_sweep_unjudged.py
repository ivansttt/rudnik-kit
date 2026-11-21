"""Spec 46: an owner given in any form the judge does not take as it stands stops the sweep before anything ends or starts."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import test_sandbox_sweep
from test_sandbox_sweep import (
    LONG,
    OWNER,
    Watched,
    _deny_reading,
    _gone_owner,
    _start,
    _tree,
)

from rudnik import sandbox

# The locked file's fixture, the kit's home on a fake podman, made this module's so its tests can take it.
box = test_sandbox_sweep.box


# Each byte a cut of plain text could drop or split at: a space, a vertical tab and the other line breaks
# splitlines knows, a newline, a tab, and a newline that forges a second container.
TAILS = [
    " ",
    "\v",
    "\f",
    "\x1c",
    "\x85",
    "\u2028",
    "\r",
    "\n",
    "\t",
    "\nrudnik-gate-dead\t1-1",
]


@pytest.mark.parametrize("tail", TAILS, ids=repr)
def test_an_owner_label_with_more_after_it_is_not_cut_into_a_dead_one(
    box: Path, tail: str
) -> None:
    runtime = Watched(box)
    tree, log = _tree()
    padded = f"{_gone_owner()}{tail}"
    runtime.seed({"rudnik-gate-dead": _gone_owner(), "rudnik-gate-padded": padded})

    with pytest.raises(sandbox.Cannot, match="rudnik-gate-padded"):
        _ = sandbox.sweep()
    with pytest.raises(sandbox.Cannot, match="rudnik-gate-padded"):
        _ = sandbox.run(["true"], tree, "gate", timeout=30, log=log)

    assert runtime.removed() == [], runtime.calls()
    assert runtime.started() == [], runtime.calls()
    assert "rudnik-gate-dead" in runtime.known()


def test_a_client_whose_owner_cannot_be_judged_stops_the_start(
    box: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = Watched(box)
    tree, log = _tree()
    # The owner is alive to every other process; only here its stat cannot be read.
    owner = subprocess.Popen(["sleep", str(LONG)], stdin=subprocess.DEVNULL)
    label = f"{owner.pid}-{_start(owner.pid)}"
    client = subprocess.Popen(
        ["sh", "-c", f"sleep {LONG} & wait", "x", "--label", f"{OWNER}={label}"],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        runtime.seed({})
        with monkeypatch.context() as patch:
            _deny_reading(patch, f"/proc/{owner.pid}/stat")
            with pytest.raises(sandbox.Cannot, match=label):
                _ = sandbox.sweep()
            with pytest.raises(sandbox.Cannot, match=label):
                _ = sandbox.run(["true"], tree, "gate", timeout=30, log=log)

        assert runtime.calls() == []
        assert client.poll() is None
    finally:
        os.killpg(client.pid, signal.SIGKILL)
        _ = client.wait()
        owner.kill()
        _ = owner.wait()


def test_docker_s_listing_is_read_whole_and_one_it_cannot_read_ends_nothing() -> None:
    gone = _gone_owner()
    tab, vertical = json.dumps(f"{gone}\t"), json.dumps(f"{gone}\v")
    listing = f'"rudnik-gate-a"\t{json.dumps(gone)}\n"rudnik-gate-b"\t{vertical}\n'

    assert sandbox._owners("docker", listing) == [  # pyright: ignore[reportPrivateUsage]
        ("rudnik-gate-a", gone),
        ("rudnik-gate-b", f"{gone}\v"),
    ]
    for unreadable in (
        f"rudnik-gate-a\t{tab}\n",
        f'"rudnik-gate-a"\t{tab}\textra\n',
        '"rudnik-gate-a"\n',
    ):
        with pytest.raises(sandbox.Cannot, match="cannot read"):
            _ = sandbox._owners("docker", unreadable)  # pyright: ignore[reportPrivateUsage]
