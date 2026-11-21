# A rehearsal without the session's logins stops before any VM, and the ready page says how to run it

## Size: ~40 lines
Bounded growth: tools/rehearse.py grows by at most 35 lines, docs/ready.md by at most 3; nothing else in the core changes.

## What
Owner, 17 Nov 2026, on publishing rudnik-core: as soon as possible, "just goooo". Step 1 of the ready bar (docs/ready.md) is
`just real` green and the rehearsal passing on Ubuntu, Fedora and Arch.

17 Nov 2026, on a test box (Arch, rootless podman, /dev/kvm), origin/main 5dfb512: `just real` passed (2 tests, 126 s). `just rehearse
--deadline 900` booted all three VMs, verified their images, bootstrapped Claude Code in each and then reported all three `FAIL`,
each with the same two reasons: "the session ended in error (exit 1): Not logged in · Please run /login" and "no demo remote with a
PLAN.md on main was found". The box has no `CLAUDE_CODE_OAUTH_TOKEN` in its environment. tools/rehearse.py `_stage` stages only the
documented credentials it finds (`ENV_NAME` names set in the environment, `HOME_FILE` files under the home) and goes on with none:
nothing checks, before `_runner` and `_rehearse`, that the session's own Claude Code has a login, or that a second family is there
for the demo's review (README, "What you need": with one family nothing lands). So a run that cannot pass boots three VMs, and its
report reads as three README failures, when the README was never read. docs/ready.md does not name `just rehearse` or what it needs.

- A login counts only when its value is non-blank. An environment value counts when `os.environ[name].strip()` is not empty. A
  keys.env row counts when its effective value is non-blank, read the way rudnik itself reads keys.env (`rudnik/seats.py` `_pairs`:
  blank, `#` and pairless lines skipped, `export ` stripped, the value stripped and unquoted, a later row of the same NAME wins), so
  `DEEPSEEK_API_KEY=`, `DEEPSEEK_API_KEY=""` or `KIMI_API_KEY=   ` count for nothing, and neither does a row a later blank row of the
  same NAME overrides. `rudnik.seats._pairs` is reused, not copied. A staged `.codex/auth.json` counts when it parses as JSON and holds
  at least one non-blank string (`_leaves`); an empty or unparsable file counts for nothing.
- In `main`, after `_stage` and before `_runner`, the rehearsal raises `Setup` (so the report's `Setup error:` line and exit 1, no
  VM booted, no runner built, no system section) when:
  - `CLAUDE_CODE_OAUTH_TOKEN` is not among `staged.env` with a non-blank value: the message is
    "the session's Claude Code has no login: set CLAUDE_CODE_OAUTH_TOKEN (make it with `claude setup-token`)". A token only in a
    staged `~/.config/rudnik/keys.env` does not count: the session's shell never reads that file.
  - no second family counts: no name of `staged.env` other than `CLAUDE_CODE_OAUTH_TOKEN` with a non-blank value, no counting staged
    `.codex/auth.json`, and no staged `.config/rudnik/keys.env` whose effective rows give a non-blank value to an `ENV_NAME` of the
    README other than `CLAUDE_CODE_OAUTH_TOKEN`. The message is "no second model family for the demo's review: `codex login`
    (~/.codex/auth.json) or a documented key such as DEEPSEEK_API_KEY".
  The first failing check alone is reported. The values are never printed (the messages name variables and files only).
- docs/ready.md step 1, under the rehearsal bullet, gains one line: it is run as `just rehearse` from the checkout, on a box with
  podman, /dev/kvm and the network, with `CLAUDE_CODE_OAUTH_TOKEN` in the environment and a second family's login
  (`~/.codex/auth.json` or a documented key); it writes `rudnik-rehearsal.md` in the folder it is called from.
- Nothing else changes: the staging, the VMs, the session, the judging and the report of a run that has both logins.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` with two runs of the
  walk's stand-in harness (its shadow podman records every build and run). One with the walk's credentials but no
  `CLAUDE_CODE_OAUTH_TOKEN` in the environment: exit 1, `rudnik-rehearsal.md` holds a `Setup error:` line naming
  `CLAUDE_CODE_OAUTH_TOKEN` and `claude setup-token` and no system section, the shadow podman recorded no `build` and no `run`, and
  no credential value of the walk is in the report or stdout. One with `CLAUDE_CODE_OAUTH_TOKEN` alone in the environment (no
  `DEEPSEEK_API_KEY`, no `~/.codex/auth.json`) and a mode-600 `~/.config/rudnik/keys.env` whose only rows give blank effective values
  (`DEEPSEEK_API_KEY=""`, `KIMI_API_KEY=   `, and `DEEPSEEK_API_KEY=x...` followed by a later `DEEPSEEK_API_KEY=`): the same, with the
  setup error naming the second family. The walk's existing runs, which hold both families, are unchanged. On the code as it is
  both new runs boot VMs (the test fails).
- [x] docs/ready.md names `just rehearse`, `CLAUDE_CODE_OAUTH_TOKEN` and `/dev/kvm` in step 1.
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py` passes.
- [ ] **you:** after landing, `just rehearse` on a box with `CLAUDE_CODE_OAUTH_TOKEN` and `~/.codex/auth.json` (a test box ran it on
  15 Nov): do Ubuntu, Fedora and Arch pass?

## Files
- tools/rehearse.py
- tests/test_rehearse.py
- docs/ready.md

## Depends on
-

## Out of scope
Making a login for the rehearser (the owner makes `claude setup-token` once); any change to what a session or a landing is judged by;
whether a non-blank token or key is valid (the session itself finds that out).
