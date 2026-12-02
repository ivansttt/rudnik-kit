# The tree names no private word, so 0.3.0 can be released

## What
`tools/release.py --words FILE` runs `tools/privacy.py --words FILE` on the staged tree and refuses the release on any hit
(`release._privacy`). On main ade2bed3 (Land 367 a1879c36, version 0.3.0) the owner's private list finds 24 lines: the older
kit's name, written `fleet-ki[t]` here (the bracketed form never matches its own text), in eight specs and one code comment, and
the phrase the walk lists as `private flee[t]` in one test comment. So v0.3.0 cannot be cut. The specs walk
(tests/test_privacy_specs.py, `test_the_specs_name_no_box_of_ours`) did not catch the name because its `PRIVATE` tuple lacks it.

After this spec no tracked file matches `fleet-ki[t]` or `private flee[t]` (ORDER.md's working rows aside, which release.py
settles), and the specs walk lists `fleet-ki[t]`, so a later spec that names the older kit is red at the gate.

1. Every match of the regex `fleet-ki[t]` in the files below becomes "the older kit": `<name>'s` becomes "the older kit's", a
   bare `<name> \`x\`` (350 lines 63, 64, 67 and 68: a backticked name after it) becomes "the older kit's \`x\`", and any other
   bare `<name>` becomes "the older kit". A match that starts a sentence (after `. ` or a list's `- `) is "The older kit".
   - plugins/update/rudnik_update/__init__.py line 46 (the comment on `CHECKS = 2`): "... as the older kit's prove re-ran reds".
   - specs/312 line 7; specs/318 lines 13, 66, 79, 80; specs/319 lines 9, 93, 95, 97; specs/320 lines 74, 75; specs/322 line
     80; specs/334 line 71; specs/341 lines 8, 21, 79, 138 (138 is the same comment inside 341's diff); specs/350 lines 12, 63,
     64, 67, 68. 23 replacements, one a line; no line changes otherwise.
2. tests/test_rehearse.py line 3038, the comment of `for grep in (`: `the docs say "they", see no <phrase>, and` becomes
   `the docs say "they", name no box of ours, and`. The grep entries below it are unchanged.
3. tests/test_privacy_specs.py: `PRIVATE` gets a sixth entry `"fleet-ki[t]"`; ruff format then writes the tuple one entry a
   line. Its comment becomes `# The five entries of the spec's grep and the older kit's name (spec 370), each a pattern that
   never matches its own text.`

## Acceptance
- [x] `python3 -m pytest tests/test_privacy_specs.py` fails on main ade2bed3 with step 3 alone
      (`test_the_specs_name_no_box_of_ours`, its stdout lists the eight specs), and passes after steps 1-3.
- [x] `git grep -n -E 'fleet-ki[t]|private flee[t]' -- . ':!specs/ORDER.md'` prints nothing.
- [x] Trial on a 32-core build box, main ade2bed3 + this change, in localhost/agent-base:pinned with `--network none` and
      `--userns=keep-id`: `just check` 543 passed (twice); ruff 0.16.10 check and format clean.
- [ ] `just check` is green.

## Inputs
- what: the tracked files of this repository
- from: the tree

## Files
- plugins/update/rudnik_update/__init__.py
- specs/312-a-seat-the-probe-reads-as-spent-is-paused-until-its-window-resets.md
- specs/318-a-claude-seats-usage-is-read-like-the-others.md
- specs/319-a-seat-is-tried-only-when-read-with-its-reserve-left.md
- specs/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.md
- specs/322-the-board-serves-a-service-worker-and-keeps-a-phones-push-subscription.md
- specs/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.md
- specs/341-a-release-is-proved-only-when-its-own-tests-pass-in-the-sandbox.md
- specs/350-a-known-kit-fault-is-one-fault-spec-named-after-it.md
- tests/test_privacy_specs.py
- tests/test_rehearse.py

## Depends on

## Size
Words only: 23 replacements in 23 spec and comment lines, one test comment, tests +8 -1. No code.

## Out of scope
- Cutting v0.3.0: `tools/release.py --words FILE` on this spec's own `Land`, by the release session.
- A version bump: the tree is still 0.3.0 (spec 366), and v0.3.0 was never published.
- Walking code and tests with the specs walk's list: the release's own privacy run with the owner's list covers the whole tree.
