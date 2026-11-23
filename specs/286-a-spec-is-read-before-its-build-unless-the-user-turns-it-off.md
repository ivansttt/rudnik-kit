# A spec is read by another family before its first build unless the user turns it off

## What
Spec 264 lets a family other than the builder's read a spec before its first build (`review.read`, called by `build.round`),
and turns the blocking holes it finds into the builder's ruling. It runs only when config.toml holds `[review] spec = true`,
so a new user who sets nothing never gets it, although it costs one review call per feature and nothing on a box where no
seat of another family can review (`role.ask` then answers `wait` at once, and the read records that and reads no hole).

With this change the read runs unless config.toml says `[review] spec = false`: one key, which 264 already reads. The walks of
other features, whose fake reviewers answer from a queue and whose counts of model calls would each gain one read, turn it off
with that key in their shared set-up helpers, and in the two walks that replace the `[review]` table those helpers write. None
of their assertions changes. The read's own walk drops its `spec = true` and runs on the default.

1. rudnik/review.py.
   - `opted` takes what an unset key means:
     ```
     def opted(key: str, unset: bool = False) -> bool:
         """Whether config.toml's [review] table sets key to true (or leaves it out, and unset is true)."""
         table = conf.load().get("review")
         return (table.get(key, unset) if conf.is_table(table) else unset) is True
     ```
     Its two other callers, `opted("confirm")` (spec 271) and `opted("red")` (spec 274), are unchanged: those stay opt-in.
   - In `read`, the guard `if "read" in f.status or not opted("spec"):` becomes
     `if "read" in f.status or not opted("spec", True):`, and its docstring starts
     `"""Once a feature, unless config.toml's [review] spec is false: a family ...` instead of `... when config.toml's
     [review] spec is true: a family ...`. Nothing else in `read` changes.

2. The walks of other features turn the read off in the helpers they share (each line with its comment exactly):
   - tests/test_stops.py, `_Walk.__init__`: directly after `mine["roles"] = {"build": ["claude"]}` and before its
     `conf.write_atomic(...)`:
     `mine["review"] = {"spec": False}  # no spec read (spec 264) unless a walk asks`
     Every walk built on `_Walk` that leaves the `[review]` table as `_Walk` wrote it (tests/test_stops.py, test_hand.py,
     test_waits.py and the others) then sees no read, as on main. The two walks that replace the whole table keep the key
     themselves, in the next two items.
   - tests/test_confirm.py, `test_a_blocking_finding_costs_a_round_only_when_a_third_family_confirms_it`: it replaces the
     `[review]` table `_Walk` wrote, so its line `mine["review"] = {"confirm": True}` becomes
     `mine["review"] = {"confirm": True, "spec": False}`.
   - tests/test_red_judge.py, `test_a_red_the_reruns_leave_standing_is_judged_by_another_family`: it too replaces the
     `[review]` table `_Walk` wrote, so its line `mine["review"] = {"red": True}` becomes
     `mine["review"] = {"red": True, "spec": False}`. Without it the new default turns the read back on for this walk.
   - tests/test_build.py, `_settle`: directly above `off = "".join(`, the comment
     `# No spec read (spec 264): a round's calls are the build's and the review's alone.`, and the line becomes
     `off = "\n[review]\nspec = false\n" + "".join(` (the generator and closing parenthesis below it unchanged).
   - tests/test_lock_freeze.py: the import line gains `conf`
     (`from rudnik import build, cli, conf, feature, plan, project, role, route`), and in `_setup`, directly after the
     `for name, value in kit.home(tmp).items(): monkeypatch.setenv(name, value)` loop:
     ```
     # No spec read (spec 264): the faked role.ask below answers the build role alone.
     conf.write_atomic(conf.mine_path(), "[review]\nspec = false\n")
     ```
   No assertion in these five files changes. Without these lines, these walks fail on the new default or run a read they
   were not written for (their faked `role.ask` asserts the build role, or a fake reviewer's queue loses its first answer to
   the read):
   test_a_builders_dispute_of_a_locked_test_is_heard_once,
   test_a_branch_that_edits_its_locked_test_is_blocked_and_one_that_puts_it_back_is_not,
   test_a_mend_that_leaves_a_conflict_keeps_the_first_head (tests/test_lock_freeze.py);
   test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository,
   test_every_family_let_write_is_an_author_whatever_became_of_its_attempt (tests/test_build.py);
   test_a_retry_with_a_note_lifts_a_stop_and_the_builder_reads_the_note (tests/test_hand.py);
   test_a_blocking_finding_costs_a_round_only_when_a_third_family_confirms_it (tests/test_confirm.py);
   test_a_red_the_reruns_leave_standing_is_judged_by_another_family (tests/test_red_judge.py);
   test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands, test_a_stop_names_its_cause,
   test_a_third_round_goes_to_the_planner_once, test_the_last_rounds_findings_land_as_a_spec_of_their_own
   (tests/test_stops.py).

