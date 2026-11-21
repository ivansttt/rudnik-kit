# The update plug-in switches a proved release in the loop and puts back a bad one

## Depends on
- 112-update-proves-then-switches-a-release

## What
After this, the loop moves a box to a release that the update plug-in has proved. It puts the running release back when the new one will not install, its installed self-check is red, or that check gives no verdict. Ported from the private kit's roll. Its proven rules: a switch never cuts a running step and waits for the box to be idle (23 Oct 2026); a release that failed its self-check is never tried again (10 Nov 2026); a check that gave no verdict is 'not yet', never a rejection. The core does not change. The plug-in package is at most 260 lines in all; this is a measure the feature lands with, not a reason to stop.

- **The tick.** `plugins/update/` gains a `rudnik.ticks` entry point `update`. The tick does one pass an hour at most, however many projects there are. It is timed by `<state>/update/stamp`, written whenever a pass runs. The tick's pass is the pass of `rudnik update`: the same lock, proof, `rejected` and `log.jsonl`, plus the switch. When the lock is held, the tick does nothing and leaves the stamp alone.
- **Only the loop switches.** The switch happens only in a pass of the tick in the loop process (`sys.argv[1:2] == ["run"]`) and only on a tag that is already `proved`. `rudnik update` by hand never runs `uv tool install`.
- **The switch waits for idle.** The switch happens only when no feature of any project on this box has a `child` in its status. Otherwise the pass ends with result `waiting` and keeps the proof.
- **The put-back source** is the running version's release: tag `v<running version>` on origin. Before anything is installed, it is checked out as a worktree at `<state>/update/v<running version>/tree`. Each carried plug-in's put-back path is the same relative path in that tree. The put-back never uses the old checkout's working tree, which may have moved since the running kit was installed. With no such tag on origin there is no switch: result `waiting`, line `update: <tag> proved; no v<running version> on origin to put back`.
- **The installed rudnik** is the file `rudnik` in the folder `uv tool install` writes its executables to: `$UV_TOOL_BIN_DIR` when set, else `$XDG_BIN_HOME` when set, else `~/.local/bin`. The installed doctor and the `os.execv` both run that file by its absolute path; neither looks `rudnik` up on PATH, so an older `rudnik` earlier on PATH is never run. A missing file there is an installed doctor that cannot start.
- **The switch** is `uv tool install --force <new tree>` with one `--with <new path>` for each carried plug-in, bounded to 300 s. Its outcomes:
  - Install fails (exits nonzero, cannot start, or runs past 300 s): the installed doctor is not run. Then the put-back runs; the tag is not rejected and its proof is kept. Result `not-yet`, line `update: <tag> not yet: install failed: <its last line>`.
  - Install exits 0: then the installed `rudnik doctor`, bounded to 300 s.
    - Green (exit 0): line `update: <old> -> <tag>`, result `switched` written to `log.jsonl`, stdout and stderr flushed, then `os.execv` of the installed rudnik with the same arguments (`sys.argv[1:]`).
    - `os.execv` raises `OSError`: the put-back, the tag not rejected and its proof kept, a second `log.jsonl` entry with result `not-yet`, line `update: <tag> not yet: restart failed: <its strerror>`. The old process goes on only against the put-back installation.
    - Red (nonzero): the put-back, the tag added to `rejected`, result `rejected`, line `update: <tag> rejected: <doctor's last line>`.
    - No verdict (cannot start, or past 300 s): the put-back, the tag not rejected and its proof kept, result `not-yet`, line `update: <tag> not yet: <why>`.
- **The put-back** is `uv tool install --force <put-back tree>` with one `--with <put-back path>` for each carried plug-in, bounded to 300 s. A put-back that exits nonzero, cannot start or runs past 300 s adds the line `update: put back failed: <its last line>; the loop stops`. Then, once the pass's result is in `log.jsonl` and stdout and stderr are flushed, the pass ends the loop process with `os._exit(1)`: the installation is neither the proved release nor the running one, so no further step may start through it. The box is idle at that point (the switch only runs when no feature has a child), so no running step is cut. `os._exit` is used because the loop catches `SystemExit` from a plug-in's tick.
- `log.jsonl` results gain `switched`.

## Acceptance
- [x] Test first: `tests/test_update_switch.py::test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one`. It uses the stand-ins of `tests/test_update_release.py`, imported rather than copied, with `Stand.fail("tool", "install")` making every stand-in `uv tool install` exit 1. `UV_TOOL_BIN_DIR` points at a folder of the test's own, and a different `rudnik` that records its runs comes first on PATH. `os.execv` is stubbed to record its call, `os._exit` is stubbed to record its code and return, and `sys.argv` is `rudnik run`. The stamp is moved back an hour between the loop's passes. The walk checks these points:
  - A tick within the hour of the last pass does nothing.
  - A feature with a `child` holds the switch (result `waiting`). The next pass, once no feature has a child, switches with no second proof.
  - The switch runs `uv tool install --force` on the `v0.2.0` tree, with the plug-in's `--with` path inside that tree.
  - While `uv tool install` exits 1, the switch runs no installed doctor. It tries the put-back on the `v0.1.0` tree with the plug-in's `--with` path inside the `v0.1.0` tree. That put-back also exits 1, so the output has `update: put back failed:` and `os._exit(1)` is recorded. `v0.2.0` stays proved and not rejected (result `not-yet`). The fail marker is then removed.
  - An installed doctor that cannot start puts back the same way, records no `os._exit`, and leaves `v0.2.0` proved and not rejected.
  - A red installed doctor puts back the same way and adds `v0.2.0` to `rejected`. It is never proved or switched again.
  - In a fresh state folder, a green installed doctor records the `os.execv` of `<UV_TOOL_BIN_DIR>/rudnik` with the same arguments. The `rudnik` earlier on PATH never ran.
  - `rudnik update` by hand on a proved tag runs no `uv tool install`.
  On the code as it is the walk fails.
- [x] `just check` is green.

## Files
- plugins/update/pyproject.toml
- plugins/update/rudnik_update/__init__.py
- tests/test_update_switch.py
