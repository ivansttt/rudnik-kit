# A build round records every family it lets write

## Size: ~130 lines

## What
After this, one function runs one build round of a feature and answers in one line, and the
feature knows every model family that ever had its hands on the branch. Why record before the
attempt and not after a success: a builder can edit and commit, run out of quota, and leave its
work for another family to finish. Counted only on success, the first family would be free to
review its own work. So a family is an author from the moment it is let write, whatever follows.

`build.round(f)` walks:
1. **Give.** `build.give` (spec 020). Then, when `status["set_up"]` is not `true`,
   `build.setup(f, f.tree, f.deps / "build")`. A success sets `status["set_up"]` to `true` in a
   hold (spec 019), and nothing in this spec sets it back: a wait, a failure, a timeout, a new
   process or `retry` keeps it, so the builder's deps are set up once a feature, and a round
   after a wait or a restart runs no setup. A setup that returns a line leaves the key unset (the
   next round sets up again) and the round answers `cannot setup failed: <that line>`, asking no
   model. Whether `status["round"]` moved plays no part. The `set_up` bookkeeping lives in
   `round`; `build.give`, `build.setup` and `build.take` keep spec 020's behaviour, and
   `tests/test_tree.py` and `tests/test_tree_take_refusals.py` stay green as they are on `main`.
2. **Ask.** `role.ask("build", prompt, authors=status["authors"], ...)` (spec 010), in a `build`
   sandbox with `creds.box` (spec 014) and `deps/build`, one session a feature and seat
   (`status["sessions"]`).
   - **Before each attempt starts**, the role's `started` hook adds the seat's family to
     `status["authors"]` and its model to `status["builders"]`, in a hold. Nothing takes a family
     out again: not a wait, a failure, a timeout, a fallback, a round with no commit, or `retry`.
     The list is conservative on purpose; the route keeps it from leaving the branch without a
     reviewer (spec 009).
   - The first prompt: read `specs/<spec>.md` and `AGENTS.md` if there is one; implement the spec
     and the tests it names; run them; commit. Keep to the spec's `## Files`. A `**you:**` box is
     the owner's to judge and never a reason to stop. If a named test cannot pass, write
     `.rudnik/BLOCKED` saying what was tried, and stop. Never weaken, skip or delete a test.
   - A later prompt: `status["brief"]` (a red gate, findings, a conflict), then "fix this with one
     targeted change, run the tests it names, commit". A seat with no session of this feature also
     gets the first prompt's reading list.
   - `status["rulings"]`, the user's notes, open every prompt.
3. **Take.** `build.take` (spec 020).
4. **Answer**, one line:
   - `wait <until> <code> <why>` when the role waits, is throttled or has no seat;
   - `blocked <text>` when `.rudnik/BLOCKED` was handed out (it is moved aside);
   - `again cut off by the clock` for a timeout that left a new commit;
   - `failed <why>` for a failed call, or a round that left no new commit;
   - `again too big: <added> lines added outside tests, over twice the spec's ~<size>` when the
     spec has a `## Size` (`spec.size`, spec 017, on `specs/<spec>.md` as `main` holds it in
     `f.repo`) and the branch's added lines outside test files are over twice that number;
   - else `built`, with `status["head"]` set in a hold. Every attempt is one `call` record in the
     ledger, through `f.log`.

**The size measure.** Added lines are the sum of the first column of
`git diff --numstat main...<the branch's head>` in `f.repo`: from where the branch left `main`
(their merge base) to its head, after this round's give updated `main`. So `main` moving on, or
a merge of `main` into the branch, never counts as the builder's lines. A binary file (`-`)
counts 0. A **test file** is a path with a folder named `test` or `tests` in it, or a file name
that starts with `test_` or holds `_test.`, `.test.` or `.spec.`; its lines are not counted.

**Fakes, not the host's CLIs.** The kit's environment puts the kit's own `bin` first on PATH and
the host's PATH after it. The gate container has no model CLI at all (no `claude`, no `codex`);
a developer's machine may have real ones. So each test below installs every CLI it expects
`seats.found()` to see with `kit.model(tmp, name, ...)` before it looks, and asserts only that
those fakes are found (`{"claude", "codex"} <= set(found)`), never that the host has or lacks a
CLI. This is a mandated edit of `tests/test_build.py`, not a weakening, and it overrides the
test's lock: where the body calls `kit.model` for `codex` alone and then expects `claude` (around
its line 289), add `kit.model(tmp_path, "claude", <the answer that writes and commits
feature.txt>)` before `seats.found()`; every other assertion of the test stays as it is. A test
that routes among seats ("only Claude and Codex ready") marks any other found seat not ready in
its own settings, so a host CLI never takes a call.

## Acceptance
- [ ] `test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository`, with no
  sandbox, a feature started from the kit's remote, a ready `codex` seat to review and a fake
  `claude` whose answer writes `feature.txt` and commits it, both installed with `kit.model`
  before `seats.found()` is called; it passes in a container with no model CLI on PATH:
  - `round(f)` answers `built`; `f.repo`'s branch holds the commit with `feature.txt`;
    `status["head"]` is that commit and `status["authors"]` is `["anthropic"]`;
  - the prompt the fake received names `specs/<spec>.md` and opens with a ruling set in the status;
  - a second round with a brief sends the brief, and the fake's arguments resume the first
    round's session;
  - with a project setup that appends a line to a file outside the deps: after a round that
    answers `wait` and the rounds after it, from a fresh `Feature` object each, the file has one
    line and `status["set_up"]` is `true`; a setup of `echo nope; exit 1` answers
    `cannot setup failed: nope`, starts no model, and runs again on the next round;
  - an answer that writes `.rudnik/BLOCKED` gives `blocked` with its text;
  - an answer that commits nothing gives `failed`; quota words give `wait` with a time;
  - a spec of `## Size: ~5 lines` and a commit of 30 lines to `feature.txt` gives `again too big`
    naming 5 and 30; the same 30 lines to `tests/test_feature.py` give `built`.
- [ ] `test_every_family_let_write_is_an_author_whatever_became_of_its_attempt`, with `kit.model`
  fakes for `claude`, `codex` and a third family, all installed before `seats.found()`:
  - Claude commits half the work and then exits with quota words; Codex finishes: the answer is
    `built`, `status["authors"]` is `anthropic` and `openai`, and `route.choices("review", ...)`
    with them gives the third family alone;
  - the status file already named `anthropic` while Claude's fake was still running;
  - Claude times out with no commit: the answer is `failed`, and `anthropic` is an author;
  - with only Claude and Codex ready, Claude out of quota in the middle answers `wait` with
    Claude's return time, Codex's fake is never started, and `openai` is no author.
- [ ] `tests/test_tree.py` and `tests/test_tree_take_refusals.py` pass unchanged.
- [ ] `just check` is green.

## Files
- rudnik/build.py
- tests/test_build.py

## Depends on
- 010-an-outage-moves-a-call-and-a-bad-answer-never-does
- 014-a-call-gets-one-credential-in-a-home-of-its-own
- 017-a-spec-is-read-one-way
- 020-the-builders-tree-is-given-set-up-and-taken-as-bundles
