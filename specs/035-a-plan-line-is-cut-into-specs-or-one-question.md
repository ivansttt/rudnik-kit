# A plan line is cut into specs, or one question

## Size: ~140 lines

## What
After this, the user writes one line in `PLAN.md` and `rudnik plan` turns it into specs the loop
can build alone. Why the kit checks the model's specs with code: a spec that names five files, or
a file another open spec names, cannot land alone, and a bound a model was only asked to keep is
not a bound.

`plan.cut(project)` cuts one line a run:
1. **The line.** In `PLAN.md` on `main`, the first `- [ ] <text>` line with no mark at its end
   (`<!-- spec ... -->`) and no question under it.
2. **The claim.** It writes the line `cutting <box> <claim> <epoch>` in the order file, with a
   new claim id (`order.claim()`, spec 016), in one `order.commit`. A `cutting` line under thirty
   minutes old belongs to a live run, and this run ends. An older one is a dead run's and is
   replaced. So two boxes never cut one project at once.
3. **The ask.** `role.ask("plan", ..., check=...)` in a `read` sandbox on a scratch clone of
   `main`, with `creds.box` (spec 014). The prompt holds the line, the heading it stands under,
   the answer's two shapes and the spec shape (title; `## Size`; `## What` with the why;
   `## Acceptance` with checkable boxes and at most two named tests; `## Files`), the names in the
   order, the files every open spec names, and the bounds. The check is `plan.check` (spec 034),
   wrapped in `plan.py` so the run keeps the faults of each answer the check refused. The role
   asks a faulty answer once more with its faults (spec 010). What the run does with the result:
   - **ok:** the answer goes to step 4.
   - **Faulty twice:** the result is `failed` and the wrapped check refused two answers in this
     ask. The kit itself makes the question: text `the planner's answers had faults: <the second
     answer's faults, joined by "; ">`, options `narrow the line to one feature` and `split the
     line into two lines`. This question is the kit's, not the model's: it is not checked by
     `plan.check`, at the ask or in step 4. It goes to step 4, where only **Still mine** applies.
   - **Any other result** (`wait`, `timeout`, `refused`, `login`, `quota`, or `failed` with fewer
     than two refused answers: a CLI crash, a bad exit): not the planner's answer and never a
     question. The run's one commit removes its `cutting` line if it still carries this run's
     claim, and nothing else; `PLAN.md` is untouched, so the next run cuts the line again. The run
     answers the result's state.
