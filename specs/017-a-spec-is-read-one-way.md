# A spec is read one way

## Size: ~50 lines

## What
After this, the loop, the builder, the planner and `status` all read a spec through one small
reader, so a spec means the same thing at every step. Why one reader: three readers with three
bullet patterns once made a spec ready for one step and unreadable for the next.

`rudnik/spec.py`, on a spec's text:
- `section(text, name)` gives the lines under `## <name>` up to the next `## ` heading. The heading
  matches exactly; `## Size: ~40 lines` is the section `Size`.
- `files(text)` gives the paths of `## Files`: each `- ` bullet's first word, backticks removed.
  A lone `-` means none.
- `depends(text)` gives the spec names of `## Depends on`, the same way.
- `size(text)` gives the number in `## Size: ~N lines`, or `None`.
- `boxes(text)` gives each `- [ ]` or `- [x]` line of `## Acceptance` with its indented lines
  joined on, as `(ticked, yours, text)`. `yours` is true for a box that starts with `**you:**`: a
  question of taste for the owner, which never blocks a landing.
- `tests(text)` gives the test names the open boxes quote in backticks (`test_...`).

## Acceptance
- [x] `test_a_spec_gives_its_files_its_waits_its_size_and_its_boxes`, on one spec text written in
  the test:
  - `files` gives its three paths in order, and `[]` for a section that holds only `-`;
  - `depends` gives two names; `size` gives 40, and `None` when the heading has no number;
  - `boxes` gives three boxes: one ticked, one open with two indented lines joined, one `yours`;
  - `tests` gives the one test name of the open machine box;
  - a heading `## Files and more` is not the section `Files`.
- [x] `just check` is green.

## Files
- rudnik/spec.py
- tests/test_spec.py

## Depends on
- 001-a-package-that-installs-and-names-its-verbs
