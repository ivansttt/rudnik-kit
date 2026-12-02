"""A seat is tried only when read with its reserve left, and the owner's own seat last (spec 319).

The kit's home, the fake `codex`, the fake `claude` and the local endpoint are tests/test_probe.py's `Box`; the walk
unsets `RUDNIK_NO_CLAUDE_USAGE`, which the kit's home sets, and points Claude's reader at an endpoint that answers no
reading, then a spent week with no reset. A 429 is answered with a Retry-After in seconds or as an HTTP date (spec 348)."""

import json
import sys
import time
from email.utils import formatdate
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_probe import (  # pyright: ignore[reportImplicitRelativeImport]
    CLAUDE_TOKEN,
    DAY,
    HOUR,
    KIMI_KEY,
    KIMI_PATH,
    Box,
    _all_exited,  # pyright: ignore[reportPrivateUsage]
    _codex_limits,  # pyright: ignore[reportPrivateUsage]
    _kimi_usages,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import quota, role, route
from rudnik.ticks import probe as probe_tick


def test_an_unread_claude_seat_is_out_and_the_owners_seat_is_tried_last(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(
        tmp_path,
        monkeypatch,
        keys={"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN, "KIMI_API_KEY": KIMI_KEY},
    )
    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
    web = box.endpoints
    try:
        # Codex, first in review, is the owner's own seat; Claude's usage endpoint answers no reading.
        box.config(
            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/usage'))}\n\n"
            f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n\n"
            "[seats.codex]\nowner = true\n"
        )
        now = int(time.time())
        # Codex's five hours 80 % used: 20 % left, its reserve exactly, which is not under it.
        box.codex(limits=_codex_limits(80, 50, (now + HOUR, now + 3 * DAY)))
        web.answers[KIMI_PATH] = (
            200,
            _kimi_usages(20, 10, (now + 4 * DAY, now + 2 * HOUR)),
        )
        web.answers["/usage"] = (503, b'{"error": "overloaded"}')
        ready = {
            n for n, row in role.seats_here().items() if row.get("state") == "ready"
        }
        assert {"claude", "codex", "kimi"} <= ready, ready

        probe_tick.tick("demo")
        _all_exited(box.servers())
        assert len(web.seen("/usage")) == 1, "the tick did not ask Claude's usage once"
        stamp = time.time()
        held = quota.paused(stamp)
        # Unread, Claude is out while a reading would live; read, Codex and Kimi are not.
        assert "claude" in held, "an unread Claude seat was not paused"
        until, why = held["claude"]
        assert why == probe_tick.UNREAD, held
        assert stamp < until <= stamp + quota.READING_LIFETIME, held
        assert "codex" not in held, "a seat with its reserve exactly left was paused"
        assert "kimi" not in held, held

        seats = role.seats_here()
        left = {name: kept.left for name, kept in quota.readings(stamp).items()}
        ranks = route.load_ranks()
        for job in ("build", "review", "plan"):
            picked = [
                choice.seat
                for choice in route.choices(job, seats, ranks, paused=held, left=left)
            ]
            assert "claude" not in picked, (job, picked)
            # The owner's seat comes after every other seat that takes the job.
            assert picked[-1:] == ["codex"] and "kimi" in picked, (job, picked)

        # Paused, the unread seat is not asked again by the next tick.
        probe_tick.tick("demo")
        assert len(web.seen("/usage")) == 1, "a paused seat was read again"
        # Its pause ends with the reading's life.
        assert "claude" not in quota.paused(until + 1)

        # Past it, Claude reads a spent week with no reset: out again while that reading would live.
        web.answers["/usage"] = (
            200,
            json.dumps({"seven_day": {"utilization": 100, "resets_at": None}}).encode(),
        )
        later = until + 1
        monkeypatch.setattr(time, "time", lambda: later)
        probe_tick.tick("demo")
        _all_exited(box.servers())
        assert len(web.seen("/usage")) == 2, "the tick did not read Claude again"
        spent = quota.paused(later).get("claude")
        assert spent is not None, "a spent Claude week with no reset was not paused"
        assert spent[1] == probe_tick.SPENT, spent
        assert later < spent[0] <= later + quota.READING_LIFETIME, spent
    finally:
        web.close()


def test_a_429_holds_its_seat_until_its_retry_after_and_no_endpoint_is_asked_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(
        tmp_path,
        monkeypatch,
        keys={"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN, "KIMI_API_KEY": KIMI_KEY},
    )
    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
    throttled = "its endpoint answered 429 until its Retry-After"
    web = box.endpoints
    try:
        box.config(
            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/usage'))}\n\n"
            f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n"
        )
        now = int(time.time())
        clock = [float(now)]
        monkeypatch.setattr(time, "time", lambda: clock[0])
        box.codex(limits=_codex_limits(10, 10, (now + HOUR, now + 3 * DAY)))
        limited = b'{"type": "error", "error": {"type": "rate_limit_error"}}'
        # Claude's message answers 429 for half an hour, in seconds; Kimi's usages for two hours, as an HTTP date.
        web.answers["/v1/messages"] = (429, limited)
        web.headers["/v1/messages"] = {"Retry-After": "1800"}
        web.answers["/usage"] = (
            200,
            json.dumps({"seven_day": {"utilization": 10, "resets_at": None}}).encode(),
        )
        web.answers[KIMI_PATH] = (429, limited)
        web.headers[KIMI_PATH] = {
            "Retry-After": formatdate(now + 2 * HOUR, usegmt=True)
        }

        probe_tick.tick("demo")
        _all_exited(box.servers())
        held = quota.pauses(clock[0])
        assert held.get("claude") == (now + 1800, "throttled", throttled), held
        assert held.get("kimi") == (
            now + 2 * HOUR,
            "throttled",
            throttled,
        ), held
        assert "codex" not in held, held
        assert web.seen("/usage") == [], "the usage endpoint was asked after a 429"
        asked = (len(web.seen("/v1/messages")), len(web.seen(KIMI_PATH)))
        assert asked == (1, 1), asked

        # Past a reading's life, before either Retry-After, a tick asks neither seat's endpoint.
        clock[0] = now + quota.READING_LIFETIME + 60
        probe_tick.tick("demo")
        _all_exited(box.servers())
        assert (len(web.seen("/v1/messages")), len(web.seen(KIMI_PATH))) == asked
        assert web.seen("/usage") == []

        # Past it, a 429 with no Retry-After is unread as before: Claude is out while a reading would live.
        web.headers["/v1/messages"] = {}
        web.answers["/usage"] = (429, limited)
        clock[0] = now + 1800 + 1
        probe_tick.tick("demo")
        _all_exited(box.servers())
        assert len(web.seen("/v1/messages")) == 2, "Claude was not asked again"
        assert len(web.seen("/usage")) == 1, "the usage endpoint was not asked"
        unread = quota.pauses(clock[0]).get("claude")
        assert unread is not None and unread[2] == probe_tick.UNREAD, unread
        assert unread[0] == clock[0] + quota.READING_LIFETIME, unread
    finally:
        web.close()


def test_an_asctime_retry_after_is_read_as_gmt_whatever_the_hosts_zone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
    web = box.endpoints
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
        now = int(time.time())
        monkeypatch.setattr(time, "time", lambda: float(now))
        box.codex(limits=_codex_limits(10, 10, (now + HOUR, now + 3 * DAY)))
        web.answers[KIMI_PATH] = (429, b'{"error": "rate limited"}')
        # asctime, the third HTTP-date form, names no zone: it is GMT (RFC 9110).
        asctime = time.strftime("%a %b %d %H:%M:%S %Y", time.gmtime(now + 2 * HOUR))
        web.headers[KIMI_PATH] = {"Retry-After": asctime}

        probe_tick.tick("demo")
        _all_exited(box.servers())
        held = quota.pauses(float(now)).get("kimi")
        assert held is not None, held
        assert held[0] == now + 2 * HOUR, held
    finally:
        web.close()
        monkeypatch.undo()
        time.tzset()
