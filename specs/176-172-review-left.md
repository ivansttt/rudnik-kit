# 172-semgrep-reads-c-sharp-and-java-for-the-analysers's review, after it landed

## What
172-semgrep-reads-c-sharp-and-java-for-the-analysers landed on its last build with a green gate; its review still named one defect and the analysers left five notes (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Each one is answered here. None of them needs a code change: each is answered as wrong.

The review's one defect, answered as wrong:
BLOAT | specs/174-the-rehearsal-proves-two-boxes-build-one-project-with-no-coordinator.md:20 | Removing the QEMU host address from spec 174 serves no item of specs/172-semgrep-reads-c-sharp-and-java-for-the-analysers.md. | The only change since the previous review deletes the qemu host address from an unrelated rehearsal specification; none of spec 172's Semgrep configuration or test requirements calls for this edit. (id a0401e45c5f4)

That edit is main's spec 174 privacy fix, which 172 took when it merged main (commit 59c4dfa). Putting the address back would fail tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours. So spec 174 stays as it is on main: "qemu's user-network host address", with no literal address. The answer is a commit message line:
`NOTE-WRONG: a0401e45c5f4: the edit is main's spec 174 privacy fix taken by merging main (59c4dfa), not 172's own change; restoring the qemu host address fails tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours.`

The analysers' notes, no red, each a false match on tests/test_analysers.py, which holds 172's locked walk (spec 1877: never change it):
- line 178 (id fbeb5fd7c63f): `SEMGREP` is a template filled by `.format(python=...)`; an f prefix would make it substitute too early.
- lines 386, 395, 455 (ids 317bef2493fa, 1df131fae643, 320428b09577): these are the separate string arguments of `_git(tree, "add", "-A")` and a parenthesised list comprehension, not one-element tuples.
- line 457 (id 93375e41bcfc): the set holds `run["config"]`, a string read from the stand-in's JSON log. Strings are hashable, so the set cannot raise TypeError.
Answer each with a `NOTE-WRONG: <id>: <why>` line in the same commit message.

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

The deliverable is the builder's one commit, empty if nothing else changes (`git commit --allow-empty`), whose message carries the six NOTE-WRONG lines. specs/174-the-rehearsal-proves-two-boxes-build-one-project-with-no-coordinator.md and tests/test_analysers.py stay unchanged from main.

## The tests commit
Replanned 19 Nov 2026 (planner, after the tests session was refused three times): there is no defect, so no test can fail on main, and none is written. The tests commit is one empty commit (`git commit --allow-empty`) directly on the commit the branch started from, its message the `Acceptance-Tests:` trailer alone, with the spec_sha256 the kit gives and every box exempt: `{"box": 1, "exempt": "look"}` (a **you:** box) and `{"box": 2, "exempt": "gate"}` (the box asking for the gate). It changes no path and names no test id, so the kit's rule 3 runs nothing and the commit is the lock. After a refusal, amend that same commit (git commit --amend); there is never a second, and the NOTE-WRONG commit is the builder's, after it.

## Depends on
- 172-semgrep-reads-c-sharp-and-java-for-the-analysers

## Size
~0 lines of code; one empty tests commit and one commit message

## Acceptance
- [ ] **you:** The builder's commit message carries `NOTE-WRONG: a0401e45c5f4: ...` naming main's privacy fix (59c4dfa) and tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours, and a NOTE-WRONG line for each analyser note: fbeb5fd7c63f, 317bef2493fa, 1df131fae643, 320428b09577, 93375e41bcfc; the branch leaves spec 174 and tests/test_analysers.py as on main.
- [ ] `just check` is green.

## Files
- specs/174-the-rehearsal-proves-two-boxes-build-one-project-with-no-coordinator.md
- tests/test_analysers.py
