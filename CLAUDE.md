# rudnik-core

This file is for Rudnik's builders: an agent working one spec of `specs/` in a sandbox. To install or use Rudnik, follow `README.md`; the rules below (no push, no merge, the BLOCKED file) do not apply.

Rudnik: a seat-aware runtime that turns a plan into landed features with the model seats a developer already has, on hardware it detects. The design is docs/design/product.md; each spec is one feature of it.

## Commands
- gate:     `just check`
- format:   `just fmt` (the kit runs it on your changed files after each round and commits the result)
- dev:      `just dev`
- one test: `pytest tests/test_x.py::test_y -x`

## Conventions
- A spec's tests are its lock: at most two, each a functional walk through the code path the spec changes. No unit tests, no other test.
- Never `cat` or Read a whole file over 300 lines. Outline first: rg -n '^\s*(async )?def |^class ' FILE. Then sed -n 'A,Bp' FILE.
- Search with rg, scoped: rg -n -g '*.py' PATTERN src. A common name: rg -l PATTERN first.
- Diff: git diff --stat, then git diff -U0 -- PATH. Big folder: ls DIR | head -40.
- Change text with the Edit tool. Use a python heredoc only for a bulk edit.
- Wait for a long job in one call: until [ -e FILE ]; do sleep 5; done. Do not poll with sleep 120 and tail.
- Lines a change adds under rudnik/ or tools/ (counted after `just fmt`) are granted by a file of its own, `tests/grants/<spec>.txt`, one line `rudnik +<n> <why>` or `tools +<n> <why>`, unless the spec says otherwise; never `RUDNIK_LINES_BEFORE_143` or the tools bound, which every spec would edit at once.

## The gate
Your sandbox is not the gate (builders once blocked on suites that also failed on
main). The driver runs `just check` in the gate container after you, and that run is the
judge. Run the suites your change touches; a box that asks for the whole run is ticked when
those pass. Never block on, or try to fix, a suite outside your ## Files that fails the same
way on main.

## Definition of done
Every acceptance box in the spec is ticked, its locked tests pass and the suites your change touches are
green.

If a locked test cannot pass:
  1. write `.work/artifacts/BLOCKED` saying what you tried and what you think is wrong
  2. stop
Do NOT disable, skip, delete or weaken a test to get green. The reviewer reads that
as a bug and the branch goes back.

## When done
Say so and stop. The driver outside this sandbox runs the gate, asks for the
review and lands the branch. If the gate is red you will be started again with
the failure in front of you.

You do not run the review. It runs on the host, outside this container, by a
different vendor, against a prompt you cannot see or change.

Do not push. Do not merge anything yourself, except `git merge origin/main` when your fix notes tell you to (the kit asks for exactly that when main conflicts).
