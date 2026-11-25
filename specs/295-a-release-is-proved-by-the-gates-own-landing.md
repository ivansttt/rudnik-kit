# A release is proved by the gate's own landing, not a GitHub check run, and the kit says 0.2.1

## What
`tools/release.py` refuses to publish unless GitHub's check run `check` on HEAD succeeded (`gh api .../check-runs`). GitHub
Actions is off on this repository and stays off (its failure mails), so no release can be cut: v0.2.0 lacks spec 294's fix of the
clone's ref-lock race. After this change the release's proof is the gate's own verdict: HEAD must be a landing, a two-parent
commit whose message starts `Land <spec>`, a blank line, `Tested-On: <sha>` with that sha its first parent, and whose
specs/ORDER.md holds the row `<spec> landed <its second parent's first 12 hex digits>`. The board writes exactly that commit only
after the branch's `just check` in the gate container was green and the units main gained were retested on the merge. No `gh` is
called. Anything else is refused with one line: `release: HEAD <sha12> is not a landing the gate passed`, or
`release: ORDER.md does not say <spec> landed`. The comment above the check says why, with the date.

The same change makes the kit's version 0.2.1 with its CHANGELOG.md section, so this spec's own landing is the commit
`tools/release.py --words FILE` cuts as v0.2.1. Two test files whose import blocks the gate image's ruff 0.16.10 refuses
(`ruff check` I001 in tests/test_red_judge.py and tests/test_update_trial.py, red on main, which turns
`test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout` red whenever pyproject.toml changes) are
fixed as `ruff check --fix` writes them.

