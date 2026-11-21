# 53-a-cut-off-answer-is-a-miss's review, after it landed

## What
53-a-cut-off-answer-is-a-miss landed on its last build with a green gate. Its review still named the defects below (owner, 13 Nov 2026: "ship any feature in max 3
builds"; a defect left over becomes its own spec). Fix each one and every case of its flaw.

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not just the named one (owner, 27 Oct 2026: three rounds each mended one phrasing of the same fault). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/role.py:156 | An unclosed broken array exposes its nested object when decoding fails at the array's own level. | For `[0, } {"findings": []}`, scan returns `([{'findings': []}], '')`, allowing a clean review from inside the broken outer array. | cites: "specs/53-a-cut-off-answer-is-a-miss.md: "A model's answer whose outer JSON is cut off or broken is a miss, never the object nested inside it"." (id eb74e7353ef4)
BUG | rudnik/role.py:154 | A matched prose bracket now suppresses the whole review object within the prose. | For `See [note: {"findings": []}]`, decoding fails on `note`, but the new unconditional matched-span skip makes scan return `([], '')`; the previous implementation accepted the review object. | cites: "specs/53-a-cut-off-answer-is-a-miss.md: "A text that holds one whole object beside prose still reads as today."" | box 1 (id 9a0f0d880ccb)

### The rule: prose bracket or broken JSON (planner, 13 Nov 2026)
At the point where it breaks, json cannot tell a prose `[` from a broken array. This rule decides it. When it is unclear, the answer is a miss: a miss costs one more ask, while reading an object out of broken JSON can pass a review that was never given.

When a `[` fails to decode, look at where its JSON broke:
- **Prose**: it broke at the array's own level (not inside a nested value) and no `,` came before the break at that level. The scan goes on from the break, so it never reads an object that came before the break. Examples: `[note`, `[note: {...}]`, `[1 of 2]`, `[1 for context: {...}`, a cut-off `[{...}`.
- **Broken JSON**: anything else. That means it broke inside a nested value, or a `,` came before the break at the array's own level. The scan skips it whole, up to the closer of its own kind, or to the end of the text if no such closer comes. Examples: `[0, } {...}`, `[0, } {...}]`, `[0, undefined, {...}`, `[1, for context: {...}]`, `[{...}, oops]`, `[{"a": ] {...}}`. Each of these is a miss.

A `{` that fails keeps today's handling: it is skipped whole. A failed `[` that has a comma before the break never counts as prose, whatever its words look like. Any finding that asks for `[1, for context: {...}]` or something like it to read as prose: answer it in the commit message with `NOTE-WRONG: <id>: spec 59 rules an array broken after a comma is broken JSON` (this includes 1ae0e63cf6a8 if it asks for that).

If you think a note or finding is wrong, answer it in your commit message with a line `NOTE-WRONG: <its id>: <why>`. A third model family checks each answer, and what the answers and fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, none of them red:
tests/test_role_cut_off.py:8 basedpyright reportImplicitRelativeImport (id 13b5ec53dc0f); tests/test_role_cut_off.py:1 ruff INP001 (id d0f33a12dac9); ruff S101 / PLR2004 / PT018 on the test asserts in tests/test_role.py:418-428 and tests/test_role_cut_off.py:42-48 (ids 05a33e45bc2c f3fd4b25332b e17f23b30539 64ec5cf41336 34b375a58ef9 32f80db62bd9 c966d417a5aa d9c2c426672f aa9426509571 d950af161a8e 62f3fb49acd8 671b59e36d6f 7e0374ed399a 07836d25d598 a30828829510 b854128afdd8 dcc97142c801 1eecab1dc9f2).

## Depends on
- 53-a-cut-off-answer-is-a-miss

## Size
~60 lines

## Acceptance
- [x] In the walk `test_a_cut_off_outer_array_is_asked_once_more_and_then_fails` (tests/test_role_cut_off.py), each of these answers is asked once more and then fails with 0 objects read: `[0, } {"findings": []}` (eb74e7353ef4), `[0, undefined, {"findings": []}` and `[1, for context: {"findings": []}]`. Each fails on main before the fix.
- [x] In the same walk, `See [note: {"findings": []}]` passes with that object read (9a0f0d880ccb). The prose answers already in the walk still pass. This fails on main before the fix.
- [x] The suites for tests/test_role.py and tests/test_role_cut_off.py are green.

## Files
- rudnik/role.py
- tests/test_role.py
- tests/test_role_cut_off.py
