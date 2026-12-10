# 381 — a hand push is judged as a feature is

## What
`rudnik push` gates a hand commit with `gate.check`, once (rudnik/verbs/push.py:111). A feature's gate goes through
`gate._run_named` (rudnik/gate.py:169-186): a red unit runs alone on a fresh merge (`flaky`), and one still red runs on main; red
there too is main's own (`main_red`) and the feature goes on. So a hand push is refused for a test main already fails, and for a
test a memory kill failed once, where a feature would land. And `push._land` (push.py:105-124) repeats `order.commit`'s loop
(rudnik/order.py:283-298): fetch, push to main, move origin/main, read `order.MOVED`, try again.

After this change:
- `gate.judged(project, repo, main, merge, at) -> tuple[str, Record]` is `_run_named`'s body without its Feature: the same three
  `_set_up_and_check` runs and the same `flaky` and `main_red` records. Where `_run_named` called `review.heard`, `judged` returns
  the first red line with `{"red": units}`; `_run_named` calls `judged` and hands that one case to `review.heard(f, line, units)`,
  returning `{}` as its record as it does now, so a feature's gate is unchanged.
- `push._land` calls `gate.judged(name, project.main(name), main, landing, at)` in place of `gate.check`, `at` being
  `(folder / "tree", folder / "deps", folder / "setup.log", folder / gate.LOG)`, and removes `folder / "tree"` after it, as
  `gate.check`'s own `finally` did. A line other than `green` (the `red` record's case included) is refused as a red is now, its
  line on stderr, nothing pushed, never sent to `review.heard`. The gate still runs once a push: a landing made again on a newer
  main is not judged again.
- A push that lands on main's own red says so on stdout, before `main is now at`: `<name>: <units> fail on main too`, the units
  joined by a space.
- `order.commit`'s `make` may return a commit sha (`str`) in place of a files dict: that commit is pushed as it is, not rebuilt
  on origin/main, and its sha returned; a dict and `None` keep their meaning, so spec pushes and the order file are unchanged.
  `push._land` hands its landing to `order.commit(project.main(name), make, ..., project.env(name))`: its `make` reads
  origin/main, answers `None` after printing `main holds <sha> already` when main holds the commit, else returns
  `_landing(...)` (the hand commit itself when main has not moved, else the merge commit with parents main and the commit), gated
  on its first call only. Push's own `for _ in range(order.ATTEMPTS)` loop goes; `_landing`'s refusal for a main moved onto a
  file the commit changes is raised from `make` and stands.

## Acceptance
- [x] tests/test_push_commit.py's `test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_takes_it` gains a
  half: main's check writes `tests/test_a.py` to FAILED on main and on the push alike; the push lands, main is the landing, and
  stdout holds `tests/test_a.py fail on main too`. A commit whose own test is red on the push and green on main is refused, nothing
  pushed. It fails at the base, where the first is refused.
- [x] The same test's step 5 (main moves while the gate runs) intercepts `gate.judged` in place of `gate.check`, keeping its claim:
  exactly one call, its merge argument the hand commit's sha, main moved by a second hand inside it, and the push lands as the
  merge of that moved main and the commit (`main^1`, `main^2`). Steps 1 and 4 still find main at the hand commit itself and at
  the merge of main and it.
- [x] `rg -c "range\(order.ATTEMPTS\)" rudnik/verbs/push.py` finds nothing.
- [x] tests/test_push*.py, tests/test_gate*.py, tests/test_order*.py and tests/test_module_budget.py pass; `ruff check` and
  `ruff format --check` are clean.

## Inputs
- what: a commit pushed by hand with `rudnik push`; the check's FAILED file (gate.FAILED) on the push and on main
- from: the owner's clone

## Files
- rudnik/gate.py
- rudnik/verbs/push.py
- rudnik/order.py
- tests/test_push_commit.py
- tests/grants/381-a-hand-push-is-judged-as-a-feature-is.txt (only when the lines under rudnik/ grow net)

## Depends on
-

## Size
About -10 lines under rudnik/: push's loop goes (~-15), `order.commit` takes a sha (~+3), `judged`'s `red` record (~+3).

## Out of scope
- Reading the sandbox's memory.events to tell a memory kill from a test's red: a spec of its own.
- `gate.check`'s folder and link guards for push's own kit-made folder.
