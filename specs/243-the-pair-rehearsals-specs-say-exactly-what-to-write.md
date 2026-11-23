# The pair rehearsal's specs say exactly what to write

## What
23 Nov 2026, `just rehearse --pair` on a test box after spec 241 landed: both Arch boxes installed from the README, both took a
spec, both specs were building at once under two boxes, and `001-words-top` landed with a review by the other family. Both
sessions passed. The pair row failed: "002-words-lines has 1 take and 0 Land commits on main". The shared remote's spec asks only
`lines.py FILE prints how many lines FILE holds`; its builder added byte-order-mark and UTF-16/UTF-32 decoding nobody asked for,
the review rightly blocked a bug in that code (a UTF-16LE file starting with U+0000 read as UTF-32), the session retried with a
note asking to fix the BOM order, and the next round stopped `again too big: 67 lines added outside tests, over twice the spec's
~30` (rudnik/build.py `too_big`, which counted right). The kit did its job; the fixture left the builder room to gold-plate, so
the pair's verdict turns on a model's taste instead of on the README and the kit.

In tools/rehearse_stage.py, the two asks of `PAIR_SPECS` and the `PAIR_SPEC` template become exact (slugs, files, `## Size: ~30
lines`, `## Acceptance`, `## Files` and the absent `## Depends on` stay as they are):
- `words-top` asks: `words.py --top N FILE prints the N commonest words of FILE, one "word count" a line, commonest first, ties in
  alphabetical order, a word being what words.py `count` already splits on (`str.split`), case kept`.
- `words-lines` asks: `lines.py FILE prints how many newline bytes (b"\n") FILE holds, reading FILE as bytes; a FILE that cannot
  be read prints one line to stderr and exits 1`.
- `PAIR_SPEC` gains, after its `## Files` list, a section `## Out of scope` holding one line: `- anything ## What does not ask:
  no other option, no encoding or byte-order-mark handling, no file outside ## Files`.

## Acceptance
- [x] Test first: in tests/test_rehearse.py `test_rehearse_uses_only_the_readme_on_three_fresh_systems`, in spec 174's part
  that reads the served remote (`shown(f"specs/{each}.md")`), the loop over `(top, ...)` and `(lines_, ...)` also asserts the
  spec text's `## Out of scope` section (read with `rudnik.spec.section`) holds `byte-order-mark`, and `rudnik.spec.size` of the
  text is 30; the `lines_` spec's text holds `newline bytes` and `exits 1`. On main the assertions fail (no `## Out of scope`).
- [x] `rudnik.spec.files` of both texts is unchanged (`["words.py", "tests/test_words.py"]`, `["lines.py", "tests/test_lines.py"]`)
  and neither has a `## Depends on` (the walk's existing assertion keeps passing).
- [x] The sum of lines of tools/*.* stays at or under the bound 1907 in tests/test_module_budget.py
  `test_no_module_passes_its_ceiling`; that file does not change.
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py tests/test_module_budget.py -x` passes.
- [ ] **you:** after landing, `just rehearse --pair` on a box with /dev/kvm, a Claude token and a second family: do both specs land?

## Files
- tools/rehearse_stage.py
- tests/test_rehearse.py

## Depends on

## Size
about +2 lines in tools/rehearse_stage.py, about +8 in the walk.

## Out of scope
- rudnik/build.py `too_big` and the review: both were right.
- The README: the sessions followed it to an install and a landing on both boxes.
