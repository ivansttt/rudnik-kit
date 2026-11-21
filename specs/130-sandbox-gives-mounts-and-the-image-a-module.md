# sandbox.py gives its mounts and its image choice a module, and is under 400

## Size: ~220 lines moved
Bounded growth: the kit's code grows by at most 10 lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Today rudnik/ is 9,714 lines and six modules pass 400 (`wc -l`): loop.py 884, sandbox.py 819,
plan.py 556, build.py 445, seats.py 412, creds.py 401. Nothing checks the rule, so it went unseen for 100 specs.

After this, what a container is given lives in `rudnik/mounts.py`: `_image`, `_project`, `base_of`, `gives_gpu`, `_gpu`,
`_cdi_names_nvidia`, `_mount`, `_label_for_containers`, `_link_to`, `_links_folder`, `_links_place`, `_csv_field` and the
constants only they read. `SELINUX_FS`, `DEVICE_ROOT`, `VENV_FIRST`, `_spawn` and `wrapper` stay in sandbox.py (tests
patch them). sandbox.py is at most 400 lines and its line leaves `tests/module_ceilings.toml`.

The move follows the budget chain's rules:
- A move, not a rewrite: each function goes with its comments, unchanged; no behaviour changes, so every existing test
  passes with no test file edited.
- A name a test patches (`monkeypatch.setattr(<module>, "<name>", ...)`) stays defined in that module, and moved code reads
  it from there when it runs (`sandbox.END_SECONDS`, never a copy taken at import).
- A name a plug-in or a test calls as `<module>.<name>` stays reachable there, by an import in the old module.
- A footnote in `docs/plugins.md.d/` that quotes moved text names the file the text now lives in.

## Acceptance
- [ ] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, with sandbox.py's line removed from `tests/module_ceilings.toml`: it fails on the code as it is and passes after the move.
- [ ] `just check` is green.

## Files
- rudnik/sandbox.py
- rudnik/mounts.py
- tests/module_ceilings.toml

## Depends on
- 129-sandbox-gives-the-sweep-a-module
