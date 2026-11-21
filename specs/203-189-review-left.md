# 189-a-stop-or-a-wait-past-its-clock-reaches-the-phone-and-a-dead-webhook-is-named's review, after it landed

## What
189-a-stop-or-a-wait-past-its-clock-reaches-the-phone-and-a-dead-webhook-is-named landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | plugins/alerts/rudnik_alerts/__init__.py:52 | REPEAT: Fleet delivery remains active when queue delivery raises fails to 3 because held retains its value from before the send. | Start a tick with fails=2, a queued stop, and an unsent fleet silence alarm on the fleet sender. The webhook refuses the stop, persisting fails=3, but held remains false, so fleet.sound makes another webhook request before any new message is queued. | cites: "specs/189-a-stop-or-a-wait-past-its-clock-reaches-the-phone-and-a-dead-webhook-is-named.md: "When `fails` reaches 3, `tick` makes no send until a new message is queued."" | box 1 (id c87595c105ea)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
plugins/alerts/rudnik_alerts/__init__.py:57 ruff TRY003: Avoid specifying long messages outside the exception class (id 4f16e4960e98)
tests/test_alerts_stop.py:339 ruff PT018: Assertion should be broken down into multiple parts (id 0c3c4555d7b1)
plugins/alerts/rudnik_alerts/__init__.py:50 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 60872f1876ea)
tests/test_alerts_stop.py:325 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 86724bc2ba22)
tests/test_alerts_stop.py:335 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 6d97d44294db)
tests/test_alerts_stop.py:362 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 000dc8bd144d)
tests/test_alerts_stop.py:349 ruff PT018: Assertion should be broken down into multiple parts (id 3ff6ad3c93f3)
plugins/alerts/rudnik_alerts/__init__.py:58 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 4322aa848c94)
tests/test_alerts_stop.py:329 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id fcd870cf68ea)
tests/test_alerts_stop.py:345 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 63b5a84bf87b)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 189-a-stop-or-a-wait-past-its-clock-reaches-the-phone-and-a-dead-webhook-is-named

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- plugins/alerts/rudnik_alerts/__init__.py
- tests/test_alerts_stop.py
