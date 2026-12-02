# Release 0.3.0: pyproject.toml says 0.3.0 and CHANGELOG.md says what it brings

## What
Since v0.2.2 (spec 304), main landed seats read before they are tried (311, 312, 318, 319, 343, 344, 347, 348),
every analyser in a sandbox and new ones (309, 310, 324, 325, 339, 353, 354), releases proved by their own tests and put back
(314, 316, 341, 342, 345, 349), the board's names, service worker, `rudnik answer` and `rudnik health` (313, 322, 323, 330), Web Push (364, 365),
fault specs (320, 321, 350), upkeep (317, 328, 329, 331, 333, 335, 336) and fixes (315, 334, 337, 340, 351, 362). These are new
features, so the version is a minor one. `tools/release.py` publishes `v<version>` from pyproject.toml, and the update plug-in
prints the tag's CHANGELOG.md section (`rudnik_update._notes`). This spec makes the version 0.3.0 and writes its section, so the
next `tools/release.py --words FILE`, run on this spec's own `Land`, cuts v0.3.0. A release that bumps only pyproject.toml fails
`test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`, which pins the version and the whole CHANGELOG.md: the three
files change together.

1. pyproject.toml: `version = "0.2.2"` becomes `version = "0.3.0"` (the kit's own; the plug-ins' pyproject.toml files keep theirs).
2. CHANGELOG.md: the 0.3.0 section, above 0.2.2's unchanged one.
3. tests/test_update_switch.py, `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section`: the section as `MINOR`, pinned
   at 0.3.0, and `_notes` read for v0.3.0 as well; 0.2.2's, 0.2.1's, 0.2.0's and 0.1.0's sections stay pinned unchanged. The
   whole-file comparison becomes one f-string (ruff format would otherwise split the sum over ten lines).

## Acceptance
- [x] `uv run pytest tests/test_update_switch.py` passes; `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` fails
      with main's pyproject.toml and CHANGELOG.md (`'0.2.2\n' == '0.3.0\n'`).
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints `0.3.0`;
      `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py
      CHANGELOG.md` passes. (Trial on main 31214513: tests/test_update_switch.py and tests/test_readme.py 6 passed.)
- [ ] `just check` is green.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
- 354-the-analysers-block-a-live-secret-and-note-copied-code
- 364-alerts-reach-the-phone-by-web-push

## Size
pyproject.toml one line, CHANGELOG.md +24, tests +31 -6. No code.

## Out of scope
- Cutting the release: `tools/release.py --words FILE` after this spec's Land, by the owner's release session.
- The plug-ins' versions.

## Exactly
Against main 31214513, no index lines: apply it by content.
```diff
diff --git i/CHANGELOG.md w/CHANGELOG.md
--- i/CHANGELOG.md
+++ w/CHANGELOG.md
@@ -1,5 +1,29 @@
 # Changelog
 
+## 0.3.0 — 2 Dec 2026
+
+- Seats are read before they are tried: a Claude seat from its rate-limit headers first, a Codex seat is held until it is
+  read, Kimi is the Kimi Code plan, a seat read as spent is paused until its window resets, one is tried only with its
+  reserve left, and a 429 holds its seat until its Retry-After; `rudnik doctor` pauses a spent seat and passes its line.
+- Every analyser runs in a sandbox, none over the branch's tree on the host, its pinned downloads too; new are actionlint,
+  hadolint, biome, sqlfluff, squawk and trivy, notes on import cycles, dead code and complexity, a block on a live secret and
+  a note on copied code; semgrep's registry rules are gone.
+- Releases: a release is proved only when its own tests pass in the sandbox, a switched kit whose loop faults within the
+  hour is put back, `rudnik update --back` puts the last release back by hand, `rudnik update --again <tag>` takes a tag out
+  of rejected, a release whose doctor misses only seats waits rather than being rejected, and each kit it installs restarts
+  a running board.
+- The board answers the names `[board] names` lists, serves a service worker and keeps a phone's push subscription;
+  `rudnik answer` answers the planner's question and `rudnik health` says whether each box is fit to build.
+- Each alert also reaches the phone by standard Web Push: the board page's **phone alerts** button subscribes, the kit
+  makes its VAPID key on first need, and ntfy still goes alongside; the board plug-in installs `cryptography` for it.
+- A kit stop becomes a fault spec the fleet can take, one for each known fault, and a full box still takes one.
+- Upkeep: the daily tidy takes dead mount links, the kit's day-old temporary trees and the night's and analysers' temps, and
+  shows what it cannot remove; the tools that update themselves are upgraded once a day; `rudnik service` keeps the local
+  seat's ollama running; `./install.sh --join` turns lingering on before it installs the service.
+- Fixes: a cut waits on an open spec's file only when it needs that spec; a hand-written spec's bare file lines keep two
+  builds apart; a local reviewer's finding blocks only when its verifier confirms it; `just check` sizes its workers by the
+  cgroup's CPU limit; a push refuses an open rebase, and a landing removes a read-only cache; the default image has ps.
+
 ## 0.2.2 — 27 Nov 2026
 
 - `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
