# A plug-in judges the branch before the review

## Size: ~70 lines
Bounded growth: rudnik/review.py grows by at most 40 lines; tests/kit.py gains the package helper that tests/test_plugins.py
loses, so the tests grow only by the new cases.

## What
Re-cut by 109-split-plugins-md (chain split): whatever this spec adds to docs/plugins.md goes into docs/plugins.md.d/89-a-plug-in-judges-the-branch-before-the-review.md, a new file; that is the file the text below means.
After this, a plug-in can read a built branch before the model review and send it back with findings of its own. It is the
seam the analysers and the lock plug-ins need (16 Nov 2026: the owner asked for every v2 plug-in, the review plug-in first);
spec 037 gave verbs and ticks only, and a tick cannot speak inside a review. The private kit runs its static analysis before
the review, and a blocking finding skips the model: the owner, 9 Nov 2026, wants the code cleaned "before it goes to actual
model to review", so no review is spent on a branch a tool already refused.

- **The group.** `cli.PLUGIN_JUDGES = "rudnik.judges"`. Each entry point resolves (`ep.load()`) to a module or object with
  `judge(project_name: str, spec: str, tree: Path, base: str, head: str) -> tuple[list[str], list[str]]`: the blocking
  lines and the notes. `tree` is the review's scratch clone with `head` checked out and `base` (the review's base, where main
  and the head part) fetched in it; the judge may read it and must not write it.
- **When.** In `review.run`, after the scratch clone is made and before `role.ask`, the entry points run in order, sorted by
  (package, entry point name) as plug-in ticks are, each at most once. A review that returns early (a clean review of this
  head already held) runs no judge.
- **One outcome, in this precedence.** The judging has exactly one outcome, decided in this order: (1) a judge that cannot
  judge, (2) a blocking line, (3) notes only, (4) nothing. A failure outranks any blocking line, so a review never carries
  both verdicts.
- **A judge that cannot judge.** One that fails to load, raises, or returns anything but two lists of strings ends the
  judging at once: no later judge runs, blocking lines and notes from earlier judges are dropped, no model is asked, the
  review's line is `failed judge <package> <entry name>: <error>` (the error folded to one line by `_one_line`), and the
  ledger `review` record has `verdict` `failed`. A judge that cannot judge never lets a branch through: the core counts it as
  any failed review (stop code `no-review` after three).
- **A blocking line.** When every judge judged and any returned a blocking line, no model is asked. The review's line is
  `findings`, then each blocking line (judges in order, lines in the order given, each folded to one line by `_one_line`),
  then `not blocking:` and the notes when there are any. Its ledger record is a `review` with `verdict` `findings`,
  `blocking` the count of blocking lines, and `seat`, `model` and `family` null. The step goes on as for a review's findings:
  back to building, one round.
- **Notes only.** When every judge judged, none blocks and some gave notes, the model is asked as now, and its prompt gains
  one section after the diff: `Notes from the plug-in judges (not defects by themselves):` and one `- <note>` row each. With
  no notes the prompt is unchanged byte for byte.
- **One helper for a test package.** The dist-info maker in tests/test_plugins.py (`_package`) moves to tests/kit.py as
  `kit.package(folder, name, module_text, entry_points)`; tests/test_plugins.py uses it and nothing else in it changes.
- docs/plugins.md gains a `rudnik.judges` section saying the above in a paragraph, the precedence included.

## Acceptance
- [x] Test first: extend `tests/test_review.py::test_the_review_goes_to_another_family_and_only_defects_block` with a judge
  package made by `kit.package`. A judge that returns one blocking line: the line starts `findings`, holds that line, the
  scripted reviewer is called 0 times, and the ledger's last `review` record has `blocking` 1 and `model` null. A judge that
  returns only a note: the reviewer is asked once and its prompt ends with the notes section holding the note. A judge that
  raises: the line starts `failed judge `, and the reviewer is called 0 times. A blocking judge sorted before a judge that
  raises: the line starts `failed judge `, does not hold the blocking line, and the ledger's last `review` record has
  `verdict` `failed`. On the code as it is the first case fails.
- [x] `tests/test_plugins.py` passes, using `kit.package`.
- [x] `just check` is green.

## Files
- rudnik/review.py
- rudnik/cli.py
- docs/plugins.md.d/89-a-plug-in-judges-the-branch-before-the-review.md
- tests/kit.py
- tests/test_plugins.py
- tests/test_review.py

## Depends on
- 037-a-plug-in-adds-a-verb-and-a-tick-and-reads-the-ledger
