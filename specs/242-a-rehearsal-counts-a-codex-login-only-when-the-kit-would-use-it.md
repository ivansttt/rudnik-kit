# A rehearsal counts a Codex login only when the kit would use it

## What
23 Nov 2026, `just rehearse` and `just rehearse --pair` on a test box that holds `CLAUDE_CODE_OAUTH_TOKEN` and a
`~/.codex/auth.json` from a ChatGPT sign-in whose `tokens.refresh_token` is blank (the box's CLI is renewed elsewhere). The
rehearsal booted every VM and ran every session, about ten minutes each. In each guest `./install.sh --yes` said
`codex: off: ~/.codex/auth.json holds an API-key login, or a sign-in with no refresh token, which the kit does not use`, every
build and review waited on a second family, and each system failed with "no demo remote with a PLAN.md on main was found" (the
pair: "this box took nothing from the shared remote"). The README was never at fault: the run could not pass from the start.

Spec 123 meant such a run to stop before any VM, but tools/rehearse_stage.py `_codex_counts` counts a staged auth.json when it
holds any non-blank string, while the kit (rudnik/seats.py `_login_file`, with the codex vendor's `[codex.login] holds =
["tokens.access_token", "tokens.refresh_token"]` in rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml) uses it only when
every held field is a non-blank string.

In tools/rehearse_stage.py:
- `_codex_counts` is replaced by the kit's own rule: `_logins` counts the staged `.codex/auth.json` only when
  `rudnik.seats._login_file(<staged home>/.codex/auth.json, holds) == rudnik.seats.READY`, where `holds` is
  `tuple(rudnik.vendors.load()["codex"]["login"]["holds"])` (the shipped table, never a copy of the field names). With no staged
  home the path is None (`_login_file` answers MISSING).
- When no second family counts and a staged `.codex/auth.json` exists but the kit refuses it, the `Setup` message is the one spec
  123 gives followed by `; the staged ~/.codex/auth.json is a login the kit does not use (it needs tokens.access_token and
  tokens.refresh_token)`, the two names taken from `holds`. No value is named.
- Nothing else changes: the staging (the file is still copied to the guest when documented and present), the VMs, the session,
  the judging and the report of a run whose logins count.

The tools/ line budget grows by +10 (1897 to 1907). tests/test_privacy.py `test_this_repository_passes_its_own_check` pins the
budget walk's bound as a literal, so it moves with the bound in the same change.

## Acceptance
- [x] Test first: in tests/test_rehearse.py `test_rehearse_uses_only_the_readme_on_three_fresh_systems`, spec 123's loop over
  `("nologin", ...)` and `("onefamily", ...)` gains a third case `"refusedcodex"`: `one_family` in the environment, no keys.env,
  and a mode-600 `~/.codex/auth.json` holding `{"tokens": {"access_token": <a sentinel>, "refresh_token": ""}}`, removed after
  the run. Like the other two: exit 1, one `Setup error:` row naming `second model family` and `refresh_token`, no system
  section, no runner built and no VM run (the loop's existing `ran` check), the sentinel in neither the report nor the output. On
  main this case boots VMs (the test fails).
- [x] Spec 135's `codex` case in the same test (the staged `auth.json` with `{"tokens": {"access_token": codex}}`) stages
  `{"tokens": {"access_token": codex, "refresh_token": <a second sentinel added to secrets>}}`, and still reaches a session on
  each system with no config.toml staged.
- [x] tools/rehearse_stage.py defines no function named `_codex_counts`, and imports `_login_file` and `READY` from rudnik.seats.
- [x] tests/test_module_budget.py `test_no_module_passes_its_ceiling`: the line
  `# Spec 242's Codex login judged as the kit judges it grows tools/ by +10 at most: 1897 + 10.` follows spec 227's grant line,
  and the bound reads `<= 1907`; no other line of that file changes.
- [x] tests/test_privacy.py `test_this_repository_passes_its_own_check`: the pinned literal `bound = 'glob("tools/*.*")) <= 1897'`
  reads `bound = 'glob("tools/*.*")) <= 1907'`; the grant and order asserts around it stay as they are, and no other line of that
  file changes.
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py tests/test_module_budget.py tests/test_privacy.py -x` passes.

## Files
- tools/rehearse_stage.py
- tests/test_rehearse.py
- tests/test_module_budget.py
- tests/test_privacy.py

## Depends on

## Size
about +4 lines net in tools/rehearse_stage.py (the helper goes, the kit's rule and the longer message come), about +20 in the walk,
+1 in tests/test_module_budget.py, 0 net in tests/test_privacy.py (one literal changes).

## Out of scope
- The kit's own refusal of such a login: it is right; a login the kit cannot renew must not be carried.
- README.md: its Seats and families table already says `codex login` makes the one login.
