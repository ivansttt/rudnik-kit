# A red unit is run again alone, and a red that main has too is not the branch's

## What
20 Nov 2026: one flaky unit costs a feature one of its three rounds, and a red that main already has is charged to the branch.
The gate runs the project's check as one opaque `sh -c`, so it cannot know a unit by itself. After this, the check tells it.
This covers the gate's own path only (`gate._judge` with no runner plug-in). A runner plug-in keeps its own line.
- **Named.** The check runs with `RUDNIK_FAILED=.rudnik-failed`, a path relative to the tree it runs in, the same inside a
  container and with no sandbox. A check that exits red may write there the units that failed, one per line, in the form its
  `RUDNIK_ONLY` reads. A red with no such file, or an empty one, is red as today.
- **Fresh each run.** Every run (the first, the one again on the merge, the one on main) is on a tree cloned fresh for it, the
  old tree removed first as `gate.check` does, and `.rudnik-failed` is removed from that tree before the check starts, so a
  file the commit carries, or one an earlier run left, never names a unit. Removing it never follows a link.
- **Read as untrusted.** The file is written by code in the sandbox, so the host reads it the way it reads nothing else:
  opened with `O_NOFOLLOW | O_NONBLOCK` and taken only when `fstat` says a regular file, at most 64 KiB, UTF-8. Each
  non-blank line, stripped, is a unit: 1 to 200 characters, none of them whitespace or a control character; at most 100
  units, deduplicated. A link, a fifo, a folder, a bigger file, bad UTF-8 or any line out of that form, and the file names
  no unit: red as today. Nothing in it is run by the host or put in a shell; the units reach the check only through
  `RUDNIK_ONLY` (space-joined) and the record only as a sorted list of strings.
- **Flaky.** The named units are run once more on the merge, alone, with `RUDNIK_ONLY` set to them (`_set_up_and_check`'s
  `only`). A green run answers `green`, and the record gains `flaky`: the units, sorted.
- **Main's own.** The units still red, as the second run's `RUDNIK_FAILED` names them (all of the first run's units when it names
  none), are run once on main's commit alone. Main is set up as the gate sets up the merge, with `RUDNIK_ONLY` set to those units.
  When every one of them is red there too, the answer is `green`, and the record gains `main_red`: those units, sorted. Otherwise
  the answer is the first run's red, with its tail as today.
- A kill, a clock or a `cannot` in either run answers as that run does, never green.
- With nothing run again, the record keeps its four keys. `flaky` and `main_red` appear only when they name a unit, and the
  `gate` ledger record carries them too.

## Acceptance
- [x] Test first: extend `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` in `tests/test_gate.py` with these
      checks, under `sandbox = "none"` as the walk runs:
      - A check that writes `unit_a` to `$RUDNIK_FAILED` and exits 1, unless `RUDNIK_ONLY` is set, answers `green` with
        `flaky == ["unit_a"]`.
      - A check that writes `unit_b` and exits 1 while `broken.txt` is in its tree answers `green` with
        `main_red == ["unit_b"]` when `broken.txt` is on main.
      - The same check answers `red` when `broken.txt` is on the branch alone.
      - Stale: a check that exits 1 and writes nothing, on a branch whose commit carries a `.rudnik-failed` naming `unit_a`,
        answers `red` with neither `flaky` nor `main_red`.
      - Untrusted: a check that makes `$RUDNIK_FAILED` a link to a file outside its tree naming `unit_a`, and exits 1 unless
        `RUDNIK_ONLY` is set, answers `red`.
      Each `green` goes through `loop.settle` with the feature at `gated` and leaves the round where it was. On the kit as it
      is, the first two are red.
- [x] The suites of the files below are green.
- [x] Bounded growth: `rudnik/` grows by no more than 50 lines.

## Files
- rudnik/gate.py
- tests/test_gate.py

## Size
~45 lines in rudnik (the env, the fresh tree and the removal, the guarded read ~12, the run again on the merge, the run on
main, two record keys), ~45 in the walk

## Depends on
- 190-the-gate-tells-a-kill-a-clock-a-flaky-unit-and-main-s-own-red-from-the-branch-s-red
