# A paused box says so on its board card: the card carries `paused`, the board page shows until when

## What
Spec 259 adds `rudnik pause <minutes>|--off` (rudnik/verbs/pause.py): a paused box takes nothing new until a time, read by
`take.paused()` (the until, Unix seconds, or None when the box is not paused). `rudnik status` on that box says so, but the
board shows every box from its card on the remote (plugins/board/rudnik_board/__init__.py `tick` writes it, `_box` turns a
card into a box of the snapshot, page.html `box(b, states)` draws it), and a card says nothing of a pause: the owner looking
at the board from another box cannot tell why a box with free slots takes nothing. This spec puts the pause on the card, the
snapshot and the page, and nothing else. Everything spec 263 put there (the card's `doctor`, the box's `doctor`, the page's
health line) stays as it is.

In plugins/board/rudnik_board/__init__.py:
- `tick`, directly after the `card["doctor"] = _doctor()` line, the two lines
  `# Until when this box takes nothing new (spec 260), else None.` and `card["paused"] = take.paused()` (`take` is already
  imported there).
- `_box`: the keys tuple `("box", "id", "kit", "machine", "seats", "doctor")` gains `"paused"` at its end and keeps every key
  it has, `doctor` among them: `("box", "id", "kit", "machine", "seats", "doctor", "paused")`. A card's `paused` reaches the
  box as it is (a card from a box on an older kit has none: `card.get("paused")` is None). `just fmt` splits that dict
  comprehension onto one more line (`key: card.get(key)` and `for key in (...)` each on its own line); that is expected.

In plugins/board/rudnik_board/page.html `box(b, states)`: the muted machine line's `joined([...])` gains, after
`"kit " + b.kit`, on a line of its own, the item
`b.paused && "takes nothing new until " + new Date(b.paused * 1000).toLocaleTimeString()`.
`joined` already drops a null item, so a box that is not paused shows its machine line as before.

## Acceptance
- [x] tests/test_board.py `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats`: home a runs
  `cli.main(["pause", "30"])` (inside `a.use()`) directly before its first `a.tick()` and `cli.main(["pause", "--off"])`
  (inside `a.use()`) directly after it, before `b.tick()`. In the `board --json` snapshot, the box whose machine os is
  `Arch Linux` has `paused` a float between 29 and 31 minutes after the walk's `started` (a variable named `a_paused`, so the
  walk's own `until` is not shadowed: its race case later reads `until`), and the `Fedora Linux` box has `paused` None.
  The walk's spec 263 asserts on `doctor` (a's card and box with miss `image`, b's card and box with `doctor` None) stay as
  they are and pass. A trial of these lines on the walk passed (the snapshot's `a_paused` 30 minutes on, b's None).
- [x] Same walk, its page part: the `GET /` body's `function box` (matched as the walk matches `specRow`:
  `re.search(rb"function box\b(.*?)\n(?:const|function|let) ", body, re.DOTALL)`) contains `b.paused` and
  `takes nothing new until`.
- [x] Same walk: its bound on the board's `__init__.py` plus `page.html` lines (`319 + 69 + 12 + 55 + 70 + 20 + 20 + 20` on
  main) gains `+ 4`, and its comment gains `, and by 4 more for a paused box on its card (spec 260)`. Measured: the module
  grows by 3 after `just fmt` (2 in `tick`, 1 in `_box`) and the page by 1. No other bound changes. These lines are under
  plugins/, not rudnik/ or tools/, so no `tests/grants/` file is needed.
- [x] tests/test_board.py and tests/test_plugins.py pass.

## Inputs
- what: this box's `take.paused()` (spec 259) when its card is pushed, and the cards on the project's remote
- from: `<state>/pause`, written only by `rudnik pause`; the remote's `refs/rudnik/card/*`

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
259-a-held-project-and-a-paused-box-take-nothing-new-again
256-the-board-page-notes-withdraws-and-rejects
257-the-board-page-is-a-web-app-a-phone-keeps
263-the-board-says-which-box-is-unfit
# 259 makes take.paused() and `rudnik pause`; 256, 257 and 263 change the same three files, so this one is built on top of them.

## Size
+4 lines in the board plug-in, measured on main after `ruff format` (581 lines now against a bound of 585; 585 with this
change against the new bound of 589). About +12 in the walk. The diff only grows: one key on the card, one key in `_box` and
one item on the page.

## Out of scope
- A pause button on the board page: the board group's spec.
- The project's hold on the board: a held project's ready rows already read `held` there through `take.held` (spec 259).
