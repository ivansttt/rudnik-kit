# Release 0.4.1: pyproject.toml says 0.4.1 and CHANGELOG.md says what it brings

## What
v0.4.0 was cut on fdf7b0ab on 2 Dec 2026. That afternoon the HP mini-PC rehearsal (a fresh minimal Arch VM with 12 threads and no GPU, running v0.4.0 from its tag) found two things a box in daily use cannot live with:
- No box could take a release cut from main. `rudnik update` proves a candidate by running that candidate's own tests (`_prove` and `_tests` in plugins/update/rudnik_update/__init__.py: the candidate's tree is checked out and cloned into the sandbox, then its check is run). Main's tree failed its own `tests/test_privacy.py::test_this_repository_passes_its_own_check` on spec 375's trial word, so every box rejected every release cut from main. Spec 377 fixed the tree. The installed kit's tests are never run, so a box on v0.4.0 proves 0.4.1 through `rudnik update` like any other release.
- The build limits ignore the local model's memory. On a 32 GB box with `qwen2.5-coder:14b`, the caps plus the model came to 35.5 GB. Spec 378 fixed `detect.limits`.
Spec 376 also landed: a seat that is turned off no longer blanks the CLI that other seats share. All three are fixes, so this is a patch release, as in spec 304.

This spec changes no update code. No line it writes, in this file or in CHANGELOG.md, may contain a word on the specs walk's private list (tests/test_privacy_specs.py `PRIVATE`).

The three files change together, as in spec 375:
1. pyproject.toml: `version = "0.4.0"` becomes `version = "0.4.1"`. The plug-ins' pyproject.toml files keep their versions.
2. CHANGELOG.md: add this section, word for word, above 0.4.0's section, which stays unchanged:

```
## 0.4.1 — 2 Dec 2026

- A box proves the next release: the tree names no word its own privacy test refuses, so `rudnik update` no longer
  rejects every release cut after 0.4.0, and a box on 0.4.0 takes this one through `rudnik update`.
- `rudnik init` counts a local model's memory out of the build limits, so builds and the gate fit beside the model on a
  32 GB box.
- A seat turned off with `use = false` leaves its CLI to the other seats that run through it.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant `FIXES` above `NETWORK`;
   - pin the version and the third line at 0.4.1;
   - put `FIXES` first in the whole-file f-string;
   - read `_notes` for v0.4.1 as well;
   - add one sentence to the docstring: "Spec 379: the kit says 0.4.1, whose section opens CHANGELOG.md above 0.4.0's
     unchanged one."

   Every other section stays pinned and unchanged.

## Acceptance
- [x] `uv run pytest tests/test_update_switch.py` passes. With main's pyproject.toml and CHANGELOG.md,
      `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` fails (`'0.4.0\n' == '0.4.1\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.4.1`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [x] `uv run pytest tests/test_privacy.py tests/test_privacy_specs.py` passes.
- [ ] `just check` is green.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 378-init-keeps-the-local-models-memory-out-of-the-build-limits

## Size
pyproject.toml one line, CHANGELOG.md +9, tests about +12. No code.

## Out of scope
- Cutting the release: spec 371's timer or the owner's `tools/release.py --words FILE` does that when this spec lands.
- The plug-ins' versions. rudnik-review releases on its own.
