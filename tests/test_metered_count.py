"""A count file the kit cannot trust is refused by name, whatever its shape (spec 030): never an exception, never a hang."""

import json
import os
import sys
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rudnik import conf, quota

SEAT = "deepseek"
DEEP_NESTING = 10_000
CALLS_DAY = 3
# Whitespace JSON allows around a sound record: well past any small cap a reader might set.
PADDING = " " * 64 * 1024


def _nested(path: Path) -> None:
    _ = path.write_text("[" * DEEP_NESTING, encoding="utf-8")


def _folder(path: Path) -> None:
    path.mkdir()


def _fifo(path: Path) -> None:
    os.mkfifo(path)


def _link(path: Path) -> None:
    target = path.with_name("elsewhere.json")
    _ = target.write_text('{"day": "2000-01-01", "count": 0}', encoding="utf-8")
    path.symlink_to(target)


BAD_SHAPES: dict[str, Callable[[Path], None]] = {
    "nested ten thousand deep": _nested,
    "a folder": _folder,
    "a fifo": _fifo,
    "a symlink": _link,
}


@pytest.fixture
def count_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """DeepSeek with a yes and a limit, in a state folder of its own; the path of its day's count file."""
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    conf.write_atomic(
        conf.config_dir() / "config.toml",
        f"[seats.deepseek]\nuse = true\ncalls_day = {CALLS_DAY}\n",
    )
    path = conf.state_dir() / "quota" / f"{SEAT}.day.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@pytest.mark.parametrize("shape", sorted(BAD_SHAPES))
def test_a_count_file_of_any_bad_shape_is_refused_by_name(
    count_file: Path, shape: str
) -> None:
    BAD_SHAPES[shape](count_file)
    kept = count_file.lstat()
    held = quota.door(SEAT, time.time())
    assert held is not None, shape
    assert held.state == "refused", (shape, held)
    assert count_file.name in held.said, (shape, held)
    assert "fix or remove it" in held.said, (shape, held)
    after = count_file.lstat()
    assert (after.st_mode, after.st_size, after.st_mtime_ns) == (
        kept.st_mode,
        kept.st_size,
        kept.st_mtime_ns,
    ), f"a count file {shape} was rewritten"


@pytest.mark.usefixtures("count_file")
def test_a_sound_count_file_still_counts() -> None:
    now = time.time()
    assert quota.door(SEAT, now) is None, "the door refused a sound count"
    taken_by_the_door = 1
    assert quota.reserve(SEAT, CALLS_DAY, now) == taken_by_the_door + 1


def test_a_sound_count_of_yesterday_counts_as_0_however_it_is_padded(
    count_file: Path,
) -> None:
    now = time.time()
    today = date(*time.localtime(now)[:3])
    yesterday = (today - timedelta(days=1)).isoformat()
    record = json.dumps({"day": yesterday, "count": CALLS_DAY})
    _ = count_file.write_text(PADDING + record + PADDING, encoding="utf-8")
    assert quota.door(SEAT, now) is None, "the door refused a sound count of yesterday"
    assert json.loads(count_file.read_text(encoding="utf-8")) == {
        "day": today.isoformat(),
        "count": 1,
    }
