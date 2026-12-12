# Release 0.5.0: pyproject.toml says 0.5.0 and CHANGELOG.md says what it brings

## What
v0.4.4 was cut on 11 Dec 2026. Since then six specs landed (395 to 400): rules the owner's own boxes proved in daily use,
typed into this kit. One of them gives a project a new key in `.rudnik.toml` (`families`, spec 399), so this is a minor
release.

This spec changes no code under rudnik/ or plugins/. No line it writes, in this file or in CHANGELOG.md, may contain a word on the specs
walk's private list (tests/test_privacy_specs.py `PRIVATE`).

The three files change together, as in spec 393:
1. pyproject.toml: `version = "0.4.4"` becomes `version = "0.5.0"`. The plug-ins' pyproject.toml files keep their versions.
2. CHANGELOG.md: add this section, word for word, above 0.4.4's section, which stays unchanged:

```
## 0.5.0 — 12 Dec 2026

- A project names the only model families its code may reach: `families = ["anthropic", "local"]` in `.rudnik.toml` keeps
  every build, review and plan call of that project on seats of those families, and a list that leaves one family holds
  the project and says so. Unset, nothing changes.
- A build round is told its clock: each prompt says the minutes the round is cut at, so a builder commits before the cut.
- `rudnik retry` says what it did: retried on this box, or written on the spec's line for the box that holds it.
- A spec that names several specs on one `## Depends on` line, with commas between, waits for each of them; before, it
  waited for ever or was taken early.
- A fault spec the kit writes asks for an existing walk to go on, a new test only where none reaches the fault.
- The release's private list hits whole words only, so a short entry no longer refuses a harmless longer word.
- docs/design/people.md says what a later version must do for several people on one fleet. It is a design; none of it is built.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant `FAMILIES` above `UBUNTU`;
   - pin the version and the third line at 0.5.0 (`"## 0.5.0 — 12 Dec 2026"`);
   - put `FAMILIES` first in the whole-file f-string;
   - read `_notes` for v0.5.0 as well (`families = [line for line in FAMILIES.splitlines()[1:] if line.strip()]`), keeping the
     v0.4.4 read and dropping the v0.4.3 one;
   - add one sentence to the docstring: "Spec 401: the kit says 0.5.0, whose section opens CHANGELOG.md above 0.4.4's
     unchanged one."

   Every other section stays pinned and unchanged. This extended test is the spec's one test: write no other.

## Acceptance
- [x] Test first: extend `tests/test_update_switch.py::test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` as ## What
      item 3 says. With main's pyproject.toml and CHANGELOG.md it fails at the base (`'0.4.4\n' == '0.5.0\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.5.0`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [x] tests/test_update_switch.py, tests/test_privacy.py and tests/test_privacy_specs.py pass.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: pyproject.toml, CHANGELOG.md

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 399-a-project-names-the-only-families-its-code-may-reach
- 400-what-v2-must-do-for-several-people-on-one-fleet

## Size
pyproject.toml one line, CHANGELOG.md +15, tests about +18. No code.

## Out of scope
- Cutting the release: the owner's side runs `tools/release.py --words FILE` when this spec lands.
- The plug-ins' versions. rudnik-review releases on its own.
