# 386 — the README says how a company box is set up

## What
A company puts the kit on a plain Linux box on its own network: no tailnet, one subscription login, and code that goes off
the box only to that subscription's vendor. Everything needed exists, but the README gives it in four places. The
**More boxes** paragraph gains one run of sentences, `**A company box**:`, in the order the installer must run them
(an install rehearsal, 2 Dec 2026, 26 minutes on a 12-thread box):

0. What the installer needs first: one subscription token, the git url of each project, and the name the box answers
   to on the company network.
1. Before the installer, both families: the token in `~/.config/rudnik/keys.env`, and a model server running on the box
   with a model pulled. That is either an ollama on 127.0.0.1:11434, which `rudnik init` finds, or `url` and `model`
   under `[seats.local]` in `~/.config/rudnik/config.toml`. They come first because install.sh runs `rudnik doctor`
   before it adds a project or installs the service, and doctor's families check fails on one family
   (rudnik/verbs/doctor.py `_families`; install.sh stops at the first failing step). init writes only its own
   found file, so a `[seats.local]` set beforehand stays.
2. Clone the kit, `git checkout` the newest `v*` tag (a release, not main), then `./install.sh --yes --join <git url>...`.
   The `--join` matters: without a project the loop has nothing to tick.
3. The board on the company's name: `[board] listen`, `names`, and `ca_cert` with `ca_key` (or `cert` with `key`).
4. `rudnik doctor` ends with no line that says missing; `rudnik service status` says it runs.

Where the code goes, said plainly: the subscription seat builds, so the source it reads goes to that vendor under the
company's subscription. The local seat only reviews (its row has `writes = false`, rudnik/local.py), and a review by it
sends no code off the box. The README makes no claim that code never leaves the building.

Six tests pin the README at exactly 152 lines (tests/test_cursor_seats.py:47, test_gemini_seat.py:48, test_hold.py:40,
test_note.py:49, test_push_commit.py:24, test_creds.py:532). So the sentences join the end of the existing
**More boxes** lines and add no line, as spec 250's sentence did.

## Acceptance
- [x] `tests/test_readme.py::test_the_readmes_board_row_gives_three_ways_in_and_what_web_push_needs` also asserts that the
  README holds `**A company box**:` and, after it and in this order, `keys.env`, `[seats.local]`, `--join`,
  `[board] listen` and `rudnik doctor`. It fails at the base.
- [x] tests/test_readme*.py, tests/test_cursor_seats.py, tests/test_gemini_seat.py, tests/test_hold.py, tests/test_note.py,
  tests/test_push_commit.py, tests/test_creds.py and tests/test_privacy.py pass.

## Inputs
- what: the README's **More boxes** paragraph
- from: README.md
- what: install.sh runs doctor before `--join` adds a project; doctor's families check
- from: install.sh, rudnik/verbs/doctor.py

## Files
- README.md
- tests/test_readme.py

## Depends on
-

## Size
0 lines under rudnik/. README stays 152 lines.

## Out of scope
- A setup script in the kit: the company's own script stays outside it.
- A box from which no code leaves at all: that needs a local builder, and the local seat never writes.
- Changing install.sh's order (doctor before add): the README follows it.
- The analysers, the emulator and the reviewer's own install: the README's analysers line and the reviewer's README say those.
