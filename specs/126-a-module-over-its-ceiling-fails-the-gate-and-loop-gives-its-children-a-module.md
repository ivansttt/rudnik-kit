# A module over its ceiling fails the gate, and loop.py gives its children a module

## Size: ~170 lines moved, ~40 new
Bounded growth: the kit's code grows by at most 15 lines; the test and its ceilings file are at most 45 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, the gate checks the module rule, and loop.py starts down to it.
- `tests/module_ceilings.toml` holds one line a module still over 400, `"<path under rudnik/>" = <its most lines>`, with one comment line
  saying why (the product's rule, and that each split lowers its line until the module is off the list). It starts with
  today's counts but loop.py's: `"sandbox.py" = 819`, `"plan.py" = 556`, `"build.py" = 445`, `"seats.py" = 412`,
  `"creds.py" = 401`, `"loop.py" = 740`.
- The test reads every `*.py` under rudnik/ (rglob) and fails naming each module whose line count (newlines, as `wc -l`)
  passes its ceiling in `tests/module_ceilings.toml`, or 400 when the file has no line for it or does not exist. A ceiling line for a module
  that is gone or at most 400 also fails it, so the list only shrinks.
- loop.py gives the children it starts and ends a module of their own, `rudnik/children.py`: `_adopt`, `ps_listing`, `_ps`,
  `_live`, `_gating`, `end`, `_kill_tree`, `_rows`, `_groups_below`, `_signal` and the constants only they read.
  loop.py is at most 740 lines after it.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`. With `tests/module_ceilings.toml` as above, the test names `loop.py` on the code as it is (884 > 740) and passes after the move. A temp
  copy of the rules (the test's own helper run on a temp folder) fails for a module of 401 lines with no ceiling and for a
  ceiling line naming a module of 300 lines, and passes for a module of 400 lines.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- rudnik/children.py
- tests/module_ceilings.toml
- tests/test_module_budget.py
- docs/plugins.md.d/02-ticks.md

## Depends on
-

## Out of scope
The 4,000-line total: rudnik/ is 9,714 lines, and whether the budget is cut to or rewritten is the owner's ruling.
