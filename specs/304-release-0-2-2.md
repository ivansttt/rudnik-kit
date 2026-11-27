# Release 0.2.2: pyproject.toml says 0.2.2 and CHANGELOG.md says what it brings

## What
Since v0.2.1 (spec 295), main landed 296 and 297 (release and rehearsal tooling), 298 and 300 (`rudnik push` in a clone finds its
project), 299 (the README's three false lines), and 301 to 303 (the ready bar's last step, the suite on SELinux, the analysers on
Ubuntu and Fedora). `tools/release.py` publishes `v<version>` from pyproject.toml, and the update plug-in prints the tag's
CHANGELOG.md section (`rudnik_update._notes`). This spec makes the version 0.2.2 and writes its section, so the next
`tools/release.py --words FILE`, run on this spec's own `Land`, cuts v0.2.2.

1. pyproject.toml: `version = "0.2.1"` becomes `version = "0.2.2"` (the kit's own; the plug-ins' pyproject.toml files keep theirs).
2. CHANGELOG.md: the 0.2.2 section, above 0.2.1's unchanged one.
3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`: the section as `NEXT`, pinned
   at 0.2.2, and `_notes` read for v0.2.2 as well; 0.2.1's, 0.2.0's and 0.1.0's sections stay pinned unchanged.

Apply exactly this diff (paths from the repository root, against main 4a4e966b; it carries no index lines, so apply it by content):
```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -1,5 +1,13 @@
 # Changelog
 
+## 0.2.2 — 27 Nov 2026
+
+- `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
+- The README says what `rudnik add` and `rudnik push` push to your `main`, that only the `plugins/analysers` plug-in runs the
+  analysers, and how to get them on Ubuntu and Fedora as well as Arch; Developing names Ubuntu's `python3-venv`.
+- The suite passes on a host with SELinux on, such as a stock Fedora.
+- The ready bar's last step goes public by the release repository, which ships the tree whole.
+
 ## 0.2.1 — 25 Nov 2026
 
 - Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
diff --git a/pyproject.toml b/pyproject.toml
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "rudnik"
-version = "0.2.1"
+version = "0.2.2"
 description = "A seat-aware runtime that turns a plan into landed features with the model seats a developer already has."
 readme = "README.md"
 license = "MIT"
diff --git a/tests/test_update_switch.py b/tests/test_update_switch.py
--- a/tests/test_update_switch.py
+++ b/tests/test_update_switch.py
@@ -324,6 +324,15 @@ def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
     assert privacy.returncode == 0, privacy.stdout + privacy.stderr
 
 
+NEXT = """## 0.2.2 — 27 Nov 2026
+
+- `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
+- The README says what `rudnik add` and `rudnik push` push to your `main`, that only the `plugins/analysers` plug-in runs the
+  analysers, and how to get them on Ubuntu and Fedora as well as Arch; Developing names Ubuntu's `python3-venv`.
+- The suite passes on a host with SELinux on, such as a stock Fedora.
+- The ready bar's last step goes public by the release repository, which ships the tree whole.
+"""
+
 PATCH = """## 0.2.1 — 25 Nov 2026
 
 - Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
@@ -372,7 +381,8 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
 ) -> None:
     """Spec 293: the kit's pyproject.toml says 0.2.0, CHANGELOG.md opens on its section above 0.1.0's unchanged one, the
     update plug-in installed as `uv tool install --with plugins/update` would reads the nine bullets' lines for v0.2.0, and
-    tools/privacy.py passes CHANGELOG.md. Spec 295: the kit says 0.2.1, whose section opens CHANGELOG.md above 0.2.0's unchanged one."""
+    tools/privacy.py passes CHANGELOG.md. Spec 295: the kit says 0.2.1, whose section opens CHANGELOG.md above 0.2.0's unchanged one.
+    Spec 304: the kit says 0.2.2, whose section opens CHANGELOG.md above 0.2.1's unchanged one."""
     version = subprocess.run(
         [
             sys.executable,
@@ -385,16 +395,19 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
         timeout=50,
         check=True,
     ).stdout
-    assert version == "0.2.1\n", version
+    assert version == "0.2.2\n", version
 
     changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
-    assert changelog.splitlines()[2] == "## 0.2.1 — 25 Nov 2026", changelog
-    assert changelog == "# Changelog\n\n" + PATCH + "\n" + RELEASE + "\n" + FIRST, (
+    assert changelog.splitlines()[2] == "## 0.2.2 — 27 Nov 2026", changelog
+    assert (
         changelog
-    )
+        == "# Changelog\n\n" + NEXT + "\n" + PATCH + "\n" + RELEASE + "\n" + FIRST
+    ), changelog
 
     update = importlib.import_module(kit.plugin("update", tmp_path, monkeypatch))
     monkeypatch.chdir(ROOT)
+    nexts = [line for line in NEXT.splitlines()[1:] if line.strip()]
+    assert update._notes(Path("."), "v0.2.2") == nexts
     patch = [line for line in PATCH.splitlines()[1:] if line.strip()]
     assert update._notes(Path("."), "v0.2.1") == patch
     notes: list[str] = update._notes(Path("."), "v0.2.0")
```

## Acceptance
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints `0.2.2`.
- [x] `uv run pytest tests/test_update_switch.py` passes; `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` fails
      with main's pyproject.toml and CHANGELOG.md (`'0.2.1\n' == '0.2.2\n'`).
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py
      CHANGELOG.md` passes. (Trial with specs 301 to 303 beside it on main 4a4e966b: 493 passed in localhost/agent-base:pinned.)

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 301-the-ready-bars-last-step-goes-public-by-the-release-repository
- 302-the-suite-passes-on-a-host-with-selinux-on
- 303-the-readme-gets-the-analysers-on-ubuntu-and-fedora

## Size
pyproject.toml one line, CHANGELOG.md +8, tests +18. No code.

## Out of scope
- Cutting the release: `tools/release.py --words FILE` after this spec's Land, by the owner's release session.
- The plug-ins' versions.
