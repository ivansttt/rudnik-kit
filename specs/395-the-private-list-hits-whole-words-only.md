# 395 — the private list hits whole words only

## What
An entry of the private list is searched anywhere in a line (`tools/privacy.py`, `line_rules`: `word.search(line)`), so a short
entry also hits inside a longer, harmless word. 11 Dec 2026: an entry of the owner's list sits inside the name of an Ubuntu
package the README's company-box line tells a reader to install, and `tools/release.py` refuses every release for it, while
the README says nothing private.

After this change an entry hits only where its match stands as a whole word: at each end of the match, a letter or digit of
the match may not touch a letter or digit outside it. The rule lives in `_pattern`, both branches, as one edge the entry is
wrapped in: `EDGE = r"(?!(?<=[^\W_])[^\W_])"`, compiled as `f"{EDGE}(?:{entry}){EDGE}"` (`[^\W_]` is any letter or digit,
non-ASCII too; `_`, `-`, `.` and `/` are edges, and an entry that ends in `-` still hits before a digit; the engine
backtracks, so `name|names` finds `names`). An entry whose wrapped form does not compile but whose bare form does is used
bare. An entry is still a regular expression matched without case, so an owner who wants a word found inside longer words
writes it so (`\w*word\w*`). `line_rules` and `check_file` do not change: lines, paths, commit fields and the masking all use
the compiled entry.

Every entry of tests/test_privacy_specs.py's `PRIVATE`, the bare words and the phrases alike (`fleet.s sea[t]`,
`private flee[t]`, `fleet-ki[t]`, `okn[o]-` too), is rewritten as `\w*<entry>\w*` (none holds a `|`, so no group is needed):
the leading `\w*` runs back to the first non-word character and the trailing one forward to the next, both of which are edges,
so each rewritten entry hits exactly where the bare entry hits today (a plural such as `private flee[t]s` or
`flee[t]'s sea[t]s` still hits; written here bracketed, since the bare phrases would trip the check), and that check keeps
exactly today's reach. This spec names no hit of an entry unbracketed, so tests/test_privacy_specs.py passes on it.

The lock is the existing walk `tests/test_privacy.py::test_a_planted_private_detail_is_refused_by_its_rule_and_a_clean_tree_passes`,
extended: no new test. Write no other test.

## Acceptance
- [x] Test first: the walk plants three more files beside its `planted` ones, all three with `notes` on line 1 and the word
  on line 2: `inside.md` with `see lib<word>1 here`, `tail.md` with `see <word>s here` and `edge.md` with `see _<word>-2 here`
  (`<word>` is the walk's own private word). `expected` gains `edge.md:2: private-list` and nothing for the other two, and
  plan.md's upper-case word is still a hit; in the walk's `--words` pass edge.md is no hit, as plan.md is none; the walk's
  `git rm` before its clean pass takes the three files too. It fails at the base (the check also prints
  `inside.md:2: private-list` and `tail.md:2: private-list`, so the lines differ from `expected`), then passes.
- [x] Every entry of tests/test_privacy_specs.py's `PRIVATE` reads `\w*<entry>\w*`, its seven entries otherwise as at the base.
- [x] tests/test_privacy.py, tests/test_privacy_edges.py, tests/test_privacy_specs.py and tests/test_release.py pass.

## Inputs
- what: the private list's match, and the walk that plants a word of a temp list
- from: tools/privacy.py, tests/test_privacy.py

## Files
- tools/privacy.py
- tests/test_privacy.py
- tests/test_privacy_specs.py

## Depends on
-

## Size
~4 lines of code, ~17 of test.

## Out of scope
The owner's list itself: an entry that relied on hitting inside a longer word (a name's plural, a name glued to a number) is
the owner's to rewrite with `\w*`; a host name of the release's list no longer hits with a digit glued to it. The generic rules (tailnet, home-path, private-ip, email, secret) do not change.
