# A rehearsal puts its logins in keys.env too, where the session's own commands can read them

## Size: ~20 lines
Bounded growth: tools/rehearse.py grows by at most 15 lines, README.md by at most 2; nothing else in the core changes.

## What
Owner, 17 Nov 2026, on publishing rudnik-core: "just goooo", and the code "tight robust nonslop". Step 1 of the ready bar
(docs/ready.md) is the rehearsal passing on Ubuntu, Fedora and Arch.

17 Nov 2026, `tools/rehearse.py --deadline 1800` at origin/main 28c497d, with `CLAUDE_CODE_OAUTH_TOKEN` and
`DEEPSEEK_API_KEY` in the environment: all three systems FAIL with "no demo remote with a PLAN.md on main". The session's
Claude Code was logged in (its calls answered), yet the first command each session ran, `echo "token set:
${CLAUDE_CODE_OAUTH_TOKEN:+yes}"`, printed nothing on all three, and `rudnik init --yes` then said "claude needs: no token:
run `claude setup-token` and put its token in ~/.config/rudnik/keys.env". `DEEPSEEK_API_KEY` did reach the same shell
(rudnik found the deepseek seat ready). Claude Code removes its own credentials (`CLAUDE_CODE_OAUTH_TOKEN`,
`ANTHROPIC_API_KEY`, ...) from the environment of every command it runs: the list is in the CLI's own code (seen in the
2.1.325 binary; the VMs ran 2.1.326). tools/rehearse.py `_prepare` hands the documented environment only to the session's
`claude` process (`SESSION`, `set -a && source ~/.rudnik-rehearsal.env`), so no rehearsal can ever give rudnik a Claude
seat, and every run's report reads as a README failure.

The README already names the second place a token goes (Seats and families: "A token or a key goes in the environment or
in `~/.config/rudnik/keys.env`"), and that is the place a person who installs with Claude Code must use, for the same
reason. After this:
- `_stage` writes a `NAME=value` row into the staged home's `.config/rudnik/keys.env` (mode 600) for each staged
  environment name whose value is a login by spec 123's own test (`_logins`: non-empty after `.strip()`) and holds no line
  break, the value written stripped. A blank or whitespace-only value writes no row, so it can never erase a usable row
  of the host's keys.env. The rows go after the rows of the host's own staged keys.env when there is one, so a held
  environment value is the effective one (`rudnik.seats._pairs`: a later row wins). `_prepare` copies it with the rest
  of the staged home, as it does today. The session's `claude` still gets its login from `~/.rudnik-rehearsal.env`.
- The values are redacted from the report and stdout exactly as today (they are already in `Staged.secrets`).
- README.md, Seats and families, gains one sentence: Claude Code hides `CLAUDE_CODE_OAUTH_TOKEN` from the commands it
  runs, so when Claude Code follows this README the token must be in `~/.config/rudnik/keys.env`.
- Spec 123's checks (`_logins`) keep their meaning: a token only in the host's keys.env still does not count as the
  session's login, and a blank environment value changes neither what `_logins` says nor the guest's effective keys.env.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`. In the
  walk's passing run (both families in the environment), the stand-in guest's `~/.config/rudnik/keys.env` exists with
  mode 600 and `rudnik.seats._pairs` of it gives `CLAUDE_CODE_OAUTH_TOKEN` and `DEEPSEEK_API_KEY` the walk's values;
  with a host keys.env holding `DEEPSEEK_API_KEY=<other>`, the guest's effective `DEEPSEEK_API_KEY` is the environment's;
  with the environment's `DEEPSEEK_API_KEY` set to whitespace only and the host keys.env holding `DEEPSEEK_API_KEY=<other>`,
  the guest's effective `DEEPSEEK_API_KEY` is `<other>`. No credential value is in the report or stdout. On the code as it
  is the guest has no keys.env (the test fails).
- [x] README.md holds `CLAUDE_CODE_OAUTH_TOKEN` and `keys.env` in one sentence of its Seats and families section that
  names Claude Code hiding the token from its commands.
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py tests/test_readme_report.py` passes.
- [ ] **you:** after landing, a rehearsal with `CLAUDE_CODE_OAUTH_TOKEN` and a second family: does `rudnik doctor` in
  each VM say `ok seat-claude`?

## Files
- tools/rehearse.py
- tests/test_rehearse.py
- README.md

## Depends on
-

## Out of scope
Making the second family usable without the owner's yes (spec 135); whether a token is valid; any change to how rudnik
reads keys.env; any change to which names `_stage` stages for the session's `~/.rudnik-rehearsal.env`.
