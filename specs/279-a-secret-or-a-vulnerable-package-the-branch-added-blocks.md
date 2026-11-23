# A secret or a vulnerable package the branch added blocks

## What
The analysers judge (spec 90, plugins/analysers) reads a branch with ruff, shellcheck, basedpyright, pmd, cpd and semgrep, and
only a new finding of a rule in a table's `blocks` sends the branch back. Nothing reads a branch for a secret it commits (an
API key in a settings file) or for a dependency it adds that has a known vulnerability. After this spec two more tables of
plugins/analysers/rudnik_analysers/tools.toml do, under the same rule (only what the branch added blocks; one the base already
held, moved or not, stays old):

- `[gitleaks]`: `gitleaks dir` on each changed file, every rule blocking (a secret is a flaw by definition). Proved with
  gitleaks 8.28.0:
  - `gitleaks dir` reads ONLY the first path it is given (three paths with a secret in the third: one file scanned, no leak),
    so the table carries a new key `each = true`: the judge runs the command once a file.
  - The branch must not be able to hide its own secret. By default gitleaks reads a `.gitleaksignore` in the folder it runs
    in (the branch's root) and skips a line marked `gitleaks:allow`: a key whose fingerprint (`settings.py:aws-access-token:2`)
    the branch put in its `.gitleaksignore` was gone from the output. `--gitleaks-ignore-path /dev/null` (an empty list) brought
    it back, and `--ignore-gitleaks-allow` the marked line. A `.gitleaks.toml` is read only from inside a folder gitleaks
    scans, never beside a file it is given: one at the root, or beside the file, allowing every path, changed nothing.
  - A secret swapped for another on the same line must be new, and the judge pairs a finding by its line's text first, then
    by tool, rule, path, symbol and message. So the command has no `--redact` and the reader puts the first 12 hex digits
    of the secret's sha256 in the message (`Detected a Generic API Key (secret sha256 19d5ae069366)`). The secret itself is
    never in a finding or a note: the output stays in the judge's pipe (`_call` captures it, and a crash notes only the exit
    status). `--exit-code 0` leaves exit 1 to an error alone (`stat nope.py: no such file` exits 1).
- `[osv-scanner]`: `osv-scanner scan --format json` on each changed lockfile, at the root or in a folder, every rule blocking:
  a vulnerability a package of the head's lockfile has and the base's had not. The lockfiles are exactly these: uv.lock,
  poetry.lock, Pipfile.lock, pdm.lock, requirements*.txt, package-lock.json, yarn.lock, pnpm-lock.yaml, packages.lock.json,
  gradle.lockfile, pom.xml, Cargo.lock, go.mod, Gemfile.lock, composer.lock, pubspec.lock and mix.lock. Checked with
  osv-scanner 2.2.4: go.mod, Gemfile.lock, composer.lock, pubspec.lock and mix.lock each gave their vulnerabilities, while
  go.sum, which it does not read, exits 128 with no output, so go.mod is the Go one. osv-scanner names a vulnerability under
  each of its aliases (PYSEC-2023-74 and GHSA-j8r2-6x86-q33q are one), and its `groups` say which ids are one, so the reader
  gives one finding a group, its first id sorted the rule. It names no line: line 0. Exit 1 is findings; exit 128 with no
  output is a lockfile holding no package, nothing to find. It asks api.osv.dev, so a box without the network gets a note
  that it could not run, as for any tool that fails.

Proved with the real tools (gitleaks 8.28.0, osv-scanner 2.2.4 and 2.7.0, whose JSON has the same `results`, `packages`,
`vulnerabilities` and `groups`) on a repo whose head adds `requests==2.25.0` to a requirements.txt holding `django==4.2.0` and
a settings.py holding an AWS-shaped key: 14 blocking lines, the key (`settings.py:2 ANALYSER gitleaks generic-api-key Detected a
Generic API Key, ...`, which now ends with its hash) and 13 vulnerabilities of requests and the idna and urllib3 it pulls in
(27 lines before the groups were read); django's 51 old ones none. A user who wants osv-scanner as notes only lays
`[analysers.osv-scanner] blocks = []` over it in config.toml, as for every table.