Apply exactly this diff (paths from the repository root):
```
--- CHANGELOG.md
+++ CHANGELOG.md
@@ -1,5 +1,11 @@
 # Changelog
 
+## 0.2.1 — 25 Nov 2026
+
+- Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
+  fetches, pushes and ref updates there now wait for the clone's lock.
+- A release is proved by the gate's own landing of its commit (`Land <spec>`), not by a GitHub check run.
+
 ## 0.2.0 — 23 Nov 2026
 
 - A second family without a second subscription: a model server on your own machine (ollama, llama.cpp, vLLM) is a seat and
--- pyproject.toml
+++ pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "rudnik"
-version = "0.2.0"
+version = "0.2.1"
 description = "A seat-aware runtime that turns a plan into landed features with the model seats a developer already has."
 readme = "README.md"
 license = "MIT"
--- tests/test_red_judge.py
+++ tests/test_red_judge.py
@@ -15,7 +15,13 @@ for path in (HERE, ROOT):
     if str(path) not in sys.path:
         sys.path.insert(0, str(path))
 
-from test_loop import CLEAN, JUSTFILE, _end_ours, _script, _until  # pyright: ignore[reportPrivateUsage]
+from test_loop import (  # pyright: ignore[reportPrivateUsage]
+    CLEAN,
+    JUSTFILE,
+    _end_ours,
+    _script,
+    _until,
+)
 from test_stops import _commit, _spec, _Walk  # pyright: ignore[reportPrivateUsage]
 
 from rudnik import conf, order
--- tests/test_release.py
+++ tests/test_release.py
@@ -1,4 +1,5 @@
-"""The release (spec 199): one clean commit on the release repository and `v<version>` on both remotes.
+"""The release (spec 199): one clean commit on the release repository and `v<version>` on both remotes; its proof (spec 295) is
+the gate's own landing, `Land <spec>`, not a GitHub check run.
 
 Every private string is joined from parts, so this file passes tools/privacy.py.
 """
@@ -47,11 +48,27 @@ def _release(env: dict[str, str], src: Path, words: Path) -> tuple[int, str]:
     return done.returncode, done.stdout + done.stderr
 
 
+def _land(env: dict[str, str], src: Path, spec: str, row: bool = True) -> str:
+    """HEAD's commit as the board lands it: `Land <spec>` merging it onto its parent, ORDER.md naming it landed (unless not row)."""
+    main, head = _git(env, src, "rev-parse", "HEAD^", "HEAD").split()
+    order = src / "specs" / "ORDER.md"
+    order.parent.mkdir(exist_ok=True)
+    rows = order.read_text(encoding="utf-8") if order.is_file() else ""
+    _ = order.write_text(rows + f"{spec} landed {head[:12]}\n" * row, encoding="utf-8")
+    _git(env, src, "add", "specs/ORDER.md")
+    tree = _git(env, src, "write-tree")
+    text = f"Land {spec}\n\nTested-On: {main}\nTests: the whole suite"
+    land = _git(env, src, "commit-tree", tree, "-p", main, "-p", head, "-m", text)
+    _git(env, src, "reset", "-q", "--hard", land)
+    _git(env, src, "push", "-q", "origin", "main")
+    return land
+
+
 def _bump(env: dict[str, str], src: Path, version: str, base: str) -> None:
     text = re.sub(r'(?m)^version = ".*"$', f'version = "{version}"', base)
     (src / "pyproject.toml").write_text(text, encoding="utf-8")
     _git(env, src, "commit", "-q", "-am", f"bump to {version}")
-    _git(env, src, "push", "-q", "origin", "main")
+    _ = _land(env, src, f"9-bump-{version}")
 
 
 def _refused(
@@ -91,20 +108,9 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
         f'[url "{release}"]\n\tinsteadOf = {KIT}\n[url "{origin}"]\n\tinsteadOf = {CORE}\n',
         encoding="utf-8",
     )
-    # A stub gh: any path answers the check run `check` with the conclusion in tmp/conclusion.
-    conclusion = tmp_path / "conclusion"
-    conclusion.write_text("success\n", encoding="utf-8")
-    calls = tmp_path / "gh.calls"
-    gh = tmp_path / "bin" / "gh"
-    gh.write_text(
-        "#!/bin/sh\n"
-        f"printf '%s\\n' \"$*\" >> '{calls}'\n"
-        f"c=$(cat '{conclusion}')\n"
-        'case " $* " in *" --jq "*|*" --jq="*|*" -q "*) echo "$c"; exit 0;; esac\n'
-        'printf \'{"total_count":1,"check_runs":[{"name":"check","status":"completed","conclusion":"%s"}]}\\n\' "$c"\n',
-        encoding="utf-8",
-    )
-    gh.chmod(0o755)
+    # No gh on PATH: the proof is the gate's landing, read from git alone.
+    (tmp_path / "bin" / "gh").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
+    (tmp_path / "bin" / "gh").chmod(0o755)
 
     # 1. A source repository: two commits by a personal address, an archive/x tag, a box's claim rows in ORDER.md.
     box = _j("rov", "ka-07")
@@ -131,6 +137,8 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
     _git(env, src, "commit", "-q", "-m", "second")
     _git(env, src, "remote", "add", "origin", CORE)
     _git(env, src, "push", "-q", "origin", "main", "archive/x")
+    second = _git(env, src, "rev-parse", "HEAD")
+    _ = _land(env, src, "008-b")
     history = _git(env, src, "rev-list", "HEAD").split()
     head = history[0]
 
@@ -151,7 +159,8 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
         r for r in ours if not r.endswith("specs/ORDER.md")
     ]
     shipped = _git(env, release, "show", f"{first}:specs/ORDER.md") + "\n"
-    assert shipped == "next 9\n007-a ready\n006-c landed 4a30e38ebcd1\n", shipped
+    landed = f"006-c landed 4a30e38ebcd1\n008-b landed {second[:12]}\n"
+    assert shipped == "next 9\n007-a ready\n" + landed, shipped
     assert _git(env, origin, "rev-parse", "v0.1.0^{commit}") == head
     for sha in history:
         assert (
@@ -186,20 +195,41 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
     # 3. The same version again is refused, naming the tag; 6. the release repository is unchanged.
     _refused(env, src, words, release, "v0.1.1")
 
-    # 4. A check run that failed on HEAD is refused, naming it.
+    # 4. A HEAD the gate did not land is refused, naming it: a commit pushed by hand, a `Land` whose ORDER.md lacks its row,
+    # a `Land` whose Tested-On is not its first parent.
     _bump(env, src, "0.1.2", base)
-    conclusion.write_text("failure\n", encoding="utf-8")
-    _refused(env, src, words, release, "check")
-    sha = _git(env, src, "rev-parse", "HEAD")
-    asked = calls.read_text(encoding="utf-8")
-    assert f"repos/ivansttt/rudnik-core/commits/{sha}/check-runs" in asked, asked
+    (src / "hand.md").write_text("# by hand\n", encoding="utf-8")
+    _git(env, src, "add", "hand.md")
+    _git(env, src, "commit", "-q", "-m", "Land 010-hand")
+    _git(env, src, "push", "-q", "origin", "main")
+    _refused(env, src, words, release, "not a landing the gate passed")
+    _ = _land(env, src, "011-rowless", row=False)
+    _refused(env, src, words, release, "ORDER.md", "011-rowless")
+    (src / "hand.md").write_text("# by hand again\n", encoding="utf-8")
+    _git(env, src, "commit", "-q", "-am", "again")
+    land = _land(env, src, "012-mistested")
+    text = f"Land 012-mistested\n\nTested-On: {land}\n"
+    forged = _git(
+        env,
+        src,
+        "commit-tree",
+        "HEAD^{tree}",
+        "-p",
+        "HEAD^",
+        "-p",
+        "HEAD^2",
+        "-m",
+        text,
+    )
+    _git(env, src, "reset", "-q", "--hard", forged)
+    _git(env, src, "push", "-q", "-f", "origin", "main")
+    _refused(env, src, words, release, "not a landing the gate passed")
 
     # 5. A private word in a tracked file is refused by file and line, never the word; ORDER.md's claim rows are no hit.
-    conclusion.write_text("success\n", encoding="utf-8")
     (src / "notes.md").write_text(f"# notes\nsee {word} here\n", encoding="utf-8")
     _git(env, src, "add", "notes.md")
     _git(env, src, "commit", "-q", "-m", "notes")
-    _git(env, src, "push", "-q", "origin", "main")
+    _ = _land(env, src, "013-notes")
     refs = _git(env, release, "for-each-ref")
     code, out = _release(env, src, words)
     assert code == 1 and "notes.md:2" in out, out
@@ -222,9 +252,6 @@ def _world(
         + gitconfig,
         encoding="utf-8",
     )
-    gh = tmp_path / "bin" / "gh"
-    gh.write_text("#!/bin/sh\necho success\n", encoding="utf-8")
-    gh.chmod(0o755)
     words = tmp_path / "words"
     words.write_text(_j("braz", "dica") + "\n", encoding="utf-8")
     src = tmp_path / "src"
@@ -255,7 +282,7 @@ def test_a_release_carries_every_tracked_file_whatever_the_ignore_rules(
     (src / ".gitignore").write_text("tools/\n", encoding="utf-8")
     _git(env, src, "add", ".gitignore")
     _git(env, src, "commit", "-q", "-m", "ignore")
-    _git(env, src, "push", "-q", "origin", "main")
+    _ = _land(env, src, "010-ignore")
 
     code, out = _release(env, src, words)
     assert code == 0, out
--- tests/test_update_switch.py
+++ tests/test_update_switch.py
@@ -324,6 +324,13 @@ def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
     assert privacy.returncode == 0, privacy.stdout + privacy.stderr
 
 
+PATCH = """## 0.2.1 — 25 Nov 2026
+
+- Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
+  fetches, pushes and ref updates there now wait for the clone's lock.
+- A release is proved by the gate's own landing of its commit (`Land <spec>`), not by a GitHub check run.
+"""
+
 RELEASE = """## 0.2.0 — 23 Nov 2026
 
 - A second family without a second subscription: a model server on your own machine (ollama, llama.cpp, vLLM) is a seat and
@@ -365,7 +372,7 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
 ) -> None:
     """Spec 293: the kit's pyproject.toml says 0.2.0, CHANGELOG.md opens on its section above 0.1.0's unchanged one, the
     update plug-in installed as `uv tool install --with plugins/update` would reads the nine bullets' lines for v0.2.0, and
-    tools/privacy.py passes CHANGELOG.md."""
+    tools/privacy.py passes CHANGELOG.md. Spec 295: the kit says 0.2.1, whose section opens CHANGELOG.md above 0.2.0's unchanged one."""
     version = subprocess.run(
         [
             sys.executable,
@@ -378,14 +385,18 @@ def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
         timeout=50,
         check=True,
     ).stdout
-    assert version == "0.2.0\n", version
+    assert version == "0.2.1\n", version
 
     changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
-    assert changelog.splitlines()[2] == "## 0.2.0 — 23 Nov 2026", changelog
-    assert changelog == "# Changelog\n\n" + RELEASE + "\n" + FIRST, changelog
+    assert changelog.splitlines()[2] == "## 0.2.1 — 25 Nov 2026", changelog
+    assert changelog == "# Changelog\n\n" + PATCH + "\n" + RELEASE + "\n" + FIRST, (
+        changelog
+    )
 
     update = importlib.import_module(kit.plugin("update", tmp_path, monkeypatch))
     monkeypatch.chdir(ROOT)
+    patch = [line for line in PATCH.splitlines()[1:] if line.strip()]
+    assert update._notes(Path("."), "v0.2.1") == patch
     notes: list[str] = update._notes(Path("."), "v0.2.0")
     bullets = [line for line in RELEASE.splitlines()[1:] if line.strip()]
     assert notes == bullets, notes
--- tests/test_update_trial.py
+++ tests/test_update_trial.py
@@ -20,7 +20,10 @@ if str(HERE) not in sys.path:
     sys.path.insert(0, str(HERE))
 
 import kit  # pyright: ignore[reportImplicitRelativeImport]
-from test_update_release import PROVED, Box  # pyright: ignore[reportImplicitRelativeImport]
+from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
+    PROVED,
+    Box,
+)
 
 from rudnik import cli, loop
 
--- tools/release.py
+++ tools/release.py
@@ -12,10 +12,9 @@ from pathlib import Path
 PRIVACY = Path(__file__).resolve().parent / "privacy.py"
 WHO = {"NAME": "ivansttt", "EMAIL": "299481760+ivansttt@users.noreply.github.com"}
 OWNER = {f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in WHO.items()}
-GITHUB = re.compile(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$")
 READ_ROW = re.compile(r"(?m)^read-.*\n?")
 CLAIM_ROW = re.compile(r"(?m)^(\S+) \S+ building$")
-CHECK = '.check_runs[] | select(.name == "check") | .conclusion'
+LAND = re.compile(r"Land (\S+)\n\nTested-On: ([0-9a-f]{40})\n")
 
 
 def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
@@ -35,17 +34,21 @@ def _out(cwd: Path, *args: str) -> str:
 
 
 def _source(src: Path) -> tuple[str, str]:
-    """HEAD checked (origin's main, clean, its check run green); the tag and the release repository."""
+    """HEAD checked (origin's main, clean, a landing the gate passed); the tag and the release repository."""
     head = _out(src, "git", "rev-parse", "HEAD")
     if _out(src, "git", "ls-remote", "origin", "refs/heads/main")[:40] != head:
         raise SystemExit(f"release: HEAD {head[:12]} is not origin's main")
     if _out(src, "git", "status", "--porcelain", "--untracked-files=normal"):
         raise SystemExit("release: the tree is dirty")
-    origin = _out(src, "git", "config", "--get", "remote.origin.url")
-    found = GITHUB.search(origin) or sys.exit("release: origin is not on GitHub")
-    api = f"repos/{found[1]}/{found[2]}/commits/{head}/check-runs"
-    if _out(src, "gh", "api", api, "--jq", CHECK).split()[:1] != ["success"]:
-        raise SystemExit("release: the check run `check` on HEAD did not succeed")
+    # Since 25 Nov 2026 GitHub Actions stays off here (its failure mails), so a release's proof is the gate's own green
+    # `just check`: HEAD is a `Land <spec>` merge of a gated branch onto its `Tested-On` main, and ORDER.md says it landed.
+    parents = _out(src, "git", "rev-parse", "HEAD^@").split()
+    found = LAND.match(_out(src, "git", "log", "-1", "--format=%B", "HEAD") + "\n")
+    order = _run(src, "git", "show", "HEAD:specs/ORDER.md").stdout.splitlines()
+    if not (found and parents[:1] == [found[2]] and len(parents) == 2):
+        raise SystemExit(f"release: HEAD {head[:12]} is not a landing the gate passed")
+    if f"{found[1]} landed {parents[1][:12]}" not in order:
+        raise SystemExit(f"release: ORDER.md does not say {found[1]} landed")
     meta = tomllib.loads((src / "pyproject.toml").read_text(encoding="utf-8"))
     return f"v{meta['project']['version']}", meta["project"]["urls"]["Repository"]
 
```

