# The last round's findings land, and become a ready spec of their own: `<n>-<spec>-review-left`

## What
Spec 265 (246 rewritten) sends a third round of review findings to the planner once. When its note still leaves the review naming findings,
the feature stops `rounds`, even though the gate is green and the review only wants more. The user then has to read the
review and write the follow-up work by hand. With this change, that last round lands instead. The landing commit itself
adds the review's findings to the order as a ready spec, `<n>-<spec number>-review-left`, through `Order.add`. The loop
builds that spec like any other, with its own rounds. A SECURITY or DATA-LOSS finding, or a plug-in judge's line (the lock's
FROZEN or CONFLICT), never lands this way: the feature stops as today.

The rule holds only at the last round, once the planner's mend is spent (`mended` in the status, set by 229 or 265). So a
box with no `[roles] plan` never gets here and keeps today's stops, and so do the walks that assert them.

1. rudnik/land.py. Add `import re`, and `from rudnik.ledger import CAPS` below the `from rudnik import ...` line. Below the
`LANDING, LEASE_HOURS = ...` line:
```python
# A model review's BUG or BLOAT (review._brief) may be left to a spec; a judge's line, SECURITY or DATA-LOSS never is.
LEAVES, SEVERE = re.compile(r"findings \S+ (BUG|BLOAT) "), (" SECURITY ", " DATA-LOSS ")
# Where a left finding points (review._brief): `<file>:<line>`, or `<file>` alone when its line is null.
PLACES = re.compile(r"(\S+?)(?::\d+)? (?:BUG|BLOAT|NOTE) ")
LEFT_BY = "none: the findings it left are a spec"  # the landing's Reviewed-By
LEFT = """# {spec}'s review, after it landed

## What
{spec} landed on its last round with a green gate, after the planner's note; its review still named these findings.
Fix each, and every case of its flaw:

{left}

## Acceptance
- [ ] Each finding above is gone, shown by a test that fails on main before the fix.

## Files
{files}
"""
```
A new function directly above `_commit`:
```python
def left(f: feature.Feature, said: str) -> bool:
    """Whether a review's findings land with f, to be a ready spec of their own (`_commit`): at its last round, the
    planner's mend spent, the gate green on its head, the first finding a model review's BUG or BLOAT and none
    SECURITY or DATA-LOSS."""
    with f.hold() as status:
        at, head = status.get("round"), status.get("head")
        gated = _table(status.get("gated"))
        last = isinstance(at, int) and at + 1 >= CAPS["rounds"] and "mended" in status
        green = (gated.get("verdict"), gated.get("head")) == ("green", head)
        severe = any(word in said for word in SEVERE)
        if not (last and green and LEAVES.match(said)) or severe:
            return False
        rest = said.partition(" ")[2]
        status["reviewed"] = {"head": head, "model": LEFT_BY, "left": rest}
    return True
```
`reviewed` of the head is what `_not_judged` asks of a landing, so a `left` lands only with the head whose review named it;
that is the whole guard against a stale follow-up, and this spec adds no other. A landing that turns `moved` because main
moved goes back to `gated` on the same head. There review.run answers `clean` from this record without asking again (its
`family` is none, so it is no author's), the `left` rides on, and only the gate judges the new main. That is right: the
findings judged that very head. A different head never lands on this record, because `_not_judged` turns it `moved`. A clean
review of a new head replaces the record with one that has no `left` (steps._save_reviewed). The step's answer is one line
(`cli.one_line`), so `rest` is every finding, separated by spaces.

In `_commit`, its docstring becomes `"""The landing commit in f.repo: the gate's merge tree with main's order line landed, and
the spec of the findings it leaves (`left`) added; order.Lost when not ours."""`. After `line.land(...)`, the one
hash-object of the order text is replaced by a dict of files, each hashed and added to the index. The later
`gated = _table(status.get("gated"))` line moves up here:
```python
    reviewed, files = _table(status.get("reviewed")), {}
    gated = _table(status.get("gated"))
    if isinstance(found := reviewed.get("left"), str):
        name = line.add(f"{f.spec.split('-', 1)[0]}-review-left")
        tree = _out(f.repo, "ls-tree", "-r", "--name-only", f"{gated.get('merge')}^{{tree}}")
        paths = sorted(set(PLACES.findall(found)) & set(tree.splitlines()))
        listed = "\n".join(f"- {path}" for path in paths) or "-"
        text = LEFT.format(spec=f.spec, left=found.strip(), files=listed)
        files[f"specs/{name}.md"] = text
    files[order.ORDER] = line.text()
```
A finding's place is the word before its severity, less a `:<line>`. So a null line (`<file>` alone) counts, and so does a
file with no extension (`Justfile`, `Dockerfile`). Only words that name a file in the merge tree are kept. That way a
severity word inside a claim adds no stray entry.
Inside the temporary index, after `read-tree`:
```python
        for path, text in files.items():
            written = _raw(f.repo, "hash-object", "-w", "--stdin", stdin=_bytes(text))
            if written.returncode != 0:
                raise cli.Refused(f"git hash-object: {_text(written.stderr)}")
            entry = f"100644,{_text(written.stdout).strip()},{path}"
            _ = _out(f.repo, "update-index", "--add", "--cacheinfo", entry, env=index)
```
The later `reviewed = _table(status.get("reviewed"))` line goes, because `reviewed` is read above. The landing and its
follow-up are one commit and one push, so neither exists without the other. A landing whose push is refused builds the
commit again on the next main, with the next `next` number.

2. rudnik/loop.py, `_go_on`, directly after `after = step if failing else NEXT[(step, word)]`:
```python
    # The last round's findings land, and become a spec of their own (land.left).
    if word == "findings" and land.left(f, said):
        after = "landing"
```
So the rounds turn is not counted (`costs` is false), and the hold below moves the step to `landing`.

## Acceptance
- [x] A new walk `test_the_last_rounds_findings_land_as_a_spec_of_their_own` in tests/test_stops.py, placed before
  `test_a_stop_names_its_cause`, on `_Walk` with `.rudnik.toml` `check = "true"`, two specs made by `_spec`:
  `001-findings-are-left-to-a-spec` (file `feature.txt`) and `002-a-security-finding-is-never-left` (file `002.txt`). The
  order is `next 3` with both ready. roles["plan"] = ["codex"] is set in the box's configuration, as in
  test_a_third_round_goes_to_the_planner_once (265). 001 builds `_commit("feature.txt", t)` for t in "one" to "four", with reviews
  `BUG, BUG, BUG, '{"note": "go on"}', BUG`. `_git` is imported from test_loop.
- [x] Same walk: after one `box.step()` takes both, 002 is settled by hand with no child, the way
  test_a_stop_names_its_cause settles its features. In one hold of `box.feature(<002>)`: step `gated`, round 2,
  `mended` "red", head `"feed" * 10`, `gated` `{"verdict": "green", "head": "feed" * 10}`. Then
  `loop.settle(f, f"findings feature.txt:1 SECURITY {CLAIM} (a reader of feature.txt)")`. It is stopped with code `rounds` at
  round 2, and its status has no `reviewed`.
- [x] Same walk: `box.step` (through `_until`) runs until 001's line reads `landed`. Then 001 has no stop record,
  `box.called("claude", <001>) == 4`, `box.called("codex", <001>) == 5`, and its one `landed` record has `rounds == 2`.
  The order file at that record's commit lists `003-001-review-left` as `["ready"]`, 001 as `landed` and 002 as stopped.
  `specs/003-001-review-left.md` at that commit starts with `# 001-findings-are-left-to-a-spec's review, after it landed`
  and holds `"feature.txt:1 BUG " + CLAIM` and `"## Files\n- feature.txt"`. The commit's message holds
  `Reviewed-By: none: the findings it left are a spec`.
- [x] Unchanged: test_a_third_round_goes_to_the_planner_once (265) holds as it is. Its 003 is red on every round, so no
  findings are left. test_a_stop_names_its_cause and test_a_red_and_a_finding_each_cost_a_round_and_the_fix_lands hold.
- [x] The lines this spec adds under rudnik/ after `just fmt` are granted by a new file of its own,
  `tests/grants/251-the-last-rounds-findings-land-as-a-spec-of-their-own.txt`, one line
  `rudnik +<n> the last round's findings land as a spec of their own`, where n is the count measured after `just fmt` (the
  trial before this mend: +47; the places rule adds about 3). tests/test_module_budget.py does not change.
- [x] tests/test_stops.py, tests/test_land.py, tests/test_land_edges.py, tests/test_loop.py, tests/test_unfinished_stops.py,
  tests/test_ledger_contract.py, tests/test_report.py, tests/test_privacy_notes.py and tests/test_module_budget.py pass.

## Inputs
- what: the gated step's one-line answer `findings <where> <SEVERITY> <claim> (<scenario>) ...`, from review._listed folded
  by `cli.one_line`, where `<where>` is `<file>:<line>` or `<file>` alone (review._brief); a plug-in judge's lines in the
  same shape with no severity word
- from: the loop's own gated child; the status's `gated`, `head`, `round` and `mended`

## Files
- rudnik/land.py
- rudnik/loop.py
- tests/test_stops.py
- tests/grants/251-the-last-rounds-findings-land-as-a-spec-of-their-own.txt

## Depends on
265-a-third-round-goes-to-the-planner-once-again   # it sets `mended` on a capped round; it changes rudnik/loop.py and tests/test_stops.py too

## Size
~50 lines in rudnik/, ~60 in the walk. A trial build on top of 246's trial passed the suite (452 tests; the new walk 24 s).
The only failures were main's own: tests/test_conf.py's ruff format check on tests/test_rehearse.py and spec 245's markdown.

## Out of scope
- Landing on a red gate, or before the planner was asked: a red is never left, and a box with no plan role stops as today.
- A follow-up of a follow-up: `003-001-review-left` gets its own rounds and its own mend. Its last round may leave a
  `<n>-003-review-left` in turn. That is the same rule, not a new one.
- Splitting a feature that stopped after three builds (unclog): a later spec of this group.
