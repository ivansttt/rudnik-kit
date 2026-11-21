# The Codex seat defaults to a model a ChatGPT login runs

## Size: 1 shipped line, 5 test lines

## What
Found 15 Nov 2026 at 08:40 by `just rehearse` on a test box, the first run with a full `codex login` (a ChatGPT account). On Ubuntu the
session installed Rudnik from the README and landed the demo feature, but `rudnik doctor` first failed its Codex seat: the shipped
default `gpt-5.1-codex` is not supported on a ChatGPT account. The session wrote `~/.config/rudnik/config.toml` by hand to pick another
model, a step the README does not give, so the rehearsal failed. The README promises a subscription login works as it is.

- `rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml`'s `[codex]` `models` names `gpt-6.1-sol` for build, review and plan:
  the model the fleet runs on ChatGPT logins every day, and a fixed id.
- Two existing tests read the shipped vendor table and assert the old id. They follow the table to `gpt-6.1-sol`, and nothing else in
  them changes: `tests/test_route_cases.py::test_a_discovered_seat_takes_the_vendor_tables_id_for_the_role` (its two `gpt-5.1-codex`
  choices) and `tests/test_role.py::test_an_outage_moves_the_call_to_the_next_seat_and_a_bad_answer_stays` (its `attempts[0]["model"]`).
  Tests that build their own vendor table or a fake result (`test_route.py`, `test_route_why.py`, `test_review.py`, `test_report.py`)
  do not read the shipped table, so they stay as they are.
- Nothing else changes.

## Acceptance
- [x] Test first: in `tests/test_seats_table.py`, the walk `test_every_shipped_vendor_has_its_command_models_login_and_words` also holds
  that the shipped `codex` table names `gpt-6.1-sol` for each of its roles, and the fixed-id walk lists `gpt-6.1-sol` among its fixed
  ids. On the code as it is the first fails.
- [x] The two tests that read the shipped table, in `tests/test_route_cases.py` and `tests/test_role.py`, expect `gpt-6.1-sol` where they
  expected `gpt-5.1-codex`, and pass.
- [x] `just check` is green.

## Files
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- tests/test_seats_table.py
- tests/test_route_cases.py
- tests/test_role.py
