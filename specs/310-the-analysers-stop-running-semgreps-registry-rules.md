# The analysers stop running Semgrep's registry rules: they found nothing and need the network

## What
The analysers plug-in runs `semgrep scan --config p/csharp` and `--config p/java` (spec 172; tools.toml `[semgrep-csharp]`
and `[semgrep-java]`). After this spec no table runs semgrep, for two reasons:

- **They found nothing.** TOOLS1 (27 Nov 2026, on a build box) ran the same registry configs with semgrep 1.187 on DEV cases and
  mined cases, none from a sealed or fresh set.
  - p/java, on 147 Java bug cases and 204 clean commits: one row on a bug line in all, a formatting "fix", not the bug; no
    row on any added line of a clean commit.
  - p/csharp, on 71 C# bug cases and 203 clean commits: no row on any added line.
  - A planted `MessageDigest.getInstance("MD5")` was found, so the runs were real.
- **They need the network.** `--config p/java` fetches the rules from semgrep.dev on every run; a box with no network gives
  `analyser semgrep-java could not run`, a note from a tool that finds nothing.

The change, exactly the diff below (tried on rudnik-core main 10f685c5):
- tools.toml loses the `[semgrep-csharp]` and `[semgrep-java]` tables and the comment above them; two comment lines in their
  place say why, so no later spec puts them back unknowingly.
- The README's analysers line drops `and \`semgrep\``: `` `basedpyright` by `uv tool install`. `` README.md stays 152 lines.
- tests/test_analysers.py's walk `test_only_a_finding_the_branch_added_blocks` keeps its stand-in `semgrep` (`SEMGREP`) on
  PATH and the `// rule:` markers in `Program.cs` and `App.java`, and now holds that semgrep never runs: no note names
  `semgrep`, the stand-in's log `semgrep.log` does not exist after the judge ran, and with pmd and semgrep unlinked the notes
  hold the `pmd` and `cpd` could-not-run lines alone.
- tests/test_readme.py's `test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too` pins the new Arch text.
- tests/test_doctor.py's `ANALYSERS` tuple drops `"semgrep"`: `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot`
  asks the README's Arch section to name each of them, and it no longer names semgrep.
- No reader goes: `sarif` stays (pmd, SpotBugs and Roslyn read through it). The module docstring of
  plugins/analysers/rudnik_analysers/__init__.py names no semgrep today and is unchanged.

