# A seat the probe reads as spent is paused until its window resets

## What
The probe tick (rudnik/ticks/probe.py, spec 032) keeps each seat's window share in `quota.note`. `route.choices` then
sorts a seat under its reserve after the others, but it still returns that seat. A seat whose window is spent
(`left` 0) is still tried whenever no other seat takes the job. Codex at 100 % of its window does not refuse: it runs on
the account's bought credits (the older kit's fleet-limits `openai_credits`, owner 6 Oct 2026). So a box whose only other
writer is a spent Codex spends money, which the owner forbids ("seats: never paid credits", 1 Dec 2026).

After this spec, when a tick reads a window share of 0 or less with a reset time, the seat is paused:
`quota.pause(seat, "quota", SPENT, now, until=max(resets, now + quota.READING_LIFETIME))`. `SPENT` is a module
constant, `"the probe read its window as spent"`. A paused seat is the existing state of spec 008. `route.choices`
already leaves it out in every role, the tick reads it no more while the pause lasts, and the pause ends by
`quota.paused`. A seat with some share left is noted as today and not paused. A reading with no reset, such as
DeepSeek's balance, is not kept and does not pause, as today.

Two edges are decided here:
- Several windows spent at once (Codex at 100 % in both its five hours and its week): `probe._least` today breaks a
  tie by input order and so names the five-hour reset while the week is still spent. After this spec, of windows with
  equally little left (compared clamped to 0..1), the one that resets last counts, so the pause runs to the last
  spent window's reset.
- A spent reading whose reset has already passed, or comes within ten minutes: the pause lasts at least as long as
  the reading (`quota.READING_LIFETIME`, ten minutes), never shorter. So a seat is never left unpaused while a fresh
  spent reading stops the tick from reading it again; once both end, the next tick reads it afresh.

The change is exactly the diff below (tried on rudnik-core 9a7af47d; tests/test_probe.py, test_module_budget.py,
test_quota*, test_role* and test_route* pass, ruff check and format clean). The allowance has room for 4 more counted rudnik lines and the diff adds 10, so it carries its own grant, `tests/grants/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.txt`.

## Acceptance
- [x] tests/test_probe.py's new `test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets` passes. A
  Codex reading of 100 % used in its five-hour window and 50 % in its week, after one `probe_tick.tick`, leaves
  `quota.paused` holding `codex` until the five-hour reset. `route.choices` for build, review and plan returns no
  `codex`. At the reset plus one second, `quota.paused` holds no `codex`. Kimi at 20 % used is noted (left 0.8) and not
  paused. It fails at the base.
- [x] tests/test_probe.py's new `test_a_spent_seat_is_out_until_its_last_spent_window_and_its_reading_end` passes.
  Codex at 100 % in both windows is paused until its weekly (later) reset. Kimi read as spent with its reset a minute
  past is paused for at least ten minutes from the tick and for less than an hour past that. It fails at the base.
- [x] `test_a_seat_under_its_reserve_steps_behind_after_a_tick` (unchanged) passes: 10 % left still sorts behind, unpaused.
- [x] tests/test_module_budget.py passes with the grant file of this spec.
- [x] `just check` is green.

