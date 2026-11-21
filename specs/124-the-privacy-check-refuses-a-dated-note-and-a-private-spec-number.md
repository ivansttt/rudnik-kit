# The privacy check refuses a dated note and a private spec number outside specs/

## Size: ~25 lines grown, ~90 new, ~30 reworded
Bounded growth: tools/privacy.py grows by at most 25 lines (294 today, so it stays under the 400-line ceiling); tests/test_privacy_notes.py is new, at most 100 lines (the sibling tests/test_privacy_edges.py is 81, tests/test_privacy.py 116); every other file named in ## Files only rewords lines.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" The privacy rule of
docs/design/product.md, rule 1: a lifted rule "carries no date, no quote, no private spec number, no machine name and no
project name". tools/privacy.py refuses generic shapes (an address, a home path, a key) and the private list, but no date
or private number, so the tree that would be the root commit carries the private kit's history today: `justfile` ("spec
1684, 12 Nov 2026", "NOTE.270715 B"), `pyproject.toml` ("(spec 1233)"), `tests/conftest.py` ("(owner, 27 Oct 2026,
NOTE.270715 B"), `CLAUDE.md` ("(spec 1675, 12 Nov 2026)"), `AGENTS.md`, `.gitignore`, `.claude/skills/breakdown/SKILL.md`,
`.claude/skills/design/SKILL.md`, `docs/design/product.md` ("(16 Nov 2026)"), `tools/rehearse.py:52` ("15 Nov 2026 (spec
86):") and comments in
`tests/test_loop.py`, `tests/test_machine_verb.py`, `tests/test_night.py`, `tests/test_no_alerts_env.py`,
`tests/test_rehearse.py`, `tests/test_rehearse_plea_judged.py` (about 30 lines in all, outside specs/). specs/ is the
project's record and keeps its dates and quotes; the gate still reads it with every other rule.

After this, tools/privacy.py gives two more line rules to every tracked file outside `specs/`:
- `dated-note`: a parenthesis that holds a day and an abbreviated month, `(` then no `(` or `)`, then `\b\d{1,2}
  (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b`, then no `(` or `)`, then `)` or `:`; or a dated lead-in, such a
  date with its year followed by `:` or by one parenthesis and `:` (`15 Nov 2026 (spec 86):`). A date in running text
  (`springs forward on 8 Mar 2026`), a month spelled whole (`2 November 2026`) and a date under `specs/` pass.
- `private-spec`: `\bspec \d{4,}\b` (the private kit's numbers run past 999; the core's run 001 to a few hundred) and
  `\bNOTE\.\d+`.
A hit prints as every other rule's does (`path:line: rule`) and never prints the line. Each hit in the files above is
reworded: the why stays, the date, the number and the quote go. Where the kit copied the file (`.claude/kit-copies`), the
local copy is edited all the same: an edited copy is the project's own from then on.

## Acceptance
- [x] Test first: `tests/test_privacy_notes.py::test_a_dated_note_or_a_private_number_is_refused_outside_specs`. In a temp
  git repository with the tracked files below, `tools/privacy.py` (run as the gate runs it, no private list) exits 1 and
  names `dated-note` for a file holding `# a slow test fails (owner, 27 Oct 2026: never allow it)` and for `# 15 Nov 2026 (spec 86): why`, `private-spec` for
  `# the lock (spec 1233)` and for `see NOTE.270715 B`; it exits 0 when the same three lines are under `specs/`, and for a
  file holding `New York springs forward on 8 Mar 2026` or `(day 1 is 2 November 2026)` or `spec 040`. No output line holds
  the refused text. On the code as it is the test fails.
- [x] `tests/test_privacy.py::test_this_repository_passes_its_own_check` passes with the new rules (every hit above
  reworded, none of those tests' assertions changed).
- [x] `just check` is green.

## Files
- tools/privacy.py
- tests/test_privacy_notes.py
- justfile
- pyproject.toml
- tests/conftest.py
- CLAUDE.md
- AGENTS.md
- .gitignore
- .claude/skills/breakdown/SKILL.md
- .claude/skills/design/SKILL.md
- docs/design/product.md
- tools/rehearse.py
- tests/test_loop.py
- tests/test_machine_verb.py
- tests/test_night.py
- tests/test_no_alerts_env.py
- tests/test_rehearse.py
- tests/test_rehearse_plea_judged.py

## Depends on
-

## Out of scope
Whether specs/, CLAUDE.md, AGENTS.md and .claude/ ship in the public root commit at all: the owner's ruling. The last
model read of every file (docs/ready.md, step 4.3) stays the owner's.
