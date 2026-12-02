# 346 — each alert also reaches the phone by Web Push

## What
Web Push needs `cryptography` (AES-GCM, ECDH, ECDSA, HKDF; never hand-rolled), and the kit's gate cannot import it: the
gate runs `setup` from origin/main's `.rudnik.toml` (rudnik/project.py `settings`: a builder cannot change the check that
judges it), and that line installs only `-e . pytest pytest-xdist ruff`, while the core keeps `dependencies = []`
(docs/design/product.md: standard library only). So a branch that imports `cryptography` is red in the gate whatever it
changes.

After this spec:
- `.rudnik.toml`'s `setup` installs `cryptography` too, so every later gate on this kit, and the update plug-in's release
  check (spec 341) in its gate sandbox, can import it.
- pyproject.toml's dev group gains `cryptography>=42`, since tests load plug-ins from their folders (tests/kit.py
  `plugin`) and not by installing them; the core keeps `dependencies = []`.
- tests/test_readme.py's dev group check names `cryptography` among the dev tools and checks that `.rudnik.toml`'s
  `setup` installs it.

The sending itself (webpush.py, the board's VAPID key and **phone alerts** button, alerts' hand-off) lands after this, in
364-alerts-reach-the-phone-by-web-push, whose gate then reads this `setup` from main.

## Acceptance
- [ ] tests/test_readme.py's `test_every_command_the_readme_shows_is_one_the_kit_has`: the dev group's tools it requires
  include `cryptography`, and the `setup` of the `.rudnik.toml` at the repository's root, read with `tomllib`, has
  `cryptography` as one of its words. It fails at the base (the dev group lacks `cryptography`).
- [ ] tests/test_readme.py, tests/test_update*.py and tests/test_spec*.py pass.
- [ ] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the kit's own pyproject.toml and .rudnik.toml.

## Files
- .rudnik.toml
- pyproject.toml
- tests/test_readme.py

## Depends on

## Out of scope
- Any import of `cryptography` under rudnik/ or plugins/: the sending is 364-alerts-reach-the-phone-by-web-push.
- `cryptography` in the core's `dependencies`: the core stays standard library only.

## Exactly
```diff
diff --git c/.rudnik.toml i/.rudnik.toml
--- c/.rudnik.toml
+++ i/.rudnik.toml
@@ -1,4 +1,4 @@
 # How the kit is checked, as the gate checks a project: the update plug-in runs these on each release's own tree, setup
 # with the network in a setup sandbox and check without in a gate sandbox, before it proves the release (spec 341).
-setup = "python3 -m pip install -q -e . pytest pytest-xdist ruff"
+setup = "python3 -m pip install -q -e . pytest pytest-xdist ruff cryptography"
 check = "just check"
diff --git c/pyproject.toml i/pyproject.toml
--- c/pyproject.toml
+++ i/pyproject.toml
@@ -23,7 +23,7 @@ Repository = "https://github.com/ivansttt/rudnik-kit"
 Issues = "https://github.com/ivansttt/rudnik-kit/issues"
 
 [dependency-groups]
-dev = ["pytest", "pytest-xdist", "ruff", "rust-just"]
+dev = ["pytest", "pytest-xdist", "ruff", "rust-just", "cryptography>=42"]  # the board plug-in's Web Push (spec 346)
 
 [project.scripts]
 rudnik = "rudnik.cli:main"
diff --git c/tests/test_readme.py i/tests/test_readme.py
--- c/tests/test_readme.py
+++ i/tests/test_readme.py
@@
     # Those tools are the dev group, and every push and pull request runs the same two lines.
     dev = pyproject.get("dependency-groups", {}).get("dev", [])
@@
-    tools = {"pytest", "pytest-xdist", "ruff", "rust-just"}
+    # cryptography too, for the board plug-in's Web Push, and the kit's own gate installs it in its setup (spec 346).
+    tools = {"pytest", "pytest-xdist", "ruff", "rust-just", "cryptography"}
     assert tools <= named, (
         f"pyproject.toml's dependency-groups.dev lacks {sorted(tools - named)}: {dev}"
     )
+    kit = tomllib.loads((ROOT / ".rudnik.toml").read_text(encoding="utf-8"))
+    assert "cryptography" in str(kit.get("setup", "")).split(), kit
```
