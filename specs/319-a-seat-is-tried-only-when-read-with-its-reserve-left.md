# 319 — a seat is tried only when read with its reserve left, and the owner's own seat last

## What
`route.choices` (rudnik/route.py) is the one place that picks a seat for a job. It leaves out paused seats only. A
seat that the probe tick (rudnik/ticks/probe.py, specs 032 and 312) reads as under its reserve
(`route.DEFAULT_RESERVE`, 20 % of its window) is only sorted after the others. It is still tried whenever the seats
before it do not take the job, so the share kept for the owner's own sessions gets spent. A Claude seat whose usage
cannot be read is tried as if it had plenty left, and if its week is spent it runs on extra usage, which is paid. The
owner's rule is "seats: never paid credits" (1 Dec 2026). The older kit's seat choice (lib/core/seat.py `decide`) leaves
out both kinds and tries the owner's seat last. rudnik's config has no notion of the owner's own seat.

After this spec, four things change:
- **Under its reserve.** The new `route.under(share)` says whether a share is under the reserve. It rounds the share
  to six places first, because the parsers turn 80 % used into 0.19999999999999996 left, and a seat with exactly its
  reserve left is not under it. `route.choices`' sort by the reserve uses it too.
- **Paused under its reserve.** When the tick reads a window share (`unit` `window`) that `route.under` calls under,
  it pauses the seat. This is spec 312's spent-seat path with the bound raised from `left <= 0`. It pauses until
  `max(resets, read + quota.READING_LIFETIME)`, and with no reset for `quota.READING_LIFETIME`, so a Claude week read
  as spent with `resets_at: null` is out too. The why is `SPENT` at 0 or less and otherwise the new `LOW`, "the probe
  read its window as under its reserve". Only a share with its reset is noted, as before. A money reading (DeepSeek)
  is left as it was. This reverses spec 032's "steps behind" and spec 312's Out of scope "that stays", under the
  owner's rule above.
- **Unread.** When `probe.reading` gives None for a seat whose reader (`probe.reader_of`, spec 318) is one of the
  new `READ_FIRST = ("claude-usage",)`, the tick pauses the seat for `quota.READING_LIFETIME` (ten minutes). The why
  is the new `UNREAD`, "the probe could not read it". The pause ends with the time a reading would live, and the next
  tick reads the seat afresh.
- **The owner's own seat.** `route.choices` sorts a seat whose row has `owner = true` after every other seat, and
  still sorts by the reserve after that. The new config key is `owner` (a boolean) under `[seats.<name>]` in
  config.toml. `role.seats_here()` already merges `[seats.<name>]` over each seat's row (spec 032's `probe_url` gets
  there the same way), so rudnik/conf.py does not change.

All the exclusions are pauses, the existing state of spec 008. So `route.choices` leaves them out in every role,
`route.why_none` names them, the tick reads them no more while the pause lasts, and `quota.paused` ends them.

On main, tests/test_probe.py's `test_a_seat_under_its_reserve_steps_behind_after_a_tick` asserts the old order
(`["kimi", "codex"]`). That contract is the one this spec reverses. The test is in ## Files, and the diff below renames
it and replaces that assertion. Changing it is this spec's work, not a weakened test.

The change is exactly the diff below. It was tried on rudnik-core 2b390a79 (spec 318 landed).
- With the rudnik/ changes reverted, both locked walks fail:
  - `AssertionError: an unread Claude seat was not paused`
  - `AssertionError: a seat under its reserve was not paused`

  Both pass with the change.
- The walk also fails without the rounding (`a seat with its reserve exactly left was paused`). It fails as well
  when the no-reset path is left out (`a spent Claude week with no reset was not paused`).
- tests/test_probe*.py, test_route*.py, test_role*.py, test_quota*.py, test_loop*.py, test_seats_add.py,
  test_no_alerts_env.py, test_module_budget.py, test_privacy*.py and test_spec*.py pass (86 tests).
- ruff check and format are clean, and `tools/privacy.py` is clean on the files the diff touches.

The diff adds 25 counted rudnik lines, which
`tests/grants/319-a-seat-is-tried-only-when-read-with-its-reserve-left.txt` grants.