## Inputs
- what: the readings `probe.reading` returns (spec 032's three readers), in the tests from the fake `codex` app-server
  and the local endpoint of tests/test_probe.py.

## Files
rudnik/ticks/probe.py
rudnik/probe.py
tests/test_probe.py
tests/grants/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.txt

## Depends on
-

## Out of scope
- Excluding a seat merely under its reserve. Spec 032 decided it steps behind, and that stays.
- A Claude reader. Spec 032 records the owner's decision that the kit shows no subscription login to an endpoint
  itself, so a Claude seat reads unknown. It is paused by its own words (spec 008) when the CLI says its limit is hit.

## Exactly
```diff
diff --git a/rudnik/probe.py b/rudnik/probe.py
index b626d7f..bbda7f6 100644
--- a/rudnik/probe.py
+++ b/rudnik/probe.py
@@ -88,10 +88,12 @@ def _shaped(
 
 
 def _least(windows: list[Window]) -> Reading | None:
-    """The window with the least left counts; None when there is none."""
+    """The window with the least left counts, of two as low the one that resets last; None when there is none."""
     if not windows:
         return None
-    share, resets = min(windows, key=lambda window: window[0])
+    share, resets = min(
+        windows, key=lambda window: (min(max(window[0], 0.0), 1.0), -(window[1] or 0.0))
+    )
     return {
         "left": min(max(share, 0.0), 1.0),
         "resets": resets,
diff --git a/rudnik/ticks/probe.py b/rudnik/ticks/probe.py
index 49eabad..491c1e4 100644
--- a/rudnik/ticks/probe.py
+++ b/rudnik/ticks/probe.py
@@ -1,12 +1,17 @@
 """Once a tick, each ready seat whose reading is older than ten minutes is read again (spec 032).
 
 Only a window share with its reset is kept: a balance or an unknown is not, for quota.note holds a window share.
+A window read as spent pauses its seat until that window resets (spec 312): a spent Codex plan runs on bought credits,
+and a seat merely sorted last would still be tried when it is the only one left. The pause lasts at least as long as
+the reading, so a reset already past, or one that comes sooner, never leaves the seat unpaused and unread.
 """
 
 import time
 
 from rudnik import probe, quota, role
 
+SPENT = "the probe read its window as spent"
+
 
 def tick(_project: str) -> None:
     """Read every ready, unpaused seat with no fresh reading, and keep each window it names; every project reads the same seats."""
@@ -22,3 +27,6 @@ def tick(_project: str) -> None:
         left, resets = got["left"], got["resets"]
         if left is not None and resets is not None:
             quota.note(seat, left, resets, "window")
+            if left <= 0:
+                until = max(resets, now + quota.READING_LIFETIME)
+                quota.pause(seat, "quota", SPENT, now, until=until)
diff --git a/tests/grants/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.txt b/tests/grants/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.txt
new file mode 100644
index 0000000..5a8895e
--- /dev/null
+++ b/tests/grants/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.txt
@@ -0,0 +1 @@
+rudnik +10 a seat the probe reads as spent is paused until its window resets
diff --git a/tests/test_probe.py b/tests/test_probe.py
index f006ab3..8656e88 100644
--- a/tests/test_probe.py
+++ b/tests/test_probe.py
@@ -509,3 +509,70 @@ def test_a_seat_under_its_reserve_steps_behind_after_a_tick(
             assert KIMI_KEY.encode() not in path.read_bytes(), (
                 f"{path} holds Kimi's key"
             )
+
+
+def test_a_seat_the_probe_reads_as_spent_is_paused_until_its_window_resets(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
+    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
+    web = box.endpoints
+    try:
+        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
+        now = int(time.time())
+        codex_resets = (now + HOUR, now + 3 * DAY)
+        # Codex's five hours are spent, its week is not: the window with least left counts.
+        box.codex(limits=_codex_limits(100, 50, codex_resets))
+        web.answers[KIMI_PATH] = (
+            200,
+            _kimi_usages(20, 10, (now + 4 * DAY, now + 2 * HOUR)),
+        )
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        stamp = time.time()
+        held = quota.paused(stamp)
+        assert "codex" in held, "a spent Codex seat was not paused"
+        assert held["codex"][0] == codex_resets[0], held
+        assert "kimi" not in held, held
+
+        # Paused, the spent seat is not tried in any role, though it is the first ranked reviewer.
+        ranks = route.load_ranks()
+        for job in ("build", "review", "plan"):
+            picked = route.choices(job, role.seats_here(), ranks, paused=held)
+            assert "codex" not in [choice.seat for choice in picked], (job, picked)
+
+        # Its window reset, the pause is gone and the seat is tried again.
+        assert "codex" not in quota.paused(codex_resets[0] + 1)
+
+        # A seat with some left is noted and not paused (unchanged).
+        assert quota.readings(stamp)["kimi"].left == pytest.approx(0.8)
+    finally:
+        web.close()
+
+
+def test_a_spent_seat_is_out_until_its_last_spent_window_and_its_reading_end(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    assert probe_tick is not None, "rudnik/ticks/probe.py does not exist"
+    box = Box(tmp_path, monkeypatch, keys={"KIMI_API_KEY": KIMI_KEY})
+    web = box.endpoints
+    try:
+        box.config(f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n")
+        now = int(time.time())
+        codex_resets = (now + HOUR, now + 3 * DAY)
+        # Both of Codex's windows are spent: it is out until the later one resets, not the first.
+        box.codex(limits=_codex_limits(100, 100, codex_resets))
+        # Kimi's five hours read spent with a reset already past: it is out while that reading lives.
+        web.answers[KIMI_PATH] = (
+            200,
+            _kimi_usages(20, 100, (now + 4 * DAY, now - 60)),
+        )
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        held = quota.paused(time.time())
+        assert held["codex"][0] == codex_resets[1], held
+        assert "kimi" in held, "a spent reading with its reset past paused nothing"
+        assert now + quota.READING_LIFETIME <= held["kimi"][0], held
+        assert held["kimi"][0] < now + quota.READING_LIFETIME + HOUR, held
+    finally:
+        web.close()
```