```diff
diff --git a/README.md b/README.md
index 315c5394..b03a967b 100644
--- a/README.md
+++ b/README.md
@@ -18,7 +18,7 @@ and run it. Following this README includes that sudo command, so do not stop to
 Ubuntu/Debian: `sudo apt update && sudo apt install -y git python3 podman curl ca-certificates`,
 Fedora: `sudo dnf install -y git python3 podman curl`,
 Arch: `sudo pacman -Syu --needed --noconfirm git python podman curl` (Arch's `python` provides `python3`); if it upgraded the kernel (rudnik doctor says so), reboot before going on.
-On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`. On Ubuntu `sudo apt install -y shellcheck default-jre-headless unzip curl` and on Fedora `sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl` stand in for both pacman lines; there `ruff` comes by `uv tool install` too, `gitleaks` from `gitleaks_<version>_linux_x64.tar.gz` of github.com/gitleaks/gitleaks/releases unpacked into `~/.local/bin` (Ubuntu's own has no `gitleaks dir`), and `osv-scanner` from `osv-scanner_linux_amd64` of github.com/google/osv-scanner/releases, saved there as `osv-scanner` and made executable.
+On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` by `uv tool install`. On Ubuntu `sudo apt install -y shellcheck default-jre-headless unzip curl` and on Fedora `sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl` stand in for both pacman lines; there `ruff` comes by `uv tool install` too, `gitleaks` from `gitleaks_<version>_linux_x64.tar.gz` of github.com/gitleaks/gitleaks/releases unpacked into `~/.local/bin` (Ubuntu's own has no `gitleaks dir`), and `osv-scanner` from `osv-scanner_linux_amd64` of github.com/google/osv-scanner/releases, saved there as `osv-scanner` and made executable.
 
 Two subscription families are enough, with no metered key: Claude, and ChatGPT through Codex CLI. Reuse
 `CLAUDE_CODE_OAUTH_TOKEN` and `~/.codex/auth.json` when present, without asking the owner for accounts or a login;
diff --git a/plugins/analysers/rudnik_analysers/tools.toml b/plugins/analysers/rudnik_analysers/tools.toml
index 563256a2..4a474706 100644
--- a/plugins/analysers/rudnik_analysers/tools.toml
+++ b/plugins/analysers/rudnik_analysers/tools.toml
@@ -46,21 +46,8 @@ exits = [0]
 whole = true
 blocks = []
 
-# semgrep reads the files it is given, one registry config a language; it blocks nothing until a measured precision pass says
-# a rule may. Roslyn's analysers build the branch, so theirs is a sandbox table (below).
-[semgrep-csharp]
-command = ["semgrep", "scan", "--sarif", "--metrics=off", "--disable-version-check", "--config", "p/csharp", "{files}"]
-files = ["*.cs"]
-reader = "sarif"
-exits = [0]
-blocks = []
-
-[semgrep-java]
-command = ["semgrep", "scan", "--sarif", "--metrics=off", "--disable-version-check", "--config", "p/java", "{files}"]
-files = ["*.java"]
-reader = "sarif"
-exits = [0]
-blocks = []
+# No semgrep registry config (p/java, p/csharp, spec 310): its rules named no bug on TOOLS1's sets, and it
+# fetched them from the network on every run, so a box with none had a could-not-run note from a tool that finds nothing.
 
 # A secret is a flaw by definition (spec 279). `gitleaks dir` reads only the first path it is given, so it runs once a file.
 # The branch must not hide its own secret: --gitleaks-ignore-path /dev/null leaves its .gitleaksignore unread and
diff --git a/tests/test_analysers.py b/tests/test_analysers.py
index fe1c8dec..41478c76 100644
--- a/tests/test_analysers.py
+++ b/tests/test_analysers.py
@@ -4,7 +4,7 @@ one (spec 91: the shell and type readers, and basedpyright's whole-project runs
 whose `check` reads Java with PMD's rules and whose `cpd` finds copies across every Java file; spec 172: a stand-in `semgrep`
 reading C# and Java, one registry config a language; spec 279: a stand-in `gitleaks` that, like the real one, reads only the
 first path it is given and honours the branch's .gitleaksignore and gitleaks:allow unless told not to, and a stand-in
-`osv-scanner` naming a lockfile's known vulnerabilities)."""
+`osv-scanner` naming a lockfile's known vulnerabilities). Spec 310: no table runs semgrep, so its stand-in is never run."""
 
 import json
 import os
@@ -506,8 +506,8 @@ def test_only_a_finding_the_branch_added_blocks(
     # new file's F841 and the new undefined name (the old possibly-unbound one moved down two lines stays old, the one in
     # the file the branch left alone is not the branch's) and the new unused private field (the old unused local moved down two
     # lines stays old); the new E501, unknown member type, SC2086, println and each new copy are notes, a copy naming the
-    # other, but none at Lib.java, which the branch did not change. Semgrep blocks nothing: its new C# and Java findings are
-    # notes (the old C# one moved down two lines stays old).
+    # other, but none at Lib.java, which the branch did not change. Semgrep never runs (spec 310): its stand-in's markers in
+    # Program.cs and App.java give no note.
     ruff.write_text(RUFF.format(python=sys.executable), encoding="utf-8")
     ruff.chmod(0o755)
     blocking, notes = judged()
@@ -532,25 +532,10 @@ def test_only_a_finding_the_branch_added_blocks(
         f"App.java:{again} {copy} App.java:{twice}",
         f"App.java:{_row(HEAD_APP, '    int triple')} {copy} Lib.java:{_row(LIB, '    int triple')}",
     ]
-    semgrep_notes = [
-        f'Program.cs:{_row(HEAD_CS, "        Console")} ANALYSER semgrep-csharp csharp.b Console.WriteLine("hi");',
-        f'App.java:{_row(HEAD_APP, "    String name")} ANALYSER semgrep-java java.c String name() {{ return "app"; }}',
-    ]
     long = f'mod.py:{_row(HEAD_MOD, "LONG")} ANALYSER ruff E501 LONG = "a line the stand-in calls too long"'
-    assert sorted(notes) == sorted([long, *type_and_shell, *java, *semgrep_notes]), (
-        notes
-    )
-
-    # semgrep reads one language a run, from the registry's config for it: p/csharp only Program.cs, p/java only App.java.
-    scanned = [
-        json.loads(line) for line in scans.read_text(encoding="utf-8").splitlines()
-    ]
-    assert {run["config"] for run in scanned} == {"p/csharp", "p/java"}, scanned
-    assert all(
-        run["files"]
-        == {"p/csharp": ["Program.cs"], "p/java": ["App.java"]}[run["config"]]
-        for run in scanned
-    ), scanned
+    assert sorted(notes) == sorted([long, *type_and_shell, *java]), notes
+    assert not any("semgrep" in note for note in notes), notes
+    assert not scans.exists(), "semgrep ran"
 
     # basedpyright reads the whole project: once in the tree on the head's .py files, once elsewhere (the unpacked base) on
     # the base's, which name the deleted file the head's do not.
@@ -581,11 +566,11 @@ def test_only_a_finding_the_branch_added_blocks(
         assert sorted(blocking) == sorted([undefined, field]), (missing, blocking)
         failed = [note for note in notes if note.startswith(COULD_NOT_RUN)]
         assert len(failed) == 1 and sorted(set(notes) - set(failed)) == sorted(
-            type_and_shell + java + semgrep_notes
+            type_and_shell + java
         ), (missing, notes)
 
-    # A pmd or semgrep that is not on PATH never blocks: pmd, cpd and each semgrep entry say so in a note, and their findings
-    # are gone.
+    # A pmd that is not on PATH never blocks: pmd and cpd say so in a note, and their findings are gone; with semgrep gone too,
+    # no note names it.
     pmd.unlink()
     semgrep.unlink()
     _ = ruff.write_text(RUFF.format(python=sys.executable), encoding="utf-8")
@@ -593,9 +578,6 @@ def test_only_a_finding_the_branch_added_blocks(
     assert sorted(blocking) == sorted(python), blocking
     not_on_path = [
         f"analyser {name} could not run: pmd is not on PATH" for name in ("pmd", "cpd")
-    ] + [
-        f"analyser {name} could not run: semgrep is not on PATH"
-        for name in ("semgrep-csharp", "semgrep-java")
     ]
     assert sorted(notes) == sorted([long, *type_and_shell, *not_on_path]), notes
 
diff --git a/tests/test_doctor.py b/tests/test_doctor.py
index c372e275..8a700a83 100644
--- a/tests/test_doctor.py
+++ b/tests/test_doctor.py
@@ -96,7 +96,6 @@ ANALYSERS = (
     "shellcheck",
     "basedpyright",
     "pmd",
-    "semgrep",
     "gitleaks",
     "osv-scanner",
 )
diff --git a/tests/test_readme.py b/tests/test_readme.py
index 6256614d..ed8d01f9 100644
--- a/tests/test_readme.py
+++ b/tests/test_readme.py
@@ -480,7 +480,7 @@ def test_the_readme_names_what_add_pushes_and_what_runs_the_analysers() -> None:
 def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
     """Spec 303: the analysers line gives, beside pacman's, the apt and dnf lines each verified on a fresh Ubuntu 24.04 and
     Fedora 43, and the release binaries gitleaks and osv-scanner come from there (Ubuntu's gitleaks 8.16 has no `dir`).
-    The line grows and none is added (README.md stays 152 lines), its Arch text is as it was, and neither new package line
+    The line grows and none is added (README.md stays 152 lines), its Arch text is as it was but for spec 310's dropped `semgrep`, and neither new package line
     is one of the prerequisites' sudo package commands, which the rehearsal holds to one a line."""
     lines = README.read_text(encoding="utf-8").splitlines()
     assert len(lines) == 152, len(lines)
@@ -493,7 +493,7 @@ def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
         " `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip"
         " (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into"
         " `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to"
-        " build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`."
+        " build and its `pmd-bin` is PMD 6), `basedpyright` by `uv tool install`."
     )
     assert analysers.startswith(arch + " "), ("the Arch text is unchanged", analysers)
     for named in (
```

## Acceptance
- [x] Test first: `tests/test_analysers.py::test_only_a_finding_the_branch_added_blocks` and
      `tests/test_readme.py::test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too`, changed exactly as in the diff
      above. On main both fail: the first at its notes, which hold the `semgrep-csharp` and `semgrep-java` lines; the second
      at its Arch text, which on main still ends `` `basedpyright` and `semgrep` by `uv tool install`. ``
- [x] `uv run pytest tests/test_analysers.py tests/test_readme.py tests/test_doctor.py tests/test_analysers_sandbox.py`
      passes (20 passed in the trial, in localhost/agent-base:pinned with `--network none`).
- [x] plugins/analysers/rudnik_analysers/tools.toml holds no line with `semgrep` but the two comment lines of the diff, and
      no `p/java` or `p/csharp` table; `git diff --stat` of the branch shows nothing under rudnik/.
- [x] `uv run just check` is green; `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff
      0.16.10, and `python3 tools/privacy.py` passes.

## Inputs
- what: the analysers plug-in's shipped tables, as today
- from: TOOLS1's semgrep runs, 27 Nov 2026
- outputs: the judge's blocking and notes lists, with no semgrep line

## Files
- plugins/analysers/rudnik_analysers/tools.toml
- README.md
- tests/test_analysers.py
- tests/test_readme.py
- tests/test_doctor.py

## Depends on
-

## Size: ~15 lines
Net code, as the kit counts a build: tools.toml −13 (2 lines added, 15 removed); nothing under rudnik/, so no grant. Not
counted: the walks (−18 net in tests/test_analysers.py, 0 in tests/test_readme.py, −1 in tests/test_doctor.py) and one README
line changed.

## Out of scope
- **Our own rules on an open engine.** Rules we write ourselves could run on semgrep or Opengrep in a later spec, once one
  shows a measured hit.
- **The fleet kit's own copy of the registry rules** in its gate image: not this repository's.
- **The `semgrep` program itself**: a user's box may keep it; no table runs it.
