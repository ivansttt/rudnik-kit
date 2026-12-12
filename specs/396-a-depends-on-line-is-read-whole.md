# 396 — a Depends on line is read whole

## What
`rudnik/spec.py::depends` reads one name a line: `_bullets` keeps a bullet's first word and drops the rest. A spec written
by hand often names its waits on one line, and both ways of doing so go wrong in silence:

- `- 101-a-first, 104-a-second` gives the one name `101-a-first,` with its comma. No line of the order is called that, so
  `take._free` never finds it landed and the spec is never taken; no stop, no word on the board says why.
- a bare line `101-a-first, 104-a-second` gives nothing, since `101-a-first,` is no slug. The spec is taken before either
  has landed.

After this change a line under `## Depends on` gives every name of its leading comma list. The line (after its `- ` when it
is a bullet) is cut at its commas; the first word of each piece, backticks removed, is a name while it is a slug
(`_SLUG`), and the list ends at the first piece whose first word is none. So `- 101-a-first, 104-a-second` and
`101-a-first,104-a-second   # both add the reader` each give both names, `- 101-a-first (it adds the reader, as 104 said)`
gives one, and prose still gives nothing. A bullet whose first word is no slug gives that word as today (a mistyped name
keeps the spec waiting, as now). `## Files` is read as it is: a path may hold a comma.

Every reader of a spec's waits goes through `spec.depends` (the take, the lock, status, push), so they change together and
no caller is touched.

## Acceptance
- [x] Test first: the existing walk `tests/test_spec.py::test_a_hand_written_spec_waits_for_a_building_spec_on_its_bare_file_lines`
  goes on; no new test. After its last line it reads four more texts with `spec.depends`, each a `## Depends on` section
  alone: the bullet `- 101-the-landed-one, 100-the-building-one` and the bare line
  `101-the-landed-one,100-the-building-one   # both` each give `["101-the-landed-one", "100-the-building-one"]`; the bullet
  ``- `101-the-landed-one` (as 100-the-building-one, said)`` gives `["101-the-landed-one"]`; the bare line
  `Spec 101-the-landed-one, then 100-the-building-one.` gives `[]`. Then, with a spec whose only wait is the first of
  these bullets, `take._free` is false while the order holds 100 as building and true once both lines read landed. It
  fails at the base (the first text gives `["101-the-landed-one,"]`), then passes.
- [x] tests/test_spec.py and tests/test_plan_faults.py pass.

## Inputs
- what: the reader of a spec's sections, and the walk of a hand-written spec
- from: rudnik/spec.py, tests/test_spec.py

## Files
- rudnik/spec.py
- tests/test_spec.py
- tests/grants/396-a-depends-on-line-is-read-whole.txt (only when the lines under rudnik/ grow net)

## Depends on
-

## Size
~8 lines of code, ~20 of test.

## Out of scope
A name under Depends on that no line of the order holds (the spec waits, as today). The plan's own check of a planned
spec's waits. Comma lists under `## Files`.