The README's Arch analysers line names both, from pacman (both are in Arch's extra repository), so doctor's analysers line
(spec 272) that points to it is true for them too. That line keeps spec 268's pmd text (its release zip, `jre-openjdk`) word
for word: only `` `ruff` and `shellcheck` by pacman`` becomes `` `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman``.

The change. The first trial build (`uv run just check`: 470 passed) had `--redact`, no ignore flags, go.sum, five fewer
lockfiles and a README hunk written against the README before spec 268. The diff below mends those four points. The mended
parts are proved against the real tools as above, but have not yet been run through `just check`:

1. plugins/analysers/rudnik_analysers/__init__.py: the docstring's line, `import hashlib`, `Tool.each`, the readers
   `gitleaks_json` (the secret's hash in the message) and `osv_json` in `READERS`, `_tool` reading `each` (a non-boolean is
   `its whole or each is not a boolean`, a note), and `_run` calling itself once a path when `tool.each`.
2. plugins/analysers/rudnik_analysers/tools.toml: the `each` key's line in the header comment, and the two tables.
3. README.md line 22 (`On a headless box ...`): `` `ruff` and `shellcheck` by pacman`` becomes
   `` `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman``. The rest of the line, spec 268's pmd zip, is unchanged.
   README stays 152 lines.
