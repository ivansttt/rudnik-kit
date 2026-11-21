# 194 — A release is a tag CI proved, and update has something to follow

## What
20 Nov 2026: there are no `v*` tags, so the update plugin follows nothing and cannot roll back. Nothing in the tree says what a release
holds. After this:
- CHANGELOG.md opens at 0.1.0: a `# Changelog` heading, then a `## 0.1.0 — 20 Nov 2026` section of a few `- ` lines on what the first
  release holds (the loop, the seats, the plug-ins in `plugins/`, `rudnik update`).
- `rudnik update`, when it proves a tag, prints under its `update: <tag> proved; the loop switches it` line that tag's CHANGELOG.md
  section, read from the tag's tree it already holds (`<state>/update/<tag>/tree`). The section is the lines after the heading
  `## <version>` (the tag without its `v`; the heading may go on, as ` — <date>`) up to the next `## ` heading. Blank lines are
  dropped, and each line is printed indented two spaces. With no CHANGELOG.md, or no section for that version, nothing more is printed.
  This gives a developer something to read before a release is switched.

The CI is spec 154's, unchanged: `.github/workflows/check.yml`, `on: [push, pull_request]`, the run lines `uv sync --group dev` then
`uv run just check`. The owner commits it by hand (154's **you:** box), because the fleet's token cannot push under
`.github/workflows/`. `tests/test_readme.py` checks its run lines once it is there. This branch does not create it. Spec 199's release
tool tags `v0.1.0` once that check is green.

The suite with every plug-in in `plugins/` installed is cut off to a spec of its own. On 20 Nov 2026 eight walks fail that way, and
the cause is a core change outside these files.

## Acceptance
- [x] Test first: extend `test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one` in `tests/test_update_switch.py`.
  At the walk's start, `v0.2.0` is deleted from origin and from the checkout, so origin carries no tag above `v0.1.0`. With the box
  idle, `rudnik update` says `v0.1.0 is the newest` and logs `none`, and a loop tick switches nothing. Neither makes a `uv` call or
  a doctor run, and neither calls `os.execv` or `os._exit`. Then `v0.2.0` is made again on the work clone (`Box.release`'s tree plus a
  CHANGELOG.md whose `## 0.2.0 — 20 Nov 2026` section holds the line `- the walk's own line`) and pushed. `rudnik update` prints the
  proved line and, under it, `  - the walk's own line`. The walk's existing steps then run on: switched when idle, put back on the
  `v0.1.0` tree when red. On the code as it is, the changelog line is not printed.
- [x] `rg -n '^## 0\.1\.0' CHANGELOG.md` prints one line; pyproject.toml's version is `0.1.0`; `python3 tools/privacy.py CHANGELOG.md`
  exits 0.
- [x] `tests/test_update_switch.py`, `tests/test_update_release.py` and `tests/test_update_putback.py` pass, and
  `git diff --name-only origin/main` names nothing under `.github/`.

## Files
- CHANGELOG.md
- plugins/update/rudnik_update/__init__.py
- tests/test_update_switch.py

## Size
~15 lines in CHANGELOG.md, ~12 in the update plug-in, ~30 in the walk

## Out of scope
The workflow file (154's owner box) and the `v0.1.0` tag (199). The suite with every plug-in installed is the spec cut off from this one.
