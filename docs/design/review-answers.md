# Answers to the outside reviews

The first review was by another model family (Codex), on 13 Nov 2026, of the design and specs 001
to 036. It named twelve defects. None is judged wrong; all twelve are fixed at their root. Where the
fix differs from the one the review proposed, one line says why. Spec numbers are the current ones
(001 to 042).

| # | Defect | Fixed in | Where the fix differs from the proposal |
|---|---|---|---|
| 1 | Malformed reviews can authorize landing | 010, 023, 027 | As proposed, and: two JSON objects in one answer are a miss too. A review that does not fit is asked again and stops the feature at the third; it is never clean. |
| 2 | Builder attribution misses models whose work survives fallback | 010, 021, 009, 023, 025, 029 | As proposed. Also: a builder may not fall back onto the family of the branch's only reviewer, or the conservative record would leave a two-family box with nobody to review. A `retry` keeps the authors, and the landing checks the reviewer against them once more. |
| 3 | Credential isolation conflicts with the persistent home | 014, 007, 012, 019 | A builder's home is one seat's and lasts the feature, for its session; its login file is removed after every call. A reviewer's or planner's home is new for each call and deleted after it. Also: a call no longer inherits the host's environment, where another seat's key could ride along. |
| 4 | Landing does not enforce claim ownership | 016, 019, 025, 026, 027, 029, 033, 035 | As proposed. A silent box's lines are freed by the claims seen, not by box name, and the planner's `cutting` line carries a claim too. |
| 5 | Metered consent and limits have bypasses | 007, 030, 031, 004 | As proposed: the door is `call.attempt`, the one place a model starts. A call is reserved before its process starts and is not given back. |
| 6 | Parallel gate and review can lose each other's state | 019, 022, 023, 024, 026, 029 | As proposed, and beyond it: there is no whole-status save at all. Every change is made in a hold, so the loop and `retry` cannot overwrite a child either. |
| 7 | The default violates the required review independence | 009 and the specs of decision 3 | Hold is the only behaviour, not a default: the owner decided it. |
| 8 | Detected login support lacks a complete lifecycle | 006, 014, 015, 008, 028, 031 | Muse leaves v1, beside Gemini: the life of its login in a sandbox is not written down. Codex is renewed before the call that needs it, not on a timer. A Claude token does not say when it ends, so its end is named when the vendor says it. |
| 9 | The default demo image cannot run the demo check | 038, 013, 040 | The demo uses the standard library. Its landing in a real container is one of two tests that need a runtime; `just real` and a workflow run them, since the building fleet's gate cannot. |
| 10 | Dependency setup has incompatible execution and persistence rules | 012, 018, 020, 022, 040 | As proposed. Also: the gate has its own `/deps`, apart from the builder's, and `add` no longer proposes Cargo and Go checks, which the default image cannot run. |
| 11 | Public reports copy unrestricted private text | 027, 031, 037, 042 | As proposed. `doctor` appears by check code and `ok` or `MISS`, never by its text. |
| 12 | Planner validation requires knowledge its interface cannot provide | 034, 035 | As proposed. |

