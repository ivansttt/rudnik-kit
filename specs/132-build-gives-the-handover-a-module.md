# build.py gives the tree's handover a module, and is under 400

## Size: ~190 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, giving the builder its set-up tree and taking its work back lives in `rudnik/handover.py`: `give`, `setup`,
`install`, `take`, `_publish`, `_not_handed`, `_refused`, `_empty_but_caches`, `_setup_line` and the constants only they
read. `build.give`, `build.setup`, `build.install` and `build.take` stay reachable; `BUNDLE_CAP_BYTES` and `SETUP_SECONDS`
stay in build.py (tests patch them). build.py is at most 400 lines and its line leaves `tests/module_ceilings.toml`.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with build.py's line removed from `tests/module_ceilings.toml`: it fails on the code as it is (445 > 400) and passes after the move.
- [x] `just check` is green.

## Files
- rudnik/build.py
- rudnik/handover.py
- tests/module_ceilings.toml

## Depends on
- 126-a-module-over-its-ceiling-fails-the-gate-and-loop-gives-its-children-a-module
