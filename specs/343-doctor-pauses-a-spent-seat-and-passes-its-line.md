# 343 — doctor pauses a spent seat and passes its line

## What
`rudnik doctor` proves each seat with one call through the door (rudnik/verbs/doctor.py `_seat`). A seat whose call
answers that its limit is hit (`call.attempt` returns state `quota` with a return code, the vendor table's `quota`
pattern matching, e.g. Claude's "You've hit your weekly limit · resets Dec 3, 4am (UTC)") ends in `_seat`'s last line:
`False, "quota: ..."`, a MISS, and doctor exits 1. Only a seat the door already held (`rc is None`) passes.

A spent seat is a fact about the seat, as a paused one is (spec 177's "a fact, not a miss"): the loop's own calls pause
it on that answer (rudnik/role.py `_pause`: `quota.pause(got.seat, got.state, ...)`, then `quota.paused(now).get(seat)`)
and routing goes on with the others. But a doctor MISS stops more than doctor: the update plug-in proves a release by its
doctor (plugins/update/rudnik_update `_prove` and `_restart`), and a red doctor writes the tag to `rejected` for good. On
a box with one weekly-spent seat, every new release was rejected ("v0.2.7 rejected: FAIL seat-claude: quota: You've hit
your weekly limit · resets Dec 3, 4am (UTC)"), while the same release proved and switched on the boxes beside it.

After this spec a `quota` answer from the seat's own call pauses the seat exactly as the loop's call would
(`quota.pause(name, got.state, got.said, now, got.until)`), and the seat's line is ok. The pause ends where the loop's
would: at `got.until` when the call read a reset from the words (`quota.reset_in`: a retry-after, an ISO time, a clock
time, a span), else after quota's own wait for the state (`quota.PAUSE_FOR["quota"]`, one hour). Claude's weekly words
name a date with the clock ("resets Dec 3, 4am (UTC)"), which `quota.reset_in` on main does not read (it returns None),
so such a seat is paused for the hour, and the doctor after that hour calls it again and pauses it again; doctor stays
green either way. The line reads `spent, paused until <utc>` from the pause as read back (`quota.paused(now).get(name)`,
as role.py's `_pause` reads it). A reset that has already come (`retry-after: 0`: `got.until` is the call's start, and
`quota.paused(now)` removes the lapsed pause) leaves no pause: the line is ok, `spent, its reset has come`, never a
KeyError. The next doctor finds a running pause and does not call the seat (the existing `held` branch: `paused until
...`). The `families` check is unchanged: a box left with no builder and reviewer of two families is still a MISS.

The change adds 8 lines under rudnik/, granted by `tests/grants/343-doctor-pauses-a-spent-seat-and-passes-its-line.txt`.

The change is exactly the diff below (tried on rudnik-core 9bdb7162: tests/test_doctor.py's
`test_a_seats_proof_goes_through_the_door_like_every_call` fails at the base with `MISS seat-claude: quota: usage limit
reached, retry-after: 0` and passes with the change; tests/test_doctor.py and tests/test_module_budget.py pass; ruff
check and format clean).

## Acceptance
- [x] tests/test_doctor.py's `test_a_seats_proof_goes_through_the_door_like_every_call`, grown at its end: claude's
  fake answers "usage limit reached, retry-after: 0" on stderr and exits 1; doctor's `seat-claude` line is
  `ok`, `spent, its reset has come`, and no pause holds claude. Then it answers "You've hit your weekly limit · resets
  Dec 3, 4am (UTC)" and exits 1; the line is ok and starts `spent, paused until`, and `quota.paused` holds claude until
  quota's own wait (`quota.PAUSE_FOR["quota"]`) after the call. With claude answering ok again, the next doctor's line
  starts `paused until` and claude's fake was not called. It fails at the base.
- [x] tests/test_doctor.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a seat's doctor call that answers its vendor's quota words, in tests/test_doctor.py's `_box` with `_fake`.

## Files
- rudnik/verbs/doctor.py
- tests/test_doctor.py
- tests/grants/343-doctor-pauses-a-spent-seat-and-passes-its-line.txt

## Depends on

## Out of scope
- Reading a dated reset ("resets Dec 3, 4am (UTC)") in `quota.reset_in`: the loop's pause and doctor's both fall back
  to quota's own wait for it today; reading it changes both at once, in rudnik/quota.py.
- A release rejected for good by a box's state rather than the release (a seat's login, the disk): the update plug-in
  still writes any red doctor's tag to `rejected`; a box whose release was rejected that way takes it again only after
  `rejected` loses the line.
- The `families` check on a box whose only second family is spent.

## Exactly
```diff
diff --git i/rudnik/verbs/doctor.py w/rudnik/verbs/doctor.py
--- i/rudnik/verbs/doctor.py
+++ w/rudnik/verbs/doctor.py
@@ -320,6 +320,14 @@ def _seat(name: str, row: conf.Table, held: Pause | None) -> Proof:
         return True, f"{model} answered"
     if got.state == "quota" and got.rc is None:  # the door held it: no call is left
         return True, f"not called, {got.said}"
+    # Spent: paused as the loop's call pauses it, a fact and not a miss (spec 343).
+    if got.state == "quota":
+        now = time.time()
+        quota.pause(name, got.state, got.said, now, got.until)
+        held = quota.paused(now).get(name)  # None: the reset its words name has come
+        if held is None:
+            return True, "spent, its reset has come"
+        return True, f"spent, paused until {route.utc_at(held[0])}"
     fix = seats.relogin(name) if got.state == "login" else _last_line(got.said)
     return False, f"{got.state}: {row.get('need') or fix}"
 
diff --git i/tests/test_doctor.py w/tests/test_doctor.py
--- i/tests/test_doctor.py
+++ w/tests/test_doctor.py
@@ -16,6 +16,7 @@ import shlex
 import shutil
 import subprocess
 import sys
+import time
 from pathlib import Path
 from typing import cast
 
@@ -27,7 +28,7 @@ for path in (ROOT, HERE):
     if str(path) not in sys.path:
         sys.path.insert(0, str(path))
 
-from rudnik import cli, conf, role, sandbox, seats, vendors
+from rudnik import cli, conf, quota, role, sandbox, seats, vendors
 from rudnik.verbs import report
 
 # Imported at the top, so the gate's load records name rudnik/verbs/doctor.py.
@@ -779,6 +780,32 @@ def test_a_seats_proof_goes_through_the_door_like_every_call(
     assert re.search(r"the day's (\d+ )?calls are used", text), said
     assert json.loads(count.read_text(encoding="utf-8"))["count"] == 1, said
 
+    # A seat whose call answers that its limit is hit is spent, not missing: doctor pauses it as the loop would and
+    # passes its line (spec 343). A reset that has already come leaves no pause; words that name none, a dated weekly
+    # reset among them, pause it for quota's own wait, and the next doctor does not call it.
+    _fake(tmp, "claude", 'echo "usage limit reached, retry-after: 0" >&2; exit 1')
+    code, lines, said = _doctor(capsys, monkeypatch)
+    assert _checks(lines).get("seat-claude") == ("ok", "spent, its reset has come"), (
+        said
+    )
+    assert "claude" not in quota.paused(time.time()), said
+    _fake(
+        tmp,
+        "claude",
+        'echo "You\'ve hit your weekly limit · resets Dec 3, 4am (UTC)" >&2; exit 1',
+    )
+    wait, before = quota.PAUSE_FOR["quota"], time.time()
+    code, lines, said = _doctor(capsys, monkeypatch)
+    word, text = _checks(lines).get("seat-claude", ("", ""))
+    assert word == "ok" and text.startswith("spent, paused until"), said
+    until = quota.paused(time.time())["claude"][0]
+    assert before + wait <= until <= time.time() + wait, said
+    _fake(tmp, "claude", *[OK] * ANSWERS)
+    code, lines, said = _doctor(capsys, monkeypatch)
+    word, text = _checks(lines).get("seat-claude", ("", ""))
+    assert word == "ok" and text.startswith("paused until"), said
+    assert _model_calls(tmp, "claude", "claude") == [], said
+
 
 def test_doctor_runs_the_sandbox_proof_once_more_when_its_first_start_is_cold(
     tmp_path: Path,
diff --git i/tests/grants/343-doctor-pauses-a-spent-seat-and-passes-its-line.txt w/tests/grants/343-doctor-pauses-a-spent-seat-and-passes-its-line.txt
new file mode 100644
--- /dev/null
+++ w/tests/grants/343-doctor-pauses-a-spent-seat-and-passes-its-line.txt
@@ -0,0 +1 @@
+rudnik +8 doctor pauses a spent seat and passes its line
```
