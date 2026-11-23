"""Spec 007's edges: nothing of a call outlives it, and its words come back as the process printed them."""

import errno
import os
import shlex
import time
from pathlib import Path

import pytest
from test_call import LONG, SEAT, _gone, _kit

from rudnik import call, conf, creds, sandbox, seats, vendors

BIG_PROMPT_BYTES = 1024 * 1024
# A child that ignores TERM and holds none of the call's pipes: only the group's KILL ends it.
STUBBORN = f"(trap '' TERM; exec sleep {LONG}) </dev/null >/dev/null 2>&1 &"
QUIET = f"sleep {LONG} </dev/null >/dev/null 2>&1 &"
IMAGE = "rudnik:test"
# A rootless podman as the client the kit runs: it keeps the XDG_RUNTIME_DIR it was given, then runs the command after
# the image where it was started; a detached run (a call's proxy, spec 211) is left as started, its ps lists nothing
# and its rm ends nothing; its inspect shows the proxy's address on its call's network (spec 241).
PODMAN = """#!/bin/sh
if [ "$1" = inspect ]; then
    for proxy; do :; done
    printf '[{{"NetworkSettings": {{"Networks": {{"rudnik-egress-%s": {{"IPAddress": "192.0.2.2"}}}}}}}}]\\n' "${{proxy%-egress}}"
    exit 0
fi
if [ "$1" = run ] && [ "$2" != --detach ]; then
    printf '%s\\n' "${{XDG_RUNTIME_DIR-none}}" > {seen}
    while [ "$#" -gt 0 ] && [ "$1" != {image} ]; do shift; done
    shift
    exec "$@"
fi
exit 0
"""


def _model() -> str:
    models = vendors.load()[SEAT]["models"]
    assert isinstance(models, dict)
    return str(models["build"])  # pyright: ignore[reportUnknownArgumentType]


def _pids(path: Path) -> list[int]:
    return [int(line) for line in path.read_text(encoding="utf-8").split()]


def test_no_process_of_a_call_outlives_it_however_it_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pids = tmp_path / "pids"
    tree = _kit(
        tmp_path,
        monkeypatch,
        f"{QUIET} echo $! > {pids}; printf fine",
        f"{QUIET} echo $! > {pids}; echo 'the tool crashed' >&2; exit 1",
        f"{STUBBORN} echo $! > {pids}; sleep {LONG}",
    )
    row = vendors.load()[SEAT]
    model = _model()

    for state, timeout in (("ok", LONG), ("failed", LONG), ("timeout", 1)):
        started = time.monotonic()
        result = call.attempt(SEAT, row, model, "Say fine.", cwd=tree, timeout=timeout)
        assert result.state == state
        assert time.monotonic() - started < LONG / 2
        assert _gone(_pids(pids), within=0.5), f"a child of the {state} call still runs"

    # Through creds.box on a rootless podman host: the runtime client is handed the host's XDG_RUNTIME_DIR, as
    # sandbox.run hands it, and nothing of the boxed call outlives it either.
    _ = _kit(tmp_path / "boxed", monkeypatch, f"{QUIET} echo $! > {pids}; printf fine")
    runtime_dir = tmp_path / "run-user"
    runtime_dir.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime_dir))
    seen = tmp_path / "client-xdg"
    podman = tmp_path / "boxed" / "bin" / "podman"
    _ = podman.write_text(
        PODMAN.format(seen=shlex.quote(str(seen)), image=shlex.quote(IMAGE)),
        encoding="utf-8",
    )
    podman.chmod(0o755)
    conf.write_found(
        {
            "image": IMAGE,
            "image_from": sandbox.DEFAULT_BASE,
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    conf.write_atomic(seats.keys_path(), "CLAUDE_CODE_OAUTH_TOKEN=kit-claude-token\n")
    state = conf.state_dir().resolve()
    boxed_tree, homes = state / "trees" / "f", state / "features" / "f" / "homes"
    for folder in (boxed_tree, homes):
        folder.mkdir(parents=True)
    box = creds.box(boxed_tree, "build", homes, "build")
    result = call.attempt(
        SEAT,
        vendors.load()[SEAT],
        _model(),
        "Say fine.",
        cwd=boxed_tree,
        timeout=LONG,
        box=box,
    )
    assert result.state == "ok", result.said
    assert seen.read_text(encoding="utf-8").strip() == str(runtime_dir), (
        "the runtime client was not handed XDG_RUNTIME_DIR"
    )
    assert _gone(_pids(pids), within=0.5), "a child of the boxed call still runs"


def test_a_large_prompt_arrives_whole_and_the_words_come_back_as_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A prompt many pipe-buffers long is written across the wait's slices; text and said are not rewritten."""
    tree = _kit(tmp_path, monkeypatch, "wc -c; echo 'one said' >&2; exit 1")
    prompt = "x" * BIG_PROMPT_BYTES
    result = call.attempt(
        SEAT, vendors.load()[SEAT], _model(), prompt, cwd=tree, timeout=LONG
    )
    assert (result.state, result.rc) == ("failed", 1)
    assert result.text.strip() == str(BIG_PROMPT_BYTES)
    assert result.said == f"one said\n\n{result.text}"


def test_a_command_that_cannot_start_names_only_its_first_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing cwd fails to start like a missing binary; said never names the cwd."""
    _ = _kit(tmp_path, monkeypatch, "printf fine")
    gone = tmp_path / "sekrit-cwd"
    result = call.attempt(
        SEAT, vendors.load()[SEAT], _model(), "Say fine.", cwd=gone, timeout=LONG
    )
    assert (result.state, result.rc) == ("failed", None)
    assert result.said == f"claude: {os.strerror(errno.ENOENT)}"
    assert "sekrit" not in repr(result)
