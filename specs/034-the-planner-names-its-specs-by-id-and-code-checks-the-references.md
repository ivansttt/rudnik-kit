# The planner names its specs by id, and code checks the references

## Size: ~110 lines

## What
After this, the kit can check a planner's answer with code and turn it into numbered specs. Why
ids: a spec's number comes from the order's counter at the moment of the commit, so the planner
cannot know it while it writes. It names each spec with an id of its own choosing and says which
ids each one needs; the kit maps ids to names afterwards and writes the dependency lines itself.

What code checks, and what it does not: code can see that a reference points somewhere and that
the references make no circle. It cannot see whether a spec *ought* to need another. That is a
judgement, and it stays with the planner; a missed one shows as a red gate or a finding in the
build that needed it. No rule here pretends otherwise.

The answer is one JSON object, one of two shapes:
- `{"specs": [{"id", "slug", "needs", "text"}]}`. `id` is the planner's name for the spec within
  this answer. `needs` lists what must land first: ids of this answer, or full names of specs the
  order already holds. `text` is the spec with no `## Depends on` section.
- `{"question", "options"}`, with two to four options, when the line and the repository disagree
  or the line cannot be made checkable.

`plan.check(answer, order, taken)` is pure and returns every fault, one line each. `taken` is the
files every open spec names.
- **Shape**: exactly one of the two shapes, with exactly its keys; `id` and `slug` are lower-case
  words with dashes, each unique in the answer; `needs` is a list of strings.
- **References**: each entry of `needs` is an id of this answer, or the name of a spec in the
  order that is not `withdrawn`; no spec needs itself; the ids make no cycle.
- **Bounds**, read with the one spec reader (spec 017): the text has `## Size`, `## What`,
  `## Acceptance` and `## Files`, and no `## Depends on` of its own; it has an open box; it names
  at most two tests and at least one test file; it names at most three files, none of them in
  `taken` or in another spec of this answer; it runs to at most 120 lines.

`plan.named(answer, order)` returns the files to write and changes `order`:
1. The specs are put in an order that builds: each after everything it needs, and otherwise as
   the planner gave them.
2. Each gets its name from the order's counter (`Order.add`, spec 016), so a spec's number is
   always higher than the numbers it needs.
3. Each text gets its `## Depends on`: the names its ids were mapped to and the existing names
   it listed, or `- -`.

## Acceptance
- [x] `test_ids_become_names_in_an_order_that_builds_and_a_dangling_reference_is_a_fault`, on an
  order with `004-old landed`, `005-gone withdrawn` and `next 7`:
  - an answer giving `c` (needs `b` and `004-old`), `b` (needs `a`) and `a`, in that order, has
    no fault; `named` gives `specs/007-<a>.md`, `008-<b>.md` and `009-<c>.md`, three `ready`
    lines and `next 10`;
  - the text of `008` ends with `## Depends on` naming `007-<a>`; `009` names `008-<b>` and
    `004-old`; `007` holds `- -`;
  - `check` names a fault for each of: a need `z` that is no id and no spec; a need of
    `005-gone`; a spec that needs itself; `a` needing `b` and `b` needing `a`; two specs with one
    id; two with one slug.
- [x] `test_a_spec_past_the_bounds_and_an_answer_off_its_shape_are_faults`: `check` names a fault
  for each of: four files; a file in `taken`; a file two specs of the answer share; no open box;
  three named tests; no test file; 121 lines; a `## Depends on` section in the text; an answer
  with both `specs` and `question`; a question with one option; a spec with a fifth key. A
  well-formed question has no fault.
- [x] `just check` is green.

## Files
- rudnik/plan.py
- tests/test_plan_check.py

## Depends on
- 016-the-order-file-is-the-state-and-a-push-is-the-claim
- 017-a-spec-is-read-one-way
