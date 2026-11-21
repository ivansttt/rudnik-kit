# A failure costs a round, a wait costs none, and five rounds stop

## Size: ~110 lines

## What
After this, the loop handles a failure by one rule. A **stop** is a feature whose own work
cannot go on: it waits for the user, with its cause and the one command that resumes it. A
failure costs a round or counts toward its stop, and five rounds stop. Why: a kit that retries a
real failure forever spends a plan. A **wait** (an account out, the remote down, the gate busy)
is nobody's job and costs nothing; it is the next spec's.

Why every stop has a code: its text is for the user and can hold anything, a test's output, a
remote's address, a model's words. The code is the kit's own word for the same cause, one of a
fixed list. What leaves the box (spec 042) carries codes and never text.

`loop.settle(f, answer)`, called by the tick for a finished child:

| step | answer | what happens |
|---|---|---|
| building | `again <why>` | `building` again, one round more, `<why>` as the brief |
| building | `failed <why>` | `building` again, one round more; the third in a row stops, `no-commit` |
| building | `blocked <text>` | stop `blocked`: the builder says the spec cannot be met |
| building, gated | `cannot <why>` | stop `cannot-check`; no round is counted |
| gated | `red ...`, `findings ...` | `building`, one round more, the answer as the brief |
| gated | `failed <why>` | `gated` again; no round is counted: a review that did not fit, or that raised, is asked anew; the third in a row stops, `no-review`. It is never read as clean. |
| gated | `raised <why>` | `gated` again; no round is counted. The gate gave no verdict, which is not the builder's work and not a review. The third in a row stops, `no-verdict`. It is never read as green. |
| landing | `moved` | `gated` again; no round is counted |
| landing | `failed <why>` | `landing` again; no round is counted: a landing that died is not the builder's work. The third in a row stops, `cannot-check`. A landing that died after its push never comes here: spec 026's step 2 keeps the feature and starts its landing again, which finds the commit (spec 025, step 1) and costs no call. What a third such start does is the next spec's, not this one's. |
| any | the child died with no answer | as `failed the step died`; at `gated`, as `raised the step died`: a judge that died says nothing about the review |

- **Five rounds, exactly.** `status["round"]` is 0 for the first build and each answer above
  that says "one round more" adds one. Five rounds are rounds 0 to 4: an answer that costs a
  round at round 4 starts no round 5. It stops the feature with the code `rounds`, the round
  left at 4, naming that answer's first line (the brief it would have given). No build ever runs
  at round 5. When the same answer is also the third failure in a row, the failure's code is the
  stop's (`no-commit`), not `rounds`.
- **Failures in a row.** `status["failures"]` counts each kind by its stop code: `no-commit`
  (building), `no-review` and `no-verdict` (gated), `cannot-check` (landing). A failure adds one
  to its own count, and the third stops. A count goes back to 0 only on an answer that leaves its
  step or costs a round (`built`, `again`, `green`, `red`, `findings`, `moved`, a landing). At
  `gated` a `failed` and a `raised` do not reset each other, so answers that alternate still
  stop by the fifth. `loop.stop` clears `status["failures"]` in its hold, so a stop that is
  lifted (spec 029) starts every count at 0.
- **`loop.STOPS`** is the list of stop codes: `blocked`, `no-commit`, `no-review`, `no-verdict`,
  `cannot-check`, `rounds`, `by-hand`. A code outside it raises.
- **`loop.stop(f, code, why)`** is three writes, in this order, and each is safe to do again:
  1. the status, in one hold: `status["stopped"]` is `{code, why, round, claim, at}`, `at` the
     moment of the stop; the child and the failure counts are cleared. Once this is written the
     feature is stopped, whatever follows fails.
  2. the order line `<spec> <box> stopped <claim> <why>` with the feature's claim (spec 016),
     pushed only when the line still reads `building` with that claim. A line already `stopped`
     with that claim needs nothing. When the claim is lost, the order is left alone and the
     feature ends as in spec 026.
  3. one `stop` record in the ledger with the code, the round, the claim and the stop's `at` as
     `stopped`, appended only when the ledger holds no `stop` record for this spec with that
     claim and that `stopped`.
  A push or an append that fails (the remote down, the ledger not writable) is said on the
  project's line as any tick error is, and the stop stands. A tick starts no child for a feature
  whose status holds a stop. A stopped feature keeps its folder: work is never lost. Finishing a
  stop whose push or record failed, on a later tick, is the next spec's.

Each locked test is a walk under the gate's per-unit bound (tests/conftest.py, 60 s) in the
gate's parallel run: drive `settle` directly where the row needs no child, and start a child
only where the box says one is started. The second walk starts at most ten children in all.

## Acceptance
- [x] `test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands`, with the fakes of spec 026's
  walk: Claude first commits a file the check rejects, then the right one; Codex first answers one
  `BUG`, then no findings. Ticked until the order says `landed`:
  - Claude's second prompt holds the check's last lines, and its third holds the finding's claim;
  - the status reached round 2, and the remote's `main` holds the fixed file.
- [x] `test_a_stop_names_its_cause`:
  - a builder child that writes `.rudnik/BLOCKED` gives the order line
    `<spec> <box> stopped <claim>` with its text, a `stop` record with the code `blocked` and
    the round 0, and a folder that is still there;
  - a builder child that commits nothing three times stops as `no-commit` at round 2;
  - a check child that cannot run stops at round 0 as `cannot-check`;
  - a reviewer child whose answers never fit: three reviews, six calls, then a stop
    `no-review`; the order never said `landed`, and the status never held `reviewed`;
  - `settle` given `red x` at `gated` at rounds 0 to 4, with `building` between: the fifth
    stops as `rounds` at round 4, its order line naming `red x`, and the status never held
    round 5;
  - `settle` given `raised boom` at `gated`: twice the step is `gated` again with its round
    unchanged, and the third stops as `no-verdict`; a `green` in between starts the count
    again, and a `failed` in between does not; a child that died with no answer at `gated`
    counts the same way, and never toward `no-review`;
  - `settle` given `failed boom` at `landing` three times in a row stops as `cannot-check`, the
    round unchanged, with the order line `stopped` and the folder kept;
  - `loop.stop(f, "nonsense", ...)` raises.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- tests/test_stops.py

## Depends on
- 026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick
