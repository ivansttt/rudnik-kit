# `rudnik add` installs a second skill, rudnik-plan, that turns an idea into PLAN.md lines

## What
`rudnik add` proposes one Claude Code skill today (spec 225: rudnik/spec-skill.md as `.claude/skills/rudnik-spec/SKILL.md`),
which writes specs. The usual way into Rudnik is a line of PLAN.md (README.md "ask for the feature as an open box in
`PLAN.md`"), and a session asked "plan this idea" has nothing that says what the cut reads: the first line that starts
`- [ ] ` with words after it, with no `<!-- spec ... -->` mark at its end and no `<!-- rudnik asks:` line under it
(rudnik/plan.py `_open_lines`), shown to the planner with only its heading (`_prompt`: "The line:", "Under the heading:").
So a session writes steps, nested boxes or one line for a whole product, and each comes back as a question.

This spec adds a second skill, `rudnik-plan`, installed by the same code that installs rudnik-spec: one table of skills,
not a second installer.

1. New file `rudnik/plan-skill.md`, exactly the text in "The skill" below (hatchling ships every file under rudnik/).
2. rudnik/verbs/add.py: directly after `SKILL_SOURCE`, a comment and a table:
   ```python
   # Every skill `rudnik add` proposes: its path in the project, its text in the kit.
   SKILLS = {
       SKILL: SKILL_SOURCE,
       ".claude/skills/rudnik-plan/SKILL.md": SKILL_SOURCE.with_name("plan-skill.md"),
   }
   ```
   In `_proposal`, the two lines `if project.show(name, SKILL) is None:` / `files[SKILL] = ...` become
   ```python
       for path, source in SKILLS.items():
           if project.show(name, path) is None:
               files[path] = source.read_text(encoding="utf-8")
   ```
   So `rudnik add` names both with the other files, asks its one question, and pushes both in the same commit; a project
   that already holds a path keeps its own file there. `SKILL` and `SKILL_SOURCE` stay (tests/test_loop.py reads them).
3. rudnik/verbs/demo.py: in `FILES`, the entry `add.SKILL: add.SKILL_SOURCE.read_text(encoding="utf-8"),` becomes
   `**{path: source.read_text(encoding="utf-8") for path, source in add.SKILLS.items()},` (same place in the dict).
4. tests/test_demo.py: `EIGHT` becomes `NINE`, its list gains `".claude/skills/rudnik-plan/SKILL.md"` first (the list is
   sorted), every use of the name follows, and its two comments say "nine files".
5. tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by 43 (the skill is 37 lines, add.py +6 after `just fmt`;
   demo.py +0), and the line `# `rudnik add` installs a second skill, rudnik-plan (244): +43.` 
   goes directly below `# remove takes a project off this box (239): +30.`, or below the last grant line under the constant
   when specs in flight added some. Raise whatever value main holds when you build by 43.

The suites this change touches: tests/test_add.py, tests/test_demo.py, tests/test_demo_edges.py,
tests/test_module_budget.py and tests/test_loop.py.

### The skill
Write `rudnik/plan-skill.md` with exactly these 37 lines, each without its first four spaces:

    ---
    name: rudnik-plan
    description: Turn an idea for this project into open lines of PLAN.md, one feature a line, that Rudnik cuts into specs and builds. Use when asked to plan or break down features here; write a short design note first only when asked for one.
    ---
    # Planning features for Rudnik

    Rudnik has a model cut the first open line of PLAN.md on main into specs, then builds and lands them; it cuts the
    next line once that cut ends, while those specs may still be building. The model reads the repository but is shown
    only the line and the heading above it, and nobody answers it at once: each line says its whole feature.

    1. Read the code and PLAN.md. Ask the user only what the code cannot answer: all questions at once, each with
       the answer you recommend.
    2. Only when the user asks for a design first: write `docs/design.md` before any line, at most 40 lines, with
       `## Goal` (who it is for, what it lets them do), `## Decisions` (one plain sentence each) and
       `## Out of scope`. Change it until the user says it is right.
    3. Cut the idea into features: each a result a user can see or a test can check, small enough for one to three
       specs. Order them so that a line needs only lines above it, and name in a line the feature it needs (`on the
       shared link`): a line is cut before the one above it lands, and the named need lets its specs wait for those.
    4. On main and up to date (`git checkout main && git pull --ff-only origin main`), append one line per feature
       to PLAN.md, under a `## <area>` heading when there are several areas:

           ## Sharing
           - [ ] a signed-in user shares a list by a link that opens it read-only
           - [ ] a shared link stops working once its owner turns sharing off

       A line starts with `- [ ] ` and is one sentence: the result, not the steps. No line break inside it, no
       nested box, no `<!-- -->` comment. A line that needs the design note names it: `(docs/design.md)`.
    5. Show the lines. On the user's yes, commit them on main and push:
       `git add PLAN.md && git commit -m 'plan: <the idea>' && git push origin main` (add docs/design.md too).

    What Rudnik does with a line:
    - A line that starts `- [ ] ` with words after it is open; Rudnik cuts open lines top to bottom, one at a time.
    - A cut line gets `<!-- spec <names> -->` at its end: the mark that it is done. Leave it.
    - A line Rudnik cannot cut alone gets a `<!-- rudnik asks: ... -->` line under it, and the lines below it are cut
      meanwhile. Answer on the board page, or rewrite the line and delete the question line.
    - A line too wide to cut comes back as a question to narrow or split it: one feature a line avoids that.
    - For one exact change rather than a feature, write a spec with the rudnik-spec skill and `rudnik push` it.

## Acceptance
- [x] `test_add_brings_a_project_in_and_proposes_its_check` (tests/test_add.py) passes, changed so: the first commit's changed
      files are `[*sorted(add.SKILLS), ".rudnik.toml", "specs/ORDER.md"]` (the three-line assert of
      `_show(env, just, add.SKILL)` becomes a loop over `add.SKILLS.items()` asserting each `_show(env, just, path)` equals
      `source.read_text(encoding="utf-8").strip()`), `_show(env, just, ".claude/skills/rudnik-plan/SKILL.md")` holds
      `rudnik-plan`, and the answer-`n` case's `assert add.SKILL in said` becomes `assert all(path in said for path in add.SKILLS)`.
- [x] `test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line` (tests/test_demo.py) passes with `NINE`:
      the demo's main holds both skills.
- [x] `grep -c '' rudnik/plan-skill.md` prints 37, and its second line is `name: rudnik-plan`.
- [x] `just check` passes.

## Files
- rudnik/plan-skill.md
- rudnik/verbs/add.py
- rudnik/verbs/demo.py
- tests/test_add.py
- tests/test_demo.py
- tests/test_module_budget.py

## Size
~87 lines: +37 skill, +6 rudnik/verbs, +12 tests

## Out of scope
- The live kit's other session skills. `design` is folded in (step 2, a note only when asked); `breakdown` is rudnik-spec
  plus this skill. fuzz, perf, property, sanitize, security, migration, ui-check, contract and gate are builder or tester
  instructions read by roles a public Rudnik does not run (a FINDING format, `.work/` files, a stored perf baseline, a
  screenshot tool, named boxes): installed in a user's project, nothing would read what they make. Not ported.
- A README line for the skills: tests/test_rehearse.py walks the README, and this spec leaves it alone.
- Updating a skill a project already holds: `rudnik add` writes a skill only when its path is missing.
- A rudnik verb that writes PLAN.md: the session commits and pushes the lines itself, as README.md says.
- Holding a line's cut until the specs of the lines above it land: the next line is cut once the last cut ends
  (rudnik/ticks/plan.py `_cut`) and a line under a question is skipped (rudnik/plan.py `_open_lines`). The skill says
  so, and has a line name what it needs so the cut can make its specs depend on those specs.
