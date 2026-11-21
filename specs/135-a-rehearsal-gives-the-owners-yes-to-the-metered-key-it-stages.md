# A rehearsal gives the owner's yes to the metered key it stages

## Size: ~20 lines
Bounded growth: tools/rehearse.py grows by at most 18 lines; nothing else in the core changes.

## What
Owner, 17 Nov 2026, on publishing rudnik-core: "just goooo". Step 1 of the ready bar (docs/ready.md) is the rehearsal
passing on Ubuntu, Fedora and Arch.

Spec 123 lets a rehearsal start with `DEEPSEEK_API_KEY` as the demo's second family ("`codex login` (~/.codex/auth.json)
or a documented key such as DEEPSEEK_API_KEY"). But the README the session holds says a metered seat stays off until the
owner says yes: "`rudnik init --yes` ... writes a metered seat as `use = false`: it stays off until the owner opts in".
The 17 Nov 2026 run (origin/main 28c497d, no Codex login, `DEEPSEEK_API_KEY` set) shows the session obeying it: `rudnik
init --yes` wrote `[seats.deepseek] ... use = false`, doctor said `ok seat-deepseek: not called, it waits for your yes`
and `MISS families: one family here`, and Ubuntu's session ended "I didn't opt in, since that is your decision". So even
with the Claude seat found (spec 134), a run whose second family is a key cannot land the demo: the harness admits a
login it never lets the session use.

The owner gave the key to the rehearsal; that is the yes. After this:
- `_stage` writes the staged home's `.config/rudnik/config.toml` (mode 600) with `[seats.<vendor>]` and `use = true` for
  each documented key that has a non-blank effective value (in the environment, or in the staged keys.env read by
  `rudnik.seats._pairs`), other than `CLAUDE_CODE_OAUTH_TOKEN`. `<vendor>` is the first cell of the README's Seats and
  families table row that names the key (`| deepseek | ... (in `DEEPSEEK_API_KEY`) |` gives `deepseek`); a key no row
  names gets no table. No key, no file.
- This is the README's own opt-in (`use = true` under `[seats.<seat>]` in `config.toml` in the config folder), which
  `rudnik init --yes` keeps; the README is unchanged.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`. In the
  walk's passing run with `DEEPSEEK_API_KEY` in the environment, `tomllib` reads the stand-in guest's
  `~/.config/rudnik/config.toml` as `{"seats": {"deepseek": {"use": True}}}` and its mode is 600. In a run whose only key
  is `KIMI_API_KEY` in a staged keys.env, it reads `{"seats": {"kimi": {"use": True}}}`. In a run with
  `~/.codex/auth.json` and no key, the guest has no config.toml. On the code as it is the guest has no config.toml in the
  first run (the test fails).
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py` passes.
- [ ] **you:** after landing, a rehearsal with `CLAUDE_CODE_OAUTH_TOKEN` and `DEEPSEEK_API_KEY` and no Codex login: does
  each VM's `rudnik doctor` say `ok families`?

## Files
- tools/rehearse.py
- tests/test_rehearse.py

## Depends on
-

## Out of scope
The README's opt-in rule for a real owner (unchanged); `calls_day` (rudnik's default stands); the session's Claude login
(spec 134).
