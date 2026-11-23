# A spec's line grant is a file of its own: two specs never edit one line of the budget

## What
tests/test_module_budget.py holds rudnik/ to `RUDNIK_LINES_BEFORE_143` + 20 and tools/ to a literal `1907`. Every spec that grows
either tree raises that one number and adds a grant comment beside it, so two specs built at once both edit the same line: the
second to land meets a conflict on main, its landing goes back to building, and that costs it a round (a feature of this repo
stopped `3 builds without a landing` with its last round gated green and reviewed clean, only because others landed first). Several
walks also re-read the budget file's layout (which grant comment sits directly above or below which, and `rudnik/ lines -
constant == 20`), so a spec's lines in that file are pinned by tests of features that have nothing to do with it.

This spec makes the grant additive: a spec that grows rudnik/ or tools/ adds its own file `tests/grants/<spec>.txt`, and the
budget is the frozen constant plus every grant file. New files never conflict. The layout checks go: the one budget test is the
budget. Nothing under rudnik/ or tools/ changes.

1. tests/test_module_budget.py, directly after `test_no_module_passes_its_ceiling` (two blank lines before and after):
   ```
   GRANTS = ROOT / "tests" / "grants"
   GRANT = re.compile(r"(rudnik|tools) \+([1-9]\d*) \S.*")


   def granted(tree: str, folder: Path = GRANTS) -> int:
       """Lines granted to tree (rudnik or tools) by every file tests/grants/<spec>.txt (spec 262): one grant a line,
       `<tree> +<n> <why>`. A spec that grows a tree adds its own file, so two specs never edit one line; a line of
       another shape fails the test."""
       rows = [row for p in sorted(folder.glob("*.txt")) for row in p.read_text(encoding="utf-8").splitlines()]
       bad = [row for row in rows if not GRANT.fullmatch(row)]
       assert not bad, bad
       return sum(int(m[2]) for row in rows if (m := GRANT.fullmatch(row)) and m[1] == tree)
   ```
   (`just fmt` wraps it.) A missing tests/grants/ folder grants 0.
2. Same file, `test_no_module_passes_its_ceiling`: the tools assertion becomes
   `assert sum(p.read_bytes().count(b"\n") for p in ROOT.glob("tools/*.*")) <= 1907 + granted("tools")`, its five
   `# Spec ...` comments above it unchanged. Directly before those comments, after the `_breaches(ROOT / "tools", ...)` assertion,
   the test proves the reader on a folder of its own: in `tmp_path / "grants"` it writes `900-one.txt` reading
   `"rudnik +12 a verb\ntools +3 its rehearsal\n"`, `901-two.txt` reading `"rudnik +5 a check\n"` and `902-notes.md` reading
   `"rudnik +1000 not a grant file\n"`, and asserts `(granted("rudnik", grants), granted("tools", grants)) == (17, 3)`; then it
   writes `903-bad.txt` reading `"rudnik 7 no plus\n"` and asserts `granted("rudnik", grants)` raises `AssertionError` matching
   `no plus` (`pytest.raises`).
