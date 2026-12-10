# 388 — spec 386 names no trial word, so a box proves 0.4.2

## What
Line 7 of specs/386-the-readme-says-how-a-company-box-is-set-up.md holds the release's trial word (the last entry of `PRIVATE` in
tests/test_privacy_specs.py, spec 377). Main therefore fails `tests/test_privacy.py::test_this_repository_passes_its_own_check` and
`tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours`, and a box that runs `rudnik update` proves a release by that release's own
tests: 0.4.2 cut from this main would be refused by every box, as every release after 0.4.0 was before spec 377. The spec's text was pushed
by hand on 10 Dec 2026 and no gate reads a spec that is pushed, so it landed; spec 387's builder met the two reds and said so.

The change is that one line of spec 386: its bracket reads `(an install rehearsal, 2 Dec 2026, 26 minutes on a 12-thread box):`. Nothing else in
the file changes, and no other file. The version stays 0.4.2: it is not cut yet. The two tests above are main's and stay as they are: this spec
writes no test, and the gate's run of them is its proof.

## Acceptance
- [x] `git grep -n -E 'p[i]lot' -- specs` prints nothing; at the base it prints line 7 of spec 386.
- [x] `just check` is green (at the base the two privacy tests named in ## What are red).

## Inputs
- what: the text of spec 386
- from: specs/386-the-readme-says-how-a-company-box-is-set-up.md

## Files
- specs/386-the-readme-says-how-a-company-box-is-set-up.md

## Depends on
- 387-release-0-4-2

## Size
One line of a spec. 0 lines under rudnik/.

## Out of scope
- A gate for spec text pushed by hand.
