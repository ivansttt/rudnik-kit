# 376 — An off seat leaves its shared CLI to the seats that are on

## What
`[seats.<name>] use = false` in config.toml (spec 143) turns off that seat's own login and routing: its reason is a
login renewed by two programs. It must not also turn off the CLI binary for every other seat that runs through it. Today
`seats.found` puts an off seat's binary in a `shut` set and reads no `--version` of it for any seat. On the three-VM
rehearsal fleet (2 Dec 2026, finding F27), `[seats.claude] use = false` left seats `c` (a second Claude token, spec 106) and
`kimi`, which run through `claude`, ready and routed (build went to kimi) but with version `?`. `image._install_lines`
then refused the image ("seat c: `claude --version` printed no version"), and doctor failed its image line for every box,
though builds still ran `claude`.

**This spec supersedes one clause of the landed spec 143-a-seat-switched-off-is-never-read-probed-or-renewed:** its first
acceptance box's "the stand-in `claude` runs zero times" (Claude off, DeepSeek on through `claude`), and the two walk lines that
assert it (tests/test_seats_add.py `assert (runs_made, heard.count(CLAUDE_VAR)) == ([], 0)` and
`assert (ran(claude_runs), seen_by.count(CLAUDE_VAR)) == ([], 0)`). Now `claude` may run `--version`, and nothing else, for a seat
that is on and runs through it. Those two lines are the behaviour this spec changes; relaxing them to `--version` only, as the diff
below does, is this spec's work, not a weakened test. Spec 143's text is not edited: it is landed, and this spec records the
clause it replaces.

After this spec only the off seat's own version goes unread. A seat that is on still reads its CLI's version, a CLI an
off seat shares included, so the image installs that CLI at the host's version and doctor's image line no longer says
"printed no version". Spec 143's other guarantees stand unchanged: an off seat's record is `needs` / `off (config.toml)`
with version unknown; its token's name is never looked up (`seats._lookup`, `seats.secret`) and never carried into a
box; `creds.door` refuses a direct `call.attempt` on it; and a CLI that only off seats run through is never run (the
walk's Codex half, unchanged).

Delete before add. In `seats.found` (rudnik/seats.py), these three lines go:
```
    rows = typed(endpoints)
    # No seat runs an off seat's CLI, even one that runs through it (DeepSeek's key through `claude`; spec 143).
    shut = {row.binary for row in rows.values() if row.off}
```
and `versions and row.binary not in shut` becomes `versions and not row.off`. rudnik/ shrinks by 2 lines
(rudnik/seats.py 400 → 398). Nothing else under rudnik/ changes.

The change is exactly the diff below, tried on rudnik-core main fdf7b0ab. The extended walk fails at the base with
`assert ('?', '?') == ('?', '2.1.37')` and passes with the change. tests/test_seats*.py, tests/test_image*.py,
tests/test_doctor*.py, tests/test_init*.py, tests/test_metered.py, tests/test_probe.py, tests/test_module_budget.py,
tests/test_spec*.py, tests/test_creds.py, tests/test_route*.py, tests/test_cursor_seats.py, tests/test_gemini_seat.py and
tests/test_detect.py pass (`ruff check` and `ruff format --check` clean). The one failure in that run,
tests/test_privacy.py's `test_this_repository_passes_its_own_check`, is the same at the base: it names
specs/375-release-0-4-0.md lines 6–7 only.

## Supersedes
- 143's "the stand-in `claude` runs zero times" with Claude off: it runs `--version` only, for DeepSeek, which is on and shares it.
  Its zero lookups of `CLAUDE_CODE_OAUTH_TOKEN`, the off record, the refused `call.attempt`, the empty secret and box, and the Codex
  half's zero runs of `codex` all stand, and the walk still asserts each of them.

## Acceptance
- [x] tests/test_seats_add.py's `test_a_seat_config_toml_switches_off_is_never_run_or_read`, in its "Claude off" half
  (config.toml `[seats.claude] use = false`, DeepSeek's key in keys.env): through init, doctor, one tick, a direct
  `call.attempt` on claude, `seats.secret` and a box, the stand-in `claude` runs nothing but `--version`, and init runs
  `--version`. `CLAUDE_CODE_OAUTH_TOKEN` is looked up zero times. `seats.found()` gives claude version `?` (UNKNOWN_VERSION)
  and deepseek `2.1.37`. `image.containerfile(seats.found())` holds `RUN npm install -g @anthropic-ai/claude-code@2.1.37`
  as a whole line. Doctor's output does not hold `printed no version`. Every other line of the walk stands as it is (the
  Codex half still asserts `codex` runs zero times). It fails at the base.
- [x] tests/test_seats*.py, tests/test_image*.py, tests/test_doctor*.py, tests/test_init*.py, tests/test_metered.py,
  tests/test_probe.py, tests/test_module_budget.py and tests/test_creds.py pass; `ruff check` and `ruff format --check`
  are clean.

## Inputs
- what: config.toml's `[seats.<name>] use = false` on a token or file seat whose CLI another seat that is on also runs
  (kimi, deepseek and a second Claude token run through `claude`)
- from: config.toml (the user), the vendor table (rudnik/vendors.toml.d, `[vendors.<name>]`), the CLI's `--version`

## Files
- rudnik/seats.py
- tests/test_seats_add.py

## Depends on
143-a-seat-switched-off-is-never-read-probed-or-renewed   # the walk this spec extends and the guarantees it keeps

## Size
-2 lines under rudnik/ (rudnik/seats.py +3 -5); +19 in the walk.

## Out of scope
- Making an off seat's sharers wait as "needs" (F27's option a): the owner chose (b), 2 Dec 2026.
- A seat that shares the off seat's own token name (spec 143's `typed` `shared`): it is off with it, as today.
- Reading a CLI's `--version` once for all its seats: each seat that is on reads it, as with every seat on today.

