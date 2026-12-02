# 341 — a release is proved only when its own tests pass in the sandbox

## What
The update plug-in (plugins/update; specs 112, 115, 273, 275, 314 and 316) proves the newest origin release before the
loop switches to it. Today `_prove` checks the tag out as a worktree at <state>/update/<tag>/tree, installs it into
<tag>/venv with `uv venv` and `uv pip install` (the carried plug-ins with it), runs that venv's `rudnik doctor`, and
touches <tag>/proved when the doctor exits 0. That is an install and a smoke run: a release whose own tests are red is
proved and switched to, as long as it imports and its doctor is green. The older kit's roll `prove`, which this plug-in
ports, ran the release's tests before it would switch to it.

After this spec, a release is proved only when its own tests pass in the sandbox, run as the gate runs a project's
(rudnik/gate.py): new `_tests(home)`, called by `_prove` after a green doctor, inside its `try`.
- It reads the tree's `.rudnik.toml` (`project.SETTINGS`) with tomllib. A file that does not parse (TOML or UTF-8), or
  that names no `check` string (a missing file is an empty one), makes the release red with one reason for both:
  `its .rudnik.toml names no check`.
- It clones the tree whole to <tag>/check (`git clone -q --no-local`, through `_git`): the worktree's `.git` file points
  into the running kit's checkout, outside the sandbox's mount, and the tree itself stays as the switch needs it.
- When the settings name a `setup`, it runs `sh -c <setup>` with `sandbox.run(..., "setup", deps=<tag>/deps)` (network on)
  bounded to `INSTALL_SECONDS`; then `sh -c <check>` with `sandbox.run(..., "gate", deps=...)` (network off) bounded to
  the new `TESTS_SECONDS = 3600`. Both write <tag>/tests.log.
- A check that exits non-zero is run once more in the same clone (`CHECKS = 2`): a busy box's timing can fail a run, and the older kit's
  prove re-ran reds too. A check that exits 0 returns None and the release is proved. Any other exit returns `its tests failed:
  <the log's last line>`, and `_prove` rejects the release through `_reject`, as a red doctor is rejected.
- A failed setup, a check past `TESTS_SECONDS` or silent (`sandbox.TIMED_OUT`, `sandbox.HUNG`), and a sandbox that cannot
  run (`sandbox.Cannot`, `cli.Refused`) are no verdict (`NotYet`): the next pass proves the tag again.

Proofs made before this spec. A box already holds <tag>/proved markers that only a green doctor wrote, and `_pass` skips
`_prove` for any tag whose marker exists, so such a tag would be switched to with its tests never run. After this spec
`_prove` writes the marker with the text `PROOF = "tests\n"`, and `_pass` asks new `_proved(<tag>)`: the marker is a
file whose text is `PROOF`. An empty marker (a doctor-only proof) is not a proof: the pass proves that tag again, tests
and all, and only then may the loop switch to it. Nothing else reads the marker.

rudnik-core gains a `.rudnik.toml` at its root, the settings its releases are proved with: `setup = "python3 -m pip
install -q -e . pytest pytest-xdist ruff"` and `check = "just check"`, the gate's own check. The same file is what the gate
reads for a project, so a fleet that adds rudnik-core as a project gates it with that check.

tests/test_update_release.py's `Box` writes config.toml with `sandbox = "none"` (rudnik/sandbox.py's bare mode: the
commands run on this machine with `sandbox.NO_SANDBOX` printed), and `Box.release(tag, settings=None)` writes each tag's
`.rudnik.toml`: by default a check that passes only in that tag's tree (`grep -qx 'version = "X"' pyproject.toml`), so
the existing walks prove as before. The plug-in lives under plugins/, which tests/test_module_budget.py does not count,
so the spec carries no grant.

