# Release 0.4.0: pyproject.toml says 0.4.0 and CHANGELOG.md says what it brings

## What
v0.3.0 was cut on 823a8af4 (2 Dec 2026). Since then main landed Cursor's CLI as two seats (369), a release on its own
(371) and the board on a company network (372, 373, 374), with pyproject.toml still at `0.3.0`. So spec 371's timer says
`release: v0.3.0 is out`, `rudnik update` on a box offers nothing, and a pilot who clones the README's release gets a board
that listens on 127.0.0.1 only. The pilot rehearsal (2 Dec 2026, a fresh Arch VM, rudnik-core main 89172eaf) ran 372 and 373
by hand from main. With a CA made for the test (`ca_cert`, `ca_key`), the board made a leaf for `board.corp.test` and
`192.0.2.7`. A client that trusted only the CA got 303 to `/login`, logged in with the `--pair` code, then got 200.
`rudnik doctor` said `ok board.corp.test until 2028-01-03`. With the board stopped, doctor gave a MISS naming
`rudnik service install`. A `ca_key` at 0644 was refused with exit 2. Those are new features, so the version is a minor
one, as in spec 366.

The three files change together, as in spec 366:
1. pyproject.toml: `version = "0.3.0"` becomes `version = "0.4.0"`. This is the kit's own version; the plug-ins'
   pyproject.toml files keep theirs.
2. CHANGELOG.md: this section, word for word, above 0.3.0's unchanged one:

```
## 0.4.0 — 2 Dec 2026

- The board serves https on a company network behind a login: `[board] listen` adds an https listener beside the
  loopback one, with the company's cert (`[board] cert` and `key`) or a leaf the kit makes and renews from the company's
  CA (`[board] ca_cert` and `ca_key`). A phone logs in once with the code `rudnik board --pair` prints, `rudnik board
  --forget` logs every phone out, and `rudnik doctor` checks the listener's cert. The README's board row gives three ways in.
- Cursor's CLI is two seats of two families on one Cursor key, `cursor-claude` and `cursor-gpt`.
- `tools/release.py --if-new` releases the version main names only when it has no tag, so a timer can release on its own.
```

3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`:
   - add the section as a new constant above `MINOR`;
   - pin the version and the third line at 0.4.0;
   - put the new constant first in the whole-file f-string;
   - read `_notes` for v0.4.0 as well;
   - add one sentence to the docstring, "Spec 375: the kit says 0.4.0, whose section opens CHANGELOG.md above 0.3.0's
     unchanged one."

   Every other section stays pinned unchanged.

## Acceptance
- [x] `uv run pytest tests/test_update_switch.py` passes. Run with main's pyproject.toml and CHANGELOG.md,
      `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` fails (`'0.3.0\n' == '0.4.0\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints
      `0.4.0`. `python3 tools/privacy.py CHANGELOG.md` passes.
- [ ] `just check` is green.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 374-373-review-left

## Size
pyproject.toml one line, CHANGELOG.md +11, tests about +14. No code.

## Out of scope
- Cutting the release. Spec 371's timer, where the owner runs it, does that on this spec's Land; otherwise the owner's
  `tools/release.py --words FILE` does.
- The plug-ins' versions.
- rudnik-review's ktlint fix (rudnik spec 2153): rudnik-review releases on its own.
