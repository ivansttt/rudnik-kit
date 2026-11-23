# `rudnik add` installs a Claude Code skill that writes specs and pushes them with `rudnik push`, and a pushed spec lands through the loop

## What
21 Nov 2026: an audit of rudnik-core found no session kit. A user who asks a
Claude Code session "build me X" in a project has nothing that says what a Rudnik spec looks like, which rules `rudnik push`
holds it to (rudnik/plancheck.py `_bounds`: `## Size: ~<n> lines`, `## What`, `## Acceptance` with an open box, `## Files`
with at most three paths and one `test_*` file, at most two backticked test names, at most 120 lines), or that `rudnik push`
exists: the README never names it, and nothing a project holds does. Sessions that build with Rudnik need this
daily. The smallest piece that closes the gap is one skill, installed by `rudnik add` beside the files it already proposes.
`rudnik push` also has no walk that lands what it pushed: tests/test_plan_verb.py stops at the order line.

The change:
1. New file `rudnik/spec-skill.md`, the skill, exactly the text in "The skill" below (hatchling ships every file under
   rudnik/, pyproject.toml needs no change).
2. rudnik/verbs/add.py: two constants after `FIRST_ORDER`:
   `SKILL = ".claude/skills/rudnik-spec/SKILL.md"` and
   `SKILL_SOURCE = Path(__file__).resolve().parent.parent / "spec-skill.md"`.
   In `_proposal`, after the `order.ORDER` lines: when `project.show(name, SKILL) is None`, add
   `files[SKILL] = SKILL_SOURCE.read_text(encoding="utf-8")`. So `rudnik add` names it with the other files, asks the one
   question it asks today, and pushes it in the same commit; a project that already holds that path keeps its own file.
3. rudnik/verbs/demo.py: `FILES` gains `add.SKILL: add.SKILL_SOURCE.read_text(encoding="utf-8")` after the
   `"specs/ORDER.md"` entry, so the demo's `add.main` finds it there and pushes nothing (tests/test_demo_edges.py makes
   every push of the demo fail on purpose, and `test_demo_edges.py` already compares main with `demo.FILES`).
4. tests/test_demo.py: `SEVEN` becomes `EIGHT`, its list gains `".claude/skills/rudnik-spec/SKILL.md"` first (the list is
   sorted), and its two comments say "eight files".
5. tests/test_module_budget.py: the grant line
   `# the spec skill `rudnik add` installs in a project (225): +48.`
   goes directly above `RUDNIK_LINES_BEFORE_143`, which rises by 48: the skill is 43
   lines, add.py and demo.py +5. Raise whatever value main holds when you build by 48; specs in flight move it too.

The walks (checked on a copy of main with this change: these suites pass, `ruff check .` and `ruff format --check .` clean):
- tests/test_add.py `test_add_brings_a_project_in_and_proposes_its_check`: import add in the walk as it imports project
  (`add = importlib.import_module("rudnik.verbs.add")`). The first commit's changed files are
  `[add.SKILL, ".rudnik.toml", "specs/ORDER.md"]`; `_show(env, just, add.SKILL)` equals
  `add.SKILL_SOURCE.read_text(encoding="utf-8").strip()` (`_show` strips); and the answer-`n` case also finds `add.SKILL`
  in what it was shown.
- tests/test_loop.py `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching`: the first spec is
  no longer seeded. `files` drops `specs/{spec}.md` and its order line (`order.ORDER: f"next 4\n{second} withdrawn\n{third} withdrawn\n"`),
  and `spec = "004-the-feature-says-what-it-is"`. Right after `_Box(...)`, inside the `try`: the remote's main holds
  `add.SKILL` equal to the kit's source (`_git("--git-dir", str(box.remote), "show", f"main:{add.SKILL}")`, which strips)
  and naming `rudnik push`; then a file `box.tmp / "the-feature-says-what-it-is.md"` holding
  `_spec("The feature says what it is", ["feature.txt", "tests/test_feature.py"])` plus
  `"\n## Acceptance\n- [ ] `test_feature` finds feature.txt\n"` is pushed with `cli.main(["push", str(written)]) == 0`,
  and `capsys.readouterr().out == f"{box.name}: specs/{spec}.md ready\n"`. The rest of the walk is unchanged: it takes,
  builds (the fake `claude` writes feature.txt, the first `## Files` path), gates, reviews and lands that spec.
  Import with `from rudnik.verbs import add`.

