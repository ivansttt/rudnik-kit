# The public files carry no wording of the kit this one was cut from: no dated owner notes, and a privacy rule that refuses a date set off by commas

## What
21 Nov 2026: an audit of the public cut found wording from the private kit it came from. Comments say "owner, 20 Nov 2026," and "the private kit's copies".
docs/design/product.md says the board's HTML page and kit faults that become specs are "left behind for good". That is wrong now: the
board plug-in serves plugins/board/rudnik_board/page.html, and mending is coming. tools/privacy.py refuses a dated note in brackets and a
"15 Nov 2026:" lead-in. It does not refuse a date set off by commas, the shape of every grant line in tests/test_module_budget.py, so
these lines got through.

A grep of every tracked file outside specs/ found each hit below. The change follows the list.

**1. Env names stay.** `FLEET_ONLY` and `FLEET_UNIT_SECONDS` are the names an outside runner sends (the kit that builds this
repository narrows its re-runs with `FLEET_ONLY` and parses "FLEET_ONLY names no shard"); renaming them would turn every narrow re-run
into a whole one. They are names, not private words, and this spec leaves them.

**2. Wording.**
- CLAUDE.md line 46 (AGENTS.md is a link to it): "(the fleet asks for exactly that when main conflicts)" becomes "(the kit asks for
  exactly that when main conflicts)".
- .gitignore line 23: "# The private kit's copies; a kit that writes them again adds nothing to the tree." becomes "# Copies a building
  kit writes into a checkout; the tree never carries them." The two paths under it stay.
- tests/test_privacy.py line 163, the same comment: "# Copies a building kit writes are not in the tree, and writing them again adds
  nothing." Its asserts stay.
- tools/privacy.py line 72: "# The private kit's history, refused outside specs/ ..." becomes "# History that belongs in specs/ (the
  project's record), refused elsewhere: ...". The rest of the comment names the new comma shape.
- rudnik/ticks/beat.py line 4: drop "since 19 Nov 2026"; the sentence reads "a claim no beat names is freed once this home first saw it
  unnamed five minutes ago".
- docs/design/product.md lines 276-277: the list ends at "settings sync and the review corpus." "Kit faults that become specs" and
  "every HTML page" go. Nothing is added.

**3. Grant lines without dates or names.** tests/test_module_budget.py lines 51-66, the grants above `RUDNIK_LINES_BEFORE_143`: each
line becomes `# <what it grants> (<spec>): +N.`, with the same words, spec and number. The lead-ins go: "owner, parity:", "owner,
20 Nov 2026,", "rollout review, 19 Nov 2026,", "spec 192 grants it, 20 Nov 2026,", "spec 190's bounded-growth box, 20 Nov 2026,",
"spec 201's bounded-growth box, 20 Nov 2026,", "spec 200's split grants it, 20 Nov 2026," (that line gets "(200)") and "spec 208's
## Size, 20 Nov 2026," / "spec 211's ## Size, 20 Nov 2026,". The bound, 10836, stays. Three walks pin those lines' old text. They check
where a comment sits, not code, and the one budget already checks the bound, so the pins go:
- tests/test_egress.py, in `test_the_proxy_is_one_stdlib_module_run_with_its_port_and_hosts_and_its_growth_is_granted`, lines 207-216
  (the comment "The budget grants the module's measured size ..." through the `in grants` assert).
- tests/test_sandbox.py lines 536-539 (`BUDGET_LINE`, `BUDGET_BEFORE`, `BUDGET_BASE, BUDGET_GROWTH` and their comment) and, in
  `test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits`, the "Bounded growth" block near lines 1008-1028 (through the
  `BUDGET_BEFORE in egress_lock` assert).
- tests/test_land_edges.py lines 27-31 (`GRANT` and its comment) and, in `test_a_remote_that_never_answers_is_a_wait`, the block near
  lines 352-364 (the comment "This walk counts no lines of rudnik/ ..." through `assert GRANT in lines[first:base]`).