3. tests/test_spec_read.py, `test_a_spec_is_read_once_by_another_family_and_its_holes_are_the_builders_ruling`: the read's
   own walk runs on the default. Its comment and two lines
   ```
   # The review ranks put the builder's family first: the read must pass it over, as the review does.
   mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
   mine["review"] = {"spec": True}
   ```
   become
   ```
   # No [review] table: the read runs by default. The review ranks put the builder's family first: the read
   # must pass it over, as the review does.
   mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
   del mine["review"]
   ```
   (`_Walk` wrote `{"spec": False}`; deleting the table leaves the key unset.) Every assertion of the walk holds unchanged:
   Codex reads each spec once, both of 001's build prompts start with `review.READ_RULING` and the BUG's brief, both land.

4. A new file `tests/grants/286-a-spec-is-read-before-its-build-unless-the-user-turns-it-off.txt`, one line:
   `rudnik +1 a spec is read before its build unless the user turns it off`. tests/test_module_budget.py does not change.

## Acceptance
- [x] test_a_spec_is_read_once_by_another_family_and_its_holes_are_the_builders_ruling (tests/test_spec_read.py), edited
  exactly as item 3, passes with no `[review]` table in the configuration.
- [x] The twelve walks named in item 2 pass with no assertion changed; the only edits to tests/test_stops.py,
  tests/test_confirm.py, tests/test_red_judge.py, tests/test_build.py and tests/test_lock_freeze.py are the lines of item 2.
- [x] `rg -n '"spec": False' tests/test_confirm.py tests/test_red_judge.py` finds one line in each file: no walk that
  replaces `_Walk`'s `[review]` table gets the read back.
- [x] `rg -n 'opted\("(confirm|red)"\)' rudnik/review.py` finds both callers unchanged.
- [x] `just check` passes.

## Inputs
- what: config.toml's review table, its spec key true, false or left out
- from: the user's config.toml (`conf.load()`)

## Files
- rudnik/review.py
- tests/test_spec_read.py
- tests/test_stops.py
- tests/test_confirm.py
- tests/test_red_judge.py
- tests/test_build.py
- tests/test_lock_freeze.py
- tests/grants/286-a-spec-is-read-before-its-build-unless-the-user-turns-it-off.txt

## Depends on
285-a-third-round-goes-to-the-planner-whenever-a-seat-can-plan   # it edits tests/test_stops.py too; build this after it

## Size
rudnik/ +1 (review.py: `opted` gains the meaning of an unset key in one line more; no gate code is left dead, since the key
is now the off switch). tests/ +5 lines over six files (test_confirm.py and test_red_judge.py each edit one line in place).

## Out of scope
- `[review] confirm` (spec 271) and `[review] red` (spec 274) stay opt-in: the confirm needs a third family that is neither
  an author nor the reviewer, which most boxes lack (with two families it does nothing), and the red's judge costs a model
  call on every red the reruns leave standing.
- Reading a spec again after it changed on main, and holding a spec in the order on a hole: as spec 264 has them.
- A README or docs line naming `[review] spec = false`: the README is held at its line count.
