# 143-a-seat-switched-off-is-never-read-probed-or-renewed's review, after it landed

## What
143-a-seat-switched-off-is-never-read-probed-or-renewed landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/seats.py:114 | seats.secret still looks up and returns an off token seat's credential without checking config.toml. | With [seats.claude] use = false and CLAUDE_CODE_OAUTH_TOKEN set, seats.secret('CLAUDE_CODE_OAUTH_TOKEN') calls _lookup and returns the token; entering creds.box(... )('claude') also reaches this lookup through _carry without passing creds.door. | cites: "specs/143-a-seat-switched-off-is-never-read-probed-or-renewed.md: "what an off token seat never gets is a lookup of its own token's name (`seats._lookup` / `seats.secret`), from detection, `creds` or anywhere else."" (id 6ae8efbda0d3)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_plan_tick.py:14 jscpd duplicate: 15 lines (70 tokens) also at tests/test_seats_add.py:16 (id a3a2b43bdb0a)
tests/test_seats_add.py:195 lizard CCN: test_a_seat_config_toml_switches_off_is_never_run_or_read has cyclomatic complexity 16, over 15 (id 954639b295ca)
tests/test_init_config.py:56 ruff S101: Use of `assert` detected (id 0a0a4fac7505)
tests/test_module_budget.py:150 ruff PLR2004: Magic value used in comparison, consider replacing `20` with a constant variable (id c271c584958c)
tests/test_seats_add.py:32 ruff E402: Module level import not at top of file (id 71bff31aecb8)
tests/test_seats_add.py:41 ruff S105: Possible hardcoded password assigned to: "CLAUDE_TOKEN" (id 39f27481ec4e)
tests/test_seats_add.py:237 ruff SLF001: Private member accessed: `_lookup` (id 1e7f9378e7e8)
tests/test_seats_add.py:314 ruff PT018: Assertion should be broken down into multiple parts (id 45c287c5fd14)
tests/test_seats_add.py:159 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `code, said` was already computed from `"add"` above, but is reassigned here by transforming `"add"` directly instead of the derived value `code, said`, silently discarding the earlier computation.
tests/test_seats_add.py:237 semgrep opt.analysers.semgrep-learned.python.python-private-attribute-access: Accessing another object's underscore-prefixed private attribute; use a public property or accessor instead. (id 77c2238a9394)
tests/test_init_config.py:124 ruff S101: Use of `assert` detected (id bdd017ade1f5)
tests/test_seats_add.py:183 ruff S101: Use of `assert` detected (id 381715cefdce)
tests/test_seats_add.py:185 ruff S101: Use of `assert` detected (id 206691bea23c)
tests/test_seats_add.py:207 ruff S101: Use of `assert` detected (id e1ac98275da0)
tests/test_seats_add.py:249 ruff S101: Use of `assert` detected (id 8e37cccec31a)
tests/test_seats_add.py:264 ruff S101: Use of `assert` detected (id e075fda4f07a)
tests/test_seats_add.py:266 ruff S101: Use of `assert` detected (id f14e6f8106f2)
tests/test_seats_add.py:293 ruff S101: Use of `assert` detected (id 178a5ec70055)
tests/test_seats_add.py:307 ruff S101: Use of `assert` detected (id e91d48ed2acc)
tests/test_seats_add.py:309 ruff S101: Use of `assert` detected
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 143-a-seat-switched-off-is-never-read-probed-or-renewed

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.
- [x] Its build's review case too (17 Nov 2026): with `[seats.claude] use = false` and an enabled vendor sharing Claude's login name,
  detection never looks up the off seat's token through that vendor; one guard at the lookup covers secret() and detection alike.
- [x] Every test of this spec is in `tests/test_seats_add.py`: a new test file is outside this spec's walks and the gate removes it (its
  third build went red on `tests/test_seats_off_shared.py`).

## Files
- rudnik/seats.py
- tests/test_init_config.py
- tests/test_module_budget.py
- tests/test_plan_tick.py
- tests/test_seats_add.py