4. tests/test_analysers.py: `ANALYSERS` names the two (so a real one on the box's PATH is not linked in). The stand-ins are
   `NO_LEAKS`, `GITLEAKS` and `OSV`. Like the real gitleaks, `GITLEAKS` reads only its first path, reads the cwd's
   `.gitleaksignore` unless `--gitleaks-ignore-path` names another, skips a `gitleaks:allow` line unless
   `--ignore-gitleaks-allow`, and gives the matched secret as `Secret`. The walk's set-up moves into a helper `_judge_with`
   that the old walk and the new one call (the old walk gets `gitleaks=NO_LEAKS`, so its notes are unchanged), and there is
   the new walk.
5. tests/test_doctor.py: `ANALYSERS` names the two, so the Arch section must name them.

The plug-in is not under rudnik/ or tools/: no line grant.

```diff
diff --git i/README.md w/README.md
--- i/README.md
+++ w/README.md
@@ -22 +22 @@
-On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers: `ruff` and `shellcheck` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`.
+On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers: `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`.
diff --git i/plugins/analysers/rudnik_analysers/__init__.py w/plugins/analysers/rudnik_analysers/__init__.py
--- i/plugins/analysers/rudnik_analysers/__init__.py
+++ w/plugins/analysers/rudnik_analysers/__init__.py
@@ -3,6 +3,7 @@ a rule that names a flaw by definition, blocks. Every other new finding is a not
 finding is matched by what it says, not by its line, so an edit above an old finding leaves it old. The tools: ruff,
 shellcheck, basedpyright, and PMD and CPD for Java (spec 171), which run no build: Error Prone, Infer and SpotBugs would
 run the branch's code outside the sandbox. cpd reads every Java file, as basedpyright does: a copy shows only among those.
+gitleaks names a secret in a changed file and osv-scanner a known vulnerability of a changed lockfile's packages (spec 279).
 
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
 """
@@ -10,5 +11,6 @@
 import fnmatch
 import functools
+import hashlib
 import json
 import shutil
 import subprocess
@@ -57,6 +59,7 @@ class Tool:
     blocks: list[str]
     exits: tuple[int, ...]
     whole: bool
+    each: bool
 
 
 def ruff_json(output: str) -> list[Said]:
@@ -153,12 +156,58 @@ def cpd_xml(output: str) -> list[Said]:
         raise CouldNotRunError(f"its output is not CPD's XML: {err}") from err
 
 
+def gitleaks_json(output: str) -> list[Said]:
+    """gitleaks' `--report-format json`: a list of {RuleID, Description, StartLine, File, Secret}. The message names the
+    secret by the first 12 hex digits of its sha256, never by itself, so a secret swapped for another on its line is new."""
+    try:
+        items: list[dict[str, object]] = json.loads(output)
+        return [
+            (
+                str(i["RuleID"]),
+                str(i["File"]),
+                int(i["StartLine"]),  # pyright: ignore[reportArgumentType] -- a bad shape is caught
+                f"{i['Description']} (secret sha256 {hashlib.sha256(str(i['Secret']).encode()).hexdigest()[:12]})",
+            )
+            for i in items
+        ]
+    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as err:
+        raise CouldNotRunError(f"its output is not gitleaks' JSON: {err}") from err
+
+
+def osv_json(output: str) -> list[Said]:
+    """osv-scanner's `--format json`: one finding for each group of a lockfile's package (a vulnerability under its aliases,
+    PYSEC and GHSA), its first id sorted the rule, at line 0 (it names no line). No output is a lockfile holding no
+    package (osv-scanner exits 128): nothing to find."""
+    if not output.strip():
+        return []
+    try:
+        found: list[Said] = []
+        for result in json.loads(output)["results"]:
+            for item in result["packages"]:
+                said = {
+                    str(v["id"]): str(v.get("summary") or v["id"])
+                    for v in item["vulnerabilities"]
+                }
+                groups = item.get("groups") or [{"ids": [each]} for each in said]
+                package = f"{item['package']['name']} {item['package'].get('version', '')}".strip()
+                for ids in (sorted(str(each) for each in g["ids"]) for g in groups):
+                    text = next((said[each] for each in ids if each in said), ids[0])
+                    found.append(
+                        (ids[0], str(result["source"]["path"]), 0, f"{package}: {text}")
+                    )
+        return found
+    except (ValueError, LookupError, TypeError, AttributeError, RecursionError) as err:
+        raise CouldNotRunError(f"its output is not osv-scanner's JSON: {err}") from err
+
+
 READERS: dict[str, Callable[[str], list[Said]]] = {
     "ruff_json": ruff_json,
     "shellcheck_json1": shellcheck_json1,
     "basedpyright_json": basedpyright_json,
     "sarif": sarif,
     "cpd_xml": cpd_xml,
+    "gitleaks_json": gitleaks_json,
+    "osv_json": osv_json,
 }
 
 
@@ -188,9 +237,9 @@ def _tool(name: str, table: object) -> Tool:
     if not isinstance(reader, str) or reader not in READERS:
         raise CouldNotRunError(f"its reader {reader!r} is none of {sorted(READERS)}")
     command, files = _words(table, "command"), _words(table, "files")
-    whole = table.get("whole", False)
-    if not isinstance(whole, bool):
-        raise CouldNotRunError("its whole is not a boolean")
+    whole, each = table.get("whole", False), table.get("each", False)
+    if not isinstance(whole, bool) or not isinstance(each, bool):
+        raise CouldNotRunError("its whole or each is not a boolean")
     return Tool(
         name,
         command,
@@ -199,6 +248,7 @@ def _tool(name: str, table: object) -> Tool:
         _words(table, "blocks"),
         _exits(table),
         whole,
+        each,
     )
 
 
@@ -284,7 +334,9 @@ def _lines(path: Path) -> list[str]:
 
 
 def _run(tool: Tool, root: Path, paths: list[str]) -> list[Finding]:
-    """The tool's findings on paths (relative to root), run in root."""
+    """The tool's findings on paths (relative to root), run in root: once a path for a tool that reads one (each)."""
+    if tool.each and len(paths) > 1:
+        return [found for path in paths for found in _run(tool, root, [path])]
     words = [w for word in tool.command for w in (paths if word == FILES else [word])]
     try:
         output = _call(words, root, exits=tool.exits).decode(errors="replace")
diff --git i/plugins/analysers/rudnik_analysers/tools.toml w/plugins/analysers/rudnik_analysers/tools.toml
--- i/plugins/analysers/rudnik_analysers/tools.toml
+++ w/plugins/analysers/rudnik_analysers/tools.toml
@@ -3,6 +3,7 @@
 # rudnik_analysers that reads the output; blocks: the rule codes whose new finding sends the branch back (`*`: every rule).
 # exits (default [0]): statuses whose output is read; any other exit, or a signal, is a crash and gives a note.
 # whole (default false): read each revision's matching files, retaining findings only on changed files.
+# each (default false): run the command once a file, for a tool that reads only the first path it is given.
 
 # --no-cache: the judge must not write the tree, and ruff writes .ruff_cache by default.
 [ruff]
@@ -60,3 +61,42 @@ files = ["*.java"]
 reader = "sarif"
 exits = [0]
 blocks = []
+
+# A secret is a flaw by definition (spec 279). `gitleaks dir` reads only the first path it is given, so it runs once a file.
+# The branch must not hide its own secret: --gitleaks-ignore-path /dev/null leaves its .gitleaksignore unread and
+# --ignore-gitleaks-allow its `gitleaks:allow` comments (a .gitleaks.toml is read only inside a folder it scans, never
+# beside a file). No --redact: the reader keeps only a hash of the secret; --exit-code 0 leaves exit 1 to an error alone.
+[gitleaks]
+command = ["gitleaks", "dir", "--report-format", "json", "--report-path", "-", "--gitleaks-ignore-path", "/dev/null", "--ignore-gitleaks-allow", "--exit-code", "0", "--no-banner", "{files}"]
+files = ["*"]
+reader = "gitleaks_json"
+each = true
+blocks = ["*"]
+
+# A known vulnerability of a package a changed lockfile names, at the root or in a folder (spec 279); one the base's
+# lockfile already had stays old. It asks api.osv.dev of the packages, so a box without the network notes it could not
+# run. Exit 1 is findings, 128 a lockfile holding no package. go.mod, not go.sum: osv-scanner reads no go.sum.
+[osv-scanner]
+command = ["osv-scanner", "scan", "--format", "json", "{files}"]
+files = [
+    "uv.lock", "*/uv.lock",
+    "poetry.lock", "*/poetry.lock",
+    "Pipfile.lock", "*/Pipfile.lock",
+    "pdm.lock", "*/pdm.lock",
+    "requirements*.txt", "*/requirements*.txt",
+    "package-lock.json", "*/package-lock.json",
+    "yarn.lock", "*/yarn.lock",
+    "pnpm-lock.yaml", "*/pnpm-lock.yaml",
+    "packages.lock.json", "*/packages.lock.json",
+    "gradle.lockfile", "*/gradle.lockfile",
+    "pom.xml", "*/pom.xml",
+    "Cargo.lock", "*/Cargo.lock",
+    "go.mod", "*/go.mod",
+    "Gemfile.lock", "*/Gemfile.lock",
+    "composer.lock", "*/composer.lock",
+    "pubspec.lock", "*/pubspec.lock",
+    "mix.lock", "*/mix.lock",
+]
+reader = "osv_json"
+exits = [0, 1, 128]
+blocks = ["*"]
diff --git i/tests/test_analysers.py w/tests/test_analysers.py
--- i/tests/test_analysers.py
+++ w/tests/test_analysers.py
@@ -2,12 +2,15 @@
 from plugins/analysers as `uv tool install --with` would, with stand-in `ruff`, `shellcheck` and `basedpyright` on PATH and no real
 one (spec 91: the shell and type readers, and basedpyright's whole-project runs at head and base; spec 171: a stand-in `pmd`
 whose `check` reads Java with PMD's rules and whose `cpd` finds copies across every Java file; spec 172: a stand-in `semgrep`
-reading C# and Java, one registry config a language)."""
+reading C# and Java, one registry config a language; spec 279: a stand-in `gitleaks` that, like the real one, reads only the
+first path it is given and honours the branch's .gitleaksignore and gitleaks:allow unless told not to, and a stand-in
+`osv-scanner` naming a lockfile's known vulnerabilities)."""
 
 import json
 import os
 import subprocess
 import sys
+from collections.abc import Callable
 from importlib.metadata import entry_points
 from pathlib import Path
 
@@ -23,7 +26,79 @@ import kit
 
 JUDGES = "rudnik.judges"
 COULD_NOT_RUN = "analyser ruff could not run: "
-ANALYSERS = ("ruff", "shellcheck", "basedpyright", "pmd", "semgrep")
+ANALYSERS = (
+    "ruff",
+    "shellcheck",
+    "basedpyright",
+    "pmd",
+    "semgrep",
+    "gitleaks",
+    "osv-scanner",
+)
+NO_LEAKS = "#!/bin/sh\necho '[]'\n"
+
+# A stand-in gitleaks: `dir --report-format json`'s list for each `SECRET-<word>` on a line of the ONE path it reads, the first
+# it is given, as the real `gitleaks dir` does, the matched word its Secret. Like the real one it skips a fingerprint
+# (`<file>:<rule>:<line>`) listed in the .gitleaksignore of the folder it runs in, unless --gitleaks-ignore-path names
+# another, and a line marked gitleaks:allow, unless --ignore-gitleaks-allow; it exits 0 under --exit-code 0.
+GITLEAKS = """#!{python}
+import json, os, re, sys
+
+args = sys.argv[1:]
+valued = {{"--report-format", "--report-path", "--exit-code", "--config", "--gitleaks-ignore-path"}}
+paths = [a for at, a in enumerate(args) if at and not a.startswith("-") and args[at - 1] not in valued]
+ignore = args[args.index("--gitleaks-ignore-path") + 1] if "--gitleaks-ignore-path" in args else "."
+ignore = os.path.join(ignore, ".gitleaksignore") if os.path.isdir(ignore) else ignore
+ignored = open(ignore, encoding="utf-8").read().split() if os.path.isfile(ignore) else []
+found = []
+with open(paths[0], encoding="utf-8") as text:
+    for row, line in enumerate(text, start=1):
+        secret = re.search(r"SECRET-[a-z]+", line)
+        fingerprint = paths[0] + ":generic-api-key:" + str(row)
+        allowed = "gitleaks:allow" in line and "--ignore-gitleaks-allow" not in args
+        if secret and fingerprint not in ignored and not allowed:
+            found.append({{
+                "RuleID": "generic-api-key",
+                "Description": "Detected a Generic API Key",
+                "StartLine": row,
+                "Match": line.strip(),
+                "Secret": secret.group(),
+                "File": paths[0],
+                "Fingerprint": fingerprint,
+            }})
+print(json.dumps(found))
+sys.exit(0 if args[args.index("--exit-code") + 1] == "0" or not found else 1)
+"""
+
+# A stand-in osv-scanner: `scan --format json`'s results for each `name==version` line of the lockfiles it is given, their
+# vulnerabilities from KNOWN, each group of aliases once in `groups`; like the real one it names each lockfile by its
+# absolute path, exits 1 when it found a vulnerability, and 128 with no output when the lockfiles hold no package.
+OSV = """#!{python}
+import json, os, sys
+
+# Each vulnerability under two aliases, as osv-scanner names them: its groups say which ids are one.
+KNOWN = {{"django==3.0.0": [["PYSEC-2020-31", "GHSA-old-1"]], "requests==2.0.0": [["PYSEC-2014-14", "GHSA-new-1"], ["PYSEC-2015-9"]]}}
+results, packages = [], 0
+for name in [a for a in sys.argv[1:] if a not in ("scan", "--format", "json")]:
+    with open(name, encoding="utf-8") as text:
+        pins = [line.strip() for line in text if "==" in line]
+    packages += len(pins)
+    held = [{{
+        "package": {{"name": pin.split("==")[0], "version": pin.split("==")[1], "ecosystem": "PyPI"}},
+        "vulnerabilities": [{{"id": v, "summary": "known flaw " + g[0]}} for g in KNOWN[pin] for v in g],
+        "groups": [{{"ids": g, "aliases": g, "max_severity": "7.5"}} for g in KNOWN[pin]],
+    }} for pin in pins if pin in KNOWN]
+    if held:
+        results.append({{"source": {{"path": os.path.abspath(name), "type": "lockfile"}}, "packages": held}})
+if not packages:
+    sys.exit(128)
+print(json.dumps({{"results": results}}))
+sys.exit(1 if results else 0)
+"""
 
 # A stand-in ruff: ruff's JSON shape for each line holding a `# <CODE>` marker, its message the code before the marker (so an
 # old and a new finding of the same line say the same). Like ruff, it writes .ruff_cache where it runs unless told not to.
@@ -330,9 +405,15 @@ def _path_without_analysers(to: Path) -> Path:
     return to
 
 
-def test_only_a_finding_the_branch_added_blocks(
-    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
-) -> None:
+def _judge_with(
+    tmp_path: Path,
+    monkeypatch: pytest.MonkeyPatch,
+    log: str = "",
+    scans: str = "",
+    **scripts: str,
+) -> Callable[[str, str, Path, str, str], tuple[list[str], list[str]]]:
+    """The plug-in's judge, installed from plugins/analysers as `uv tool install --with` would (its entry point found in the
+    judges group), on a PATH of tmp_path/bin's stand-ins, one a script, before every program but a real analyser."""
     programs = _path_without_analysers(tmp_path / "programs")
     env = kit.home(tmp_path)
     for name in list(os.environ):
@@ -342,24 +423,12 @@ def test_only_a_finding_the_branch_added_blocks(
         monkeypatch.setenv(name, value)
     stand_in = tmp_path / "bin"
     monkeypatch.setenv("PATH", os.pathsep.join([str(stand_in), str(programs)]))
-    ruff = stand_in / "ruff"
-    runs = tmp_path / "basedpyright.log"
     stand_in.mkdir(exist_ok=True)
-    pmd = stand_in / "pmd"
-    semgrep, scans = stand_in / "semgrep", tmp_path / "semgrep.log"
-    for name, script in (
-        ("shellcheck", SHELLCHECK),
-        ("basedpyright", BASEDPYRIGHT),
-        ("pmd", PMD),
-        ("semgrep", SEMGREP),
-    ):
+    for name, script in scripts.items():
         _ = (stand_in / name).write_text(
-            script.format(python=sys.executable, log=str(runs), scans=str(scans)),
-            encoding="utf-8",
+            script.format(python=sys.executable, log=log, scans=scans), encoding="utf-8"
         )
         (stand_in / name).chmod(0o755)
-
-    # The plug-in, installed from plugins/analysers: its entry point is found in the judges group.
     site = tmp_path / "site"
     site.mkdir()
     assert kit.plugin("analysers", site, monkeypatch) == "rudnik_analysers"
@@ -367,7 +436,26 @@ def test_only_a_finding_the_branch_added_blocks(
     assert [(entry.value, entry.dist and entry.dist.name) for entry in found] == [
         ("rudnik_analysers", "rudnik-analysers")
     ]
-    judge = found[0].load().judge
+    return found[0].load().judge
+
+
+def test_only_a_finding_the_branch_added_blocks(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    runs = tmp_path / "basedpyright.log"
+    semgrep, scans = tmp_path / "bin" / "semgrep", tmp_path / "semgrep.log"
+    judge = _judge_with(
+        tmp_path,
+        monkeypatch,
+        shellcheck=SHELLCHECK,
+        basedpyright=BASEDPYRIGHT,
+        pmd=PMD,
+        semgrep=SEMGREP,
+        gitleaks=NO_LEAKS,
+        log=str(runs),
+        scans=str(scans),
+    )
+    ruff, pmd = tmp_path / "bin" / "ruff", tmp_path / "bin" / "pmd"
 
     # A repo whose base holds an old F401 and whose head adds above it, a new F401 in a new function, an E501 and a new file;
     # whose head moves an old type finding down two lines and adds two new ones, adds a shell script, deletes a file and
@@ -542,3 +630,87 @@ def test_sarif_keeps_a_uri_that_is_not_a_file_as_it_is(
         "HTTPS://example.com/App.java",
         "C:/src/App.java",
     ], said
+
+
+def test_a_secret_or_a_vulnerable_package_the_branch_added_blocks(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """Spec 279: gitleaks runs once on each changed file and osv-scanner on each changed lockfile; only a secret or a known
+    vulnerability the branch added blocks, once under its aliases; one the base already held, moved or not, stays old; a
+    secret swapped on its line is new, and the branch's own .gitleaksignore or gitleaks:allow hides none."""
+    judge = _judge_with(
+        tmp_path, monkeypatch, gitleaks=GITLEAKS, **{"osv-scanner": OSV}
+    )
+    tree = tmp_path / "tree"
+    tree.mkdir()
+    _git(tree, "init", "-q", "-b", "main")
+    _ = (tree / "deploy.yml").write_text("token: SECRET-old\n", encoding="utf-8")
+    _ = (tree / "app.env").write_text("API=SECRET-one\n", encoding="utf-8")
+    _ = (tree / "requirements.txt").write_text("django==3.0.0\n", encoding="utf-8")
+    _git(tree, "add", "-A")
+    _git(tree, "commit", "-q", "-m", "base")
+    # The head moves the old secret down two lines, swaps another for a new one on its line, and adds two in a new file,
+    # one listed in its own .gitleaksignore and one marked gitleaks:allow; its lockfile keeps django's old vulnerability
+    # and adds requests with two; a new web/ lockfile holds no package; a file holds nothing to find.
+    _ = (tree / "deploy.yml").write_text(
+        "# deploy\n\ntoken: SECRET-old\n", encoding="utf-8"
+    )
+    _ = (tree / "app.env").write_text("API=SECRET-two\n", encoding="utf-8")
+    _ = (tree / "settings.env").write_text(
+        "NAME=app\nKEY=SECRET-new\nPASS=SECRET-hidden # gitleaks:allow\n",
+        encoding="utf-8",
+    )
+    _ = (tree / ".gitleaksignore").write_text(
+        "settings.env:generic-api-key:2\n", encoding="utf-8"
+    )
+    _ = (tree / "notes.txt").write_text("nothing here\n", encoding="utf-8")
+    _ = (tree / "requirements.txt").write_text(
+        "django==3.0.0\nrequests==2.0.0\n", encoding="utf-8"
+    )
+    (tree / "web").mkdir()
+    _ = (tree / "web" / "requirements-dev.txt").write_text(
+        "# none yet\n", encoding="utf-8"
+    )
+    _git(tree, "add", "-A")
+    _git(tree, "commit", "-q", "-m", "head")
+    base, head = _git(tree, "rev-parse", "HEAD~1", "HEAD").split()
+
+    blocking, notes = judge(
+        "kit-project",
+        "279-a-secret-or-a-vulnerable-package-the-branch-added-blocks",
+        tree,
+        base,
+        head,
+    )
+    assert sorted(blocking) == [
+        "app.env:1 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 35b6be6ff74a)",
+        "requirements.txt:0 ANALYSER osv-scanner GHSA-new-1 requests 2.0.0: known flaw PYSEC-2014-14",
+        "requirements.txt:0 ANALYSER osv-scanner PYSEC-2015-9 requests 2.0.0: known flaw PYSEC-2015-9",
+        "settings.env:2 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 19d5ae069366)",
+        "settings.env:3 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 e76e8b9fc6d3)",
+    ], blocking
+    assert notes == [], notes
+    assert all("SECRET-" not in line for line in blocking), blocking
+
+    # A gitleaks or osv-scanner that is not on PATH never blocks: each says so in a note.
+    for name in ("gitleaks", "osv-scanner"):
+        (tmp_path / "bin" / name).unlink()
+    blocking, notes = judge(
+        "kit-project",
+        "279-a-secret-or-a-vulnerable-package-the-branch-added-blocks",
+        tree,
+        base,
+        head,
+    )
+    assert (blocking, sorted(notes)) == (
+        [],
+        [
+            "analyser gitleaks could not run: gitleaks is not on PATH",
+            "analyser osv-scanner could not run: osv-scanner is not on PATH",
+        ],
+    ), (blocking, notes)
diff --git i/tests/test_doctor.py w/tests/test_doctor.py
--- i/tests/test_doctor.py
+++ w/tests/test_doctor.py
@@ -90,7 +90,16 @@ CGROUP_FIX = (
 )
 RELOGIN = "log out and back in"
 NOT_ROOTLESS = "not a rootless podman box"
-ANALYSERS = ("ruff", "shellcheck", "basedpyright", "pmd", "semgrep")
+# Spec 279: gitleaks and osv-scanner are analysers too, from pacman.
+ANALYSERS = (
+    "ruff",
+    "shellcheck",
+    "basedpyright",
+    "pmd",
+    "semgrep",
+    "gitleaks",
+    "osv-scanner",
+)
 
 # The fake runtime. Every call is kept in calls.jsonl. `info` and `--version` answer; `build -t <tag>` keeps the tag
 # in images.json with an ID of the build's count (kept in builds, so a tag built again has a new ID);
```

## Acceptance
- [x] Test first: tests/test_analysers.py `test_a_secret_or_a_vulnerable_package_the_branch_added_blocks`, exactly as in the diff
  above. On main it fails at `assert sorted(blocking) == [` (blocking is `[]`). With the two tables it fails there too:
  - without `each = true`, gitleaks read only the first changed file;
  - without `--gitleaks-ignore-path /dev/null`, `settings.env:2 ...` is missing;
  - without `--ignore-gitleaks-allow`, `settings.env:3 ...` is missing;
  - with a reader that leaves the secret's hash out of the message, `app.env:1 ...` is missing.
- [x] tests/test_analysers.py `test_only_a_finding_the_branch_added_blocks` passes with its set-up through `_judge_with` and a
  stand-in gitleaks that finds nothing; its blocking lines and notes are unchanged.
- [x] tests/test_doctor.py `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot` passes with
  `ANALYSERS` naming `gitleaks` and `osv-scanner`, and with its spec 268 asserts (`pmd-dist-<version>-bin.zip`,
  `jre-openjdk`) untouched; on main's README it fails (`('gitleaks', ...)`).
- [x] README.md is 152 lines, and its line 22 differs from main's only in `` `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by
  pacman``; `pytest tests/test_analysers.py tests/test_doctor.py tests/test_doctor_misses.py tests/test_creds.py -x` passes
  and `uv run just check` is green.

## Inputs
- what: the branch's changed files and lockfiles, as the judge already reads them (base and head revisions of the project's
  repository); the JSON gitleaks 8 and osv-scanner 2 print for them, as captured in the What above
- from: the project's repository on this box; api.osv.dev, which osv-scanner asks

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- README.md
- tests/test_analysers.py
- tests/test_doctor.py

## Depends on
- 268-the-readme-gets-pmd-from-its-release-zip-and-the-uninstall-leaves-nothing

## Size
+54 lines in the plug-in, +40 in tools.toml, one README line changed, +175 in tests/test_analysers.py (stand-ins, helper, walk;
the old walk's set-up moves into the helper), +10 in tests/test_doctor.py. Nothing under rudnik/ or tools/.

## Out of scope
- Running the analysers in the gate container instead of on the host, and choosing them by what the project holds: their own
  specs.
- A secret in the branch's history that its final tree no longer holds: gitleaks reads the head's files, as every analyser does.
- A lockfile osv-scanner reads that is not in the table's list (Package.resolved, conan.lock, renv.lock and the like): no one
  has proved it with osv-scanner here yet. A project adds one by laying its own `files` over the table.
- Blocking only a vulnerability that has a fixed version: every new one blocks; a project lays `blocks = []` over the table to
  make them notes.
