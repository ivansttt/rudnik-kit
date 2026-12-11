# Release 0.4.4: pyproject.toml says 0.4.4 and CHANGELOG.md says what it brings

## What
v0.4.3 was cut on 10 Dec 2026. The Ubuntu install rehearsal of that day then found two things a company box needs: the lock held
the first spec of a project whose test file already held a test (spec 391), and the README gave no Ubuntu line for a model
server, the reviewer's build tools and an emulator's libraries (spec 392). Two fixes, so this is a patch release, as in specs 379,
387 and 390.

This spec changes no code under rudnik/ or plugins/. No line it writes, in this file or in CHANGELOG.md, may contain a word on the specs
walk's private list (tests/test_privacy_specs.py `PRIVATE`).

The three files change together, as in spec 390:
1. pyproject.toml: `version = "0.4.3"` becomes `version = "0.4.4"`. The plug-ins' pyproject.toml files keep their versions.
2. CHANGELOG.md: add this section, word for word, above 0.4.3's section, which stays unchanged:

```
## 0.4.4 — 11 Dec 2026

- The lock counts only the tests its writer wrote: a spec that names a test file main already holds tests in is locked, where
  the file's own tests were counted against the two a spec may have and proved red with them.
- The README's **A company box** gives Ubuntu's line beside Arch's for a model server, the reviewer's build tools and an
  emulator's libraries.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant `UBUNTU` above `VERIFIER`;
   - pin the version and the third line at 0.4.4 (`"## 0.4.4 — 11 Dec 2026"`);
   - put `UBUNTU` first in the whole-file f-string;
   - read `_notes` for v0.4.4 as well (`ubuntu = [line for line in UBUNTU.splitlines()[1:] if line.strip()]`), keeping the
     v0.4.3 read and dropping the v0.4.2 one;
   - add one sentence to the docstring: "Spec 393: the kit says 0.4.4, whose section opens CHANGELOG.md above 0.4.3's
     unchanged one."

   Every other section stays pinned and unchanged. This extended test is the spec's one test: write no other.

## Acceptance
- [x] Test first: extend `tests/test_update_switch.py::test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` as ## What
      item 3 says. With main's pyproject.toml and CHANGELOG.md it fails at the base (`'0.4.3\n' == '0.4.4\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.4.4`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [x] tests/test_update_switch.py, tests/test_privacy.py and tests/test_privacy_specs.py pass.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 392-a-company-box-gets-its-ubuntu-lines-beside-archs
- 394-a-company-box-restarts-its-board-and-joins-kvm

## Size
pyproject.toml one line, CHANGELOG.md +7, tests about +10. No code.

## Out of scope
- Cutting the release: the owner's side runs `tools/release.py --words FILE` when this spec lands.
- The plug-ins' versions. rudnik-review releases on its own.
