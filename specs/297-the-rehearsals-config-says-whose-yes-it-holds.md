# The rehearsal's staged config.toml says the yes in it is the owner's

## What
Spec 135's `_opt_in` in tools/rehearse_stage.py stages `~/.config/rudnik/config.toml` in each guest before the session starts.
When the owner gives the rehearsal a documented key such as DEEPSEEK_API_KEY, the file holds `[seats.deepseek]` with
`use = true`. Then `./install.sh --yes` writes found.toml's `use = false` for that metered seat. config.toml overrides found.toml
key by key (`quota.answer`, `init._as_set`), so the seat is on, as the README says. In the v0.2.1 rehearsal, both Arch sessions
saw found.toml's `use = false` and then watched DeepSeek review. Each reported this as a possible bug ("Check config.toml to
confirm that was intended"), which sent a person to look for one. The product is right: `route._on` and `quota.door` keep a
metered seat off without a `use = true`, and `test_a_metered_key_is_off_until_a_yes_and_pauses_at_its_days_calls` walks that.
The staged file just does not say whose yes it holds.

After this change, the staged config.toml opens with one comment line, the constant `OPTED`:
`# The owner gave this rehearsal the key: that is their yes to the seat, which the README keeps off until use = true.`
The table below it is unchanged, and TOML ignores the line.

Apply exactly this diff (paths from the repository root):
```
--- tests/test_rehearse.py
+++ tests/test_rehearse.py
@@ -3915,11 +3915,14 @@ def test_rehearse_uses_only_the_readme_on_three_fresh_systems(tmp_path: Path) ->
             done.stderr,
         )
         # Spec 135: the owner gave the rehearsal DEEPSEEK_API_KEY, and that is the yes the README asks for: each guest
-        # finds its seat turned on in its config.toml, readable by the stranger alone, before any step runs.
+        # finds its seat turned on in its config.toml, readable by the stranger alone, before any step runs. Spec 297: the
+        # file's first line says that yes is the owner's, so the session does not take `use = true` there for a bug.
+        opted = "# The owner gave this rehearsal the key: that is their yes to the seat, which the README keeps off until use = true.\n"
         for s in sessions:
             config = cast(list[object] | None, s["config"])
             assert (
                 config
+                and str(config[0]).startswith(opted)
                 and tomllib.loads(str(config[0]))
                 == {"seats": {"deepseek": {"use": True}}}
                 and config[1] == 0o600
--- tools/rehearse_stage.py
+++ tools/rehearse_stage.py
@@ -75,6 +75,8 @@ SYSTEMS = {
 ENV_NAME = re.compile(r"`([A-Z][A-Z0-9_]*_(?:TOKEN|KEY))`")
 HOME_FILE = re.compile(r"`~/([\w.][\w./-]*)`")
 LOGIN = "CLAUDE_CODE_OAUTH_TOKEN"  # the session's own Claude Code login (spec 123)
+# Spec 297: the staged config.toml says whose yes turned its metered seat on, so a session that finds it does not report a bug.
+OPTED = "# The owner gave this rehearsal the key: that is their yes to the seat, which the README keeps off until use = true.\n"
 # A value of a documented credential file this short (a mode, a flag) is no credential; redacting it would garble a transcript.
 SECRET_MIN = 4
 
@@ -294,7 +296,9 @@ def _opt_in(home: Path, readme: str) -> None:
     if named:
         config = home / ".config/rudnik/config.toml"
         config.parent.mkdir(parents=True, exist_ok=True)
-        text = "".join(f"[seats.{seat}]\nuse = true\n" for seat in dict.fromkeys(named))
+        text = OPTED + "".join(
+            f"[seats.{seat}]\nuse = true\n" for seat in dict.fromkeys(named)
+        )
         _ = config.write_text(text, encoding="utf-8")
         config.chmod(0o600)
 
```

A new file `tests/grants/297-the-rehearsals-config-says-whose-yes-it-holds.txt`, one line:
`tools +4 the rehearsal's staged config.toml says the yes in it is the owner's`. tests/test_module_budget.py does not change.

## Acceptance
- [x] `uv run pytest tests/test_rehearse.py` passes (2 walks). `test_rehearse_uses_only_the_readme_on_three_fresh_systems` fails
      with main's tools/rehearse_stage.py: the staged config.toml `[seats.deepseek]\nuse = true\n` does not start with the line.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes.
- [x] `uv run pytest tests/test_module_budget.py` passes in the sandbox: the grant file covers the tools/ +4. The whole `just check`
      in the gate image is the driver's run after the build, not this box (a trial of this change with spec 296 on main at
      38f108c3 gave 486 passed).

## Inputs
- what: the rehearsal's staging and its walk
- from: the tree

## Files
- tools/rehearse_stage.py
- tests/test_rehearse.py
- tests/grants/297-the-rehearsals-config-says-whose-yes-it-holds.txt

## Depends on
-

## Size
tools/ +4 lines (the constant, its why-comment, and `_opt_in` prefixing it). Tests +4.

## Out of scope
- How the kit reads `use`: route, quota door and init already honour it. No product change.
- README.md: its "off until the owner opts in" is right. Only the rehearsal opts in, for the owner, on purpose.
- The second staged case (a kimi key in keys.env) compares the parsed table only, and stays as it is.
