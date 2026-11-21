# `report` is the ready bar's evidence

## Size: ~110 lines of code, and one page

## What
After this, a tester sends one file that says how the install and the first landing went, and the
owner has one page that says how the ready bar is run and how the repository becomes public. Why a
file sent by hand: the kit has no telemetry and never will, and the tester must be able to read
every line before it leaves the box.

Why the report holds no text: a reason is whatever a tool said. A check's last lines can hold a
path or a secret a test printed; a remote's refusal holds its address and a user name; a runtime's
last words hold a home folder. Cutting such a string to 200 characters does not clean it. So the
report is built from an **allow-list**: numbers, yes or no, and words out of fixed lists the kit
ships. No string that a tool, a model, a file or the user wrote is ever copied into it.

`rudnik report [project]` writes `rudnik-report.md` in the current folder and prints its path.
**Which projects it reads** is the rule `status` uses (spec 028): bare `rudnik report` reads every
project in `project.projects()`, all in one report; `rudnik report <name>` reads that one alone.
A name that is not in `project.projects()`, or more than one name, is refused with `cli.Refused`
and exit non-zero, and no file is written or overwritten, so a typo never yields a report that
looks valid with no landings and no stops. With no project at all, bare `rudnik report` still
writes the box's lines and none for specs. No project's name is in the file: specs of every project
read are numbered together, `spec 1`, `spec 2`, in the order of their `landed` records' times.

Each value is one of the kinds in brackets, and anything else is the word `other`:
- the kit's version [its own]; the distribution [one of a shipped list] and its major version
  [number]; cores, memory and free disk [numbers]; GPU [`yes`, `no`]; runtime [`podman`, `docker`,
  `none`]; WSL [`yes`, `no`];
- the seats: family and vendor [names of the shipped `vendors.toml`; a vendor the user added is
  `other`], `cli` or `key`, the CLI's version [digits and dots], `ready` or `needs`;
- the limits in use [numbers], and the names of the limits the user overrode [the kit's own keys];
- for each landed spec, as `spec 1`, `spec 2`: seconds from take to landing, rounds, the families
  that wrote and the family that reviewed, and seconds waited by wait code (`loop.WAITS`);
- each stop by its code (`loop.STOPS`, spec 027) and its round;
- `doctor --no-calls` as `doctor.checks` gives it (spec 031): each check's code, and `ok` or
  `MISS`. Never its text.

**What happened is read from the ledger, and from nowhere else.** A landing deletes its feature's
folder, so no status file knows a landed spec. Its `landed` record holds the rounds, the families
and the seconds waited by code (spec 025); the `take` record of the same spec and the same claim
gives the start; a `stop` record holds its code and its round (spec 027). So a report written days
later, by a process that saw none of it, says what one written at once would.

**A landing with no take of its claim** is still reported. `_take_one` saves the feature and pushes
the claim before it appends `take`, so a crash between them can leave work that lands later; and
the ledger's reader skips a torn line. Such a landing keeps its line, its rounds, families and
waits, and its seconds from take to landing read `other`: never a crash, never a dropped landing,
never 0, and never the start of another claim or another spec.

`report.line(label, value, kind)` is the one way a value gets in, and it raises on a value that is
not of its kind. The file's first line says what it holds and what it leaves out.

`docs/ready.md`, one page for the owner:
1. Before anyone is asked: `just real` is green (spec 040), and the rehearsal
   passes: three fresh systems, a model session that holds only the README, the demo landed.
2. The run: four people lined up, each with two model families or willing to add a key billed by
   use; what each is given; what counts as a pass (a `Land` commit whose reviewer is of another
   family than every builder); that a question asked is a README defect and spends that attempt.
3. The evidence: each report saved as `docs/ready/<n>.md`.
4. Going public, when two passes stand: one root commit of the tree, authored by `ivansttt` at
   that account's GitHub no-reply address; `tools/privacy.py --commits` on it; the last read by a
   model of another family; the owner reads the file list; the repository is made public.

## Acceptance
- [x] `test_a_report_tells_how_it_went_and_names_nobody`, after a walk as in spec 027, on a
  clock the test moves and with every tick a new process: one feature takes two rounds, waits
  twice with the code `paused` and once with `remote`, and lands; another stops. The report is
  written after the landing removed the feature's folder:
  - the file holds the kit's version, the cores and memory, the two families, one landed spec
    with its seconds from take to landing, 2 rounds, its writer's and reviewer's families, one
    stop by its code and its round, and one line a doctor check;
  - the two `paused` waits stood still 90 and 40 seconds, the first with an `until` that named
    60: the line reads `paused 130`, one sum for the code, of the time that really passed;
    `remote` has a number of its own;
  - with every status file of the box deleted, a second report holds the same lines for the
    landed spec and the stop;
  - a second project registered with one landing of its own: bare `rudnik report` holds both
    landings as `spec 1` and `spec 2`, `rudnik report <first>` holds only the first's, and
    `rudnik report <no-such-name>` exits non-zero and leaves the last report's file as it was;
  - with the landed spec's `take` line torn from the ledger, the report still holds that landing,
    its rounds and families, with seconds from take to landing `other`;
  - the fake models were not called.
- [x] `test_a_private_word_planted_in_every_source_reaches_no_report`: one marker word each is
  planted in: the box's name; the project's and the spec's names; the remote's address, with a
  user name in it; a wait's `why` and a stop's `why`; the gate's log and the review's findings;
  a ruling; `os-release`'s version text; a CLI's `--version` output; a fake runtime's last
  words, which `doctor` quotes; the name and family of a vendor added in `config.toml`; a key in
  `keys.env` and the home folder's path:
  - `rudnik report` exits 0 and none of the markers is in the file;
  - every word of the file is a number, punctuation, or in `report.WORDS`, the fixed list of
    labels and allowed values; `tools/privacy.py rudnik-report.md` exits 0;
  - `report.line("x", "anything else", "family")` raises.
- [ ] **you:** `docs/ready.md`: could you run the ready bar from this page with no other note?
- [x] `just check` is green.

## Files
- rudnik/verbs/report.py
- docs/ready.md
- tests/test_report.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
- 031-doctor-proves-the-box
- 040-the-real-path-is-proven-in-real-containers
