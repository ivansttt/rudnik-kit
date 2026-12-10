# 383 — a red main a gate carries is said

## What
When a feature's red units are red on main too, `gate._run_named` answers green with `{"main_red": units}` (rudnik/gate.py:186) and
`gate.run` writes it to the feature's log. No one is told: main stays red until a night run (plugins/night), and a box without the
night plug-in, or with nights off, never hears. The live kit met this on 3 Dec 2026 (its spec 2162).

After this change `rudnik status` says it from the ledger it already reads (`feature.records`). Under the project's name it prints one line,
`main is red at <sha12>: <units>`, where `<sha12>` is the first 12 hex of the record's `main`. It prints that line when the project's newest
`gate` record with verdict `green` names `main_red`. When the newest green gate names no `main_red`, it prints nothing. So the line stays through
the carrying feature's own landing, since a landing writes a `landed` record and no gate record. It goes away once a later gate on a mended main is green
without a carry. The rule never compares the record with origin/main's head: the carrying feature's own landing moves that head.

The gate's ledger record does not carry `main` today: `gate.run` logs only `verdict`, the NAMED keys and `seconds` (rudnik/gate.py:53-54).
This change adds `main` to the keys it logs. Spec 64 allows the extra field: a record may carry more than its kind's fields.
No new file, no alert, no blame: the night plug-in still blames.

## Acceptance
- [x] tests/test_gate.py's `test_a_failed_file_is_read_by_line_stripped_and_main_must_name_its_red` goes on after its last gate. Main carries a
  file that makes unit_b red on main as on the merge, and `gate.run(f)` answers green with `main_red == ["unit_b"]`. Then `rudnik status`'s
  stdout holds `main is red at ` followed by the first 12 hex of that record's `main`, then `unit_b`. Main then drops the file, and `gate.run(f)`
  is green with no `main_red`. `rudnik status` then prints no `main is red` line. The test fails at the base.
- [x] tests/test_gate.py, tests/test_ledger_contract.py, tests/test_status*.py and tests/test_module_budget.py pass; `ruff check` and
  `ruff format --check` are clean.

## Inputs
- what: the gate records of a project's features (`feature.records`), each now carrying `main`
- from: rudnik/gate.py `run`

## Files
- rudnik/gate.py
- rudnik/verbs/status.py
- tests/test_gate.py
- tests/grants/383-a-carried-red-main-is-said.txt

## Depends on
-

## Size
About +14 lines under rudnik/ (granted): one key in gate.py's logged tuple, a short reader and one print in status.py.

## Out of scope
- Blaming and reverting from a carry (the live kit's 2162 and 2166 took a claim and three builds for it): not wanted here.
- Comparing the record's `main` with origin/main's head: the carrying feature's own landing moves that head.
