# A held ready line shows why on the board

## What
20 Nov 2026: after 188, `rudnik status` says why a hold plug-in holds a ready line, but the board does not. `_row` in plugins/board/rudnik_board/__init__.py gives a bare `ready` spec the state "not started" and nothing else. Only claimed features have a card, so a held line has no card to carry its reason. Spec 187 also writes a ready line as `ready freed <n>`, and `order.READY` and `take` count that as ready too. `_row` misreads such a line today: it takes `ready` as a box and `freed` as a state, so the line shows as "working".

After this, `_row` treats every line whose first two words are in `order.READY` (`ready`, and `ready freed <n>`) as a ready line. That line has box None. `_row` asks `take.held(name, spec)` (188) about it. A held line gets the state "held" and a `held` key with the reason. An unheld one stays "not started" with `held` None. Every other row carries `held` None.

In plugins/board/rudnik_board/page.html, `specRow` shows a row's `held` reason after its state tag, as "held by <reason>" in the muted span. The stylesheet gets a `--held` colour and an `.s-held` class for the new state word. No card shape changes.

## Acceptance
- [x] Test first: extend `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` in `tests/test_board.py`. A test hold plug-in holds two ready specs with a reason: one is bare `ready` and one is `ready freed 1`. Both show in the board's rows with state "held", that reason in `held` and box None. An unheld ready spec still shows "not started" with `held` None. The page the test fetches at GET / carries `s-held` and reads `held` in its spec row. On the kit as it is, the bare held spec shows "not started" with no reason, and the freed one shows "working".
- [x] Bounded growth: `plugins/board/` (`__init__.py` and `page.html` together) grows by no more than 12 lines.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
- 188-the-lock-writer-s-misses-are-counted-and-a-hold-says-why

## Size
~6 lines in the board, ~4 in the page, ~16 in the walk
