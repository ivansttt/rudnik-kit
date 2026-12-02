# 347 — a Codex seat the probe cannot read is held like a Claude seat

## What
A Codex seat is read today: rudnik/probe.py `READERS["codex"]` is the `codex-app-server` reader, `reading` asks the
host's `codex app-server` for `account/rateLimits/read` (`appserver.ask`, `APP_SERVER_SECONDS`), and `_codex` reads
`rateLimits`' `primary` and `secondary` windows (`usedPercent`, `resetsAt` epoch seconds) into one reading with `_least`.
Measured on a box with codex-cli 0.172.0 and a signed-in plan: the read answers in 0.6 s with `rateLimits.primary`
`{usedPercent, windowDurationMins: 10080, resetsAt}` and `secondary` null, and `probe.reading` gives that window's share
and reset; a plan with a five-hour window names it in `primary` and the week in `secondary`, both read. rudnik/ticks/probe.py
then keeps the window (`quota.note`) and pauses a seat read as spent or under its reserve until its reset (specs 312,
319). A `rudnik seat add` second seat cannot be a Codex seat (its login is a file; plugins/workers refuses it), so the
one Codex seat is the one named `codex`, and `reader_of` finds its row.

The gap is the seat the probe cannot read. rudnik/ticks/probe.py pauses an unread seat only when its reader is in
`READ_FIRST`, which is `("claude-usage",)`. A Codex seat whose app-server does not start, errs, is silent past
`APP_SERVER_SECONDS` or answers no window gets `None` from `probe.reading`, is not paused and stays routable: it is tried
with no reading at all, though a spent Codex plan runs on bought credits (the tick's own docstring, spec 312). So the
probe never holds a Codex seat by its usage unless it reads it.

After this spec `READ_FIRST` is `("claude-usage", "codex-app-server")`: an unread Codex seat is paused exactly as an
unread Claude seat is (spec 319): state `quota`, why `UNREAD` ("the probe could not read it"), until the read's time plus
`quota.READING_LIFETIME`; the next tick past it reads it again. The kit's own walks set `probe.NO_CLAUDE_USAGE`
(tests/conftest.py, tests/kit.py) and run a fake `codex` with no app-server (tests/test_loop.py, test_beat.py,
test_plan_tick.py, test_unfinished_stops.py); under that variable an unread Codex seat is not held, as an unread Claude
seat has no reader there, so those walks keep a Codex builder. A box with no `codex` on PATH has no Codex seat
(`seats.found` lists none), so the tick starts no app-server and pauses nothing for it, and doctor prints no
`seat-codex` line, which is not a miss; a `codex` that is not signed in is a `needs` seat, which the tick skips and doctor
passes as "not set up, routing skips it". Doctor and health are unchanged: an unread Codex seat's line reads
`paused until <utc> (the probe could not read it)`, as an unread Claude seat's does.

The change adds 4 lines under rudnik/, granted by `tests/grants/347-a-codex-seat-is-held-until-it-is-read.txt`.

The change is exactly the diff below (tried on rudnik-core 3c11e697: tests/test_probe.py's
`test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets` fails at the base with
`AssertionError: a Codex seat the probe could not read was not paused` and passes with the change; tests/test_probe.py,
test_probe_reserve.py, test_probe_claude.py, test_module_budget.py, test_loop*.py, test_beat.py, test_plan_tick.py,
test_unfinished_stops.py, test_seats*.py, test_role*.py, test_route*.py, test_doctor*.py and test_login*.py pass; ruff
check and format clean).

## Acceptance
- [x] tests/test_probe.py's `test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets`, grown at its end:
  with `RUDNIK_NO_CLAUDE_USAGE` unset and the clock past Codex's first reset, the fake app-server answers a snapshot with
  no window; one tick starts the app-server once more and `quota.paused` holds codex with why `probe_tick.UNREAD`, until
  after the tick's time and no later than `quota.READING_LIFETIME` after it. Then, with the fake `codex` removed from
  the kit's bin and the clock past that pause, `role.seats_here()` has no codex, a tick starts no app-server and
  `quota.paused` holds no codex. It fails at the base.
- [x] tests/test_probe.py, tests/test_probe_reserve.py, tests/test_probe_claude.py, tests/test_loop.py,
  tests/test_beat.py, tests/test_plan_tick.py, tests/test_unfinished_stops.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the host's `codex app-server` answer to `account/rateLimits/read`, from tests/test_probe.py's fake `codex`
  (`Box.codex(limits=...)`); a box with no `codex` on PATH.

## Files
- rudnik/ticks/probe.py
- tests/test_probe.py
- tests/grants/347-a-codex-seat-is-held-until-it-is-read.txt

## Depends on

## Out of scope
- The answer's other fields: `ordinaryUsageAllowed` (false when the plan's included usage is not allowed),
  `rateLimitReachedType`, `rateLimitsByLimitId` (per-model buckets) and `credits`. A snapshot with both windows null is
  unread and held; a plan that answers no window at all would be held while unread, tick after tick.
