## What happened: the ledger and the beats

- **The ledger** is `ledger.jsonl` in the project's state folder (`$RUDNIK_STATE/<project>/`, by default
  `~/.local/state/rudnik/<project>/`), one JSON record a line. Read it with `rudnik.feature.records(project)`.[^c6]
  Every record carries `at`, `box`, `project`, `spec` and `kind`, each a string,[^c7] and `v`, the version of the
  contract below, now 1.[^c12][^c23]
- **The contract.** `KINDS` in `rudnik/ledger.py` names each kind and the fields a record of it carries:[^c13]

  | kind | fields |
  |---|---|
  | `take`, `freed` | `claim` |
  | `call` | `role`, `seat`, `model`, `family`, `state` (the call's end state), `seconds` |
  | `gate` | `verdict` (first word of the gate's line, e.g. `green`), `seconds` |
  | `review` | `verdict`, `blocking`, `model`, `family` |
  | `wait` | `code` (in `ledger.WAITS`), `why`, `until` (epoch seconds, or null) |
  | `stop` | `code` (in `ledger.STOPS`), `why`, `round` |
  | `landed` | `commit`, `claim`, `rounds`, `authors`, `reviewer`, `waited` |
  | `cut` | `specs`, `question` |

  - A `review`'s `verdict` is the first word of the review's line: `clean`, `findings`, `wait` or `failed`.[^c14]
    Its `blocking` is the count of blocking findings, 0 for every verdict but `findings`.[^c15] Its `model` and
    `family` are null when no seat answered.[^c16]
  - A `cut` lists in `specs` the spec names it wrote, with `question` null; when the planner asked, `specs` is
    empty and `question` holds the question.[^c17][^c18]
  - Every field of a record's kind is present: an outcome with no value for it writes null, or an empty list for
    a list field. The writer refuses, with `ValueError`, a kind outside `KINDS`, a record that lacks a field of its
    kind, and a stop or wait `code` outside the core's words, and writes nothing of it.[^c19][^c20]
  - A record may carry more fields (`head`, `line`, `holder`, `stopped`); those are not the contract and change
    without a new `v`.[^c21]
  - A `landed` record is all that is left of its feature: the landing removes the feature's folder.[^c22]
- **The beats** are git refs `refs/rudnik/beat/<box>-<id>` on the project's remote, one for each home,
  fetched into the kit's clone at `<state folder>/<project>/main`.[^c8] Each ref's commit message is one JSON
  record that names the claims its home holds; a claim that no beat names is freed five minutes after a home first saw
  it unnamed.[^c10]

A plug-in reads these and never writes the core's files: not the ledger, not a feature's status, not the
order, not a beat ref. What it keeps of its own goes in a place of its own.

[^c6]: rudnik/feature.py "return conf.state_dir() / project_name / LEDGER"
[^c7]: rudnik/feature.py "The fields every ledger record carries, each a string."
[^c8]: rudnik/ticks/beat.py "the id made once in its state folder, so two boxes that share"
[^c10]: rudnik/ticks/beat.py "freed once this home first saw it unnamed five minutes ago"
[^c12]: rudnik/ledger.py "the version every record carries"
[^c13]: rudnik/ledger.py "The ledger's contract (spec 64): the version every record carries and the fields each kind of record must carry."
[^c14]: rudnik/review.py "verdict=line.split(maxsplit=1)[0],"
[^c15]: rudnik/review.py "The role's end as one of four answers, its record (only clean has one) and its count of blocking findings."
[^c16]: rudnik/review.py "No seat answered: the seat's fields are null."
[^c17]: rudnik/plan.py "wrote.update(specs=names, question=None)"
[^c18]: rudnik/plan.py "wrote.update(specs=[], question=str(question))"
[^c19]: rudnik/feature.py "A record off the ledger's contract raises ValueError and writes nothing."
[^c20]: rudnik/ledger.py "missing = [field for field in KINDS[kind] if field not in fields]"
[^c21]: rudnik/ledger.py "A record may carry more fields than its kind's; those are not the contract and change without a new"
[^c22]: rudnik/land.py "record of this claim, remove the feature's folder; the answer."
[^c23]: rudnik/ledger.py "V = 1"