3. Same file, `test_the_core_imports_one_way_and_the_ledger_owns_its_codes`: after `grown = sum(...)`, everything to the end of
   the function (the `grown - RUDNIK_LINES_BEFORE_143 <= 20` assertion and spec 230's grant check) becomes
   ```
   budget = RUDNIK_LINES_BEFORE_143 + granted("rudnik")
   assert grown - budget <= 20, f"rudnik/ grew {grown - budget} lines"
   ```
4. Same file: directly below the comment line `# Lines under rudnik/ on main when spec 143 was mended: it may add 20 at most.`
   (far from the constant, so a spec in flight that still raises it meets no conflict) add
   `# Since spec 262 a spec's grant is its own file in tests/grants/ (see granted()); the lines below and the constant stay.`
   The constant's value and every grant comment stay exactly as main has them when this is built.
5. The layout checks go, each with the names only it used:
   - tests/test_doctor.py: `BUDGET_LINE` and, in the walk that reads the README's Arch section, the `budget = ...`, `at = ...`
     and `assert BUDGET_LINE.match(...)` lines; its comment `# Its install line says to reboot when that upgrade took the kernel
     (spec 226), and the budget names the grant.` loses `, and the budget names the grant`.
   - tests/test_split.py: `GRANT_255` and the block from `# The budget names the grant, below the constant, within the spec's
     bound.` to its `assert len(grants) == 1 ...`.
   - tests/test_note.py: `OVER_BEFORE_245`, `MOST_245`, `CONSTANT`, `GRANT_245`, `GRANT` and the comment above them, `_rudnik_lines`,
     and the block from `# The budget's grant for 245 is one of the grant comments` to `assert _rudnik_lines() - constant == ...`.
   - tests/test_withdraw.py: `OVER_BEFORE_238`, `AFTER_221`, `GRANT_238` and the comment above them, `_rudnik_lines`, and the
     block from `# The budget's grant for 238 sits directly below 221's` to `assert _rudnik_lines() - constant == ...`.
   - tests/test_remove.py: `OVER_BEFORE_239`, `AFTER_238`, `GRANT_239` and the comment above them, `_rudnik_lines`, and the
     block from `# The budget's grant for 239 sits directly below 238's` to `assert _rudnik_lines() - constant == ...`.
   - tests/test_sandbox.py: `OVER_BEFORE_241`, `AFTER_241`, `GRANT_241` and the comment above them, and the block from
     `# Its grant in the module budget sits directly above 226's` to `assert grown - int(rows[at].split("=")[1]) == ...`.
   - tests/test_privacy.py: the block from `# The budget walk allows the --words growth and the release tool's, and says why.`
     to `assert budget.index(grant) < budget.index(bound)`.
   - tests/test_local_seat.py: `OVER_BEFORE_249`, `AFTER_248`, `GRANT_249` and the comment above them, `_rudnik_lines`, and
     the block from `# The budget's grant for 249 sits directly below 248's` to `assert _rudnik_lines() - constant == ...`; the
     `seats_lines` check after it stays, under the comment `# seats.py stays small.`
   - tests/test_alerts_stop.py: the comment `# rudnik/ only by the grants tests/test_module_budget.py holds.` becomes
     `# rudnik/ only by the grants of its module budget.` (a comment only; the walk is otherwise unchanged).
   - Any other walk on main when this is built that reads tests/test_module_budget.py's layout or holds `rudnik/ lines -
     constant` to a number goes the same way: its names, its block, and nothing else of the walk (the third acceptance box
     finds them).
   An import left unused (`re` in test_note.py, test_split.py, test_withdraw.py, test_local_seat.py) goes too (ruff says which).
6. CLAUDE.md, under `## Conventions`, directly after the line that starts `- Wait for a long job in one call`, one line:
   `- Lines a change adds under rudnik/ or tools/ (counted after `just fmt`) are granted by a file of its own, `tests/grants/<spec>.txt`, one line `rudnik +<n> <why>` or `tools +<n> <why>`, unless the spec says otherwise; never `RUDNIK_LINES_BEFORE_143` or the tools bound, which every spec would edit at once.`

A spec built before or beside this one that raises the constant as its text says still passes: a raised constant is a larger
budget. Its walk then holds no layout check of its own to break.

## Acceptance
- [x] `test_no_module_passes_its_ceiling` passes and holds the `granted` proof of step 2 (17 and 3 from the fixture folder, and
      `AssertionError` matching `no plus` on the bad line); on main it fails (no `granted`).
- [x] `test_the_core_imports_one_way_and_the_ledger_owns_its_codes` passes with `budget = RUDNIK_LINES_BEFORE_143 + granted("rudnik")`.
- [x] `rg -n "RUDNIK_LINES_BEFORE_143|test_module_budget|OVER_BEFORE_|GRANT_2" tests/ --glob '!tests/test_module_budget.py'`
      prints nothing.
- [x] `git diff --stat origin/main -- rudnik tools` prints nothing, and in tests/test_module_budget.py the line
      `RUDNIK_LINES_BEFORE_143 = <n>` and every `# ... (<spec>): +<n>.` comment are unchanged from main.
- [x] CLAUDE.md holds `tests/grants/<spec>.txt` on the line directly after the one starting `- Wait for a long job in one call`.
- [x] tests/test_module_budget.py, tests/test_doctor.py, tests/test_split.py, tests/test_note.py, tests/test_withdraw.py,
      tests/test_remove.py, tests/test_sandbox.py, tests/test_privacy.py, tests/test_local_seat.py, tests/test_alerts_stop.py
      and tests/test_guidance.py pass, and `just check` passes.

## Inputs
- what: the files under tests/grants/ (none on main yet), each `<tree> +<n> <why>` lines, written by later specs' builders
- from: this repository's tree

## Files
- tests/test_module_budget.py
- tests/test_doctor.py
- tests/test_split.py
- tests/test_note.py
- tests/test_withdraw.py
- tests/test_remove.py
- tests/test_sandbox.py
- tests/test_privacy.py
- tests/test_local_seat.py
- tests/test_alerts_stop.py
- CLAUDE.md

## Depends on
-

## Size
0 lines under rudnik/ and tools/. A trial of exactly this change on main at 5b5a737d: +39 and -170 lines in tests and CLAUDE.md,
and `just check` passed (455 tests). Spec 249 landed since with one more layout walk (tests/test_local_seat.py, about -25
lines) and tests/test_alerts_stop.py's one comment line; both are now in step 5.

## Out of scope
- Folding the existing grant comments into grant files: they stay as the history of the constant.
- The README line count that tests/test_creds.py holds: specs that change README.md are held one after another by its ## Files.
- Any check under rudnik/ or tools/.