4. **One commit** (`order.commit`). Everything it rests on is checked inside its `make`, on the
   files of the `main` the push lands on. `make` runs again after every refused push (spec 016),
   so both checks are made anew each time:
   - **Still mine.** The `cutting` line still carries this run's claim, and the plan line is
     still as it was read. Else nothing is committed and the run answers `lost`: a slow run
     that was replaced cannot write over its successor.
   - **Still true** (the model's answer only). `plan.check` once more, with the order and the
     open specs' files as that `main` holds them. The ask's check saw the `main` of before the
     call, and a call takes minutes: a spec the answer needs may be `withdrawn` by now, or a new
     spec may name one of its files. With any fault the answer is thrown away: the commit holds
     the removal of the `cutting` line and nothing else, and the run answers `stale`. The plan
     line is as it was, so the next run cuts it again from what is there now. A stale answer is
     not the planner's fault and is never made a question.

   Else the commit holds:
   - each spec as `specs/<name>.md`, named by `plan.named` from the order's counter as it is on
     that `main`, with its `ready` line; the `cutting` line removed;
   - and one of two edits to `PLAN.md`: the mark `<!-- spec <names> -->` appended to the line;
     or, for a question, one comment line under the line: `<!-- rudnik asks: <question> (a) ...
     (b) ... Change the line above and delete this comment to answer. -->`
   - **The comment stays one comment.** Before the question, its options and any faults go into
     it, each is made safe: every run of whitespace (newlines included) becomes one space, and
     every `-` that follows a `-` gets a space before it, until no `--` is left. So no generated
     text can hold `-->` or a line break: the comment is one line, ends only at its own `-->`, and
     never adds a line to the plan.
5. A run that ends with no commit (a lost claim, a crash) leaves at most its `cutting` line,
   which the next run replaces after thirty minutes.

The user's words are never rewritten: those two edits are the only ones the kit makes to the plan.
Each run that commits specs or a question writes one `cut` record in the ledger (`feature.log`,
with no spec).
`rudnik plan [project]` runs `cut` once and prints what it did in one line.

### The gate waits for 49-020-review-left (planner, 13 Nov 2026)
Three builds of this spec stopped on one gate failure outside its files:
`tests/test_tree.py::test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container`
raises `JSONDecodeError`, because the sweep of spec 46 json-parses the empty `podman ps` listing
of that file's fake runtime. It fails the same way on main, and its fix is
`49-020-review-left`'s (an empty podman listing is no containers, in `rudnik/sandbox.py`). This
spec now depends on it, so it builds on a main whose gate can be green. Do not edit
`tests/test_tree.py` or `rudnik/sandbox.py` here; once it has landed, `git merge origin/main`.

## Acceptance
- [x] `test_a_plan_line_becomes_specs_in_one_commit_and_the_users_words_stay`, with no sandbox, a
  project whose `PLAN.md` holds a heading, two feature lines and a paragraph, and a fake `claude`:
  - an answer of two specs, `b` needing `a`, makes one commit on the remote's `main`:
    `specs/001-<slug>.md` and `specs/002-<slug>.md`, the second depending on the first by name,
    two `ready` lines, `next 3`, the first plan line ending in `<!-- spec 001-<slug>, 002-<slug>
    -->`, and no `cutting` line;
  - every other byte of `PLAN.md` is unchanged; the prompt held the line and its heading;
  - a second `cut` takes the second line, and a third finds nothing and commits nothing.
- [x] `test_a_faulty_answer_becomes_a_question_and_a_stale_or_replaced_run_commits_no_spec`:
  - a spec that names four files, then a good one: two calls, the second prompt names the bound,
    and the good spec lands;
  - faulty twice: a question comment under the line holding the second answer's faults and the
    kit's two options as `(a)`, `(b)`, no spec file, no `cutting` line;
  - the fake `claude` exiting non-zero with no answer: no question, no spec, no mark, no
    `cutting` line, `PLAN.md` unchanged, and the next `cut` asks the model again;
  - an answer that is a question with three options writes them as `(a)`, `(b)`, `(c)`;
  - an answer question holding `-->` and a newline then `- [ ] injected`: `PLAN.md` gains exactly
    one line, one comment holding no `--` inside it, and the next `cut` finds no line to cut;
  - a line with a question under it is not cut again; with the comment deleted it is;
  - with a `cutting` line of another box one minute old, `cut` ends without a call;
  - with the run's `cutting` line replaced by another claim while its model answers, the run
    commits nothing: no spec file, no mark, and the other claim's line is still there;
  - an answer that needs `001-<slug>`, with that line changed to `withdrawn` on the remote
    while the model answers: the run answers `stale`; its one commit removes the `cutting`
    line and adds no spec file, no mark and no question; the next `cut` asks the model again;
  - a spec pushed to the remote while the model answers, naming a file the answer names:
    `stale` the same way;
  - that spec pushed between the commit's fetch and its push instead, so the push is refused
    once: `make` ran twice, the second run found the overlap, and the result is `stale` again.
- [x] `just check` is green.

## Files
- rudnik/plan.py
- rudnik/verbs/plan.py
- tests/test_plan.py

## Depends on
- 010-an-outage-moves-a-call-and-a-bad-answer-never-does
- 014-a-call-gets-one-credential-in-a-home-of-its-own
- 019-a-feature-is-one-folder-and-one-status-file
- 034-the-planner-names-its-specs-by-id-and-code-checks-the-references
- 49-020-review-left