The change is exactly the diff below (tried on rudnik-core 0d30c8d3: tests/test_update_tests.py fails at the base, and
with the plug-in half of this spec's earlier diff (no `PROOF`), at its first step with v0.2.0 left on its empty marker
(`assert sandbox.NO_SANDBOX in said`); with `CHECKS = 1` it fails `update: v0.2.4 rejected: its tests failed:
kit-flake`; with the change it passes. tests/test_update_*.py, test_module_budget.py, test_privacy*.py, test_spec*.py and
test_readme.py pass, 53 tests; `just fmt`'s ruff fix and format leave the files as below, and ruff check is clean).

## Acceptance
- [x] tests/test_update_tests.py's new `test_a_release_is_proved_only_when_its_own_tests_pass_in_the_sandbox` passes.
  v0.2.0, holding an empty `proved` (a doctor-only proof from before this spec), is proved again by the first pass:
  `sandbox.NO_SANDBOX` is printed, the pass is logged `proved`, the marker is no longer empty, <v0.2.0>/check is a clone
  with a `.git` folder at the tag's commit, and the tree has no changes or untracked files. v0.2.1, with a green doctor
  and `check = "echo kit-tests-red; exit 1"`, is reported `update: v0.2.1 rejected: its tests failed: kit-tests-red`:
  it is in `rejected`, has no `proved` and is logged `rejected`. v0.2.2, whose `setup` fails, is `not yet: its setup
  failed: kit-setup-red`, neither rejected nor proved. v0.2.3, with an empty `.rudnik.toml`, and v0.2.5, whose
  `.rudnik.toml` does not parse (`check = `), are both `rejected: its .rudnik.toml names no check`. v0.2.4, whose check
  fails on its first run and passes on its second, is proved. It fails at the base, its first step fails without
  `_proved`, and its v0.2.4 step fails with `CHECKS = 1`.
- [x] tests/test_update_release.py, test_update_switch.py, test_update_back.py, test_update_trial.py,
  test_update_putback.py, test_update_byhand_back.py and test_update_board.py pass with the `Box` changes.
- [x] test_module_budget.py, test_privacy*.py, test_spec*.py and test_readme.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a pass of `rudnik update` as tests/test_update_release.py walks it, with its `Box` and `Stand`, and
  rudnik/sandbox.py's bare mode (`sandbox = "none"`).

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_release.py
- tests/test_update_tests.py
- .rudnik.toml

## Depends on
- 340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it

## Out of scope
- The older kit's roll `prove` also re-ran each red test and forgave one the running kit fails as well (a red shared with the
  running release). Here any red check rejects the release; that comparison is a follow-up.
- Tidying <tag>/check, <tag>/deps and tests.log: they sit in the tag's folder, which the next proof of that tag
  deletes with the rest.
- Choosing an image for the kit's own tests: the default image (no `from` in `.rudnik.toml`) is used.
- Making rudnik-core's own check green in the default image beyond spec 340's procps. It was tried in a container close
  to that image (debian:stable-slim with the same packages, run as root, network on): `just check` stopped red, 9 failed
  and 142 passed, `ps` missing among the causes and other walks failing as root. Until that check passes in the default
  image, this spec rejects every rudnik-core release; a follow-up gives rudnik-core an image of its own if 340 is not
  enough.