- A literal "no codex seat" line in doctor or health: a box with no `codex` simply lists no Codex seat.
- A second Codex seat with a login home of its own (plugins/workers `seat add` refuses a file login).
- Holding a 429 for its Retry-After (spec 348).

## Exactly
```diff
diff --git i/rudnik/ticks/probe.py w/rudnik/ticks/probe.py
index e0f211a3..9283347b 100644
--- i/rudnik/ticks/probe.py
+++ w/rudnik/ticks/probe.py
@@ -6,9 +6,10 @@ and a seat merely sorted last would still be tried when it is the only one left.
 the reading, so a reset already past, or one that comes sooner, never leaves the seat unpaused and unread.
 A window under the reserve pauses its seat the same way, one with no reset while its reading would live, and a Claude
 seat the probe cannot read is paused while a reading would live: spent, it would run on extra usage, which is paid
-(spec 319).
+(spec 319). So is a Codex seat whose app-server gives no reading, for a spent plan runs on bought credits (spec 347).
 """
 
+import os
 import time
 
 from rudnik import probe, quota, role, route
@@ -16,8 +17,9 @@ from rudnik import probe, quota, role, route
 SPENT = "the probe read its window as spent"
 LOW = "the probe read its window as under its reserve"
 UNREAD = "the probe could not read it"
-# The readers whose seat is out until it is read (spec 319).
-READ_FIRST = ("claude-usage",)
+# The readers whose seat is out until it is read (specs 319, 347). The kit's own walks, which set probe.NO_CLAUDE_USAGE,
+# run a `codex` with no app-server, so there an unread Codex seat is not held.
+READ_FIRST = ("claude-usage", "codex-app-server")
 
 
 def tick(_project: str) -> None:
@@ -30,7 +32,9 @@ def tick(_project: str) -> None:
             continue
         got = probe.reading(seat, row)
         if got is None:
-            if (probe.reader_of(seat, row) or {}).get("reader") in READ_FIRST:
+            reader = (probe.reader_of(seat, row) or {}).get("reader")
+            walk = reader == READ_FIRST[1] and os.environ.get(probe.NO_CLAUDE_USAGE)
+            if reader in READ_FIRST and not walk:
                 read = time.time()
                 until = read + quota.READING_LIFETIME
                 quota.pause(seat, "quota", UNREAD, read, until=until)
diff --git i/tests/grants/347-a-codex-seat-is-held-until-it-is-read.txt w/tests/grants/347-a-codex-seat-is-held-until-it-is-read.txt
new file mode 100644
index 00000000..d7bc3bf0
--- /dev/null
+++ w/tests/grants/347-a-codex-seat-is-held-until-it-is-read.txt
@@ -0,0 +1 @@
+rudnik +4 a Codex seat the probe cannot read is held like an unread Claude seat
diff --git i/tests/test_probe.py w/tests/test_probe.py
index 73632845..4314b082 100644
--- i/tests/test_probe.py
+++ w/tests/test_probe.py
@@ -554,6 +554,31 @@ def test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets(
 
         # A seat with some left is noted and not paused (unchanged).
         assert quota.readings(stamp)["kimi"].left == pytest.approx(0.8)
+
+        # Past it, the app-server gives no window: unread, Codex is out while a reading would live (spec 347). The kit's
+        # home sets RUDNIK_NO_CLAUDE_USAGE, under which no Codex seat is held unread; this box has no Claude token.
+        monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
+        box.codex(limits={})
+        later = codex_resets[0] + 1
+        monkeypatch.setattr(time, "time", lambda: later)
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        assert len(box.servers()) == 2, "the tick did not ask Codex's app-server"
+        unread = quota.paused(later).get("codex")
+        assert unread is not None, (
+            "a Codex seat the probe could not read was not paused"
+        )
+        assert unread[1] == probe_tick.UNREAD, unread
+        assert later < unread[0] <= later + quota.READING_LIFETIME, unread
+
+        # A box with no `codex` has no Codex seat: a tick starts and pauses nothing for it.
+        (box.tmp / "bin" / "codex").unlink()
+        gone = unread[0] + 1
+        monkeypatch.setattr(time, "time", lambda: gone)
+        assert "codex" not in role.seats_here()
+        probe_tick.tick("demo")
+        assert len(box.servers()) == 2, "a box with no codex started its app-server"
+        assert "codex" not in quota.paused(gone), "a box with no codex paused it"
     finally:
         web.close()
 
```
