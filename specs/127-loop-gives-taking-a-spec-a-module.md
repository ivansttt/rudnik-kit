# loop.py gives taking a spec a module of its own

## Size: ~170 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, the taking of a ready spec lives in `rudnik/take.py`: `free_slots`, `two_families`, `_take`, `_main_reader`,
`_Pass`, `_first_ready`, `_asked`, `_start_at`, `_free`, `_take_one` and the constants only they read. loop.py's line in
`tests/module_ceilings.toml` drops to 570, and loop.py is at most 570 lines.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in; a footnote that quotes
  text which does not move keeps the file it names.

## Acceptance
- [ ] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with loop.py's ceiling in `tests/module_ceilings.toml` lowered to 570: it fails on the code as it is and passes after the move. In
  `docs/plugins.md.d/97-a-plug-in-holds-a-ready-spec-and-names-its-start.md`, the footnotes that quote rudnik/loop.py today (h3, h5, h6, h7, h8, h9, h10, h11 and h12) name rudnik/take.py; h1, h2 and h4 quote rudnik/cli.py, which does not move, and still name rudnik/cli.py.
- [ ] `just check` is green.

17 Nov 2026 (owner's session): the ceiling came from Claude refusing the build seat for about an hour ("Your organization has disabled Claude subscription access"), not this work. Build the spec as it stands.

## Files
- rudnik/loop.py
- rudnik/take.py
- tests/module_ceilings.toml
- docs/plugins.md.d/97-a-plug-in-holds-a-ready-spec-and-names-its-start.md

## Depends on
- 126-a-module-over-its-ceiling-fails-the-gate-and-loop-gives-its-children-a-module
