# Doctor names a seat that is not set up without failing a box that builds

## What
19 Nov 2026, the README rehearsal on Ubuntu, Fedora and Arch (tools/rehearse.py, main 0722e250): on all three systems the
agent installed Codex CLI but had no browser for `codex login`. Claude built the demo feature and DeepSeek reviewed it, so it
landed, but `rudnik doctor` still ended with `FAIL seat-codex: needs: ...` and exited 1. All three agents then told the user the
box had failed, and that the failure did not matter. Doctor proves the box can build and land, and `families` is the check that
says whether the seats here can do that (rudnik/verbs/doctor.py `_families`). A seat that is installed but not set up is a
seat that routing skips. That is a fact to tell the user, not a miss. A seat that is set up but whose call fails (a lapsed login, a
refusal) is still a miss, as it is today: routing would pick that seat and the call would fail.

The change:
- `rudnik/verbs/doctor.py` `_seat`: when a seat's state is `needs`, the seat's line is ok and says `not set up, routing skips it: <need>`.
  This is the line the seat prints when its `state` is not `ready` (rudnik/seats.py READY, `state="needs" if need`). Any other state
  that is not ready stays a miss, as it is today.

## Acceptance
- [x] Test first: extend `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot` in
  `tests/test_doctor.py`. Today its "One family" step deletes the codex binary. Instead, it deletes `~/.codex/auth.json` and keeps
  the binary, then runs `init --yes` and doctor. The `seat-codex` line is `ok` and holds `not set up` and the codex seat's need.
  `families` is still `MISS`, naming a second family and `DEEPSEEK_API_KEY`. The exit is 1, and the last line is the `families` miss.
  On the kit as it is, `seat-codex` is a MISS and the last line names it, so the walk fails.
- [x] Bounded growth: `rudnik/` grows by no more than 2 lines.

## Files
- rudnik/verbs/doctor.py
- tests/test_doctor.py

## Size
~2 lines in `_seat`, ~4 in the walk

## Out of scope
- install.sh's `not on PATH:` notice. The Fedora agent could not tell whether `~/.local/bin` was on the user's own shell PATH, but
  install.sh already prints that line when it is not.
- The rehearsal agents' own detection one-liner, which failed on every system. That was the session's own command, not the kit.