## Exactly
Against main fdf7b0ab.
```diff
diff --git a/rudnik/seats.py b/rudnik/seats.py
index f4c3aa90..6db5387b 100644
--- a/rudnik/seats.py
+++ b/rudnik/seats.py
@@ -390,11 +390,9 @@ def found(
 ) -> dict[str, Seat]:
     """{name: seat} for every vendor whose binary or key is here; env alone gives PATH, HOME and every variable."""
     keys = functools.cache(_read_keys)
-    rows = typed(endpoints)
-    # No seat runs an off seat's CLI, even one that runs through it (DeepSeek's key through `claude`; spec 143).
-    shut = {row.binary for row in rows.values() if row.off}
+    # An off seat's version is never read; a seat that is on reads its CLI's, one an off seat shares too (spec 376).
     return {
         name: seat
-        for name, row in rows.items()
-        if (seat := _seat(name, row, env, keys, versions and row.binary not in shut))
+        for name, row in typed(endpoints).items()
+        if (seat := _seat(name, row, env, keys, versions and not row.off))
     }
diff --git a/tests/test_seats_add.py b/tests/test_seats_add.py
index 12e5d584..08917306 100644
--- a/tests/test_seats_add.py
+++ b/tests/test_seats_add.py
@@ -29,7 +29,7 @@ for path in (HERE, ROOT):
 
 import kit
 
-from rudnik import call, cli, conf, creds, loop, probe, quota, role, seats
+from rudnik import call, cli, conf, creds, image, loop, probe, quota, role, seats
 
 FIRST_TOKEN = "kit-claude-first-token"
 SECOND_TOKEN = "kit-claude-second-token"
@@ -372,7 +372,8 @@ def test_a_seat_config_toml_switches_off_is_never_run_or_read(
             ("box", box),
         )
 
-    # Claude off: its token's name is never looked up and `claude` never runs; DeepSeek is found ready from keys.env.
+    # Claude off: its token's name is never looked up and `claude` runs only `--version`, for DeepSeek, which is on and
+    # runs through it (spec 376); DeepSeek is found ready from keys.env.
     conf.write_atomic(
         conf.mine_path(),
         'sandbox = "none"\n\n[seats.codex]\nuse = false\n\n[seats.claude]\nuse = false\n'
@@ -380,7 +381,10 @@ def test_a_seat_config_toml_switches_off_is_never_run_or_read(
     )
     seen = claude_walk()
     for name, (runs_made, heard, said) in seen.items():
-        assert (runs_made, heard.count(CLAUDE_VAR)) == ([], 0), (
+        assert (set(runs_made) - {"--version"}, heard.count(CLAUDE_VAR)) == (
+            set(),
+            0,
+        ), (
             name,
             runs_made,
             heard,
@@ -389,8 +393,23 @@ def test_a_seat_config_toml_switches_off_is_never_run_or_read(
     record = _found("claude")
     assert (record["state"], record["need"]) == ("needs", OFF), record
     assert _found("deepseek")["state"] == "ready", _found("deepseek")
+    found = seats.found()
+    assert (found["claude"].version, found["deepseek"].version) == (
+        seats.UNKNOWN_VERSION,
+        "2.1.37",
+    ), found
+    assert (
+        "RUN npm install -g @anthropic-ai/claude-code@2.1.37\n"
+        in image.containerfile(found)
+    )
+    assert (
+        "--version" in seen["init"][0] and "printed no version" not in seen["doctor"][2]
+    ), seen
     refused_off(got[-1])
-    assert (ran(claude_runs), seen_by.count(CLAUDE_VAR)) == ([], 0)
+    assert (set(ran(claude_runs)) - {"--version"}, seen_by.count(CLAUDE_VAR)) == (
+        set(),
+        0,
+    )
     # Neither a direct seats.secret nor a box entered past the door gives an off seat's token.
     assert (tokens[-1], carried[-1].get(CLAUDE_VAR)) == ("", None), (
         tokens,
```
