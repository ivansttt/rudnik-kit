# seats.py and creds.py fit in 400 lines, and no module passes 400

## Size: ~15 lines deleted
Bounded growth: the kit's code shrinks by at least 13 lines; nothing is added.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "From the
private kit": "The public core has a budget: **4,000 lines of code, no module over 400** ... A spec that would pass the
budget deletes first." Specs 128, 130, 131 and 132 split loop.py, sandbox.py, plan.py and build.py. Two modules are still over
400 (`wc -l` on main): seats.py 412 and creds.py 401. `tests/module_ceilings.toml` lets them stay there.

After this, seats.py and creds.py are at most 400 lines each, by deleting lines in place. Nothing moves to another
module and no module is added. What may go:
- a helper that copies one already in `rudnik/cli.py` or `rudnik/conf.py`, replaced by a call to that one;
- a comment that only says what the next line of code already says;
- a constant used once, inlined where it is used;
- blank lines or wrapped lines that `just fmt` does not put back.
`tests/module_ceilings.toml` then lists nothing, so it is deleted. From then on the test holds every module to 400.

The deletes follow these rules:
- No behaviour changes. Every existing test passes and no test file is edited.
- A name a test patches (`monkeypatch.setattr(seats, "<name>", ...)` or `creds`) stays defined in its module, and code reads
  it from there when it runs. Such a constant is never inlined.
- A name a plug-in or a test calls as `seats.<name>` or `creds.<name>` stays reachable there. A helper replaced by
  the one in cli.py or conf.py is kept as an import under the old name.
- A docstring that says what a function promises stays. Only a comment that repeats its code goes.

## Acceptance
- [x] Test first: `tests/test_module_budget.py::test_no_module_passes_its_ceiling`, unedited, with `tests/module_ceilings.toml` deleted: it fails on the code as it is (seats.py 412, creds.py 401) and passes after the deletes.
- [x] `wc -l rudnik/seats.py rudnik/creds.py` shows each at 400 or fewer, and no file is added under rudnik/.
- [x] `just check` is green.

## Files
- rudnik/seats.py
- rudnik/creds.py
- tests/module_ceilings.toml

## Depends on
- 128-loop-gives-stops-and-waits-a-module
- 130-sandbox-gives-mounts-and-the-image-a-module
- 131-plan-gives-its-answer-check-a-module
- 132-build-gives-the-handover-a-module
