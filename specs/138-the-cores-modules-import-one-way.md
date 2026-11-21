# The core's modules import one way: no module imports one that imports it back

## What
Owner, 17 Nov 2026: the code is to read as if "written by an extremely capable principal engineer". The owner's session ran rudnik-review
on the day's work (specs 126-133, which split loop, sandbox, plan, build, seats and creds under 400 lines): pylint and basedpyright both
found the splits left import cycles: `build <-> handover`, `sandbox <-> mounts`, `sandbox <-> sweep`, `children -> feature -> ledger ->
loop -> stops`, `feature -> ledger -> loop -> take`. A cycle hides which module owns what and works only by import order.

- Each cycle is broken by its direction, not by a late import: what both sides need moves down into the lower module (the new
  module, or a small shared one), and the higher module alone imports it. No `import` inside a function to dodge a cycle.
- The two ledger cycles both run through one edge: `rudnik/ledger.py`'s `check` imports `loop` inside the function to read
  `loop.STOPS` and `loop.WAITS`. Those codes are the ledger's record contract, so `STOPS` and `WAITS` move from `rudnik/stops.py`
  into `rudnik/ledger.py`. `stops.py` imports them from `ledger`, and `loop` keeps re-exporting them, so `loop.STOPS`, `loop.WAITS`
  and their readers (`rudnik/verbs/report.py`, the tests) do not change. After the move `ledger` imports no module of the package.
- `tests/test_module_budget.py` (or a sibling) gains the check: the import graph of `rudnik/` and `plugins/`, read with `ast`, has no
  cycle; a failure names the cycle. An edge is every `import`/`from` of the package's own modules wherever it sits in the file
  (walk the whole tree with `ast.walk`, not just the module's top level), so an import inside a function is an edge too and cannot
  hide a cycle.

## Acceptance
- [x] Test first: the check above fails on main naming one of the five cycles, then passes; no module grows past its 400-line ceiling.
- [x] `rudnik/ledger.py` has no `import` inside a function, and `STOPS`/`WAITS` are defined there; `loop.STOPS` and `loop.WAITS` still resolve.
- [x] Bounded growth: `rudnik/` grows by no more than 10 lines.

## Files
- rudnik/build.py
- rudnik/handover.py
- rudnik/sandbox.py
- rudnik/mounts.py
- rudnik/sweep.py
- rudnik/children.py
- rudnik/feature.py
- rudnik/ledger.py
- rudnik/loop.py
- rudnik/stops.py
- rudnik/take.py
- tests/test_module_budget.py

## Size
~40 lines
