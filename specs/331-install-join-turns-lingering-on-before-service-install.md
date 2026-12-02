# 331 — install.sh --join turns lingering on before doctor

## What
`rudnik doctor` misses `linger` when `loginctl` says the user does not linger (rudnik/verbs/doctor.py `lingering`,
spec 193), naming `sudo loginctl enable-linger <user>`, and exits 1; `rudnik service install` (rudnik/verbs/service.py
`main`, specs 039 and 193) refuses on the same miss. So `./install.sh --yes --join <git url>...` (spec 179), the one way
a box joins the fleet, stops at doctor, before any `rudnik add`, on every box where lingering was not turned on by hand
first, and the units it was about to start would stop at logout anyway. A three-box fleet's setup turned lingering on
itself before it installed its units.

After this spec, install.sh under `--join`, after init succeeded and right before `"$rudnik" doctor`, asks
`loginctl show-user "$USER" --property=Linger --value` and, when the answer is not `yes`, runs
`loginctl enable-linger "$USER"`. So doctor, the adds and service install all run on a lingering user. It runs it without
sudo (spec 069: install.sh never runs sudo): logind's polkit rule lets an active local session turn its own lingering
on. Its exit is not read: where polkit refuses (a remote session without the grant), doctor misses `linger` with the sudo
fix and stops the run, as today. A box without `loginctl` on PATH (a Mac, a box without logind) asks nothing. A run
without `--join` never calls loginctl. The `--dry-run` listing's step 4 and the header's list of commands the script
runs name loginctl.

rudnik/verbs/doctor.py and rudnik/verbs/service.py are unchanged: their misses stay the places that name the sudo fix,
and tests/test_service.py (service never calls `*-linger`) stands. install.sh is shell, so the spec carries no grant.

The change is exactly the diff below (tried on rudnik-core 0fd966d0: the new test fails at the base, its first run
exiting 1 with the call log ending `rudnik init --yes, rudnik doctor`, and passes with the change; tests/test_install.py,
test_install_check.py, test_install_source.py, test_service.py, test_readme.py and test_module_budget.py pass; ruff check
and format clean; shellcheck clean on install.sh; `tools/privacy.py` clean on the files the diff touches).

## Acceptance
- [x] tests/test_install.py's new `test_join_turns_lingering_on_before_doctor` passes. The installed rudnik's stand-in
  `doctor` exits 1 as doctor's `lingering` misses: loginctl on PATH, `$FAKE_LINGER` not `yes` and no successful
  `enable-linger` yet. With a stand-in `loginctl` on the script's PATH that logs its arguments, answers `show-user` with
  `$FAKE_LINGER` and exits `$FAKE_ENABLE_EXIT` on `enable-linger`, and `USER=kit`: `install.sh --yes --join U1` with
  lingering `no` ends its call log `rudnik init --yes`, `loginctl show-user kit --property=Linger --value`,
  `loginctl enable-linger kit`, `rudnik doctor`, `rudnik add U1 --yes`, `rudnik service install`, exit 0; with
  `enable-linger` exiting 1, the log ends at `rudnik doctor` and the run exits 1; with lingering `yes`, show-user is asked,
  enable-linger is not run and service install is the last call; with no loginctl on PATH service install is still the
  last call; `install.sh --yes` calls no loginctl; `--dry-run` prints `loginctl enable-linger`; no run calls sudo. It
  fails at the base.
- [x] tests/test_install.py, tests/test_install_check.py, tests/test_install_source.py, tests/test_service.py,
  tests/test_readme.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean on tests/test_install.py; `shellcheck install.sh` is clean.

## Inputs
- what: `loginctl show-user <user> --property=Linger --value`, which prints `yes` or `no` (as rudnik/verbs/doctor.py
  `lingering` reads it); `$USER` from the login that runs install.sh.

## Files
- install.sh
- tests/test_install.py

## Depends on
-

## Out of scope
- `rudnik doctor` or `rudnik service install` turning lingering on, or running sudo: they still miss and refuse with the
  sudo fix (specs 039, 193).
