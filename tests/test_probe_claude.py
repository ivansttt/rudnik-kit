"""A Claude seat's usage is read like the others' (spec 318).

The kit's home, the fake `claude` and the local endpoint are tests/test_probe.py's `Box`; the kit's home sets
`RUDNIK_NO_CLAUDE_USAGE` for every walk, so this walk unsets it and points each seat's `probe_url` at the local
endpoint. The answers are the usage endpoint's two shapes: `limits` with a `weekly_all` week, and the older
`seven_day` with its `utilization`."""

import json
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_probe import (  # pyright: ignore[reportImplicitRelativeImport]
    CLAUDE_STORE,
    CLAUDE_TOKEN,
    DAY,
    Box,
    _iso,
)

from rudnik import probe, quota, role, route
from rudnik.ticks import probe as probe_tick

SECOND_TOKEN = "sekrit-claude-second-token"


def test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(
        tmp_path,
        monkeypatch,
        keys={
            "CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN,
            "CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2": SECOND_TOKEN,
        },
    )
    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE", raising=False)
    web = box.endpoints
    try:
        # A second seat of the vendor, as `rudnik seat add claude claude-2` writes it.
        box.config(
            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/a'))}\n\n"
            f"[seats.claude-2]\nprobe_url = {json.dumps(web.url('/b'))}\n\n"
            '[vendors.claude-2]\nfamily = "anthropic"\nwrites = true\nseat_of = "claude"\n'
            'command = ["claude", "-p", "--model", "{model}"]\n'
            'env = { CLAUDE_CODE_OAUTH_TOKEN = "{key}" }\n\n'
            '[vendors.claude-2.login]\nkind = "key"\nname = "CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2"\n'
            'make = "claude setup-token"\n'
        )
        now = int(time.time())
        week = now + 3 * DAY
        # The seat's week 70 % used (a per-model week beside it is not the week); the second seat's week spent, its
        # reset in epoch seconds.
        a = {"limits": [{"kind": "weekly_all", "percent": 70, "resets_at": _iso(week)}]}
        a["limits"].append({"kind": "weekly_fable", "percent": 99})
        b = {"seven_day": {"utilization": 100.0, "resets_at": str(week + DAY)}}
        web.answers["/a"] = (200, json.dumps(a).encode())
        web.answers["/b"] = (200, json.dumps(b).encode())
        ready = {
            n for n, row in role.seats_here().items() if row.get("state") == "ready"
        }
        assert {"claude", "claude-2"} <= ready, ready

        got = probe.left("claude")
        assert got is not None, "a Claude seat's usage gave no reading"
        assert got["left"] == pytest.approx(0.3) and got["resets"] == week, got
        assert got["unit"] == "window", got
        (asked,) = web.seen("/a")
        headers = asked["headers"]
        assert isinstance(headers, dict) and asked["method"] == "GET", asked
        assert headers.get("authorization") == f"Bearer {CLAUDE_TOKEN}", headers
        assert headers.get("anthropic-beta") == "oauth-2025-04-20", headers
        assert box.calls("claude") == [], "the claude CLI was run for a reading"

        # One tick keeps the first seat's week and pauses the second, spent, until its week resets.
        probe_tick.tick("demo")
        stamp = time.time()
        assert quota.readings(stamp)["claude"].left == pytest.approx(0.3)
        held = quota.paused(stamp)
        assert held.get("claude-2", (0.0,))[0] == week + DAY, held
        assert "claude" not in held, held
        (second,) = web.seen("/b")
        assert second["headers"].get("authorization") == f"Bearer {SECOND_TOKEN}"  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        # The second seat reads by its own name as well, not only through the tick.
        alone = probe.left("claude-2")
        assert alone is not None and alone["left"] == pytest.approx(0.0), alone
        assert alone["resets"] == week + DAY, alone
        picked = route.choices(
            "build", role.seats_here(), route.load_ranks(), paused=held
        )
        assert "claude-2" not in [choice.seat for choice in picked], picked

        # An answer off its shape is unknown.
        web.answers["/a"] = (200, b'{"limits": [{"kind": "weekly_all"}]}')
        assert probe.left("claude") is None

        # Spec 344: the windows come first from a 1-token message's rate-limit headers, on probe_url's host. Its 5h,
        # 90 % used, is the least left, and the usage endpoint is not asked.
        unified = "anthropic-ratelimit-unified-"
        web.answers["/v1/messages"] = (200, b'{"type": "message"}')
        web.headers["/v1/messages"] = {
            f"{unified}7d-utilization": "0.07",
            f"{unified}7d-reset": str(week),
            f"{unified}5h-utilization": "0.9",
            f"{unified}5h-reset": str(now + 3600),
        }
        usage_asks = len(web.seen("/a"))
        got = probe.left("claude")
        assert got is not None and got["left"] == pytest.approx(0.1), got
        assert got["resets"] == now + 3600 and got["unit"] == "window", got
        assert len(web.seen("/a")) == usage_asks, "the usage endpoint was asked too"
        message = web.seen("/v1/messages")[-1]
        sent = message["headers"]
        assert isinstance(sent, dict) and message["method"] == "POST", message
        assert sent.get("authorization") == f"Bearer {CLAUDE_TOKEN}", sent
        assert sent.get("anthropic-version") == "2023-06-01", sent
        assert json.loads(str(message["body"]))["max_tokens"] == 1, message
        # The usage endpoint rate-limited, as on a box with a setup-token: the week alone, from the headers, is read.
        web.answers["/a"] = (
            429,
            b'{"type": "error", "error": {"type": "rate_limit_error"}}',
        )
        web.headers["/v1/messages"] = {
            f"{unified}7d-utilization": "0.07",
            f"{unified}7d-reset": str(week),
        }
        got = probe.left("claude")
        assert got is not None and got["left"] == pytest.approx(0.93), got
        assert got["resets"] == week, got
        # A window with no reset is no reading, for the probe tick keeps only a window with its reset and would send
        # a message every tick: the usage endpoint is asked, and its 429 leaves the seat unread.
        web.headers["/v1/messages"] = {f"{unified}7d-utilization": "0.07"}
        usage_asks = len(web.seen("/a"))
        assert probe.left("claude") is None
        assert len(web.seen("/a")) == usage_asks + 1, "the usage endpoint was not asked"
    finally:
        web.close()
    assert all(CLAUDE_STORE not in json.dumps(request) for request in web.heard), (
        "the CLI's own login store was sent"
    )
