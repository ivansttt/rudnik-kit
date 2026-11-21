# CLAUDE.md says it is for builders in a sandbox

## What
19 Nov 2026, the publish audit: `CLAUDE.md` (and `AGENTS.md`, a link to it) is what a coding agent reads first in a checkout. It is
written for the kit's own builder working one spec in a sandbox ("Do not push. Do not merge anything yourself", "write
`.work/artifacts/BLOCKED`"), but nothing says so. An agent a stranger asks to install or use Rudnik reads those rules as its own:
the README's `## Your first feature` has it push `PLAN.md` to `main`, and CLAUDE.md tells it never to push. Two more lines are
wrong for this tree: the outline line is Go's (`rg -n '^(static )?func ' FILE`), and the tree is Python; and lines 12-13 are the
template's placeholders, `(only things NOT discoverable from the code in one command)` and `(only things that change what you do)`.

The change, in `CLAUDE.md`:
- Under the title, before the paragraph that says what Rudnik is, one short paragraph: this file is for Rudnik's builders, an agent
  working one spec of `specs/` in a sandbox. To install or use Rudnik, follow `README.md`; the rules below (no push, no merge, the
  BLOCKED file) do not apply.
- The outline line reads: `Outline first: rg -n '^\s*(async )?def |^class ' FILE.`
- The two placeholder lines go.

## The tests commit
The kit builds test first: the branch's first commit is its one tests commit, and a spec with no test it can name is stopped as
not testable (this spec stopped so on 19 Nov 2026, when it said no test is added). So the lock is one new test, the walk an agent
makes when it opens the checkout: `tests/test_guidance.py::test_an_agent_opening_agents_md_is_told_it_is_for_builders`. It reads
`AGENTS.md` at the repository root as a file (through the link) and checks, on that text:
- `os.readlink` of `AGENTS.md` is `CLAUDE.md`;
- the first 6 lines name `README.md` and hold the words `builder` and `sandbox`;
- neither `func ` nor `only things` is in the text, and the line `rg -n '^\s*(async )?def |^class ' FILE` is;
- the text has at most 48 lines (46 at the commit the build started from, plus 2).

It fails on main (lines 1-6 name no `README.md`), and passes after the change. The tests commit adds only that file, with an
Acceptance-Tests trailer naming that node for every box; it may be amended after a refusal (amend that same commit as the kit
asks), and there is never a second. The `CLAUDE.md` change goes in the commits after it.

## Acceptance
- [ ] Test first: `tests/test_guidance.py::test_an_agent_opening_agents_md_is_told_it_is_for_builders`, added by the branch's
  single tests commit: it fails on the code as it is and passes after the change.
- [ ] `sed -n '1,6p' CLAUDE.md` names `README.md` and says the file is for builders working a spec in a sandbox.
- [ ] `rg -n 'func |only things' CLAUDE.md` prints nothing and exits 1; `rg -nF "rg -n '^\s*(async )?def |^class ' FILE" CLAUDE.md`
  prints the outline line.
- [ ] `readlink AGENTS.md` still prints `CLAUDE.md`.
- [ ] Bounded growth: CLAUDE.md grows by no more than 2 lines.

## Files
- CLAUDE.md
- tests/test_guidance.py

## Size
CLAUDE.md: ~4 lines added, 2 removed, 1 changed; tests/test_guidance.py: ~30 lines

## Out of scope
`tests/test_rehearse.py`'s `GUIDANCE` is about the files a rehearsal must not carry; it stays as it is. No other test reads
CLAUDE.md, and no other line of it changes.
