# End removes the logins a killed call left

## Size: ~50 lines, one credential cleanup function and one extended gate walk

## What
Found 15 Nov 2026 at 01:55 by `just real` on a test box. `tests/real/test_real.py::test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call` fails at line 342, `assert _logins_in(f.homes) == []`: after `loop.end(f, child)` kills a stalled build, `<state>/features/002-stall/homes/build-one/.one/login.json` remains.

`creds.box` normally removes a call's login through `_close`, or sets its home aside on an exception. A process tree killed by `loop.end` with SIGKILL runs neither path. Main's `loop.end` kills the tree and sweeps the containers, but leaves the login copy behind.

After the tree is dead and `sandbox.sweep` has returned without raising, `loop.end` calls one new function in rudnik/creds.py. That function runs `_sweep(home, _login_paths(seats.table()))` on every folder directly under `f.homes`. Delete before add: reuse `_sweep` (the removal code `_close` already uses) and `_login_paths`. Do not add another login-path list or removal mechanism. `_sweep` opens a home with `FOLDER_FLAGS` (O_NOFOLLOW), so a home that is a link is never followed. Keep that protection: skip an entry that is a link or not a folder, and a `*.open` mark is a file, so it is skipped too. If `f.homes` does not exist, the function does nothing.

Only login files are removed. Homes keep their existing lifecycle, which this spec does not change: no home is deleted or renamed, its other files stay, and `stuck-*` homes stay set aside. The killed builder's `build-<seat>.open` mark is left as it is. On the next build of that seat, the existing `_claim` rule sets that home aside as `stuck-build-<seat>-*` and starts an empty one, as it does on main. Add no timeout, sleep or retry. The session proves the fix afterwards with `just real` on a box with podman (the real walk above). The gate never runs tests/real.

## Acceptance
- [x] Test first: extend `tests/test_creds.py::test_each_call_gets_one_seats_login_in_a_home_that_keeps_none` with one functional walk through `loop.end`, using the fixture's own seat: Codex, its login `LOGIN` (`.codex/auth.json`) and its builder home `build-codex`.
  - Use a Feature `f` whose `f.homes` is the walk's homes folder or a fresh one beside it. Start a child process whose command line ends with ` step <f.project> <f.spec>`, so `loop._live` names it from the record `{"pid": <pid>}`. The child opens `creds.box(tree, "build", f.homes, "build")("codex")` under the fixture's environment (sandbox = "none") and blocks inside it on a read of its stdin until it is killed, so its normal cleanup never runs.
  - Wait for the box to open by reading one line the child writes once it is inside the box. Do not poll. Then assert `f.homes/build-codex/.codex/auth.json` exists and `build-codex.open` exists. Write an unrelated file into `build-codex`. Also make one `stuck-*` home: either reuse the one the walk already made or create one. Record its tree.
  - Call `loop.end(f, {"pid": <pid>})`, then prove: the child is dead (waited for, killed by a signal); no `auth.json` is left anywhere under `f.homes`; `build-codex` is still a folder holding the unrelated file; `build-codex.open` is still there; the `stuck-*` home is unchanged.
  - The walk needs no podman or network. Add no timeout, sleep or retry. It fails on main before the fix (the login copy remains).
  - This extension is the only locked test. Add no test file and no other test.
- [x] `loop.end` calls the one creds cleanup function only after the tree is dead and `sandbox.sweep` has returned. The cleanup uses `_login_paths(seats.table())` and `_sweep`, and it never follows a link out of a home. Homes, open marks and set-aside homes keep their existing lifecycle.
- [x] Affected suites `tests/test_creds.py` and `tests/test_loop.py` are green. The gate never runs tests/real.

## Files
- rudnik/loop.py
- rudnik/creds.py
- tests/test_creds.py

## Depends on
- none

## Out of scope
- Any file under tests/real/, runner recipes, container removal behaviour and image contents.
- Changing home reuse, open-mark or set-aside rules (including whether a killed builder's home is reused), adding a credential cleanup mechanism, or changing any timeout, sleep or retry.
