# 345 — a release whose doctor misses only seats is not yet, not rejected

## What
The update plug-in proves a release by running its doctor (plugins/update/rudnik_update `_prove`, in the release's
venv) and switches by running the installed kit's doctor (`_restart`). A red doctor writes the tag to `rejected`, and a
rejected tag is never proved again (`_newest` skips it). But some of a doctor's misses are about the box's seats at that
moment, not about the release: a seat whose week is spent (`MISS seat-<name>: quota: ...`), a seat that cannot be read
and is paused (spec 319), or no builder and reviewer of two families left once those are paused (`MISS families: every
review seat is paused; ...`). Such a miss is gone when the seat resets or is read again, often within the hour.

Measured on a three-box fleet: one box rejected a release for good with "FAIL seat-claude: quota: You've hit your weekly
limit · resets Dec 3, 4am (UTC)", and two boxes rejected the next release with "FAIL families: every review seat is
paused; claude is back first, at ... (the probe could not read it)", while the same release, tests and all, was sound.
After that the boxes could only take a later tag, and a fix released as that same tag never reached them.

After this spec a red doctor whose every `MISS` line is a seat's (`seats`, `families` or `seat-<name>`, the codes of
rudnik/verbs/doctor.py's `_seats` and `_families`) is no verdict: the new `_seats_out` raises `NotYet` with "its doctor
misses only seats: <the doctor's last line>", so `_prove` and `_restart` say "<tag> not yet: ..." and log `not-yet`, as
they do for a doctor that cannot start, and the tag stays out of `rejected`. What the next pass does is what it does
after any other not-yet of that step, unchanged by this spec: after `_prove`'s not-yet no `proved` marker was written, so
the next pass proves the tag again (venv doctor and the release's tests); after `_restart`'s not-yet the `proved` marker
from the earlier proof stays, `_switch` puts the running release back, and the next idle pass (`_pass`) skips `_prove`
and tries the switch again, running the installed kit's doctor again. A red doctor with any other miss (`image`,
`sandbox`, `push`, a plug-in's line, ...) is rejected as before. A release that breaks every seat's call is then never
rejected, only never switched to: it stays "not yet" on every pass.

The change is under plugins/, which tests/test_module_budget.py does not count: no grant.

The change is exactly the diff below (tried on rudnik-core 38543566: tests/test_update_release.py's
`test_by_hand_a_pass_proves_the_newest_origin_release` fails at the base with `AssertionError: update: v0.2.1 rejected:
FAIL seat-claude: quota: weekly limit` and passes with the change; tests/test_update_*.py, tests/test_module_budget.py,
tests/test_privacy*.py and tests/test_spec*.py pass; ruff check and format clean).

## Acceptance
- [x] tests/test_update_release.py's `test_by_hand_a_pass_proves_the_newest_origin_release`, grown: its stand-in rudnik
  has a "seats" doctor that prints `MISS seat-claude: ...`, `MISS families: ...` and `FAIL seat-claude: ...` and exits 1;
  a pass on the newer tag v0.2.1 with that doctor says "update: v0.2.1 not yet: its doctor misses only seats: FAIL
  seat-claude", logs `not-yet` and leaves v0.2.1 out of `rejected`; the next pass with the red doctor proves it again
  and rejects it as before. It fails at the base.
- [x] tests/test_update_*.py (the switch walk's red doctor is still rejected), tests/test_module_budget.py,
  tests/test_privacy*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a release's doctor output whose misses are only seat lines, from tests/test_update_release.py's stand-in rudnik.

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_release.py

## Depends on

## Out of scope
- Taking a tag out of `rejected` that an earlier kit rejected for a seat: a box keeps its `rejected` file; the owner
  removes the line by hand (`update/rejected` under the state folder) or waits for the next tag.
- Why a seat is unread (the reader itself): a spec of its own.
- A seat miss beside a kit miss: the release is rejected, as the kit miss alone would reject it.
- Proving a tag again (venv doctor and tests) after a seats-only miss at the switch: the tag keeps its `proved` marker and
  the next pass retries the switch, as after any other not-yet of `_restart`.

## Exactly
```diff
diff --git i/plugins/update/rudnik_update/__init__.py w/plugins/update/rudnik_update/__init__.py
index 61e4e0cd..e4157dc9 100644
--- i/plugins/update/rudnik_update/__init__.py
+++ w/plugins/update/rudnik_update/__init__.py
@@ -43,6 +43,9 @@ CHECKS = 2  # a red check runs once more before the release is rejected, as flee
 # <tag>/proved's text once the release's own tests passed; an empty marker is a doctor-only proof from before spec 341,
 # and that tag is proved again.
 PROOF = "tests\n"
+# A doctor's misses that say nothing of the release (spec 345): a seat spent or unread, or no second family left, changes by
+# the hour, so a release whose doctor misses only these is proved again at the next pass, never rejected.
+SEAT_MISSES = ("seats", "families")
 # A switched kit's loop that systemd restarts FAULTS times within WATCH_SECONDS of the switch is put back (spec 342).
 WATCH_SECONDS = 3600
 FAULTS = 2
@@ -259,7 +262,9 @@ def _prove(checkout: Path, home: Path, tag: str) -> tuple[str, str]:
         _worktree(checkout, home, tag)
         _ = _run(["uv", "venv", str(venv)], INSTALL_SECONDS, step=True)
         _ = _run(install, INSTALL_SECONDS, step=True)
-        done = _run([str(venv / "bin" / "rudnik"), "doctor"], DOCTOR_SECONDS)
+        done = _seats_out(
+            _run([str(venv / "bin" / "rudnik"), "doctor"], DOCTOR_SECONDS)
+        )
         red = _last(done) if done.returncode != 0 else _tests(home)
     except NotYet as why:
         return "not-yet", f"{tag} not yet: {why}"
@@ -505,7 +510,7 @@ def _restart(
         return "not-yet", f"{tag} not yet: install failed: {failed}"
     rudnik = _installed()
     try:
-        done = _run([str(rudnik), "doctor"], DOCTOR_SECONDS)
+        done = _seats_out(_run([str(rudnik), "doctor"], DOCTOR_SECONDS))
     except NotYet as why:
         return "not-yet", f"{tag} not yet: {why}"
     if done.returncode != 0:
@@ -690,6 +695,17 @@ def _run(
     return done
 
 
+def _seats_out(
+    done: subprocess.CompletedProcess[str],
+) -> subprocess.CompletedProcess[str]:
+    """done, unless it is a red doctor whose every miss is a seat's (SEAT_MISSES, `seat-<name>`): that is no verdict."""
+    misses = re.findall(r"^MISS (\S+):", done.stdout, re.MULTILINE)
+    seats = [m for m in misses if m in SEAT_MISSES or m.startswith("seat-")]
+    if done.returncode != 0 and misses and seats == misses:
+        raise NotYet(f"its doctor misses only seats: {_last(done)}")
+    return done
+
+
 def _last(done: subprocess.CompletedProcess[str]) -> str:
     lines = done.stdout.strip().splitlines()
     return lines[-1] if lines else f"exit {done.returncode}"
diff --git i/tests/test_update_release.py w/tests/test_update_release.py
index b3e099a7..5b7bdec8 100644
--- i/tests/test_update_release.py
+++ w/tests/test_update_release.py
@@ -71,13 +71,20 @@ if made is not None:
 """
 
 # The stand-in rudnik: its interpreter is stand/sh, a link to /bin/sh the "dead" marker takes away, so it cannot start.
-# Each run is a line of doctors ($0 and its arguments); green exits 0, red prints RED_LINE last and exits 1.
+# Each run is a line of doctors ($0 and its arguments); green exits 0, red prints RED_LINE last and exits 1, seats misses
+# only seat lines and exits 1 (spec 345).
 _RUDNIK = """#!{sh}
 printf '%s\\n' "$0 $*" >> {doctors}
 if [ "$(cat {marker})" = green ]; then
     echo 'doctor: kit-green'
     exit 0
 fi
+if [ "$(cat {marker})" = seats ]; then
+    echo 'MISS seat-claude: quota: weekly limit'
+    echo 'MISS families: every review seat is paused'
+    echo 'FAIL seat-claude: quota: weekly limit'
+    exit 1
+fi
 echo 'doctor: kit-checks'
 echo '{red}' >&2
 echo '{red}'
@@ -138,8 +145,9 @@ class Stand:
         self.doctor("green")
 
     def doctor(self, verdict: str) -> None:
-        """Every stand-in rudnik's doctor from now on: "green" exits 0, "red" exits 1, "dead" cannot start."""
-        assert verdict in ("green", "red", "dead"), verdict
+        """Every stand-in rudnik's doctor from now on: "green" exits 0, "red" exits 1, "seats" misses only seats, "dead"
+        cannot start."""
+        assert verdict in ("green", "red", "seats", "dead"), verdict
         _ = self.marker.write_text(verdict, encoding="utf-8")
         if verdict == "dead":
             self.sh.unlink(missing_ok=True)
@@ -379,15 +387,25 @@ def test_by_hand_a_pass_proves_the_newest_origin_release(
     assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == []
     passed("waiting", "v0.2.0", 3)
 
-    # A newer origin tag whose proof is red is rejected with the doctor's last line, and never proved again.
+    # A newer origin tag whose doctor misses only seats is not yet, and is proved again at the next pass (spec 345).
     box.release("v0.2.1")
+    stand.doctor("seats")
+    code, said = box.update(capsys)
+    assert code == 0, said
+    assert (
+        "update: v0.2.1 not yet: its doctor misses only seats: FAIL seat-claude" in said
+    ), said
+    assert "v0.2.1" not in box.rejected(), box.rejected()
+    passed("not-yet", "v0.2.1", 4)
+
+    # A newer origin tag whose proof is red is rejected with the doctor's last line, and never proved again.
     stand.doctor("red")
     code, said = box.update(capsys)
     assert code == 0, said
     assert f"update: v0.2.1 rejected: {RED_LINE}" in said, said
     assert "v0.2.1" in box.rejected() and "v0.2.0" not in box.rejected()
     assert not (box.updates / "v0.2.1" / "proved").exists()
-    passed("rejected", "v0.2.1", 4)
+    passed("rejected", "v0.2.1", 5)
 
     stand.doctor("green")
     calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
@@ -396,7 +414,7 @@ def test_by_hand_a_pass_proves_the_newest_origin_release(
     assert PROVED.format(tag="v0.2.0") in said, said
     assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == []
     assert not (box.updates / "v0.2.1" / "proved").exists()
-    passed("waiting", "v0.2.0", 5)
+    passed("waiting", "v0.2.0", 6)
 
     # While another process holds the lock, the pass does not run: no uv, no line.
     holder = subprocess.Popen(
@@ -421,7 +439,7 @@ def test_by_hand_a_pass_proves_the_newest_origin_release(
     assert code == 2, said
     assert LOCKED in said, said
     assert stand.uv_calls()[calls:] == []
-    assert len(box.log()) == 5, box.log()
+    assert len(box.log()) == 6, box.log()
 
     # No pass ever installed anything, nor touched an older tag or one only the checkout has.
     assert not any("tool" in call["argv"] for call in stand.uv_calls()), (
```