**What changed in the list of specs.** Three specs were split so that none passes 120 lines: the
image and its credential (now 013 and 014), the builder (020 and 021) and the planner (034 and
035). Three are new: 015 (a login's end), 024 (the parent of the gate and the review) and 040
(the real-container suite). Everything from old 014 on moved; `ORDER.md` holds the 42 names.

| Old | New | Old | New | Old | New |
|---|---|---|---|---|---|
| 001–012 | the same | 019 | 022 | 027 | 032 |
| 013 | 013, 014 | 020 | 023 | 028 | 030 |
| 014 | 016 | 021 | 025 | 029 | 033 |
| 015 | 017 | 022 | 026 | 030 | 034, 035 |
| 016 | 018 | 023 | 027 | 031 | 036 |
| 017 | 019 | 024 | 028 | 032 | 037 |
| 018 | 020, 021 | 025 | 029 | 033–034 | 038–039 |
| | | 026 | 031 | 035–036 | 041–042 |

**The reviewer's last line** was "Would I ship v1 on this plan? No", for review authorization,
credential handling and the default container path. Those are defects 1, 3 and 8, and 9 and 10.
Each now has a test that would have failed on the first design: the review's own example answer
(023), a seat switch in one feature (014), and the demo and two real dependencies in the default
image (040).

## Round 2

The second review was by the same family (Codex), on 13 Nov 2026, of the design and specs 001 to
042. It agreed that the twelve are fixed and named five new defects. None is judged wrong; all
five are fixed in the spec that owns the code path. No spec was added and none renumbered:
`ORDER.md` holds the same 42 names.

| # | Defect | What changed | Where |
|---|---|---|---|
| 1 | A model call's timeout does not end its container | `sandbox.wrapper` is a context that owns one container and removes it by name on every exit, and `attempt` returns only after it. Beyond the proposal: a container carries its owner's label, so one left by a killed process is swept before the next starts and when the loop ends a child. Proven on a real runtime. | 012, 007, 014, 026, 029, 040 |
| 2 | The planner's answer is checked on an old `main` | `plan.check` runs again inside the commit's `make`, on the `main` the push lands on and after every refused push. A stale answer is thrown away and the line is cut again; it is never made a question. | 035 |
| 3 | The gate's kept environment hides a dropped dependency | Every setup starts from an emptied `/deps` that keeps only the download caches, and the gate sets up for every merge it judges. | 020, 022, 040 |
| 4 | The report asks for what the ledger does not keep | Time waited is counted when a wait ends, by the time that passed. The landing writes rounds, families and waits into its `landed` record before the folder goes, once; a `stop` record holds its round. The report reads the ledger alone. | 027, 025, 037, 042 |
| 5 | A gate that raises has no row in the judge's table | A gate that raises is `raised`, not `failed`. The table covers all sixteen pairs. `raised` runs the judge again, costs no round, and stops at the third as `no-verdict`; it never counts toward `no-review`. | 024, 027 |

**New words.** One stop code, `no-verdict`; two answers, `raised` (the judge) and `stale` (the
planner). Three tests were renamed for what they now walk: the second of 022, the second of 035
and the first of 040.

**The reviewer's last line** was "Ship v1 on this plan: no", for container termination, stale
planner validation and contaminated gate environments. Those are defects 1 to 3. Each now has a
test that would have failed on the reviewed design: a stalled call on a real runtime (040), a
dependency withdrawn while the planner answers (035), and a dependency dropped between two gates
(022, 040).

## Round 3

The third review was by the same family (Codex), on 13 Nov 2026, of the five fixes of round 2. It
agreed that four are fixed and named two defects, both in the recovery of a landing. Neither is
judged wrong; both are fixed in the spec that owns the code path. No spec was added and none
renumbered: `ORDER.md` holds the same 42 names.

| # | Defect | What changed | Where |
|---|---|---|---|
| 1 | A landing child that died is `failed`, and the table has no row for it | A new row: `landing` again, no round counted, and the third in a row stops with the existing code `cannot-check`. Differs from the proposal in one point: a landing that died after its push is never stopped, because a stop needs the claim and the push took it off the line. Defect 2's rule finishes it instead, at no cost of a call. Both deaths are in the walk. | 027 |
| 2 | A landing that pushed and died loses its folder before its `landed` record is written | The tick's "still mine?" keeps a feature whose head is on `main` under its `Branch-Commit` trailer, leaves its running child alone, and otherwise starts its landing again, which writes the record once and removes the folder. Withdrawn, freed and retaken claims are discarded as before. The walk restarts the loop on that state and finds exactly one record. | 026 |

## Round 4

The fourth review was by the same family (Codex), on 13 Nov 2026, of the two fixes of round 3. It
agreed that the folder is no longer lost and named one defect. It is not judged wrong, and it
takes back round 3's "never stopped". No spec was added and none renumbered: `ORDER.md` holds
the same 42 names.

| # | Defect | What changed | Where |
|---|---|---|---|
| 1 | A landing that died after its push is started again every tick and never stopped | Its starts are counted in the status, and after the third that leaves no record it is stopped as `cannot-check` on this box alone: the folder is kept, the remote's `landed` line is not touched, and no later tick starts a child. `retry` clears that stop without a claim and the landing goes on, never the build. Beyond the proposal: the stop is in the status before its ledger record is tried, so the ledger that caused it cannot undo it. The proposed walk is two, since `retry` comes after 027: the bound in 027, the verb in 029. | 026, 027, 029 |

## Round 5

| Defect | Fix |
|---|---|
| status may not show a landed feature stopped locally at finalization | 028: such a feature counts among the stops, shown as `landed; local finalization stopped` with its reason and `rudnik retry <spec>`; its acceptance case gains that combination. |