- install.sh without `--join`: it installs no units, so it leaves lingering alone.
- The README's headless-box line (`sudo loginctl enable-linger $USER`), which stays right for a remote session polkit
  refuses.

## Exactly
diff --git i/install.sh w/install.sh
index 17d73f9..e4c1ccd 100755
--- i/install.sh
+++ w/install.sh
@@ -4,9 +4,10 @@
 # usage: install.sh [--dry-run | --yes [--join <git url>...]]; --yes goes on to init, so it asks nothing.
 # --join joins the box to the fleet: uv installs every plug-in of the checkout beside the kit, then the
 # installed rudnik add <url> --yes for each url and rudnik service install follow doctor; any failure stops it.
+# Under --join, before doctor: loginctl enable-linger "$USER" when loginctl says the user does not linger (spec 331).
 # No `set -e`: each step reads the exit code of the command it ran. Only builtins besides uv, pipx, the
-# installed rudnik (init, doctor, add, service) and the probes of python3, git, podman and docker, so a PATH
-# holding nothing else runs it.
+# installed rudnik (init, doctor, add, service), loginctl and the probes of python3, git, podman and docker, so
+# a PATH holding nothing else runs it.
 
 newline='
 '
@@ -51,6 +52,7 @@ if [ "$mode" = --dry-run ]; then
     "2. install $checkout with uv tool install --force, else pipx install --force" \
     "3. run <installer's bin dir>/rudnik init, then rudnik doctor" \
     "4. only with --yes --join <git url>...: step 2 needs uv and adds --with $checkout/plugins/<name> for each plug-in," \
+    '   step 3 runs loginctl enable-linger before doctor when lingering is off,' \
     '   then rudnik add <git url> --yes for each url in order, then rudnik service install; a failure stops the run'
   exit 0
 fi
@@ -219,6 +221,12 @@ if [ "$code" -ne 0 ] && [ -z "$urls" ]; then
   exit "$code"
 fi
 if [ "$code" -eq 0 ]; then
+  # Doctor misses linger and service install refuses until the user lingers. Without sudo (spec 069): where
+  # polkit refuses, doctor's miss names the sudo fix and stops the run.
+  if [ -n "$urls" ] && command -v loginctl >/dev/null 2>&1 &&
+    [ "$(loginctl show-user "$USER" --property=Linger --value 2>/dev/null)" != yes ]; then
+    loginctl enable-linger "$USER"
+  fi
   "$rudnik" doctor
   code=$?
 fi
diff --git i/tests/test_install.py w/tests/test_install.py
index 47d8453..92a88fd 100644
--- i/tests/test_install.py
+++ w/tests/test_install.py
@@ -398,3 +398,102 @@ def test_join_checks_uv_first_and_installs_hidden_plugins(tmp_path: Path) -> Non
     head = f"uv tool install --force {checkout}"
     withs = installs[0][len(head) :].split(" --with ")[1:]
     assert sorted(withs) == [f"{checkout}/plugins/{n}" for n in (".company", "alpha")]
