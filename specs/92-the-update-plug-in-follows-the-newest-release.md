# The update plug-in follows the newest release

## Size: ~200 lines
Bounded growth: the core does not change; the plug-in package is at most 220 lines.

## What
After this, a box with the update plug-in moves itself to the kit's newest release, and puts the old one back when the new one's
self-check is red. Ported from the private kit's roll. Its proven rules: the new kit is proved beside the old before anything
is switched (11 Nov 2026: features had waited 146 of 256 roll minutes while a box drained before its proof); a switch never
cuts a running step, it waits for the box to be idle (23 Oct 2026); a release that failed its self-check is never tried again
(the rejected rule, 10 Nov 2026); a check that gave no verdict is "not yet", never a rejection.

- **The package.** `plugins/update/`, laid out as spec 90 says: distribution `rudnik-update`, a `rudnik.ticks` entry point
  `update` and a `rudnik.verbs` entry point `update`. Its own state is the folder `<state folder>/update/` (`conf.state_dir()`).
- **The checkout** is the one the running kit was installed from: the `url` of the `rudnik` distribution's `direct_url.json`
  (a `file://` path, which `install.sh` makes). With none, or when `uv` is not on PATH, a pass does nothing and says one line.
- **A release** is a tag `v<major>.<minor>.<patch>` on the checkout's `origin`. A pass fetches the tags and picks the highest
  that is above the running version (`rudnik.verbs.version.declared_version()`) and not in `rejected` (one tag a line in the
  state folder). An older or equal tag is never installed.
- **The carried plug-ins.** Before anything is installed, the pass reads every installed plug-in distribution's
  `direct_url.json`; a plug-in is carried when that is a path inside the old checkout. Each carried plug-in has two paths: its
  old path, as read, and its new path, the same relative path in the new tree. The new kit is installed with the new paths; the
  old kit is only ever put back with the old paths, so a put-back leaves none of the failed release's plug-ins installed.
- **Proof beside the old.** The tag is checked out as a worktree of the checkout at `<state>/update/<tag>/tree`, and installed
  with the carried plug-ins' new paths into its own venv, `<state>/update/<tag>/venv`, by `uv venv` and `uv pip install`. The
  proof is that venv's `rudnik doctor` exiting 0. A doctor that exits nonzero rejects the tag; one that cannot start or runs
  past 300 s is "not yet" and the next pass proves again. A proved tag is written as `<state>/update/<tag>/proved` and never
  proved twice.
- **Only the loop switches.** The step children of this box are started by the loop alone (`rudnik run`, one project after
  another in one process), and a plug-in tick runs inside it between those starts, so while the tick runs no child can start.
  The switch therefore happens only in a pass of the tick in the loop process (`sys.argv[1:2] == ["run"]`). `rudnik update` by
  hand proves but never switches: with a proved tag it ends `waiting` with one line `update: <tag> proved; the loop switches
  it`.
- **The switch waits for idle.** In the loop's pass, the switch happens only when no feature of any project on this box has a
  `child` in its status; otherwise the pass ends `waiting` and the next one tries, the proof kept. The switch is
  `uv tool install --force <new tree>` with one `--with <new path>` for each carried plug-in, then the installed
  `rudnik doctor`, with the same 300 s bound. Its three outcomes:
  - Green (exit 0): one line `update: <old> -> <tag>`, result `switched`, and the loop replaces itself with the installed
    `rudnik` and the same arguments (`os.execv`), so the service runs the new kit with no restart of its own.
  - Red (exits nonzero): the put-back, the tag added to `rejected`, result `rejected`, and one line `update: <tag> rejected:
    <doctor's last line>`.
  - No verdict (cannot start, or runs past 300 s): the put-back, the tag not rejected and its proof kept, result `not-yet`, and
    one line `update: <tag> not yet: <why>`; the next pass tries the switch again.
  The put-back is `uv tool install --force <old checkout>` with one `--with <old path>` for each carried plug-in. A put-back
  that fails adds one line `update: put back failed: <its last line>`; the result stays as above.
- **How often.** The tick does one pass an hour at most (a stamp file in the state folder), whatever the number of projects.
  `rudnik update` does one pass now, prints its lines and exits 0; it exits 2 with one line when the pass could not run.
- Each pass appends one JSON line to `<state>/update/log.jsonl`: `at`, `from`, `to` (or null), `result`
  (`none`, `proved`, `waiting`, `switched`, `rejected` or `not-yet`).

## Acceptance
- [ ] Test first: `tests/test_update.py::test_a_box_moves_to_a_proved_release_and_puts_back_a_red_one`, the plug-in installed
  with `kit.plugin("update", ...)`. A temp origin with tags `v0.1.0` (the running version, faked through a stand-in
  `direct_url.json` and version), `v0.0.9` and `v0.2.0`; a stand-in `uv` on PATH records its arguments and makes a stand-in
  `rudnik` whose `doctor` exits, or cannot start, as a marker file says; `os.execv` is stubbed to record its call. The walk
  checks that: `rudnik update` by hand proves `v0.2.0` and installs no tool; in the loop's pass a feature with a `child` holds
  the switch, and the next pass switches with no second proof; the switch installs the `v0.2.0` tree with the carried
  plug-in's `--with` path inside that tree; `v0.0.9` is never installed; an installed doctor that cannot start puts the old
  checkout back with the plug-in's `--with` path inside the old checkout and leaves `v0.2.0` unrejected; with a red installed
  doctor the old checkout is put back the same way, `v0.2.0` is in `rejected` and never proved again; a green one records the
  `os.execv`. On the code as it is the walk fails.
- [ ] `just check` is green.

## Files
- plugins/update/pyproject.toml
- plugins/update/rudnik_update/__init__.py
- tests/test_update.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