## Acceptance
- [x] tests/test_probe_reserve.py's new `test_an_unread_claude_seat_is_out_and_the_owners_seat_is_tried_last`
  passes.
  - Setup: Claude, Codex and Kimi are ready. Codex has `owner = true`. Codex's five hours are 80 % used, which reads
    as 20 % left (0.19999999999999996), and Kimi reads 80 % left. Claude's usage endpoint answers 503.
  - After one `probe_tick.tick`, `claude` is paused with why `UNREAD` until no later than ten minutes on. `codex`, at
    exactly its reserve, and `kimi` are not paused.
  - `route.choices` for build, review and plan leaves out `claude` and holds `kimi`. Its last seat is `codex`,
    though Codex ranks first in review.
  - A second tick does not ask Claude's endpoint again.
  - Past the pause's end, `quota.paused` holds no `claude`.
  - Then Claude's endpoint answers `{"seven_day": {"utilization": 100, "resets_at": null}}`. A tick past the pause
    reads it again and pauses `claude` with why `SPENT` for no more than ten minutes.
  - It fails at the base.
- [x] tests/test_probe.py's `test_a_seat_under_its_reserve_steps_behind_after_a_tick` is renamed
  `test_a_seat_under_its_reserve_is_out_until_its_window_resets_after_a_tick` and passes.
  - After one tick, Codex at 10 % left is paused until that window's reset with why `LOW`, and Kimi at 80 % is not.
  - `route.choices("review", ...)` gives `kimi` first and no `codex`.
  - The second tick within ten minutes still starts no reader.
  - It fails at the base.
- [x] tests/test_probe.py's spent-seat walks (spec 312) and tests/test_probe_claude.py (spec 318) pass unchanged.
  test_route*.py, test_role*.py, test_quota*.py, test_loop*.py and test_module_budget.py with this spec's grant pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the readings the probe gives, in the walks from tests/test_probe.py's fake `codex` and local endpoint, and
  `[seats.<name>] owner = true` in config.toml.

## Files
- rudnik/route.py
- rudnik/ticks/probe.py
- tests/test_probe.py
- tests/test_probe_reserve.py
- tests/grants/319-a-seat-is-tried-only-when-read-with-its-reserve-left.txt

## Depends on
- 318-a-claude-seats-usage-is-read-like-the-others

## Out of scope
- A reserve of each seat's own (the older kit's `SEAT_RESERVE_<S>`: 30 % for the owner's seat, 5 % for the others).
  The one `route.DEFAULT_RESERVE` holds for every seat.
- Judging the reserve on the week only, as the older kit does. A Codex five-hour window under 20 % pauses the seat until
  that window resets.
