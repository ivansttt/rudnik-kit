# 385 — `seat add` keeps no copy of the role ranks

## What
`rudnik seat add <vendor> <name>` writes every role's whole ranked list into the user's `[roles]` table, with the new seat after
its vendor (plugins/workers/rudnik_workers/seat.py:55-60). A `[roles]` list replaces the shipped one whole
(rudnik/route.py:39), so from then on that box never sees a change a release makes to rudnik/roles.toml: a new vendor, a new
order. `seat remove` takes the name out but leaves the frozen lists (seat.py:75-78).

After this change `add` writes only the seat's `[vendors.<name>]` table. `route.load_ranks` reads the user's `[vendors]` table
(conf.load()). In every list, shipped or the user's own, it puts each seat with `seat_of` right after the vendor that `seat_of`
names, unless the list already names that seat. Seats of one vendor go in the order config.toml's `[vendors]` table lists them,
so the oldest comes first: after `add claude claude-2` then `add claude claude-3`, a list `[claude, codex]` reads
`[claude, claude-2, claude-3, codex]`. A seat whose vendor a list does not name is not put in that list.

`add` refuses a vendor argument that is itself a seat (its table carries `seat_of`) and names the vendor to use instead: "claude-2
is a seat of claude; run `rudnik seat add claude <name>`". So every seat's `seat_of` names a vendor that `remove` cannot take
out, and removing a seat never leaves another seat without a vendor to follow. `remove` still takes the name out of any
`[roles]` list an older kit wrote, and drops a list that then equals the shipped one.

## Acceptance
- [x] Test first: extend `tests/test_seats_add.py::test_a_second_seat_of_one_vendor_takes_the_call_when_the_first_runs_out`
  so it also asserts: after `seat add`, config.toml has no `[roles]` table, and `route.load_ranks()` names the new seat right
  after its vendor in each role that ranks the vendor. It fails at the base.
- [x] tests/test_seats*.py, tests/test_route*.py and tests/test_module_budget.py pass; `ruff check` and
  `ruff format --check` are clean.

## Inputs
- what: the user's `[vendors]` table, each seat that has `seat_of`, in the order the table lists them
- from: rudnik/route.py `load_ranks` (conf.load())

## Files
- rudnik/route.py
- plugins/workers/rudnik_workers/seat.py
- tests/test_seats_add.py
- tests/grants/385-seat-add-keeps-no-copy-of-the-role-ranks.txt

## Depends on
-

## Size
+10 lines under rudnik/ (rudnik/route.py: read `[vendors]`, group seats by `seat_of` in table order, splice them in after
each vendor). The plug-in shrinks: `_after` and the `[roles]` write go, and the refusal of a seat as the vendor adds two lines.
Grant: `rudnik +10 the ranks place each seat after its vendor`.

## Out of scope
- Mending a config.toml an older `seat add` already froze, beyond what `seat remove` does.
- A config.toml an older kit wrote with a seat whose `seat_of` names another seat: that seat is ranked only where its
  `seat_of` name is.
- A second seat for a vendor whose login is a file (seat.py:37 refuses it).
