# sandbox.py gives the sweep of dead owners' containers a module

## Size: ~250 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, ending a container and finding and ending what a dead kit process left live in `rudnik/sweep.py`: `_ask`,
`_listed`, `_end`, `_end_all`, `_left`, `_sweep`, `_owners`,
`_podman_pair`, `_kill_left_clients`, `_kill_and_wait`, `_me`, `_judge`, `_stat` and the constants only they read.
`sandbox.sweep`, `sandbox.end` and `sandbox._owners` stay reachable; `END_SECONDS` and `_spawn` stay in sandbox.py (tests patch them).
sandbox.py's line in `tests/module_ceilings.toml` drops to 570, and sandbox.py is at most 570 lines (measured 17 Nov 2026: the listed functions are 227 lines, about 255 with their blank lines and constants, so 819 drops to about 567 with the import back).

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## The tests commit
The locked test already exists on main (spec 126). This spec's tests commit is one line and nothing else: in
`tests/module_ceilings.toml`, `"sandbox.py" = 819` becomes `"sandbox.py" = 570`, with an Acceptance-Tests trailer naming
`tests/test_module_budget.py::test_no_module_passes_its_ceiling` for box 1. It fails on main's code (sandbox.py:
819 > 570), so it is the test-first proof. The branch already holds current main (132 is in it), so no merge is needed.
If the branch does not yet hold that one-line commit, make it as the branch's first commit; an earlier object of it
outside the branch's history does not count and need not be recovered. The kit's rule holds: there is one tests commit
on the branch, it may be amended after a refusal (amend that same commit's message as the kit asks), and there is never
a second. The move goes in the commits after it.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with sandbox.py's ceiling in `tests/module_ceilings.toml` lowered to 570 by the branch's single one-line tests commit: it fails on the code as it is and passes after the move.
- [x] `just check` is green.

17 Nov 2026 (owner's session): the ceiling came from Claude refusing the build seat for about an hour ("Your organization has disabled Claude subscription access"), not this work. Build the spec as it stands.

## Files
- rudnik/sandbox.py
- rudnik/sweep.py
- tests/module_ceilings.toml

## Depends on
- 126-a-module-over-its-ceiling-fails-the-gate-and-loop-gives-its-children-a-module
