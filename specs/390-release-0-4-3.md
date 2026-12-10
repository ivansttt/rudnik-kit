# Release 0.4.3: pyproject.toml says 0.4.3 and CHANGELOG.md says what it brings

## What
v0.4.2 was cut on 10 Dec 2026. The install rehearsal of that day then stopped its first feature on a box whose only reviewer of
another family is a small local model; spec 389 mends it. One fix, so this is a patch release, as in specs 379 and 387.

This spec changes no code under rudnik/ or plugins/. No line it writes, in this file or in CHANGELOG.md, may contain a word on the specs
walk's private list (tests/test_privacy_specs.py `PRIVATE`).

The three files change together, as in spec 387:
1. pyproject.toml: `version = "0.4.2"` becomes `version = "0.4.3"`. The plug-ins' pyproject.toml files keep their versions.
2. CHANGELOG.md: add this section, word for word, above 0.4.2's section, which stays unchanged:

```
## 0.4.3 — 10 Dec 2026

- A local model's finding that its verifier does not confirm no longer stops the feature: the verifier is told the answer for
  no finding, where a small model answered `{}` and the review counted as none.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant `VERIFIER` above `COMPANY`;
   - pin the version and the third line at 0.4.3 (`"## 0.4.3 — 10 Dec 2026"`);
   - put `VERIFIER` first in the whole-file f-string;
   - read `_notes` for v0.4.3 as well, keeping the v0.4.2 read and dropping the v0.4.1 one;
   - add one sentence to the docstring: "Spec 390: the kit says 0.4.3, whose section opens CHANGELOG.md above 0.4.2's
     unchanged one."

   Every other section stays pinned and unchanged.

## Acceptance
- [x] Test first: extend `tests/test_update_switch.py::test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` as ## What
      item 3 says. With main's pyproject.toml and CHANGELOG.md it fails at the base (`'0.4.2\n' == '0.4.3\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.4.3`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [x] tests/test_update_switch.py, tests/test_privacy.py and tests/test_privacy_specs.py pass.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 389-the-verifier-is-told-the-answer-for-no-finding

## Size
pyproject.toml one line, CHANGELOG.md +5, tests about +8. No code.

## Out of scope
- Cutting the release: the owner's side runs `tools/release.py --words FILE` when this spec lands.
- The plug-ins' versions. rudnik-review releases on its own.
