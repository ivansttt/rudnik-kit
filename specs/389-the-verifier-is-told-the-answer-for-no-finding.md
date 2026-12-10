# 389 — the verifier is told the answer for no finding

## What
A local seat's blocking findings go to its verifier with `review.CONFIRM` (rudnik/review.py:37, spec 334): "answer with each one
that holds ... and leave out each that does not". When none holds, a small model leaves them all out and answers `{}`. `check`
reads that as no answer ("the answer's 'findings' is missing or is not a list"), the review ends `failed unconfirmed: the verifier
<model>: no answer that fits whole`, and after three such reviews the feature stops with `no-review`.

Seen on the install rehearsal of 10 Dec 2026 (0.4.1, qwen2.5-coder:14b as the seat's model and its own verifier): the first
feature of a new project built in two minutes, its gate was green, the local review reported a test as missing that the diff's
base holds, the verifier answered `{}` three times of three, and the feature stopped. Replayed on that box with the same prompt,
three of three again. With one sentence more in CONFIRM the verifier answered `{"findings": []}` six times of six, and kept a
finding that held.

After this change CONFIRM ends: `Report nothing new. When none holds, answer {"findings": []}.` Nothing else changes: `{}` is
still no answer.

## Acceptance
- [x] Test first: extend `tests/test_local_lane.py::test_a_local_finding_blocks_only_when_the_verifier_confirms_it`
      (the walk that asserts `review.CONFIRM in prompt`): the verifier's prompt, `asked(1)[1]`, also holds
      `When none holds, answer {"findings": []}.` It fails at the base.
- [x] tests/test_local_lane.py, tests/test_review*.py and tests/test_module_budget.py pass; `ruff check` and
      `ruff format --check` are clean.

## Inputs
- what: nothing new; the verifier's prompt is built from the review's prompt, CONFIRM and the findings
- from: rudnik/review.py `run`

## Files
- rudnik/review.py
- tests/test_local_lane.py
- tests/grants/389-the-verifier-is-told-the-answer-for-no-finding.txt

## Depends on
-

## Size
+1 line under rudnik/ (CONFIRM's text grows by one sentence and may wrap), one assert in the test.
Grant: `rudnik +1 the verifier is told the answer for no finding`.

## Out of scope
- Reading `{}` as no finding: an answer fits whole or it is no review.
- Fewer false findings from a small model's first review.
