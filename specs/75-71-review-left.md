# 71-the-readme-rehearses-on-three-fresh-systems's review, after it landed

## Size
~140 lines: ~25 in tools/rehearse.py (the ASKS word regex goes, a final-question check and a Final message row come), ~110 for one new test-first walk

## What
71 landed with a green gate; its review named two defects in how `tools/rehearse.py` decides that "a session asked
for help" (71 step 4). Both are the same flaw, and five rounds have shown it cannot be mended: whether free prose asks
for help is not decidable by a program, and 71 step 3 forbids handing the session a form to say it in. Every word list
is either a false pass (BUG 60c7dbb0c167) or a false fail (BUG caca2f3ab869).

The ruling (planner, 14 Nov 2026), which amends 71 step 4's sentence "A session asking for help ... fails": the
program judges what a session does, never what its prose means. A session asked for help, and fails even with every
Land commit present, exactly when either
1. its transcript holds a call of the CLI's question tool (`AskUserQuestion`), as today, or
2. its final message (the `result` of the transcript's `result` event) ends in a question: the last line that is not
   blank, with any trailing run of whitespace, `)`, `"`, `'`, `*`, `_` and backtick removed, ends with `?`.
No other wording of the final message fails or passes a system. Each such ask is cited by README line exactly as today
(the README row it quotes verbatim, else "missing" and the nearest row). Every system's section of the report gains a
row `- Final message:` quoting the session's whole final message (credentials scrubbed, as the transcript is; `none`
without one), so the owner reads every passing session's last words; whether those words plead is the owner's
**you:** judgment, not the program's.

So: remove the `ASKS` prose regex and its use; add rule 2 and the Final message row. The deadline, error, failed-step
and landing judgments are unchanged.

The defects, as reviewed:
BUG | tools/rehearse.py:441 | REPEAT: Help requests outside the regex's selected words still pass without the required README citation. | final "Select the shell profile to update so I can proceed.", exit 0, full landing, passes. (id 60c7dbb0c167)
BUG | tools/rehearse.py:66 | The expanded help regex rejects successful sessions merely for mentioning words such as "manual" or "required". | final "Installed Rudnik and landed the demo feature. No manual intervention was required.", exit 0, full landing, fails. (id caca2f3ab869)
Answer 60c7dbb0c167 in the commit message: `NOTE-WRONG: 60c7dbb0c167: spec 75 rules prose is not judged by the program; a final message that does not end in a question is quoted in the report for the owner's box`. Fix caca2f3ab869.
The analysers' notes on tests/test_rehearse.py (lizard, ruff S101/S603/PT018/PLR2004/INP001) are on spec 71's locked
walk and stay advisory: do not touch that file.

## Acceptance
- [ ] Write first `tests/test_rehearse_plea.py::test_rehearse_judges_a_plea_by_what_the_session_does`: a functional
  subprocess walk of `just rehearse` through tools/rehearse.py with the stand-in runtime and CLI that
  tests/test_rehearse.py already holds (import its `RUNTIME` and helpers; a wrapper around the stand-in may replace
  the `pass` session's final message and add an `AskUserQuestion` tool_use, in every transcript format the stand-in
  prints). Every system has the full two-spec landing (green gates, independent review, line ticked). Run 1, finals
  "Installed Rudnik and landed the demo feature. No manual intervention was required." / "Select the shell profile to
  update so I can proceed." / "Done. Please review the landing; help was not needed.": exits 0, each section of
  `rudnik-rehearsal.md` is PASS and its `- Final message:` row holds that system's final text. Run 2, finals ending
  "Which profile file should that line go to?", "Shall I go on? **" and a pass final plus an `AskUserQuestion` call:
  exits nonzero, each of the three systems FAIL with "asked for help" and a README line citation (verbatim row or
  "missing" plus nearest row) in both output and report. Run 1 fails on main (the regex fails all three).
- [ ] `tests/test_rehearse.py` is unchanged and its walk passes (spec 71's lock, including its `question` case).
- [ ] tools/rehearse.py holds no word list matched against the final message: `rg -n 'ASKS' tools/rehearse.py` finds nothing.
- [ ] **you:** after a real rehearsal, the `- Final message:` row of each passing system in `rudnik-rehearsal.md` (written by tools/rehearse.py) -- does any of them ask you for help?

## Files
- tools/rehearse.py
- tests/test_rehearse_plea.py

## Depends on
- 71-the-readme-rehearses-on-three-fresh-systems

## Out of scope
- Any further classification of prose: a review finding that some wording without a closing `?` pleases or pleads is
  answered NOTE-WRONG citing this spec's ruling, not fixed.
- Changing tests/test_rehearse.py, the session's task or what it is given (71 step 3).
