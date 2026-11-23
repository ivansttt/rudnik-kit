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
