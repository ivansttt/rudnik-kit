"""A clock-time reset means that wall-clock time, across a daylight-saving change too, with the local zone or a named one."""

import os
import time
from collections.abc import Iterator
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from rudnik import quota

NEW_YORK = ZoneInfo("America/New_York")


@pytest.fixture
def new_york_local() -> Iterator[None]:
    """The process's local zone is New York, which springs forward on 8 Mar 2026 and falls back on 1 Nov 2026."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    yield
    if before is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = before
    time.tzset()


def _at(*moment: int) -> float:
    return datetime(*moment, tzinfo=NEW_YORK).timestamp()


@pytest.mark.parametrize(
    ("now", "reset"),
    [
        # 22 hours: the clocks spring forward overnight
        (_at(2026, 3, 7, 16), _at(2026, 3, 8, 15)),
        # 24 hours: they fall back overnight
        (_at(2026, 10, 31, 16), _at(2026, 11, 1, 15)),
        # the same day, the change between now and the reset
        (_at(2026, 3, 8, 1), _at(2026, 3, 8, 15)),
    ],
)
@pytest.mark.usefixtures("new_york_local")
def test_a_clock_reset_keeps_its_wall_time_across_a_daylight_saving_change(
    now: float, reset: float
) -> None:
    assert quota.reset_in("Usage limit reached, resets at 3pm", now) == pytest.approx(
        reset - now
    )
    assert quota.reset_in("resets 3pm (America/New_York)", now) == pytest.approx(
        reset - now
    )
