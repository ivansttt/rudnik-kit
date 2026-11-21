# The ledger holds to one contract

## Size: ~130 lines

## What
A plug-in knows what happened by reading the ledger. So the ledger's records have one fixed shape, a
contract with a version. A record off that shape is a bug, found when it is written and not by a
plug-in a month later.

- **The common fields.** `rudnik/ledger.py` holds `V = 1` and `KINDS`, a map from each kind of
  record to the fields it must carry. Every record also has the five common fields (`at`, `box`,
  `project`, `spec`, `kind`) and `v`, which `feature.log` writes as `ledger.V`.
- **The table.** Each kind's fields and their values:

  | kind | fields |
  |---|---|
  | `take`, `freed` | `claim` (str) |
  | `call` | `role`, `seat`, `model`, `family`, `state` (the call's end state), `seconds` (number) |
  | `gate` | `verdict` (first word of the gate's line, e.g. `green`), `seconds` (number) |
  | `review` | `verdict`, `blocking`, `model`, `family` |
  | `wait` | `code` (in `loop.WAITS`), `why` (str), `until` (epoch seconds, or null) |
  | `stop` | `code` (in `loop.STOPS`), `why` (str), `round` (int) |
  | `landed` | `commit`, `claim`, `rounds`, `authors`, `reviewer`, `waited` |
  | `cut` | `specs`, `question` |

  - **`review`.** `verdict` is the first word of the review's line, one of `clean`, `findings`,
    `wait` or `failed`. `blocking` is the count of blocking findings (int): 0 for every verdict
    but `findings`. `model` and `family` are the seat's, or null when no seat answered.
  - **`cut`.** `specs` is the list of spec names the cut wrote, empty when the planner asked.
    `question` is the question text when it asked, and null when it cut specs.
  - **Absent values.** A field in the table is always present. When an outcome has no value for
    it, the value is JSON null, or an empty list for a list field.
  - **Extra fields.** A record may carry fields beyond its kind's, such as `head`, `line`,
    `holder` and `stopped`. Those are not the contract and can change without a new `V`.
  - **No own-family review.** There is no field for a review by the builder's own family, because
    there is no such review.
- **The writer refuses a record off its shape.** `feature.log` and `Feature.log` raise
  `ValueError` for:
  - a kind `KINDS` does not hold;
  - a record that lacks one of its kind's fields;
  - a `code` outside `loop.STOPS` or `loop.WAITS` (spec 027) for its kind.

  `feature` reads `KINDS` from `ledger`. The stop and wait codes are checked where the circular
  import allows, for example by `ledger` importing `loop` lazily.
- **The producers that change to fit.**
  - `review.run` writes `verdict` and `blocking` from `_judged`'s answer.
  - `plan` writes a `cut` record with `specs` and `question` instead of `line` and `said`. It
    still writes none for a stale cut.
  - The loop's `stop` records carry `why`, the stop's own why.
  - Any other writer that the walk shows off the table is fixed the same way.
- **The existing ledger tests.** `tests/test_feature.py` and `tests/test_feature_edges.py` write
  the made-up kinds `taken`, `built` and `gated`. They move onto the contract:
  - `take` with a `claim`;
  - `gate` with `verdict` and `seconds`, keeping `green` as an extra field.

  Each keeps every check it makes (the five fields, the order, the torn line, the folder
  removed). Only the kinds and the fields they write change. This is the contract's change, not a
  weakened test.
- **A `landed` record is its feature's whole story** (spec 025): the landing deletes the folder,
  and the ledger is what is left to read.
- `docs/plugins.md` gains the table, `v`, the review and cut values, and the null rule.

## Acceptance
- [x] `test_every_record_of_a_whole_walk_fits_the_contract`: after spec 026's walk and spec 027's
  stop and wait, plus a clean review and a plan cut, every ledger record has:
  - the five fields and `v` equal to 1;
  - a kind in `KINDS`, and every field of that kind;
  - for `review`, a `verdict` in the four words and an int `blocking`.

  Then `Feature.log("nope")`, a `gate` record with no `verdict` and a `stop` record with the code
  `other` each raise `ValueError`.
- [x] `just check` is green.

## Files
- rudnik/ledger.py
- rudnik/feature.py
- rudnik/review.py
- rudnik/plan.py
- rudnik/loop.py
- rudnik/ticks/beat.py
- docs/plugins.md
- tests/test_feature.py
- tests/test_feature_edges.py
- tests/test_ledger_contract.py

## Depends on
- 037-a-plug-in-adds-a-verb-and-a-tick-and-reads-the-ledger
