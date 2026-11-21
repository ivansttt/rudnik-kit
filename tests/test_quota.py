"""A spent seat is paused until the time it named: its own words give the reset, a pause lasts until then and no longer."""

import importlib
import json
import os
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

HOUR = 3600.0
DAY = 24 * HOUR


@pytest.fixture
def utc() -> Iterator[None]:
    """The process's local zone is UTC, so a clock time with no zone (`resets at 3pm`) means one moment only."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    yield
    if before is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = before
    time.tzset()


def _next(now: float, hour: int) -> float:
    """The next hour:00 UTC strictly after now, as an epoch second."""
    moment = datetime.fromtimestamp(now, UTC).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    if moment.timestamp() <= now:
        moment += timedelta(days=1)
    return moment.timestamp()


def _iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _holds(reading: object, value: float) -> bool:
    """A reading is whatever shape note keeps; it holds the value when one of its fields is that value."""
    if isinstance(reading, dict):
        fields = list(reading.values())
    elif isinstance(reading, (tuple, list)):
        fields = list(reading)
    else:
        fields = list(vars(reading).values())
    return any(
        isinstance(field, (int, float)) and field == pytest.approx(value)
        for field in fields
    )


def test_a_pause_lasts_until_the_time_the_vendor_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, utc: None
) -> None:
    kit = importlib.import_module("kit")
    env = kit.home(tmp_path)
    for name in ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    conf = importlib.import_module("rudnik.conf")
    quota = importlib.import_module("rudnik.quota")

    # now is fixed once: the wall clock at the start, in whole seconds, never on an hour so no "next 7pm" is now itself.
    now = float(int(time.time()))
    if now % HOUR == 0:
        now += 1
    folder = conf.state_dir() / "quota"

    # reset_in reads the five phrasings: a clock time (with a zone or without), an ISO timestamp, a span, retry-after.
    seven_pm = _next(now, 19)
    readings_of = {
        "You've hit your usage limit · resets 7pm (UTC)": seven_pm - now,
        "Usage limit reached, resets at 3pm": _next(now, 15) - now,
        f"Rate limited; resets {_iso(now + 5 * HOUR)}": 5 * HOUR,
        "You've hit your limit, try again in 2 hours 14 minutes": 2 * HOUR + 14 * 60,
        "Weekly limit reached. Resets in 136h": 136 * HOUR,
        "HTTP 429 Too Many Requests\nretry-after: 900": 900.0,
    }
    for said, seconds in readings_of.items():
        got = quota.reset_in(said, now)
        assert got is not None, f"reset_in read no time in {said!r}"
        assert got == pytest.approx(seconds, abs=1), said
    assert quota.reset_in("You have reached your usage limit.", now) is None
    # A time thirty days away is over eight days: a misread, not a reset.
    assert quota.reset_in(f"resets {_iso(now + 30 * DAY)}", now) is None

    # A quota pause that names 7pm (UTC) holds the seat until the next 19:00 UTC, in <seat>.pause.json.
    quota.pause(
        "claude", "quota", "You've hit your usage limit · resets 7pm (UTC)", now
    )
    held = quota.paused(now)
    assert set(held) == {"claude"}
    until, _why = held["claude"]
    assert until == pytest.approx(seven_pm, abs=1)
    pause_file = folder / "claude.pause.json"
    written = json.loads(pause_file.read_text())
    assert {"until", "state", "why"} <= set(written)
    assert written["state"] == "quota"
    # One second after until the pause is over and its file is gone.
    assert quota.paused(until + 1) == {}
    assert not pause_file.exists()

    # No time in its words: a quota pause lasts one hour, a throttled one a minute.
    quota.pause("codex", "quota", "You have reached your usage limit.", now)
    quota.pause("kimi", "throttled", "429 Too Many Requests", now)
    # An until the caller knows wins over the words, whatever they say.
    quota.pause(
        "deepseek", "quota", "try again in 2 hours 14 minutes", now, until=now + 500
    )
    # A login pause lasts ten minutes and says the seat's need.
    need = "run `claude setup-token`; its token goes in ~/.config/rudnik/keys.env as CLAUDE_CODE_OAUTH_TOKEN"
    quota.pause("glm", "login", need, now)
    held = quota.paused(now)
    assert set(held) == {"codex", "kimi", "deepseek", "glm"}
    assert held["codex"][0] == pytest.approx(now + HOUR, abs=1)
    assert held["kimi"][0] == pytest.approx(now + 60, abs=1)
    assert held["deepseek"][0] == pytest.approx(now + 500, abs=1)
    assert held["glm"][0] == pytest.approx(now + 600, abs=1)
    assert held["glm"][1] == need
    assert quota.paused(now + HOUR + 1) == {}
    assert sorted(folder.glob("*.pause.json")) == []

    # What a probe measured is read back while younger than ten minutes; with no reading the seat is simply absent.
    quota.note("codex", 0.4, now + 3600, "window")
    fresh = quota.readings(now)
    assert "codex" in fresh
    assert _holds(fresh["codex"], 0.4), fresh["codex"]
    assert "claude" not in fresh
    assert quota.readings(now + 11 * 60) == {}
