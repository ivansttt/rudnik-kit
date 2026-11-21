# The gate and the review run side by side, and one parent saves

## Size: ~95 lines

## What
After this, a built branch is gated and reviewed at the same time, and neither result can be lost
to the other. Why side by side: a gate takes up to an hour and a review ten minutes, and nothing
in one waits on the other. Why one parent: two tasks that each load the status, work for minutes
and save it whole will, sooner or later, save in the wrong order, and the later writer's old copy
erases `gated` or `reviewed`. An atomic rename does not help; the file is whole and wrong. So the
tasks write nothing. Each returns its result, and one place saves both.

`steps.judge(f)`:
1. It starts `gate.run(f)` (spec 022) and `review.run(f)` (spec 023) as two threads, each on its
   own scratch tree, and waits for both. The two can raise, and they do not mean the same:
   - a gate that raises counts as `raised <its last line>`. It gave no verdict and has no
     record, and it says nothing about the review;
   - a review that raises counts as `failed <its last line>`: no review was had.
2. **One hold** (spec 019), after both have returned: `status["gated"]` gets the gate's record
   when the gate gave one, and `status["reviewed"]` the review's when it is `clean`. A review
   that is not clean removes a `reviewed` of the same head.
3. It answers one line, the first that applies:

   | the gate | the review | answer |
   |---|---|---|
   | `cannot` | any | `cannot <why>` |
   | `red` | `findings` | `red`, the red's summary and the findings' brief joined |
   | `red` | any other | `red` and its summary |
   | `green`, `raised` | `findings` | `findings` and the brief |
   | `raised` | any other | `raised <why>` |
   | `green` | `failed` | `failed <why>` |
   | `green` | `wait` | `wait <until> <code> <why>` |
   | `green` | `clean` | `green` |

   The gate ends in one of four ways and the review in one of four, and every pair has a row. A
   red does not wait for a reviewer that is out: the builder has work to do either way. For the
   same reason, findings do not wait for a gate that raised. Beside anything else, a gate that
   raised comes first: no wait and no second review gives it a verdict. Spec 027 runs the judge
   again and counts it, apart from the reviews that failed.

**One fetch at a time.** The two scratch trees are apart, but both tasks fetch into the one
project clone (`project.fetch`), and two `git fetch` in one repository at once can fail on a ref
lock. So `project.fetch` holds `conf.locked(project.main(name))` (the flock on the `main.lock`
file beside the clone) for the whole fetch: two fetches of one clone, from two threads or two
processes, run one after the other and both succeed. The lock is the clone's, not the judge's, so
every other caller (build, add) is covered too. A fetch that fails for its own reason raises as
before; nothing retries.

The gate and the review still append their own ledger records. A record is one appended line and
no shared state.

## Acceptance
- [x] `test_a_green_gate_and_a_clean_review_are_both_saved_in_either_order`, with no sandbox, a
  feature with one built commit, a check that passes, and a fake `codex` that answers no findings:
  - with the check sleeping two seconds, so the review returns first: the answer is `green`, and
    the status holds `gated` and `reviewed`, both of this head;
  - with the fake reviewer sleeping two seconds, so the gate returns first: the same;
  - in both, `judge` itself writes the status file exactly once, and that write comes after both
    tasks had returned (count the writes made by `judge`'s own hold; another process's hold is
    its own write and is not counted);
  - in both, a key another process added in its own hold while the tasks ran is still in the
    status after `judge`;
  - a `gate.run` made to raise answers `raised` with its last line; `gated` is not written, and
    the review's clean result is still saved.
- [x] `test_the_answer_is_the_first_thing_that_must_happen_next`: with the two functions replaced
  by ones that end each of the sixteen ways the table covers, `judge` answers as the table says:
  - a red with findings holds both texts; `reviewed` is absent after `findings` and `failed`;
  - a gate that raises answers `findings` beside findings, and `raised` beside a `wait`, a
    `failed`, a `clean`, and a review that raises at the same moment; none of these is `failed`
    or `wait`;
  - a review that raises beside a green gate answers `failed`, and `gated` is saved.
- [x] `test_two_fetches_of_one_clone_run_one_after_the_other`: with `git` on the PATH replaced by
  a wrapper that records when each `fetch` starts and ends and sleeps one second inside it, two
  threads calling `project.fetch` on one project at once both return without raising, and the two
  fetches' spans do not overlap; while one thread holds `conf.locked(project.main(name))`, a
  `project.fetch` from another thread does not start its git until the hold ends.
- [x] `just check` is green.

## Files
- rudnik/steps.py
- rudnik/project.py
- tests/test_steps.py

## Depends on
- 022-the-gate-runs-the-projects-check-with-no-network
- 023-a-reviewer-of-another-family-names-defects-only