## Exactly
```diff
diff --git a/.rudnik.toml b/.rudnik.toml
new file mode 100644
index 00000000..3df8681d
--- /dev/null
+++ b/.rudnik.toml
@@ -0,0 +1,4 @@
+# How the kit is checked, as the gate checks a project: the update plug-in runs these on each release's own tree, setup
+# with the network in a setup sandbox and check without in a gate sandbox, before it proves the release (spec 341).
+setup = "python3 -m pip install -q -e . pytest pytest-xdist ruff"
+check = "just check"
diff --git a/plugins/update/rudnik_update/__init__.py b/plugins/update/rudnik_update/__init__.py
index 22c1dec4..0cfb6479 100644
--- a/plugins/update/rudnik_update/__init__.py
+++ b/plugins/update/rudnik_update/__init__.py
@@ -4,7 +4,8 @@ The loop's tick also switches the box to a proved release when it is idle, and p
 new one fails (spec 115). With other boxes on the board, one box goes first (spec 273): the rest switch once its
 cards have shown the release an hour clean. `rudnik update --back` puts back by hand the release this box last switched
 from, for a switched kit that started and then misbehaved (spec 314). Each of these installs restarts a running
-rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316).
+rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316). A release is
+proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341).
 """
 
 import fcntl
@@ -16,13 +17,14 @@ import shutil
 import subprocess
 import sys
 import time
+import tomllib
 from contextlib import suppress
 from datetime import UTC, datetime
 from importlib import metadata
 from pathlib import Path
 from urllib.parse import unquote, urlparse
 
-from rudnik import cli, conf, feature, project
+from rudnik import cli, conf, feature, project, sandbox
 from rudnik.verbs.service import UNITS
 from rudnik.verbs.version import declared_version
 
@@ -34,6 +36,12 @@ PASS_SECONDS = 3600
 # How long another box runs a release clean, as this box saw it on the board, before this box takes it (spec 273).
 TRIAL_SECONDS = 3600
 BOARD_SECONDS = 60
+# The bound on a release's own tests (spec 341).
+TESTS_SECONDS = 3600
+CHECKS = 2  # a red check runs once more before the release is rejected, as the older kit's prove re-ran reds
+# <tag>/proved's text once the release's own tests passed; an empty marker is a doctor-only proof from before spec 341,
+# and that tag is proved again.
+PROOF = "tests\n"
 ONE = "one"  # <state>/update/one: `rudnik update --one` made this box the next release's trial box
 BACK = "back.sh"  # <state>/update/back.sh: the put-back rudnik-back.service runs when a switched kit cannot start (spec 275)
 CARRIED_ENV = (
@@ -136,7 +144,7 @@ def _pass(checkout: Path, folder: Path, switch: bool) -> None:
     tag = _newest(tags, folder, running)
     if tag is None:
         result, line = "none", f"v{running} is the newest"
-    elif not (folder / tag / "proved").exists():
+    elif not _proved(folder / tag):
         result, line = _prove(checkout, folder / tag, tag)
     elif switch and f"v{running}" not in tags:
         result, line = "waiting", f"{tag} proved; no v{running} on origin to put back"
@@ -235,7 +243,8 @@ def _newest(tags: set[str], folder: Path, running: str) -> str | None:
 
 
 def _prove(checkout: Path, home: Path, tag: str) -> tuple[str, str]:
-    """Check tag out beside the running kit, install it with the carried plug-ins into a venv and run its doctor."""
+    """Check tag out beside the running kit, install it with the carried plug-ins into a venv, run its doctor and then its
+    own tests (spec 341)."""
     tree, venv = home / "tree", home / "venv"
     install = ["uv", "pip", "install", "--python", str(venv), str(tree)]
     try:
@@ -244,16 +253,80 @@ def _prove(checkout: Path, home: Path, tag: str) -> tuple[str, str]:
         _ = _run(["uv", "venv", str(venv)], INSTALL_SECONDS, step=True)
         _ = _run(install, INSTALL_SECONDS, step=True)
         done = _run([str(venv / "bin" / "rudnik"), "doctor"], DOCTOR_SECONDS)
+        red = _last(done) if done.returncode != 0 else _tests(home)
     except NotYet as why:
         return "not-yet", f"{tag} not yet: {why}"
-    if done.returncode != 0:
+    if red is not None:
         _reject(home.parent, tag)
-        return "rejected", f"{tag} rejected: {_last(done)}"
-    (home / "proved").touch()
+        return "rejected", f"{tag} rejected: {red}"
+    _ = (home / "proved").write_text(PROOF, encoding="utf-8")
     notes = "".join(f"\n  {note}" for note in _notes(tree, tag))
     return "proved", f"{tag} proved; the loop switches it{notes}"
 
 
+def _proved(home: Path) -> bool:
+    """Spec 341: home/proved says its release's own tests passed; a doctor-only marker from before does not."""
+    path = home / "proved"
+    return (
+        path.is_file() and path.read_text(encoding="utf-8", errors="replace") == PROOF
+    )
+
+
+def _tests(home: Path) -> str | None:
+    """Spec 341: the release's own tests, as the gate runs a project's: the tree cloned whole to home/check, the `setup`
+    its .rudnik.toml names (if any) run there in a setup sandbox (network on) into home/deps, then its `check` in a gate
+    sandbox (network off), output in home/tests.log, a red check run once more as a busy box's timing can fail it; None
+    when a run exits 0, else why the release is red. A tree whose .rudnik.toml does not parse or names no check is red; a
+    failed setup, a check past TESTS_SECONDS or silent, and a sandbox that cannot run are no verdict."""
+    tree, check, log = home / "tree", home / "check", home / "tests.log"
+    path = tree / project.SETTINGS
+    try:
+        text = path.read_text(encoding="utf-8") if path.is_file() else ""
+        table = tomllib.loads(text)
+    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
+        return f"its {project.SETTINGS} names no check"
+    line, setup = table.get("check"), table.get("setup") or ""
+    if not isinstance(line, str) or not line or not isinstance(setup, str):
+        return f"its {project.SETTINGS} names no check"
+    _ = _git(tree, "clone", "-q", "--no-local", str(tree), str(check))
+    deps = home / "deps" if setup else None
+    try:
+        if deps is not None:
+            deps.mkdir()
+            ran = sandbox.run(
+                ["sh", "-c", setup],
+                check,
+                "setup",
+                timeout=INSTALL_SECONDS,
+                log=log,
+                deps=deps,
+            )
+            if ran != 0:
+                raise NotYet(f"its setup failed: {_logged(log)}")
+        code = 1
+        for _ in range(CHECKS):
+            code = sandbox.run(
+                ["sh", "-c", line],
+                check,
+                "gate",
+                timeout=TESTS_SECONDS,
+                log=log,
+                deps=deps,
+            )
+            if code == 0 or code in (sandbox.TIMED_OUT, sandbox.HUNG):
+                break
+    except (cli.Refused, sandbox.Cannot) as why:
+        raise NotYet(f"its tests cannot run: {cli.one_line(str(why))}") from why
+    if code in (sandbox.TIMED_OUT, sandbox.HUNG):
+        raise NotYet(f"its tests ran past {TESTS_SECONDS} s or went silent")
+    return None if code == 0 else f"its tests failed: {_logged(log)}"
+
+
+def _logged(log: Path) -> str:
+    lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
+    return lines[-1].strip() if lines else "(no output)"
+
+
 def _notes(tree: Path, tag: str) -> list[str]:
     """The tag's CHANGELOG.md section: the lines under `## <version>` (which may go on, as ` — <date>`) up to the next
     `## ` heading, blank lines dropped; none with no CHANGELOG.md or no section for that version."""
diff --git a/tests/test_update_release.py b/tests/test_update_release.py
index 62d2a65d..56eaafc1 100644
--- a/tests/test_update_release.py
+++ b/tests/test_update_release.py
@@ -4,7 +4,8 @@ would, `rudnik update` run in this process against a temp origin and a checkout
 The running kit is v0.1.0: a stand-in `rudnik` dist-info whose direct_url.json names the checkout, and the checkout's own
 pyproject.toml as the version's source. A carried plug-in, `rudnik-extra`, was installed from plugins/extra inside the checkout.
 A stand-in `uv` records every call; its `uv venv` makes a stand-in `rudnik` whose `doctor` is green, red or cannot start, as
-the marker says. The stand-ins are helpers the next spec's test (tests/test_update_switch.py) imports: `Box` and `Stand`."""
+the marker says. The stand-ins are helpers the next spec's test (tests/test_update_switch.py) imports: `Box` and `Stand`.
+config.toml says sandbox = "none", so a release's own tests (spec 341) run on this machine."""
 
 import contextlib
 import json
