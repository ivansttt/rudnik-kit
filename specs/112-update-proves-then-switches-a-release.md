# The update plug-in proves the newest origin release by hand

## What
Split from 92-the-update-plug-in-follows-the-newest-release, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/92-the-update-plug-in-follows-the-newest-release on GitHub: reuse what holds. The loop's switch and put-back are cut off into 115-update-switches-a-proved-release, which depends on this spec.

After this, `rudnik update` on a box with the update plug-in finds the kit's newest release on origin, proves it beside the running kit and records the verdict. Nothing installed is touched. Ported from the private kit's roll. Its proven rules: the new kit is proved beside the old before anything is switched (11 Nov 2026); a release that failed its self-check is never tried again (10 Nov 2026); a check that gave no verdict is 'not yet', never a rejection. The core does not change. The plug-in package is at most 160 lines; this is a measure the feature lands with, not a reason to stop.

- **The package.** `plugins/update/`, laid out as spec 90 says: distribution `rudnik-update` with a `rudnik.verbs` entry point `update`. Its own state is `<state folder>/update/` (`conf.state_dir()`).
- **The checkout** is the one the running kit was installed from: the `url` of the `rudnik` distribution's `direct_url.json` (a `file://` path).
- **A release** is a tag `v<major>.<minor>.<patch>` on the checkout's `origin`. It is read from the origin itself (`git ls-remote --tags origin`) and then fetched. A tag that is only in the local checkout is never a release. A pass picks the highest tag above the running version (`rudnik.verbs.version.declared_version()`) that is not in `<state>/update/rejected` (one tag a line). It never proves an older or equal tag.
- **The carried plug-ins.** Before anything is installed, the pass reads every installed plug-in distribution's `direct_url.json`. A plug-in is carried when that path is inside the checkout. Its new path is the same relative path in the tag's tree. The proof installs carried plug-ins only from their new paths.
- **Proof beside the old.** The tag is checked out as a worktree of the checkout at `<state>/update/<tag>/tree`. It is installed with the carried plug-ins' new paths into `<state>/update/<tag>/venv` by `uv venv` and `uv pip install`. The proof is that venv's `rudnik doctor`, bounded to 300 s:
  - Exit 0 writes `<state>/update/<tag>/proved`, result `proved`, line `update: <tag> proved; the loop switches it`. A proved tag is never proved twice. A later pass that finds it proved ends with result `waiting` and the same line.
  - Nonzero adds the tag to `rejected`, result `rejected`, line `update: <tag> rejected: <doctor's last line>`.
  - Cannot start, or runs past 300 s: no verdict. It writes no `proved` and does not reject. Result `not-yet`, line `update: <tag> not yet: <why>`. The next pass proves again.
  - No tag above the running version: result `none`, line `update: <version> is the newest`.
- **One pass at a time.** Each pass holds an exclusive non-blocking `fcntl.flock` on `<state>/update/lock` from its start to its end. Every git, uv and doctor step happens under it, so two passes never share the worktree, venv, proof or `rejected` at once. A pass that cannot take the lock does not run.
- **`rudnik update`** does one pass now, prints its lines and exits 0. When the pass could not run (no checkout, no `uv` on PATH, origin unreachable, or the lock is held), it prints one line saying why and exits 2. The lock line is `update: another pass is running`.
- Each pass that runs appends one JSON line to `<state>/update/log.jsonl`: `at`, `from`, `to` (or null), `result` (`none`, `proved`, `waiting`, `rejected` or `not-yet`). A pass that could not run appends nothing.

## Acceptance
- [x] Test first: `tests/test_update_release.py::test_by_hand_a_pass_proves_the_newest_origin_release`, the plug-in installed with `kit.plugin("update", ...)`. A temp origin has tags `v0.1.0`, `v0.0.9` and `v0.2.0`. `v0.1.0` is the running version, faked through a stand-in `direct_url.json` and version. The checkout also has a local-only tag `v0.3.0`, and a carried plug-in sits inside it. A stand-in `uv` on PATH records its arguments. It makes a stand-in `rudnik` whose `doctor` exits 0, exits 1 or cannot start, as a marker file says. Keep the stand-ins as importable helpers, because the next spec's test reuses them. The walk checks these points:
  - With a doctor that cannot start, `rudnik update` leaves `v0.2.0` neither proved nor rejected, and the next `rudnik update` proves it again.
  - A green proof writes `proved`, prints `update: v0.2.0 proved; the loop switches it`, exits 0 and runs no `uv tool install`.
  - The proof's install carries the plug-in's path inside the `v0.2.0` tree.
  - A further `rudnik update` proves nothing again.
  - `v0.0.9` and `v0.3.0` are never checked out or installed.
  - An origin tag `v0.2.1` whose proof doctor exits 1 is written to `rejected` and is never proved again.
  - While another process holds `<state>/update/lock`, `rudnik update` prints `update: another pass is running`, exits 2, runs no `uv` and appends no line.
  - Each pass that runs appends one line to `log.jsonl`.
  On the code as it is the walk fails.
- [x] `just check` is green.

## Files
- plugins/update/pyproject.toml
- plugins/update/rudnik_update/__init__.py
- tests/test_update_release.py
