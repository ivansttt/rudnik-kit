# 195 — The public tree carries no fleet or company context

## What
20 Nov 2026: 199 releases this repository's tree (`git archive HEAD`) as the public repository, and runs `privacy.py --words FILE` on
it first. Today that tree carries the private kit's copies in `.claude/skills` and `.claude/kit-copies`. Thirteen specs and four comments
in tests/test_module_budget.py name a company trial (the word the check below spells `p[i]lot`), and docs/design/questions.md row 5 names
"their fleet". After this, `tools/privacy.py --words FILE` reads FILE as the private list and fails on any tracked hit. The two `.claude`
paths leave the tree, and every one of those lines is reworded. 199 supersedes the by-hand steps: no history is rewritten and no tag deleted.

`--words FILE` (usage `privacy.py [--words FILE] [--commits RANGE] [PATH...]`, `--words` first) is read instead of `RUDNIK_PRIVATE_WORDS`
and the default list; neither is read when it is given. A FILE that is not a file prints one stderr line and exits 2, like a missing named
list; `--words` with no FILE prints the usage and exits 2. A hit prints `<path>:<line>: private-list` and never the word, as now.

The rewording keeps each line's facts and drops the trial's name and the company:
- In specs 164, 165, 167, 168, 170, 171, 172, 173, 174, 179, 180, 193 and 197: "the company `p[i]lot`" / "the `p[i]lot`" becomes "a team" or
  "a ten-box fleet"; "the `p[i]lot` parity audit" becomes "the parity audit"; "the `p[i]lot` rollout review" becomes "the rollout review";
  "a company Java repo" (171) becomes "a Java repository". The quoted budget comments in 164, 167, 168 and 174 follow the test's new words.
- tests/test_module_budget.py lines 49-52: `# owner, parity: ...`, `the workflow lands hand-written specs (167)`, `# rollout review, ...`.
- docs/design/questions.md row 5: "One. The public core becomes upstream; the private kit moves onto it once the plug-ins cover it."
- `.claude/skills/` and `.claude/kit-copies` are `git rm -r --cached` and listed in .gitignore, so a kit that writes them again adds nothing.

## Acceptance
- [x] Test first: extend `test_a_planted_private_detail_is_refused_by_its_rule_and_a_clean_tree_passes` in `tests/test_privacy.py`. With
  `RUDNIK_PRIVATE_WORDS` still naming the first list, a run with `--words` naming a second list whose word a tracked file holds on line 2
  exits 1 and prints that file's `<file>:2: private-list`. It does not print plan.md's line, since the first list is not read, and its
  output holds neither word. `--words` naming a missing file exits 2 with one stderr line. `test_this_repository_passes_its_own_check` stays green.
- [x] With a words file built from main's own history and the trial's word,
  `{ git log --format=%s origin/main | sed -n 's/ takes a spec$//p' | sort -u; echo 'p[i]lot'; } > /tmp/words`, the run
  `python tools/privacy.py --words /tmp/words` prints only `specs/ORDER.md` lines (its claim rows, which 199 rewrites in the release).
- [x] `git ls-files .claude/skills .claude/kit-copies` prints nothing, and .gitignore lists `.claude/skills/` and `.claude/kit-copies`.
- [x] `just check`'s budget walk passes: tests/test_module_budget.py raises the `tools/` sum from 1747 to 1767, with the comment
  `# Spec 195's --words grows tools/ by +20 at most: 1747 + 20.`

## Files
- tools/privacy.py
- tests/test_privacy.py
- tests/test_module_budget.py
- docs/design/questions.md
- .gitignore
- .claude/skills/ (removed from the tree)
- .claude/kit-copies (removed from the tree)
- specs/164-a-retry-or-a-stop-given-on-any-box-reaches-the-box-that-holds-the-feature.md
- specs/165-show-names-a-features-box-and-step-from-any-box-and-logs-tails-it-on-its-own.md
- specs/167-rudnik-push-numbers-checks-and-lands-specs-written-by-hand.md
- specs/168-a-project-added-for-every-box-reaches-every-box.md
- specs/170-a-seat-out-of-quota-on-one-box-is-paused-on-every-box-that-shares-its-account.md
- specs/171-the-analysers-read-java-with-pmd-and-cpd.md
- specs/172-semgrep-reads-c-sharp-and-java-for-the-analysers.md
- specs/173-a-claim-no-beat-ever-named-is-freed-after-five-minutes.md
- specs/174-the-rehearsal-proves-two-boxes-build-one-project-with-no-coordinator.md
- specs/179-one-command-joins-a-fresh-box-to-the-fleet.md
- specs/180-a-sandbox-reaches-only-the-hosts-its-call-needs.md
- specs/193-doctor-proves-a-headless-rootless-box-and-prints-the-one-fix-for-each-miss.md
- specs/197-a-render-node-alone-is-not-a-gpu.md

## Size
Measured on main 3376080: ~15 lines in the tool, ~10 in the walk, 32 reworded lines (28 in 13 specs, 4 in the budget test), one row
in questions.md, two in .gitignore, one budget number. The 12 removed `.claude` files are deletions, not lines written.

## Out of scope
- The release itself, its ORDER.md rewrite and the commit history: 199.
- `.claude/agents`: they name no host and stay.