A new file `tests/grants/295-a-release-is-proved-by-the-gates-own-landing.txt`, one line:
`tools +3 a release is proved by the landing the gate passed, not a GitHub check run`. tests/test_module_budget.py does not change.

## Acceptance
- [x] `uv run pytest tests/test_release.py` passes (3 walks), and all three fail with main's tools/release.py (it calls the stub
      `gh`, which exits 1).
- [x] `test_the_kit_says_0_2_0_and_update_prints_its_changelog_section` passes: pyproject.toml says 0.2.1 and
      `update._notes(Path("."), "v0.2.1")` returns the two bullets' lines.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py` passes.
- [x] `just check` passes in the gate image with no network (trial of exactly this change on main at 5d2d63d5: 486 passed).
- [x] On main at 5d2d63d5 (`Land 294-the-order-waits-for-the-clones-lock`) the new `_source` accepts HEAD and returns
      `('v0.2.0', <the release repository>)`.

## Inputs
- what: this repository's release tool, its version and its changelog
- from: the tree

## Files
- tools/release.py
- tests/test_release.py
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py
- tests/test_red_judge.py
- tests/test_update_trial.py
- tests/grants/295-a-release-is-proved-by-the-gates-own-landing.txt

## Depends on
-

## Size
tools/ +3 lines (release.py: the gh call and its two patterns go, the landing check comes). Tests +60.

## Out of scope
- Running tools/release.py and the release repository itself: done by hand after this lands.
- `.github/workflows/check.yml` stays as it is, and the workflow stays disabled on GitHub.
- A landing proves the branch's whole check and a retest of what main gained, not a whole-suite run on the merge itself.
