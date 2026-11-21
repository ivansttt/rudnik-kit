# The gate runs the project's check with no network

## Size: ~130 lines

## What
After this, one function judges a built branch: the project's own check, run on the branch merged
with `main` as it is now, in a container with no network and no credential. Why on the merge: what
lands is the merge, so the merge is what must be green. Why no network: the check is code a model
wrote, and it must not be able to send anything anywhere. Why the gate installs for itself: what
the builder left in its own `/deps` is a model's to write, and the diff a reviewer reads does not
show it. Why it installs anew for every merge: an environment that only grows still holds what an
earlier merge installed, and a branch that drops a dependency it still imports would be green
here and red on a clean box.

`gate.run(f)` returns one line and a record. It writes nothing to the status: it runs beside the
review, and their parent saves both results (spec 024).
1. It fetches the project's `main` into `f.repo`. A head the status records as green on this
   very `main` is not judged again: `green`, with the same record. Else it merges `main` with the
   branch's head in git's object store alone (`git merge-tree`), touching no work tree. A
   conflict answers `red Main moved and your branch no longer merges: merge host/main, resolve
   the conflict with one targeted change, run the tests, commit.` No check runs.
2. It writes the merge as a commit on no branch (parents: `main`, the head) and clones `f.repo` at
   that commit into a scratch folder of the feature with `git clone --no-local --no-hardlinks`.
   The scratch clone owns its objects: no hard link into `f.repo`, no
   `.git/objects/info/alternates`, no shared object directory. Why: setup and the check get the
   scratch tree read-write, and a hard-linked object is the host's own file; code that chmods and
   rewrites it would corrupt `f.repo` through the mount.
3. **Setup, with the network.** `build.setup` (spec 020) on the scratch tree with `deps/gate`,
   which it empties first: every merge the gate judges gets an install of its own. A failure
   answers `cannot setup failed: <its last line>`.