diff --git i/pyproject.toml w/pyproject.toml
--- i/pyproject.toml
+++ w/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "rudnik"
-version = "0.2.2"
+version = "0.3.0"
 description = "A seat-aware runtime that turns a plan into landed features with the model seats a developer already has."
 readme = "README.md"
 license = "MIT"
diff --git i/tests/test_update_switch.py w/tests/test_update_switch.py
--- i/tests/test_update_switch.py
+++ w/tests/test_update_switch.py
@@ -324,6 +324,31 @@ def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
     assert privacy.returncode == 0, privacy.stdout + privacy.stderr
 
 
+MINOR = """## 0.3.0 — 2 Dec 2026
+
+- Seats are read before they are tried: a Claude seat from its rate-limit headers first, a Codex seat is held until it is
+  read, Kimi is the Kimi Code plan, a seat read as spent is paused until its window resets, one is tried only with its
+  reserve left, and a 429 holds its seat until its Retry-After; `rudnik doctor` pauses a spent seat and passes its line.
+- Every analyser runs in a sandbox, none over the branch's tree on the host, its pinned downloads too; new are actionlint,
+  hadolint, biome, sqlfluff, squawk and trivy, notes on import cycles, dead code and complexity, a block on a live secret and
+  a note on copied code; semgrep's registry rules are gone.
+- Releases: a release is proved only when its own tests pass in the sandbox, a switched kit whose loop faults within the
+  hour is put back, `rudnik update --back` puts the last release back by hand, `rudnik update --again <tag>` takes a tag out
+  of rejected, a release whose doctor misses only seats waits rather than being rejected, and each kit it installs restarts
+  a running board.
+- The board answers the names `[board] names` lists, serves a service worker and keeps a phone's push subscription;
+  `rudnik answer` answers the planner's question and `rudnik health` says whether each box is fit to build.
+- Each alert also reaches the phone by standard Web Push: the board page's **phone alerts** button subscribes, the kit
+  makes its VAPID key on first need, and ntfy still goes alongside; the board plug-in installs `cryptography` for it.
+- A kit stop becomes a fault spec the fleet can take, one for each known fault, and a full box still takes one.
+- Upkeep: the daily tidy takes dead mount links, the kit's day-old temporary trees and the night's and analysers' temps, and
+  shows what it cannot remove; the tools that update themselves are upgraded once a day; `rudnik service` keeps the local
+  seat's ollama running; `./install.sh --join` turns lingering on before it installs the service.
+- Fixes: a cut waits on an open spec's file only when it needs that spec; a hand-written spec's bare file lines keep two
+  builds apart; a local reviewer's finding blocks only when its verifier confirms it; `just check` sizes its workers by the
+  cgroup's CPU limit; a push refuses an open rebase, and a landing removes a read-only cache; the default image has ps.
+"""
+
 NEXT = """## 0.2.2 — 27 Nov 2026
 
 - `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
@@ -382,7 +407,8 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
     """Spec 293: the kit's pyproject.toml says 0.2.0, CHANGELOG.md opens on its section above 0.1.0's unchanged one, the
     update plug-in installed as `uv tool install --with plugins/update` would reads the nine bullets' lines for v0.2.0, and
     tools/privacy.py passes CHANGELOG.md. Spec 295: the kit says 0.2.1, whose section opens CHANGELOG.md above 0.2.0's unchanged one.
-    Spec 304: the kit says 0.2.2, whose section opens CHANGELOG.md above 0.2.1's unchanged one."""
+    Spec 304: the kit says 0.2.2, whose section opens CHANGELOG.md above 0.2.1's unchanged one. Spec 364: the kit says 0.3.0,
+    whose section opens CHANGELOG.md above 0.2.2's unchanged one."""
     version = subprocess.run(
         [
             sys.executable,
@@ -395,17 +421,18 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
         timeout=50,
         check=True,
     ).stdout
-    assert version == "0.2.2\n", version
+    assert version == "0.3.0\n", version
 
     changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
-    assert changelog.splitlines()[2] == "## 0.2.2 — 27 Nov 2026", changelog
+    assert changelog.splitlines()[2] == "## 0.3.0 — 2 Dec 2026", changelog
     assert (
-        changelog
-        == "# Changelog\n\n" + NEXT + "\n" + PATCH + "\n" + RELEASE + "\n" + FIRST
+        changelog == f"# Changelog\n\n{MINOR}\n{NEXT}\n{PATCH}\n{RELEASE}\n{FIRST}"
     ), changelog
 
     update = importlib.import_module(kit.plugin("update", tmp_path, monkeypatch))
     monkeypatch.chdir(ROOT)
+    minor = [line for line in MINOR.splitlines()[1:] if line.strip()]
+    assert update._notes(Path("."), "v0.3.0") == minor
     nexts = [line for line in NEXT.splitlines()[1:] if line.strip()]
     assert update._notes(Path("."), "v0.2.2") == nexts
     patch = [line for line in PATCH.splitlines()[1:] if line.strip()]
```