+
+
+def test_join_turns_lingering_on_before_doctor(tmp_path: Path) -> None:
+    """Spec 331: under --join, a user loginctl reads as not lingering gets `loginctl enable-linger "$USER"`, without sudo,
+    right before doctor, whose linger miss would stop the run; a lingering user, a box without loginctl and a run
+    without --join get no call. The fake doctor misses as doctor's `lingering` does: loginctl on PATH, user not lingering."""
+    base = tmp_path.resolve()
+    box, uv_dir, logind, bin_dir = (base / d for d in ("box", "uv", "logind", "bin"))
+    bin_dir.mkdir()
+    log, lingers = base / "calls.log", base / "lingers"
+    template = base / "installed-rudnik"
+    _fake(
+        template,
+        """log "$0" "$@"
+if [ "$1" = doctor ] && command -v loginctl >/dev/null && [ "$FAKE_LINGER" != yes ] && [ ! -e "$FAKE_LINGERS" ]; then
+  exit 1
+fi""",
+    )
+    _fake(box / "sudo", 'log sudo "$@"')
+    _fake(box / "python3", "log python3 \"$@\"\nprintf '%s\\n' 'Python 3.12.1'")
+    _fake(box / "git", "log git \"$@\"\nprintf '%s\\n' 'git version 2.43.0'")
+    _fake(box / "podman", 'log podman "$@"')
+    _installer(uv_dir / "uv", "tool install --force", "tool dir --bin", template)
+    _fake(
+        logind / "loginctl",
+        """log loginctl "$@"
+case "$1" in
+show-user) printf '%s\\n' "$FAKE_LINGER" ;;
+enable-linger) [ "$FAKE_ENABLE_EXIT" != 0 ] || : > "$FAKE_LINGERS"; exit "$FAKE_ENABLE_EXIT" ;;
+esac""",
+    )
+    seen: list[str] = []
+
+    def run(
+        *args: str, linger: str = "no", enable: int = 0, dirs: tuple[Path, ...] = ()
+    ) -> tuple[int, str, list[str]]:
+        log.unlink(missing_ok=True)
+        lingers.unlink(missing_ok=True)
+        done = subprocess.run(
+            ["/bin/sh", str(INSTALL), *args],
+            cwd=base,
+            env={
+                "PATH": ":".join(str(d) for d in (box, uv_dir, *dirs)),
+                "HOME": str(base),
+                "USER": "kit",
+                "FAKE_LOG": str(log),
+                "FAKE_BIN": str(bin_dir),
+                "FAKE_INSTALL_EXIT": "0",
+                "FAKE_DIR_SILENT": "0",
+                "FAKE_LINGER": linger,
+                "FAKE_LINGERS": str(lingers),
+                "FAKE_ENABLE_EXIT": str(enable),
+            },
+            stdin=subprocess.DEVNULL,
+            capture_output=True,
+            text=True,
+            timeout=30,
+            check=False,
+        )
+        calls = log.read_text().splitlines() if log.exists() else []
+        seen.extend(calls)
+        return done.returncode, done.stdout + done.stderr, calls
+
+    asked = "loginctl show-user kit --property=Linger --value"
+    enabled = "loginctl enable-linger kit"
+    rudnik = f"{bin_dir}/rudnik"
+    join = ("--yes", "--join", "U1")
+
+    # Not lingering: asked and turned on between init and doctor, then add and service install; exit 0.
+    code, out, calls = run(*join, dirs=(logind,))
+    assert code == 0, (out, calls)
+    after = [f"{rudnik} init --yes", asked, enabled, f"{rudnik} doctor"]
+    assert calls[-6:] == [
+        *after,
+        f"{rudnik} add U1 --yes",
+        f"{rudnik} service install",
+    ], calls
+
+    # enable-linger refused (no polkit grant): doctor runs next, misses, and stops the run before add.
+    code, out, calls = run(*join, enable=1, dirs=(logind,))
+    assert code == 1 and calls[-3:] == [asked, enabled, f"{rudnik} doctor"], (
+        out,
+        calls,
+    )
+
+    # Lingering already: asked, never turned on, the run goes through.
+    code, out, calls = run(*join, linger="yes", dirs=(logind,))
+    assert code == 0 and asked in calls and enabled not in calls, (out, calls)
+    assert calls[-1] == f"{rudnik} service install", calls
+
+    # No loginctl on PATH: no call, service install as before.
+    code, out, calls = run(*join)
+    assert code == 0 and calls[-1] == f"{rudnik} service install", calls
+    # No --join: loginctl is never called, whatever doctor says.
+    code, out, calls = run("--yes", dirs=(logind,))
+    assert not any(c.startswith("loginctl") for c in calls), calls
+    code, out, calls = run("--dry-run")
+    assert "loginctl enable-linger" in out, out
+    assert not any(c.startswith("sudo") for c in seen), seen