@@ -182,7 +183,8 @@ class Box:
     """A box whose running kit was installed from a checkout of a temp origin.
 
     The origin's main and the checkout stand at v0.1.0; the origin also has v0.0.9 (below it) and v0.2.0, and the checkout a
-    local-only v0.3.0. Every tag's tree holds pyproject.toml (rudnik, its version) and plugins/extra/pyproject.toml. tmp/site
+    local-only v0.3.0. Every tag's tree holds pyproject.toml (rudnik, its version), plugins/extra/pyproject.toml and a
+    .rudnik.toml whose check (spec 341) passes in that tag's tree alone, unless release() is given other settings. tmp/site
     holds a `rudnik` dist-info naming the checkout, `rudnik-extra`'s naming the checkout's plugins/extra, and the update
     plug-in's. use() is the kit home as the process's environment."""
 
@@ -190,6 +192,9 @@ class Box:
         self.tmp: Path = Path(tmp).resolve()
         self.monkeypatch: pytest.MonkeyPatch = monkeypatch
         self.env: dict[str, str] = kit.home(self.tmp)
+        config = Path(self.env["RUDNIK_CONFIG"])
+        config.mkdir()
+        _ = (config / "config.toml").write_text('sandbox = "none"\n', encoding="utf-8")
         self.stand: Stand = Stand(self.tmp)
         self.origin: Path = kit.remote(self.tmp, {})
         self.work: Path = kit.clone(self.origin, self.tmp / "work", self.env)
@@ -242,10 +247,17 @@ class Box:
         assert done.returncode == 0, (args, done.stderr)
         return done.stdout.strip()
 
