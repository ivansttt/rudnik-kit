# Release 0.4.2: pyproject.toml says 0.4.2 and CHANGELOG.md says what it brings

## What
v0.4.1 was cut on 2 Dec 2026. Since then main took six fixes a box in a company needs before its first day: specs 380, 381 and 383
(found on the live kit, 3 Dec) and 384, 385 and 386 (found on the HP mini-PC rehearsal and its review, 10 Dec). Spec 382 moved the git
calls to one place and shows a user nothing, so it has no line. All are fixes, so this is a patch release, as in spec 379.

This spec changes no code under rudnik/ or plugins/. No line it writes, in this file or in CHANGELOG.md, may contain a word on the specs
walk's private list (tests/test_privacy_specs.py `PRIVATE`).

The three files change together, as in spec 379:
1. pyproject.toml: `version = "0.4.1"` becomes `version = "0.4.2"`. The plug-ins' pyproject.toml files keep their versions.
2. CHANGELOG.md: add this section, word for word, above 0.4.1's section, which stays unchanged:

```
## 0.4.2 — 10 Dec 2026

- A box with no project yet still takes releases: the loop runs the update pass before the first `rudnik add`.
- `rudnik seat add` writes only the seat, so a box with a second seat still gets the role ranks a later release ships.
- The README's **A company box** says in order what a box on a company network needs, from the token to the board.
- `rudnik status` says when main is red and the newest green gate carried it.
- A push made by hand to main is judged as a feature's is.
- A power loss no longer leaves an empty git file in the kit's clones.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant `COMPANY` above `FIXES`;
   - pin the version and the third line at 0.4.2 (`"## 0.4.2 — 10 Dec 2026"`);
   - put `COMPANY` first in the whole-file f-string;
   - read `_notes` for v0.4.2 as well, keeping the v0.4.1 read;
   - add one sentence to the docstring: "Spec 387: the kit says 0.4.2, whose section opens CHANGELOG.md above 0.4.1's
     unchanged one."

   Every other section stays pinned and unchanged.

## Acceptance
- [x] Test first: extend `tests/test_update_switch.py::test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` as ## What
      item 3 says. With main's pyproject.toml and CHANGELOG.md it fails at the base (`'0.4.1\n' == '0.4.2\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.4.2`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [ ] tests/test_update_switch.py, tests/test_privacy.py and tests/test_privacy_specs.py pass.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 386-the-readme-says-how-a-company-box-is-set-up

## Size
pyproject.toml one line, CHANGELOG.md +9, tests about +14. No code.

## Out of scope
- Cutting the release: the owner's side runs `tools/release.py --words FILE` when this spec lands.
- The plug-ins' versions. rudnik-review releases on its own.
