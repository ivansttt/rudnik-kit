# 146 — Main passes its own privacy check again

## What
`tools/privacy.py` exits 1 on main's tree, so every gate on main is red on `tests/test_privacy.py`: rule `dated-note` matches
`docs/ready.md:46` ("(owner, 17 Nov 2026)") and `docs/design/product.md:243` ("(owner, 17 Nov 2026: ...)"), both from a hand commit
(3308de6). After this, both lines say the same thing without the dated note, and main's privacy check passes.

## Acceptance
- [x] `python3 tools/privacy.py` exits 0 on the tree (the private word list, when absent, is skipped as it is today).
- [x] `tests/test_privacy.py` passes; no test or rule of `tools/privacy.py` changes.
- [x] `docs/ready.md` and `docs/design/product.md` keep every instruction they give: only the two parenthesised notes are reworded
  (the owner's quote in product.md stays as plain words, without the date or "owner,").

## Files
- docs/ready.md
- docs/design/product.md

## Size
~4 lines of docs
