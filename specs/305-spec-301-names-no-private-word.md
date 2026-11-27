# Spec 301's text names no private word, so main passes test_privacy_specs again

## What
`tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours` fails on main 2e502037 (`Land 304-release-0-2-2`), in the gate
image and on any host: `specs/301-the-ready-bars-last-step-goes-public-by-the-release-repository.md:110: private-list` and `:111`.
Those two lines are the diff's `-` and `+` lines of test_rehearse.py's spec 160 comment, which holds a phrase of the walk's own
`PRIVATE` list (the comment is fine in tests/test_rehearse.py: the walk reads only `specs/*.md`). No landing noticed, because a
gate runs only the units a branch's files reach, and a spec file reaches none.

After this change, in specs/301-the-ready-bars-last-step-goes-public-by-the-release-repository.md, line 110 (it starts
`-    for grep in (  # Spec 160: the docs say "they", see no `) is exactly

    -    for grep in (  # Spec 160: (the comment's first two clauses as on main), and the ready bar's §4 step 1 keeps it private.

and line 111 (it starts `+    for grep in (  # Spec 160: the docs say "they", see no `) is exactly

    +    for grep in (  # Spec 160: (the comment's first two clauses as on main), and no code names the ready bar's file.

each without its first four spaces. No other line of any file changes: tests/test_rehearse.py keeps its comment.

## Acceptance
- [x] `uv run pytest tests/test_privacy_specs.py` passes; on main 2e502037 `test_the_specs_name_no_box_of_ours` fails naming
      specs/301-the-ready-bars-last-step-goes-public-by-the-release-repository.md lines 110 and 111.
- [x] `git diff --stat origin/main` names only specs/301-the-ready-bars-last-step-goes-public-by-the-release-repository.md, with
      2 lines changed.
- [x] `python3 tools/privacy.py` passes. (Trial: with these two lines, `RUDNIK_PRIVATE_WORDS` set to the walk's list, privacy.py
      over every `git ls-files 'specs/*.md'` file exits 0.)

## Inputs
- what: spec 301's text
- from: the tree

## Files
- specs/301-the-ready-bars-last-step-goes-public-by-the-release-repository.md

## Depends on
-

## Size
2 lines of a spec file. No code, no test.

## Out of scope
- Making a gate reach test_privacy_specs.py when a branch changes `specs/`: a spec of its own (the workers plug-in's reach).
- Spec 298's two lines, already reworded on main by the commit that added specs 301 to 304.
