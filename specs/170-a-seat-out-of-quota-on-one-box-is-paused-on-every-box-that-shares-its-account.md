# A seat out of quota on one box is paused on every box that shares its account

## What
19 Nov 2026, the parity audit (S7), checked the same day on main 0e9ae89. A team runs ~10 boxes, and several
of them log in to one vendor account. When box A hits that account's limit, A pauses its seat until the reset. `quota.pause`
writes `<seat>.pause.json` under A's own state folder, and nothing else learns of it. Every other box on the same account
spends a call to hit the same limit, then pauses on its own. The kit avoids this with one pause per account (`q_key`:
`V_<vendor>_ACCOUNT` in lib/core/quota.py), which every box reads through the controller. rudnik has no controller, and no
account identity. Its card (spec 100) already carries each seat's `paused` kind and `until`, but no box reads them.

The account is named by the owner, not detected: two boxes on one vendor may hold two accounts, and pausing a seat because a
stranger's account ran out is the wrong rule. `role._seats` already lays `config.toml`'s `[seats.<name>]` over each seat row, so
a new `account` key arrives in the row without any core change. Once a box holds the pause, `route.choices` and `why_none`
already skip the seat and name the wait (tests/test_route_why_paused.py), so route.py is left alone.

An account is one vendor's: the same email label on a Claude seat and a Codex seat names two accounts with two limits. So the
account code is bound to the seat's family, and a pause is shared only between seats of the same name.

The change, all in plugins/board/rudnik_board/__init__.py:
- `_seats` adds `account` to each seat on the card: the first 12 hex digits of the sha256 of `<family>` NUL `<account>` (the
  seat row's `family`, then `[seats.<name>] account`), or none when `account` is unset. The card keeps to codes (spec 100), and
  an account label such as an email address never leaves the box.
- `tick`, after its card goes out, fetches the project's cards (the `_entry` fetch line, cards only). Take each seat on
  another card that is paused `quota`, whose `name` is a seat here and whose `account` equals that local seat's own code (both
  set). Its `until` is shared only when it is an int (not a bool) with now < until <= now + `quota.LONGEST_RESET`; any other
  value (a string, a float such as Infinity, a deadline past or over eight days out, a seat entry that is not a table) skips
  that seat and never stops the tick. If this box's pause of that seat ends sooner, or it has none, call
  `quota.pause(seat, "quota", ACCOUNT_PAUSED, now, until=until)`. ACCOUNT_PAUSED is fixed text ("paused on another box that
  shares its account"), never the other box's words. A `login` or `throttled` pause is the box's own and is never shared.
- The module's doc says what `account` means, that it is bound to the seat's family, and that unset shares nothing.

19 Nov 2026, after three builds: the branch is right but for one race, and its last gate went red on spec 174's line, not on this
change (mended on main at 1912cbb). The review's race is true: `share` read this box's pauses before `_carded` fetched the cards, so a
pause a local worker set during the fetch could be shortened by an older card. Read this box's pauses after the fetch, just before
comparing, and give the walk that case: a pause set here while the cards are read is never shortened. Build on from the branch.

## Acceptance
- [x] Test first: extend `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` in `tests/test_board.py`.
  Both homes' config.toml set `[seats.claude] account = "team@example.com"`. After a's tick and then b's,
  `quota.pauses(now)` in home b holds SEAT with state `quota`, `until` within a second of a's `until`, and a why without
  PAUSE_WHY. No card holds `team@example.com`, and SEAT's `account` on a's card is not the first 12 hex of the sha256 of the
  label alone (the family is in it). On main today home b holds no pause of SEAT.
- [x] `uv run pytest tests/test_board.py tests/test_route_why_paused.py tests/test_module_budget.py` passes.
- [x] Bounded growth: `git diff --stat main -- rudnik/` is empty, so the core stays at its 10004-line cap.
  plugins/board/rudnik_board/__init__.py grows by at most 36 lines.

## Files
- plugins/board/rudnik_board/__init__.py
- tests/test_board.py

## Depends on
165-show-names-a-features-box-and-step-from-any-box-and-logs-tails-it-on-its-own: same two files.
169-the-phone-hears-of-a-silent-box-and-a-box-on-another-release: it also edits `plugins/board/rudnik_board/__init__.py`.

## Size
~32 lines added in the board plug-in (the until check is one guard of ~4 lines), ~14 added to the existing walk; no new test.

## Out of scope
- A Claude usage reader in rudnik/probe.py (the audit's third part). The kit reads it from a 1-token call's rate-limit headers
  (bin/fleet-limits), so every reading spends a call. A seat already pauses on the CLI's own limit words (`quota.reset_in`).
  The core is at its line cap. That is its own spec if a team shows a need.
- A seat-in-use mark on the card. The kit marks one because seats B and C rotate on one box. rudnik's route picks a seat per
  call, and the board's row already says which features are working.
- Changes to route.py or quota.py: the shared pause arrives as a local pause, which both already honour.
- Sharing a pause between two differently named seats on one account: a seat is matched by its own name only.