4. **The check, with none.** The project's `check` runs in a `gate` sandbox on the same tree and
   the same `deps/gate`, under `limits.gate.minutes`, with two variables in its environment:
   - `RUDNIK_BASE`: the `main` commit;
   - `RUDNIK_CHANGED`: what landing the merge changes on `main`, exactly
     `git -c core.quotePath=true diff --name-only --no-renames <main> <merge>`: git's quoting
     always on, whatever the host's config says, so a name with a byte that is not UTF-8 or a
     non-ASCII byte arrives C-quoted (`"caf\303\251.txt"`), one path a line, sorted, no blank line.
     A path only `main` changed is not in it (the merge holds `main`'s side). A deleted path is
     in it. A rename is a deletion and an addition: both the old and the new path are in it.
   Its output is appended to `work/gate.log`; the gate notes the log's size before the check.
5. Exit 0 answers `green`. Exit 124 answers `red out of time after <N> minutes`. Any other exit
   answers `red` and the last 40 lines of what this check appended to `work/gate.log` (the bytes
   past the size noted in 4, never an earlier run's); when it appended nothing, `red the check
   exited <N> with no output`. `sandbox.Cannot` answers `cannot <why>`.
6. The record is `{"main", "head", "merge", "verdict"}`. The scratch folder is removed whatever
   the end. Of `deps/gate`, only the download caches serve the next gate. One `gate` record with
   the verdict and the seconds goes to the ledger.

A red is the builder's next brief. A `cannot` is not the builder's fault and never costs a round
(spec 027).

### The fake podman answers `ps` (planner, 13 Nov 2026)
Spec 46 landed on main (6735816): `sandbox.run` and `sandbox.wrapper` now sweep before they start
anything, and the sweep json-parses `podman ps --all --filter label=rudnik.owner --format json`.
Real podman with no such containers prints `[]`. A fake that prints nothing makes the sweep raise
`Cannot` (`cannot podman ps listing ...`), which is the fake being wrong, not the sweep: the sweep
stays strict and `rudnik/sandbox.py` is not changed by this spec.
- The fake `podman` in `tests/test_gate.py` records every call's argv as before, and when its first
  argument is `ps` it also prints `[]` to stdout. Its comment says so ("every call succeeds; `ps`
  lists no containers, as `[]`"). This is part of this spec, not a weakened locked test: no
  assertion changes.
- A "container" in the acceptance is a `run` (or `create`) call of the fake. The `ps` (and any
  `rm`) calls the sweep makes are not containers and are not counted in "two ran, in this order".
- `tests/test_tree.py::test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container`
  fails on main for the same cause in that file's own fake. That is spec 49-020-review-left's to
  fix; it is outside this spec's ## Files, and the builder neither edits nor blocks on it.

## Acceptance
- [x] `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now`, with no sandbox, on a project
  whose check is `test -f feature.txt && ! test -f broken.txt`:
  - a branch without `feature.txt` answers `red`, and the answer holds the check's last lines;
  - a branch with it answers `green`, and the record names the `main` and the head it judged;
    with that record in the status, a second run starts no check and answers `green`;
  - after `main` gains `broken.txt` on the remote, the same head answers `red`: the merge is judged;
  - a branch and a `main` that change one line two ways answer the conflict line, and the check's
    log is not written;
  - a check that sleeps past a clock of one second answers `red out of time`;
  - `status.json` is byte for byte unchanged after every case, and no scratch folder is left.
- [x] `test_the_gate_red_quotes_only_this_check`, with no sandbox: a check that prints `first-run`
  and exits 1 answers `red` with `first-run`; after the check changes (a new head) to print
  `second-run` and exit 1, the answer holds `second-run` and not `first-run`; a check that prints
  nothing and exits 3 answers `red the check exited 3 with no output`.
- [x] `test_the_gate_names_what_the_merge_changes`, with no sandbox, on a check that copies its
  environment into a file outside the tree: `RUDNIK_BASE` is `main`'s commit; with a branch that
  edits `a.txt`, deletes `b.txt` and renames `c.txt` to `d.txt`, and a `main` that has since gained
  `e.txt`, `RUDNIK_CHANGED` is exactly `a.txt`, `b.txt`, `c.txt`, `d.txt`, one a line, sorted.
- [x] `test_the_scratch_clone_shares_no_object_with_the_repo`, with no sandbox: a check that runs
  `chmod -R u+w .git/objects` and overwrites every file under `.git/objects` with garbage, then
  exits 0; after the gate, `git -C f.repo fsck --full` passes and `main` and the head still read;
  a check that lists `.git/objects/info/alternates` finds none.
- [x] `test_the_gate_installs_anew_with_the_network_and_checks_without`, on a project with a
  `setup`:
  - with a fake `podman` that records each call and prints `[]` for `ps` (see above), two
    containers ran, in this order: the kind `setup` with the network, then the kind `gate` with
    `--network none`; both mount the same scratch tree and `deps/gate` at `/deps`, and neither
    mounts `deps/build`, a home or a credential;
  - a project whose `setup` exits 1 answers `cannot setup failed`, and no `gate` container ran;
  - with no sandbox, a setup that makes one empty file in `$RUDNIK_DEPS` for each name in the
    tree's `wants`, and a check of `test -f "$RUDNIK_DEPS/six"`: with `six` in `main`'s `wants`
    the gate is `green`; after `main` drops that line, the next gate of the same head is `red`,
    because the file the first gate installed is gone; a file planted in `deps/gate/pip` is
    still there.
- [ ] `tests/test_gate.py` passes whole on the merge with `main`, with `rudnik/sandbox.py` unchanged.
- [ ] `just check` is green, except suites outside ## Files that fail the same way on main
  (`tests/test_tree.py` until 49-020-review-left lands).

## Files
- rudnik/gate.py
- tests/test_gate.py

## Depends on
- 020-the-builders-tree-is-given-set-up-and-taken-as-bundles
- 46-a-container-ends-with-what-started-it