- Choosing, of the able seats, the one whose week resets first (the older kit's `decide`). The role's ranks still order
  the seats.
- Leaving out a Codex, Kimi or DeepSeek seat that cannot be read. Those stay unknown and in, as spec 032 says. Codex
  at 100 % does not refuse, so this matters, but the walks' fake `codex` reads nothing and would need its own change.
- Pausing a DeepSeek account its vendor calls unavailable (a money reading of 0).
- The time before the first tick reads a Claude seat. A job taken in that time may still use it.
- A 429 `Retry-After` from the usage endpoint. It is unread, and the seat is out for ten minutes.
- `rudnik seats` showing `owner`, and docs/design/product.md (step 5 of its routing still says "steps behind").

## Exactly
```diff
diff --git i/rudnik/route.py w/rudnik/route.py
index 505d466..0fa102d 100644
--- i/rudnik/route.py
+++ w/rudnik/route.py
@@ -131,8 +131,20 @@ def choices(
             continue
         seat = seats[name]
         picked.append(Choice(name, model(role, name, seat), _family(seat)))
-    low = {name for name, share in left.items() if share < reserve}
-    return sorted(picked, key=lambda choice: choice.seat in low)
+    low = {name for name, share in left.items() if under(share, reserve)}
+    # The owner's own seat (`[seats.<name>] owner = true`) is tried last (spec 319).
+    return sorted(
+        picked,
+        key=lambda choice: (
+            seats[choice.seat].get("owner") is True,
+            choice.seat in low,
+        ),
+    )
+
+
+def under(share: float, reserve: float = DEFAULT_RESERVE) -> bool:
+    """A share under the reserve; rounded, for 80 % used reads as 0.19999999999999996 left (spec 319)."""
+    return round(share, 6) < reserve
 
 
 def _families(seats: Seats) -> set[str]:
diff --git i/rudnik/ticks/probe.py w/rudnik/ticks/probe.py
index 7917d89..e0f211a 100644
--- i/rudnik/ticks/probe.py
+++ w/rudnik/ticks/probe.py
@@ -4,13 +4,20 @@ Only a window share with its reset is kept: a balance or an unknown is not, for
 A window read as spent pauses its seat until that window resets (spec 312): a spent Codex plan runs on bought credits,
 and a seat merely sorted last would still be tried when it is the only one left. The pause lasts at least as long as
 the reading, so a reset already past, or one that comes sooner, never leaves the seat unpaused and unread.
+A window under the reserve pauses its seat the same way, one with no reset while its reading would live, and a Claude
+seat the probe cannot read is paused while a reading would live: spent, it would run on extra usage, which is paid
+(spec 319).
 """
 
 import time
 
-from rudnik import probe, quota, role
+from rudnik import probe, quota, role, route
 
 SPENT = "the probe read its window as spent"
+LOW = "the probe read its window as under its reserve"
+UNREAD = "the probe could not read it"
+# The readers whose seat is out until it is read (spec 319).
+READ_FIRST = ("claude-usage",)
 
 
 def tick(_project: str) -> None:
@@ -23,11 +30,17 @@ def tick(_project: str) -> None:
             continue
         got = probe.reading(seat, row)
         if got is None:
+            if (probe.reader_of(seat, row) or {}).get("reader") in READ_FIRST:
+                read = time.time()
+                until = read + quota.READING_LIFETIME
+                quota.pause(seat, "quota", UNREAD, read, until=until)
             continue
         left, resets = got["left"], got["resets"]
-        if left is not None and resets is not None:
+        if left is None or got["unit"] != "window":
+            continue
+        if resets is not None:
             quota.note(seat, left, resets, "window")
-            if left <= 0:
-                read = time.time()  # after the note: the pause outlives the reading, however long the probe took
-                until = max(resets, read + quota.READING_LIFETIME)
-                quota.pause(seat, "quota", SPENT, read, until=until)
+        if route.under(left):
+            read = time.time()  # after the note: the pause outlives the reading, however long the probe took
+            until = max(resets or 0.0, read + quota.READING_LIFETIME)
+            quota.pause(seat, "quota", SPENT if left <= 0 else LOW, read, until=until)
diff --git i/tests/grants/319-a-seat-is-tried-only-when-read-with-its-reserve-left.txt w/tests/grants/319-a-seat-is-tried-only-when-read-with-its-reserve-left.txt
new file mode 100644
index 0000000..1aa8398
--- /dev/null
+++ w/tests/grants/319-a-seat-is-tried-only-when-read-with-its-reserve-left.txt
@@ -0,0 +1 @@
+rudnik +25 a seat is tried only when read with its reserve left, the owner's seat last
diff --git i/tests/test_probe.py w/tests/test_probe.py
index f0f14e1..cbc92fc 100644
--- i/tests/test_probe.py
+++ w/tests/test_probe.py
@@ -446,7 +446,7 @@ def test_a_reading_comes_from_the_vendors_own_cli_or_api_and_a_failure_is_unknow
     _secrets_absent([printed.out, printed.err, caplog.text], keys, "a log")
 
 
-def test_a_seat_under_its_reserve_steps_behind_after_a_tick(
+def test_a_seat_under_its_reserve_is_out_until_its_window_resets_after_a_tick(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
     assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
@@ -487,12 +487,17 @@ def test_a_seat_under_its_reserve_steps_behind_after_a_tick(
         assert kept.resets == codex_resets[0]
         assert kept.unit == "window"
 
-        # Routing built from it puts the seat under its reserve behind Kimi.
+        # Under its reserve, the seat is paused until that window resets and routing leaves it out (spec 319).
+        held = quota.paused(stamp)
+        assert "codex" in held, "a seat under its reserve was not paused"
+        assert held["codex"] == (codex_resets[0], probe_tick.LOW), held
+        assert "kimi" not in held, held
         left = {name: reading.left for name, reading in readings.items()}
         picked = route.choices(
-            "review", role.seats_here(), ranks, paused=quota.paused(stamp), left=left
+            "review", role.seats_here(), ranks, paused=held, left=left
         )
-        assert [choice.seat for choice in picked][:2] == ["kimi", "codex"], picked
+        assert [choice.seat for choice in picked][:1] == ["kimi"], picked
+        assert "codex" not in [choice.seat for choice in picked], picked
 
         # A second tick within ten minutes starts no reader.
         probe_tick.tick("demo")
diff --git i/tests/test_probe_reserve.py w/tests/test_probe_reserve.py
new file mode 100644
index 0000000..caad8ef
--- /dev/null
+++ w/tests/test_probe_reserve.py
@@ -0,0 +1,110 @@
+"""A seat is tried only when read with its reserve left, and the owner's own seat last (spec 319).
+
+The kit's home, the fake `codex`, the fake `claude` and the local endpoint are tests/test_probe.py's `Box`; the walk
+unsets `RUDNIK_NO_CLAUDE_USAGE`, which the kit's home sets, and points Claude's reader at an endpoint that answers no
+reading, then a spent week with no reset."""
+
+import json
+import sys
+import time
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_probe import (  # pyright: ignore[reportImplicitRelativeImport]
+    CLAUDE_TOKEN,
+    DAY,
+    HOUR,
+    KIMI_KEY,
+    KIMI_PATH,
+    Box,
+    _all_exited,  # pyright: ignore[reportPrivateUsage]
+    _codex_limits,  # pyright: ignore[reportPrivateUsage]
+    _kimi_usages,  # pyright: ignore[reportPrivateUsage]
+)
+
+from rudnik import quota, role, route
+from rudnik.ticks import probe as probe_tick
+
+
+def test_an_unread_claude_seat_is_out_and_the_owners_seat_is_tried_last(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    box = Box(
+        tmp_path,
+        monkeypatch,
+        keys={"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN, "KIMI_API_KEY": KIMI_KEY},
+    )
+    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
+    web = box.endpoints
+    try:
+        # Codex, first in review, is the owner's own seat; Claude's usage endpoint answers no reading.
+        box.config(
+            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/usage'))}\n\n"
+            f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n\n"
+            "[seats.codex]\nowner = true\n"
+        )
+        now = int(time.time())
+        # Codex's five hours 80 % used: 20 % left, its reserve exactly, which is not under it.
+        box.codex(limits=_codex_limits(80, 50, (now + HOUR, now + 3 * DAY)))
+        web.answers[KIMI_PATH] = (
+            200,
+            _kimi_usages(20, 10, (now + 4 * DAY, now + 2 * HOUR)),
+        )
+        web.answers["/usage"] = (503, b'{"error": "overloaded"}')
+        ready = {
+            n for n, row in role.seats_here().items() if row.get("state") == "ready"
+        }
+        assert {"claude", "codex", "kimi"} <= ready, ready
+
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        assert len(web.seen("/usage")) == 1, "the tick did not ask Claude's usage once"
+        stamp = time.time()
+        held = quota.paused(stamp)
+        # Unread, Claude is out while a reading would live; read, Codex and Kimi are not.
+        assert "claude" in held, "an unread Claude seat was not paused"
+        until, why = held["claude"]
+        assert why == probe_tick.UNREAD, held
+        assert stamp < until <= stamp + quota.READING_LIFETIME, held
+        assert "codex" not in held, "a seat with its reserve exactly left was paused"
+        assert "kimi" not in held, held
+
+        seats = role.seats_here()
+        left = {name: kept.left for name, kept in quota.readings(stamp).items()}
+        ranks = route.load_ranks()
+        for job in ("build", "review", "plan"):
+            picked = [
+                choice.seat
+                for choice in route.choices(job, seats, ranks, paused=held, left=left)
+            ]
+            assert "claude" not in picked, (job, picked)
+            # The owner's seat comes after every other seat that takes the job.
+            assert picked[-1:] == ["codex"] and "kimi" in picked, (job, picked)
+
+        # Paused, the unread seat is not asked again by the next tick.
+        probe_tick.tick("demo")
+        assert len(web.seen("/usage")) == 1, "a paused seat was read again"
+        # Its pause ends with the reading's life.
+        assert "claude" not in quota.paused(until + 1)
+
+        # Past it, Claude reads a spent week with no reset: out again while that reading would live.
+        web.answers["/usage"] = (
+            200,
+            json.dumps({"seven_day": {"utilization": 100, "resets_at": None}}).encode(),
+        )
+        later = until + 1
+        monkeypatch.setattr(time, "time", lambda: later)
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        assert len(web.seen("/usage")) == 2, "the tick did not read Claude again"
+        spent = quota.paused(later).get("claude")
+        assert spent is not None, "a spent Claude week with no reset was not paused"
+        assert spent[1] == probe_tick.SPENT, spent
+        assert later < spent[0] <= later + quota.READING_LIFETIME, spent
+    finally:
+        web.close()
```
