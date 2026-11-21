# plan.py gives the check of a planner's answer a module, and is under 400

## Size: ~200 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, reading and checking a planner's answer lives in `rudnik/plancheck.py`: `Faulty`, `Planned`, `_list`, `_texts`,
`_question`, `_fields`, `_planned`, `_built`, `_references`, `_path`, `_bounds`, `_given_ids`, `_parsed`, `_specs`, `check`
and `named`. `plan.check`, `plan.named` and `plan.Faulty` stay reachable. The cut (`Cut`, `_Run`, `cut`) stays in plan.py
with the text footnotes c17 and c18 quote. plan.py is at most 400 lines and its line leaves `tests/module_ceilings.toml`.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with plan.py's line removed from `tests/module_ceilings.toml`: it fails on the code as it is (556 > 400) and passes after the move.
- [x] `just check` is green.

17 Nov 2026 (owner's session): the ceiling came from Claude refusing the build seat for about an hour ("Your organization has disabled Claude subscription access"), not this work: the gate was green at 07:17Z. Build the spec as it stands.

## Files
- rudnik/plan.py
- rudnik/plancheck.py
- tests/module_ceilings.toml

## Depends on
- 126-a-module-over-its-ceiling-fails-the-gate-and-loop-gives-its-children-a-module
