# A plug-in sends a landed spec back

## Size: ~30 lines
Bounded growth: rudnik/order.py grows by at most 15 lines.

## What
Re-cut by 109-split-plugins-md (chain split): whatever this spec adds to docs/plugins.md goes into docs/plugins.md.d/94-a-plug-in-sends-a-landed-spec-back.md, a new file; that is the file the text below means.
After this, the order has one way to send a landed spec back to `ready`, so the night plug-in can reopen the spec whose landing
made main red without writing the order's lines itself. The order's grammar has one owner, `rudnik/order.py`, and docs/plugins.md
says a plug-in never writes the order; this is the one change a plug-in may ask of it, through the order's own methods. The
private kit reopens a sent-back spec at the front of the order, so it is built again before newer work (owner, 23 Oct 2026: the
fix goes forward, first).

- `Order.reopen(spec: str, sha: str) -> None` judges and changes one and the same line. It walks `self.lines` once and collects
  every line whose spec words (`_spec_words` of the line's body) name `spec`. It does not go through `specs()` or `_set()`:
  `specs()` keeps the last line of a spec and `_set()` changes the first, so with two lines for one spec they would judge one
  landing and reopen another.
- Exactly one line names `spec`, and its words are `landed <sha>` with that very sha: that line becomes `<spec> ready` with its
  line ending kept, and moves to just above the first line that reads `<other> ready`, or stays where it is when no ready line
  is above it.
- Anything else raises `Lost` and changes nothing: no line names `spec`, more than one line names it (the file is ambiguous and
  is never guessed at), or its one line is not `landed <sha>` with that very sha. A landing that is no longer the one judged is
  never sent back by mistake.
- docs/plugins.md: the sentence "a plug-in never writes the core's files" gains its one exception: a plug-in may send a landed
  spec back with `order.change(repo, lambda lines: lines.reopen(spec, sha), message)`, and never edits the order's text.

## Acceptance
- [x] Test first: extend `tests/test_order.py::test_a_change_without_the_lines_claim_is_refused`, whose `step` lands `001-x`
  as `landed 3fa84340be4b`, with a file that also holds a later ready spec: `step` with `reopen("001-x", "3fa84340be4b")` gives
  a file where `001-x ready` sits above that ready line and every other line is as it was; a `reopen` with another sha raises
  `Lost` and the remote's file is unchanged; on a fresh remote whose file holds two `001-x` lines, `001-x landed 3fa84340be4b`
  and `001-x landed 0123456789ab`, `order.change` with `reopen("001-x", "3fa84340be4b")` returns False and the remote's file is
  unchanged. On the code as it is the new cases fail.
- [x] `just check` is green.

## Files
- rudnik/order.py
- docs/plugins.md.d/94-a-plug-in-sends-a-landed-spec-back.md
- tests/test_order.py
