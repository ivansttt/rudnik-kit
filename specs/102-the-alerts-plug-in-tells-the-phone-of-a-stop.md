# The alerts plug-in tells the phone of a stop

## Size: ~120 lines
Bounded growth: the core does not change; the plug-in package is at most 120 lines; the test kits gain one line each.

## What
After this, a box with the alerts plug-in sends one phone message for each thing only its owner can settle, a stop or a question
from the planner, and nothing else. Ported from the private kit's notify. Its proven rules: only what needs the owner reaches the
phone, every other event stays silent (24 Sep 2026; the alerts list left the board, 9 Nov 2026); each event is queued once and
sent until a server confirms it; a message that no channel took is kept and sent again, oldest first, and never sent blank; a test
run never reaches a phone (15 Sep 2026: fake alerts had). In the core every stop but `by-hand` waits for its owner's
`rudnik retry`, and a wait goes on by itself, so a stop is the event and a wait never is.

The delivery is at least once, not exactly once, and says so: a POST whose answer is lost (a timeout after the server took it),
or a process that dies between a 2xx and saving that, sends that one message again on the next tick. No local state can tell
those cases from a message never taken, and a stop seen twice costs the owner less than a stop never seen. What the plug-in does
promise: a record is turned into a message once, and a message a server answered 2xx is never sent again.

- **The package.** `plugins/alerts/`, laid out as spec 90 says: distribution `rudnik-alerts`, a `rudnik.ticks` entry point
  `alerts` and a `rudnik.verbs` entry point `alerts`. Its own state is `<state folder>/<project>/alerts/state.json`: the cursor
  and the queue of messages not yet confirmed, in one file, written whole to a temporary file and renamed over the old one, so the
  cursor and the queue never disagree.
- **Where it sends.** config.toml's `[alerts]`: `url` (an ntfy topic URL, e.g. `https://ntfy.sh/<topic>`) and, when the topic
  needs one, `token` (the name of a variable in the environment or keys.env, read with `seats.secret`, sent as a Bearer
  header). No `url`: the tick does nothing.
- **What it sends.** The tick reads the project's ledger (`feature.records`) past its cursor, the count of records already read.
  The first tick on a box (no state.json) sets the cursor to the ledger's end, so no old stop is sent.
  - a `stop` record whose `code` is not `by-hand`: title `<project>: <spec> stopped (<code>)`, body
    `rudnik retry <spec>` and nothing more;
  - a `cut` record with a non-null `question`: title `<project>: the planner asks a question`, body `rudnik status`. The
    question's text is a model's words about the user's plan and does not leave the box;
  - nothing else: no wait, no landing, no review.
  No message holds a `why`: the codes are the core's fixed words, safe to send (docs/plugins.md).
- **Sending.** Each tick first appends the new records' messages to the queue and moves the cursor past them, in one write of
  state.json; only then does it send. It sends the queue oldest first, at most 20, each an HTTP POST to `url`, the body as the
  text, the headers `Title`, `Priority: high` and `Tags: rudnik`, 10 s at most. A 2xx removes that message from the queue and
  state.json is written again; anything else (an error, a timeout, a status that is not 2xx) stops the round and the message
  stays queued for the next tick. A message with an empty title or body is never queued.
- **Tests never send.** Every POST goes through one function, and that function sends nothing while `RUDNIK_NO_ALERTS` is set to
  any value: the tick then leaves the queue as it is, and `rudnik alerts --test` prints one line saying alerts are off and exits 1.
  The variable is set for every test environment: `tests/conftest.py` sets it in `os.environ` at import, `tests/kit.py::home`
  puts it in the environment it builds (it strips every other `RUDNIK_*`), and `tests/real/kit.py::Kit` puts it in `self.env`
  (which `use()` makes the whole process environment). The walk alone unsets it, with `monkeypatch.delenv`.
- `rudnik alerts --test` sends one message, `rudnik: a test message`, to the configured `url` and exits 0 when it was taken,
  1 with one line when not (no `url`, refused, or alerts off).

## Acceptance
- [ ] Test first: `tests/test_alerts.py::test_a_stop_reaches_the_phone_once_and_a_wait_never`, the plug-in installed with
  `kit.plugin("alerts", ...)`, the `url` a local HTTP server in a thread that records each request. The walk checks that with
  `RUDNIK_NO_ALERTS` as the kit leaves it a tick with a new stop and `rudnik alerts --test` reach no request; then, with it
  unset, that the first tick on a fresh state sends nothing for the stops already in the ledger; that a new `no-commit` stop
  sends one message whose title names the spec and the code and whose body is the retry line; that a `wait`, a `landed` and a
  `by-hand` stop send nothing; that a cut with a question sends one message without the question's text; that with the server
  answering 500 the message stays queued and is sent on the next tick once the server answers 200, and not on the tick after;
  and that no request ever holds a record's `why`. On the code as it is the walk fails.
- [ ] `just check` is green.

## Files
- plugins/alerts/pyproject.toml
- plugins/alerts/rudnik_alerts/__init__.py
- tests/conftest.py
- tests/kit.py
- tests/real/kit.py
- tests/test_alerts.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