**4. The privacy rule grows by one alternative.** In tools/privacy.py, `DATED_NOTE` also matches `, {MONTH} \d{{4}},`: a date with its
year between commas. That is the lead-in "owner, 20 Nov 2026, ...". It still passes "springs forward on 8 Mar 2026", "## 0.1.0 —
20 Nov 2026" (CHANGELOG.md) and "(day 1 is 2 November 2026)". The rule stays one regex on the same line. No rule is added for
`FLEET_` names: they are the outside runner's (part 1), and a private word is what `--words` and the private list are for.

**Kept, checked by hand** (dates and words that are not notes): CHANGELOG.md line 3 (a release date); docs/design/questions.md line 3 and
docs/design/review-answers.md lines 3, 47, 72, 84 (the design record says when the owner answered); tests/test_night.py line 70,
tests/test_quota_clock.py line 18 and tests/test_update_switch.py lines 180-181 (dates a walk computes with); tests/test_privacy_specs.py
line 15 (words built from parts so the check can refuse them); tests/test_rehearse.py line 2937 (a check that the docs show no private
fleet); tools/release.py line 22 and tests/test_creds_edges.py line 20 ("owner" as the account that owns a file); "fleet" as a plain
word in install.sh line 5, docs/design/product.md line 47 and tests/test_alerts_stop.py.
"The private kit" as the design record of the cut: docs/design/product.md lines 63, 67, 240, 242, 253 and 343 (the port's history
and its table of what was lifted, rewritten and left) and docs/design/questions.md line 12 (an owner's answer); docs/ready.md line 45,
which names the kit's copies and leaves the public tree with `.claude/` before going public.

## Acceptance
- [x] tests/test_privacy_notes.py::test_a_dated_note_or_a_private_number_is_refused_outside_specs: its `refused` dict gets one more file,
  `"grant.py"`, whose line is a grant comment with a date between commas (joined from parts, as the others are, so this file passes the
  check), refused as `dated-note`, the fragment never printed; the same line under specs/ passes, and the kept shapes still pass.
- [x] `git grep -niE 'owner, (parity|[0-9]+ [A-Z][a-z]{2} [0-9]{4})|private kit|since 19 Nov|the fleet asks' -- ':!specs' ':!docs'`
  prints nothing, and `git grep -niE 'owner, (parity|[0-9]+ [A-Z][a-z]{2} [0-9]{4})|since 19 Nov|kit faults that become specs|every HTML page' -- docs`
  prints nothing. The "private kit" lines under docs/ are kept (see **Kept**).
- [x] `python3 tools/privacy.py` exits 0 on the tree (tests/test_privacy.py::test_this_repository_passes_its_own_check passes).
- [x] tests/test_module_budget.py, tests/test_egress.py, tests/test_sandbox.py, tests/test_land_edges.py and tests/test_privacy.py pass.

## Files
- CLAUDE.md
- .gitignore
- tools/privacy.py
- rudnik/ticks/beat.py
- docs/design/product.md
- tests/test_module_budget.py
- tests/test_egress.py
- tests/test_sandbox.py
- tests/test_land_edges.py
- tests/test_privacy.py
- tests/test_privacy_notes.py

## Size
About -45 lines: the pins go (about -50) and one refused case (+5) comes in. tools/privacy.py stays the same length.

## Out of scope
- The asserts on the tools/ budget text in tests/test_privacy.py (lines 175-181): their lines carry no date.
- Any rename of `RUDNIK_*` names that exist already, and the word "fleet" where it means a set of boxes.
- docs/design/questions.md and docs/design/review-answers.md: their dates are the design record.
- "The private kit" in docs/design/product.md outside lines 276-277, docs/design/questions.md and docs/ready.md: the design record of
  the cut, and a file the public tree drops.
- A privacy rule for env names: the private list (`--words`) covers words.
