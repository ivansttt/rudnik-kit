# The docs say "they", and the ready bar stays private

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd:

- The docs call the owner "he": `docs/design/questions.md:8` "His personal account", `:12` "his fleet", `docs/ready.md:45` "his
  projects".
- `docs/design/product.md` writes as from inside the private kit: `:66` says the owner's fleet moves onto it, `:170` and
  `:208` cite what the private kit's fleet measured and learned, and `:253` names the private kit's
  one-file command by its file name in the table of what was rewritten. A stranger reads of a fleet they cannot see. (`:47`, "v2:
  the fleet plug-ins", names the plug-ins and stays.)
- `docs/ready.md` is the owner's own launch procedure ("The ready bar, run by the owner"): who tests, the rehearsal, the steps to go
  public. It is of no use to a stranger, and its step 1 of §4 already takes `.claude/` out of the public tree for the same reason.
  It cannot simply leave: `tests/test_rehearse.py` reads it. Lines 2760-2768 assert spec 123's words in its step 1 (a check of
  where text sits in a doc), and the rehearsal walk uses it as its probe of an uncommitted change (`_checkout` appends a mark to it,
  line 2565; `"probes"` at 3003; the assertion at 3493). In a tree without it, both fail.

The change:
- `docs/design/questions.md` and `docs/ready.md`: "his"/"His" become "their"/"The owner's".
- `docs/design/product.md`: line 66 "The owner's own boxes move onto it", line 170 "measurements from the owner's own boxes", line
  208 "an earlier kit learned", and line 253's file is named "the private kit's one-file command".
- `docs/ready.md` §4 step 1: `git rm -r --cached .claude docs/ready.md`, and one clause saying why: the ready bar is the owner's.
- `tests/test_rehearse.py`: the spec 123 assertion on step 1 goes; the probe of an uncommitted change is
  `docs/design/product.md` (not the README, which the rehearsal reads as its task), in `_checkout`, `"probes"` and the assertion.

## Acceptance
- [x] `git grep -nwiE 'his|him|he' docs` and `git grep -nE "owner.s flee[t]|private flee[t]|ruda[r]" docs` print nothing and exit 1.
- [x] `git grep -n 'ready\.md' -- tests rudnik tools justfile` prints nothing and exits 1; `docs/ready.md` §4 step 1 names
  `docs/ready.md` in its `git rm --cached` line.
- [x] `tests/test_rehearse.py` passes, the walk asserting its uncommitted-change mark in `docs/design/product.md`.
- [x] Bounded growth: `tests/test_rehearse.py` shrinks; no doc grows by more than 1 line.

## Files
- docs/design/questions.md
- docs/design/product.md
- docs/ready.md
- tests/test_rehearse.py

## Size
~7 lines reworded in the docs, ~10 removed and 3 changed in tests/test_rehearse.py

## Out of scope
`specs/` (spec 151 rewords the machine names; a spec keeps its day's words otherwise) and `.claude/`, which leaves at publish
time. No test is added: the docs' wording is held by the commands above, as spec 146 held its docs.
