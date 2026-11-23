"""A stop whose why names a fault the box knows a fix for is fixed at once, once a claim, and its step runs again
(stops.KNOWN): the walk of spec 026, ticked by `rudnik run --once` in this process, with test_stops' fakes."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
    JUSTFILE,
    _end_ours,
    _until,
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
    _commit,
    _spec,
    _Walk,
)

from rudnik import order

FIXED = "001-a-broken-npm-cache-is-rebuilt"
STAYS = "002-a-cache-that-stays-broken-stops"
BROKEN = "npm ERR! code EINTEGRITY sha512 checksum failed"


def test_a_known_fault_is_fixed_at_once_and_its_step_runs_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The setup fails on a broken npm cache, and always in 002's folder.
    setup = (
        f'case "$PWD" in */{STAYS}/*) echo "{BROKEN}" >&2; exit 1;; esac; '
        f'if [ -e "$npm_config_cache/broken" ]; then echo "{BROKEN}" >&2; exit 1; fi'
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\nsetup = {json.dumps(setup)}\n",
        f"specs/{FIXED}.md": _spec(FIXED, "001.txt"),
        f"specs/{STAYS}.md": _spec(STAYS, "002.txt"),
        order.ORDER: f"next 3\n{FIXED} ready\n{STAYS} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(FIXED, _commit("001.txt", "the feature"))
        box.builds(STAYS, _commit("002.txt", "the feature"))
        said = [box.step()]
        cache = box.feature(FIXED).deps / "build" / "npm-cache"
        cache.mkdir(parents=True)
        (cache / "broken").touch()

        def settled() -> bool:
            stopped = box.folder(STAYS).exists() and box.status(STAYS).get("stopped")
            return (box.line(FIXED) or [""])[0] == "landed" and bool(stopped)

        assert _until(settled, lambda: said.append(box.step())), (
            box.line(FIXED),
            box.line(STAYS),
        )

        # 001: its first setup failed on the broken cache; the cache went, the step ran again, and it landed.
        assert box.records(FIXED, "stop") == [], box.records(FIXED, "stop")
        assert any(
            f"{FIXED}: npm cache rebuilt, and its step runs again" in s for s in said
        ), said
        assert box.called("claude", FIXED) == 1, box.model_calls()

        # 002: fixed once, its second setup failed the same way, and it stopped `cannot-check`.
        held = box.stopped(STAYS)
        assert held.get("code") == "cannot-check" and "EINTEGRITY" in str(
            held.get("why")
        ), held
        assert box.status(STAYS).get("fixed") == "npm cache rebuilt", box.status(STAYS)
        assert box.started(STAYS) == 2, box.starts.read_text("utf-8")
        assert box.called("claude", STAYS) == 0, box.model_calls()
    finally:
        _end_ours(box.tmp)
