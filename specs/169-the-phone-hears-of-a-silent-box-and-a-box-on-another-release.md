# The phone hears of a box gone silent and of a box left on another release, once from the fleet

## What
19 Nov 2026, the parity audit: the private kit's minute tick says when a box goes silent, when a box runs another kit than
the rest, and when a unit is down (`lib/core/minute.py`, `SILENT = 300`; drift through `fixer.notify`). rudnik-core has no
controller box to do this, and nothing does it. Every box already pushes its card once a minute
(`refs/rudnik/card/<box>-<id>`, `plugins/board/rudnik_board/__init__.py`), with `at` and `kit` in it. The board's `_entry`
fetches the cards, and `_box` marks a card `silent` when it is older than `SILENT_AFTER_SECONDS` (300,
`rudnik/ticks/beat.py`). Nobody is told: a box whose service died, or one that `rudnik update` left behind, sits on the
board until the owner happens to look. A service that is down is a silent box: a card says nothing of a service but its
age. So one alarm, silent, covers both.

Every box runs the alerts plug-in, so every box would send the same alarm. The box sends whose card sorts first by
`<box>-<id>` among the cards that are not silent. It reads only what the cards already hold, with no dedupe ref and
nothing more written to the remote. A silent box is never the sender. When the sender itself goes silent, the next live
card takes over, and that new sender sends the conditions that still stand once more.

The change:
- The board: `_entry` becomes `entry` (the alerts plug-in reads it). `_box` keeps the card's `id`. A new `card_name()`
  gives this home's `<box>-<id>`, and `tick` pushes to that name.
- The alerts plug-in reads `rudnik_board.entry(project)` before it takes its lock. It imports the board inside that read:
  with no board installed there are no cards, so there are no fleet alarms, and an `ImportError` means none. A read that
  fails (one of the board's `READ_FAULTS`) gives no fleet alarm on that tick: nothing fleet is sent and the fleet part of
  `state.json` is left as it was. The ledger's stops still go out.
- A kit's numbers: the leading run of dot-separated integers of the card's `kit` (`re.match(r"\d+(\.\d+)*", kit)`),
  compared as a tuple of ints, so `1.10.0` is newer than `1.9.2`. Anything after that run (a pre-release or local
  suffix) is ignored: `1.3.0rc1` and `1.3.0` are the same release and never drift. A `kit` that is missing, not a
  string, or does not start with a digit has no numbers: that card is never the newest and never drifts (it can still
  be silent).
- Two conditions, each keyed by its card in `state.json` under `fleet`, with the time it was first seen and whether this
  box sent it. Every box keeps the first-seen times; only the sender sends.
  - `silent`: a card the board marks silent. Sent at once, priority `high`, titled `<project>: <box> is silent`.
  - `kit`: a live card with numbers lower than the newest numbers among the live cards, for two hours
    (`DRIFT_AFTER_SECONDS = 7200`: `rudnik update` brings the boxes on one by one). Priority `low`, titled
    `<project>: <box> runs <kit>, the newest is <newest>`.
- The clears say only what the cards show. `silent` clears when the card is on the remote and live again: one `low`
  `<project>: <box> is back`. `kit` clears when the card is live and its numbers equal the newest: one `low`
  `<project>: <box> runs <newest>`. A drifting card that goes silent drops its `kit` key with no message (its `is silent`
  says it); a card gone from the remote drops all its keys with no message. A clear goes out only from the box that
  sent the condition and is still the sender; otherwise the key is dropped quietly.
- The fleet messages do not enter the stop queue. On a tick where this box is the sender, it posts each due message
  directly through the stops' delivery (`post`, with the priority 166 gives it), after the queue's round, under the same
  lock. A condition is marked sent only when `post` returns True; one not taken stays unsent and is judged afresh next
  tick from the cards then read: sent if this box is still the sender and the condition still stands, dropped if not.
  So a box that is no longer the sender, or whose read failed, sends nothing fleet. The cursor and the stop queue are
  untouched.

## Acceptance
- [x] Test first: extend `test_a_stop_reaches_the_phone_once_and_a_wait_never` in `tests/test_alerts_stop.py`. Install the
  board plug-in beside alerts, and add a project with a remote (`kit.remote`, `rudnik add`). Push two cards to the remote
  as the board's `tick` writes them: one whose `<box>-<id>` sorts after this home's card, with `at` ten minutes ago, and one
  live card with a lower `kit` that sorts after it too. One tick sends one `high` message, `<project>: <box> is silent`. The
  next tick sends nothing. With the drifting card first seen two hours back in `state.json`, a tick sends one `low` message
  for it. A fresh `at` on the stale card brings one `low` `is back` message. An `at` ten minutes ago on the drifting card
  brings its `is silent` and no `runs` message. A live card pushed that sorts before this home's makes the next new silent
  card send nothing from this home. On the kit as it is, the first tick sends nothing.
- [x] `tests/test_alerts_stop.py`, `tests/test_board.py`, `tests/test_no_alerts_env.py` and `tests/test_module_budget.py`
  pass.
- [x] Bounded growth: `plugins/alerts/rudnik_alerts/__init__.py` grows by at most 60 lines,
  `plugins/board/rudnik_board/__init__.py` by at most 5, and no file under `rudnik/` changes.

## Files
- plugins/alerts/rudnik_alerts/__init__.py
- plugins/board/rudnik_board/__init__.py
- tests/test_alerts_stop.py

## Depends on
- 165-show-names-a-features-box-and-step-from-any-box-and-logs-tails-it-on-its-own: it changes plugins/board/rudnik_board/__init__.py
- 166-the-phone-rings-only-for-a-stop-that-needs-the-owner: the priority on each message and in the queue

## Size
~50 lines in plugins/alerts/rudnik_alerts/__init__.py, ~4 in plugins/board/rudnik_board/__init__.py, ~45 in
tests/test_alerts_stop.py

## Out of scope
- A "service is down" alarm apart from silence: a card carries no service state, only its age (the audit's "a card that
  says `run` is down" names a field no card has).
- Retiring a box for good: its card stays on the remote and is said silent once. Deleting its card ref
  (`git push origin :refs/rudnik/card/<box>-<id>`) drops its conditions with no message.
- One message for a box that serves several projects: the cards are per project, so is the alarm.
- Ordering pre-releases against their release: the numbers ignore the suffix, so a box on `1.3.0rc1` beside `1.3.0` is
  not called behind.