-    def release(self, tag: str) -> None:
-        """A commit of tag's tree on the work clone, tagged and the tag pushed to origin."""
+    def release(self, tag: str, settings: str | None = None) -> None:
+        """A commit of tag's tree on the work clone, tagged and the tag pushed to origin; its .rudnik.toml is settings, by
+        default a check that passes where pyproject.toml is tag's."""
+        version = f'version = "{tag[1:]}"'
         _ = (self.work / "pyproject.toml").write_text(
-            f'[project]\nname = "rudnik"\nversion = "{tag[1:]}"\n', encoding="utf-8"
+            f'[project]\nname = "rudnik"\n{version}\n', encoding="utf-8"
+        )
+        check = f"grep -qx {shlex.quote(version)} pyproject.toml"
+        _ = (self.work / ".rudnik.toml").write_text(
+            f"check = {json.dumps(check)}\n" if settings is None else settings,
+            encoding="utf-8",
         )
         extra = self.work / EXTRA / "pyproject.toml"
         extra.parent.mkdir(parents=True, exist_ok=True)
diff --git a/tests/test_update_tests.py b/tests/test_update_tests.py
new file mode 100644
index 00000000..58b7c300
--- /dev/null
+++ b/tests/test_update_tests.py
@@ -0,0 +1,81 @@
+"""A release is proved only when its own tests pass in the sandbox (spec 341).
+
+The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported: config.toml says
+sandbox = "none", so rudnik/sandbox.py runs each release's .rudnik.toml `setup` and `check` on this machine, as it runs a
+project's when no container is in use."""
+
+import sys
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
+    PROVED,
+    Box,
+)
+
+from rudnik import sandbox
+
+
+def test_a_release_is_proved_only_when_its_own_tests_pass_in_the_sandbox(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    box = Box(tmp_path, monkeypatch)
+
+    # v0.2.0 holds an empty `proved`, a doctor-only proof from before spec 341: the pass proves it again. Its check passes
+    # only in v0.2.0's tree, run in a clone of it with a repository of its own at the tag, the tree itself left as the
+    # switch needs it.
+    home = box.updates / "v0.2.0"
+    home.mkdir(parents=True)
+    (home / "proved").touch()
+    code, said = box.update(capsys)
+    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
+    assert sandbox.NO_SANDBOX in said, said
+    assert box.log()[-1]["result"] == "proved", box.log()
+    assert (home / "proved").read_text(encoding="utf-8") != ""
+    assert (home / "check" / ".git").is_dir()
+    tag = box.git(box.origin, "rev-parse", "v0.2.0^{commit}")
+    assert box.git(home / "check", "rev-parse", "HEAD") == tag
+    assert (
+        box.git(home / "tree", "status", "--porcelain", "--untracked-files=all") == ""
+    )
+
+    # A release whose doctor is green and whose own check fails is rejected with the check's last line, never proved.
+    box.release("v0.2.1", 'check = "echo kit-tests-red; exit 1"\n')
+    code, said = box.update(capsys)
+    assert code == 0, said
+    assert "update: v0.2.1 rejected: its tests failed: kit-tests-red" in said, said
+    assert box.rejected() == ["v0.2.1"], box.rejected()
+    assert not (box.updates / "v0.2.1" / "proved").exists()
+    assert box.log()[-1]["result"] == "rejected", box.log()
+
+    # A setup that fails is no verdict: neither proved nor rejected, the next pass tries again.
+    box.release("v0.2.2", 'setup = "echo kit-setup-red; exit 1"\ncheck = "true"\n')
+    code, said = box.update(capsys)
+    assert code == 0, said
+    assert "update: v0.2.2 not yet: its setup failed: kit-setup-red" in said, said
+    assert "v0.2.2" not in box.rejected()
+    assert not (box.updates / "v0.2.2" / "proved").exists()
+
+    # A release whose .rudnik.toml names no check, or does not parse, has no tests to pass: rejected.
+    box.release("v0.2.3", "")
+    code, said = box.update(capsys)
+    assert code == 0, said
+    assert "update: v0.2.3 rejected: its .rudnik.toml names no check" in said, said
+    box.release("v0.2.5", "check = \n")
+    code, said = box.update(capsys)
+    assert code == 0, said
+    assert "update: v0.2.5 rejected: its .rudnik.toml names no check" in said, said
+    assert box.rejected() == ["v0.2.1", "v0.2.3", "v0.2.5"], box.rejected()
+
+    # A check red once and green when run again, as a busy box's timing can make it, proves the release.
+    box.release(
+        "v0.2.4",
+        'check = "test -e .red-once || { touch .red-once; echo kit-flake; exit 1; }"\n',
+    )
+    code, said = box.update(capsys)
+    assert code == 0 and PROVED.format(tag="v0.2.4") in said, said
```