### The skill
Write `rudnik/spec-skill.md` with exactly these 43 lines, each without its first four spaces:

    ---
    name: rudnik-spec
    description: Turn a request to build or change something in this project into specs Rudnik builds unattended, and push them with `rudnik push`. Use when asked to build, add, fix or change a feature here.
    ---
    # Writing specs for Rudnik

    Rudnik builds each spec on its own branch, runs this project's check, has a second model family review the
    branch, and lands it on main. Nobody is there to answer a question, so the spec is the whole brief.

    1. Read the code the request touches. Ask the user only what the code cannot answer: all questions at once,
       each with the answer you recommend.
    2. Cut the request into specs of one behaviour each, small enough for one build.
    3. Write each spec to a file outside the repository, named by its slug and no number:
       `the-result-in-a-few-words.md`. Rudnik numbers it.
    4. Push them: `rudnik push [project] <file.md>...`. A spec with a fault is refused, each fault on its own
       line, and nothing is pushed: fix the files and push again. Each spec pushed prints
       `<project>: specs/<NNN>-<slug>.md ready`, and the loop takes it from there.

    A spec has this shape:

        # The result, said as a sentence
        ## Size: ~40 lines
        ## What
        Why, then the exact change: which file, which function, what it does. Give the facts (a value,
        a format, a file and line): each one left out is a search for the builder.
        ## Acceptance
        - [ ] `test_the_walk` shows one thing a machine can check
        ## Files
        - src/the_module.py
        - tests/test_the_module.py
        ## Depends on
        - an-earlier-slug
        ## Out of scope
        What it does not do, and which spec does.

    What `rudnik push` holds a spec to:
    - `# title`, `## Size: ~<n> lines`, `## What`, `## Acceptance` and `## Files` are there; at most 120 lines.
    - Acceptance boxes are open, `- [ ]`, and each is something a test or a command can check. No adjectives.
    - A test name in backticks is the spec's lock: at most two, each a walk through the code the spec changes.
    - Files lists every path the builder may change: at most three, one of them a `test_*` file, and none an
      open spec already names. Two specs that would share a file: merge them, or push the second once the first lands.
    - Depends on names each spec that must land first: a name in specs/ORDER.md, or the slug of a file in the
      same push. Leave the section out when it needs none.

## Acceptance
- [x] `test_add_brings_a_project_in_and_proposes_its_check` (tests/test_add.py) passes: `rudnik add` pushes
      `.claude/skills/rudnik-spec/SKILL.md` with `.rudnik.toml` and `specs/ORDER.md` in one commit, its text is
      rudnik/spec-skill.md's, and answered `n` it names the skill and pushes nothing.
- [x] `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching` (tests/test_loop.py) passes: the
      project `rudnik add` made holds the skill, a spec written in its shape is pushed by `rudnik push` as
      `004-the-feature-says-what-it-is`, and the loop lands it with the scripted models.
- [x] `just check` passes.

## Files
- rudnik/spec-skill.md
- rudnik/verbs/add.py
- rudnik/verbs/demo.py
- tests/test_add.py
- tests/test_loop.py
- tests/test_demo.py
- tests/test_module_budget.py

## Depends on
226-doctor-names-the-reboot-a-kernel-upgrade-needs
# 219 and 226 raise the same budget line first.

## Size
~110 lines: +43 skill, +5 rudnik/verbs, +30 tests

## Out of scope
- More skills (a design interview, a breakdown of a whole product): one skill first; a later spec adds others if users ask.
- A README line for the skill or for `rudnik push`: tests/test_rehearse.py walks the README, and this spec leaves it alone.
- Updating a skill a project already holds: `rudnik add` writes it only when the path is missing.
- tests/test_plan_verb.py's push walks: they stay as they are; the landing is walked in tests/test_loop.py.
