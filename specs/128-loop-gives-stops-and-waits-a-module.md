# loop.py gives stops and waits a module of their own, and is under 400

## Size: ~190 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, how a feature waits and stops lives in `rudnik/stops.py`: `wait`, `_backoff`, `_moment`, `_wait_over`,
`_end_wait`, `_stop_finishing`, `stop`, `end_ending`, `_unfinished`, `_record_stop`, `_push_stop` and `WAITS` and `STOPS`
with the constants only they read. `loop.wait`, `loop.stop`, `loop.end_ending`, `loop.WAITS` and `loop.STOPS` stay
reachable (plug-ins call them). loop.py is at most 400 lines and its line leaves `tests/module_ceilings.toml`.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with loop.py's line removed from `tests/module_ceilings.toml`: it fails on the code as it is (570 > 400) and passes after the move.
  The footnotes c9 and c11 of `docs/plugins.md.d/04-what-may-leave-the-box.md` name rudnik/stops.py.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- rudnik/stops.py
- tests/module_ceilings.toml
- docs/plugins.md.d/04-what-may-leave-the-box.md
- docs/plugins.md.d/02-ticks.md

## Depends on
- 127-loop-gives-taking-a-spec-a-module
