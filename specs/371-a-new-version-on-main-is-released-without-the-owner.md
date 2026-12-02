# A new version on main is released without the owner

## What
`tools/release.py --words FILE` is the only way a version reaches the release repository, and only the owner runs it.
Version 0.2.2 was published on 22 Nov 2026. Version 0.3.0 landed with spec 366 on 2 Dec 2026, but it was not published
until a session ran the tool by hand that day, after spec 370. So for that time no box on 0.3.0 could switch
(`rudnik update` asks for `v<running>` on origin to put back), and the README's clone gave 0.2.2. Each run is the same three
facts: main is on a landing the gate passed, the version in pyproject.toml has no tag yet, and the owner's list is on the
box. A timer can check those three facts, so the owner should not have to.

After this spec:
1. `tools/release.py --words FILE --if-new` reads `[project] version` from HEAD's pyproject.toml. Before anything else it
   runs `git ls-remote origin refs/tags/v<version>`. If the tag is on origin, it prints `release: v<version> is out` and
   exits 0, cloning nothing. If not, it runs as `--words FILE` does today, and any refusal exits non-zero as today. Without
   `--if-new`, nothing changes. `main` takes the flag after the two words in any order. Any other argument is refused, as
   today. The tool still finds the source repository from its working directory (`git rev-parse --show-toplevel` in
   `Path.cwd()`), as today.
2. docs/ready.md §4 gets a step 0, "Releasing on its own". On the one box that can push to both repositories, with the
   private list at `~/.config/rudnik/private-words` (0600), a user timer runs every 15 minutes. The step gives the two unit
   files in full. `rudnik-release.service` is `Type=oneshot` with `WorkingDirectory=<clone>` (so release.py finds the
   clone from its working directory) and
   `ExecStart=/bin/sh -c 'git pull -q --ff-only && python3 tools/release.py --words %h/.config/rudnik/private-words --if-new'`.
   `rudnik-release.timer` has `OnCalendar=*:0/15` and `Persistent=true`. The step also gives the one
   `systemctl --user enable --now rudnik-release.timer`.
   What a tick does, said plainly in the step: it releases the version HEAD of main names, if that version has no tag. It
   makes no promise of time. A refusal (privacy, a landing the gate did not pass, a dirty clone) is in
   `journalctl --user -u rudnik-release`, and the version waits until a later tick passes or the owner acts. If main
   raises the version twice between two ticks, the earlier version is never tagged: the timer releases what main is, as
   the hand run does today. Steps 1-6 still hold: step 0 replaces only the hand run in step 1.

The release session cut v0.3.0 by hand on 2 Dec 2026 (rudnik-kit e0eb5cd5, rudnik-core tag on 823a8af4). That release
is this flag's first `is out`.

Spec 160's guard holds for this spec's test too: no text under tests, rudnik, tools or the justfile names the ready bar's
file literally (tests/test_rehearse.py runs `git grep -n 'ready\.md' -- tests rudnik tools justfile` and wants nothing).
The test reads the bar as tests/test_rehearse.py does, `(ROOT / "docs" / "ready").with_suffix(".md")`, and its comments
say "the ready bar", not the file name.

## Acceptance
- [x] tests/test_release.py's new `test_if_new_releases_a_new_version_once_and_then_says_it_is_out` uses the local bare
  repositories the file's other tests use. On a landing at version 0.9.0 with no tag, `--if-new` exits 0 and the release
  repository's `refs/tags/v0.9.0` exists. A second `--if-new` on the same HEAD exits 0, its stdout is
  `release: v0.9.0 is out`, and the release repository's `main` is the sha it was after the first run. It fails at the
  base (the flag is refused).
- [x] The same test: `--if-new` on a HEAD that is not origin's main, with no tag, exits non-zero with today's message.
- [x] The same test reads the ready bar's §4 by `(ROOT / "docs" / "ready").with_suffix(".md")` and finds `--if-new`,
  `OnCalendar=*:0/15`, `WorkingDirectory=` and `rudnik-release.timer` there, and no promise of a release within a time.
  `git grep -n 'ready\.md' -- tests rudnik tools justfile` finds nothing, so
  `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` keeps spec 160's guard.
  `tests/test_privacy.py::test_this_repository_passes_its_own_check` passes.
- [ ] `just check` is green.

## Inputs
- what: HEAD's pyproject.toml and origin's tags, read by git
- from: a clean clone of the project's main on the box that releases

## Files
- tools/release.py
- tests/test_release.py
- docs/ready.md
- tests/grants/371-a-new-version-on-main-is-released-without-the-owner.txt

## Depends on

## Size
tools +8 (the flag and the early tag check), one test, about 25 lines of docs.

## Out of scope
- A timer the kit installs. The releasing box is the owner's one box with push rights to both repositories, so the units
  are docs, not code.
- Releasing every version main ever named. The timer releases HEAD's version; an intermediate version skipped between ticks
  stays untagged, as with the hand run.
- Raising the version. A spec that changes what a box runs raises pyproject's version, as today.
- GitHub Actions: they stay off (release.py's note on 25 Nov 2026).
- Changing spec 160's guard in tests/test_rehearse.py.
