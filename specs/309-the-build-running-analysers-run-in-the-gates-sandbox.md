# The build-running analysers run in the gate's sandbox, by default (308 rewritten)

## What
Error Prone, SpotBugs and Roslyn's .NET analysers find real Java and C# defects that PMD, CPD and semgrep do not (a dropped
exception, `equals` across unrelated types, a rethrow that loses its stack), but they compile the branch, which runs its
code, so today's analysers plug-in leaves them out (tools.toml: "they stay in the project's own check"). After this spec they
run by default in every review whose change touches a `*.java` or `*.cs` file, and only in the gate's sandbox:

- A tools.toml table may say `sandbox = true`. Such a table's words never run on this machine: the judge runs them through
  `gate.check` (spec 93) in place of the project's check, in `<state>/<project>/analysers/<spec>/<tool>/tree`, set up by the
  project's own `setup` with the network and built with none, in the project's own image (`from`), with no home and no
  credential, as every gate is. The words run as `sh -c` with `$RUDNIK_TOOLS` first on PATH and write what the table's
  reader reads into `$RUDNIK_OUT` (`.rudnik-analysers/out` of the tree); the names of the files they wrote (`made`) and their
  exit are kept beside it, and the gate keeps that folder (spec 291's `keep`) for the judge to read.
- `gate.check` gains `tools`: a folder inside the state mounted read-only at `/opt/rudnik-tools` and named by
  `RUDNIK_TOOLS` (`mounts.tools_args`, two lines in `sandbox.run`). With `sandbox = "none"` a check given tools answers
  `cannot` and runs nothing.
- The tools folder is `<state>/analysers-tools`: the plug-in's `build.sh`, and each `fetch = [[URL, sha256], ...]` pair of a
  table downloaded here (no code of the branch runs in a download) into `<tool>/<file name>`, kept while its sha256 is the
  pinned one; a `.tgz` is unpacked once beside it as `<file name>.<sha256>.d`, so a new pin is unpacked anew. Whatever else
  the tool's folder holds (an older pin's file or unpacking) is removed first, so build.sh's globs find the pinned files
  alone; build.sh exits 2 unless it finds exactly one `spotbugs.jar`. A download that fails, is not the pinned bytes or is
  no archive `tarfile` unpacks with its `data` filter (`tarfile.TarError`, ReadError and FilterError among them) skips the
  tool.
- Three shipped tables, each `blocks = []` until a measured precision pass says a rule may, as semgrep's are:
  `error-prone` (Error Prone 2.52.0 with its dataflow jar, forked as javac by Maven's compile, `maven.compiler.*` and Apache
  Commons' `commons.compiler.*` properties, or by a Gradle init script; read by a new reader `javac_text`, Error Prone's
  `[CheckName]` lines alone), `spotbugs` (4.9.8 on the compiled classes, SARIF) and `roslyn` (the SDK's own .NET analysers at
  `latest-recommended`, `dotnet build --no-restore` of every solution in the tree in turn (`*.sln`, `*.slnx`, none under
  `bin`, `obj` or `.git`), else of every `*.csproj`, so a changed file of any solution is built; one SARIF log a project
  by an imported props file, a result two builds both gave read once; the worst exit is the run's). The project's image
  holds its JDK and Maven or Gradle, or its .NET SDK; its setup fills `$RUDNIK_DEPS/m2` (Maven), `$RUDNIK_DEPS/gradle`
  (Gradle) or restores its NuGet packages (`NUGET_PACKAGES` under `$RUDNIK_DEPS`). The README's analysers row says so.
- The `sarif` reader joins a result's `uriBaseId` to its run's `originalUriBaseIds` (SpotBugs names files under the source
  folder) and passes over a result with no location (Roslyn's assembly-level ones) instead of calling the output no SARIF.
  A path under `/work`, where the sandbox sees the tree, is read as the tree's.
- As for every other table, only a finding on a changed file that the base has not blocks or is a note: the head is built
  first; the base is built only when the head gave a finding on a changed file.
- Where no sandbox is: one note, never a failure: `analysers error-prone, spotbugs skipped: they build the branch, which runs
  its code, so only in the gate's sandbox, and <why>` (`config.toml says sandbox = "none", which runs every command on this
  machine`, the runtime missing from PATH, or no `rudnik init`). A build that fails with no finding, one past the gate's
  minutes, a setup that fails, a missing image or download: one note each, `analyser <tool> skipped: <why>`, never a block
  and never a failed judge. A build that failed with findings (Error Prone's errors fail javac) is read.
- Every kept output file the reader reads is read, each on its own: a file it cannot read (a log a failed build left half
  written), or a file `made` names that the gate's keep left out (its 20 MiB in all, `gate.KEEP_BYTES`), never drops the
  others' findings. Each such gap is one note beside the findings, `analyser <tool> read in part: <why>` (`1 of its 15
  output files unread: its output is not SARIF: ...`, `the gate kept 3 of its 4 output files, 20 MiB in all`); a run that
  read no finding is skipped with the build's exit when it failed, else with its gaps; one that exited 0 with no gap and
  no finding is clean. A base run with a gap cannot say what the base had, so a head finding its unread output may have
  held would read as new: the tool is skipped, `analyser <tool> skipped: on the base <sha>, read in part: <gaps>`, and
  no head finding of it is a note.
- doctor's `unset` passes over a sandbox table: its words run in the project's image, not on this box.

Trial (outside the walks): the three tables' words in podman with `--network none --cap-drop ALL --security-opt
no-new-privileges --pids-limit 1024 --memory 4096m`, after a setup with the network, on apache/commons-cli (Maven, image
maven:3-eclipse-temurin-21): Error Prone 42 diagnostics in 5 s, SpotBugs 27 results in 7 s; on serilog/serilog (image
dotnet/sdk:10.0): 15 SARIF logs, 870 results, in 7 s (one project of its solution failed, exit 1: the logs were read); the readers map all of them to tree paths (`src/...`, `test/...`).
A planted dropped exception and `String.equals(Integer)` in a Maven project gave Error Prone's `DeadException` and
`EqualsIncompatibleType` and SpotBugs' `RV_EXCEPTION_NOT_THROWN` and `EC_UNRELATED_TYPES`; a planted `throw e;` and an
unused `ToUpper()` gave Roslyn's CA2200 and CA1806. Without `commons.compiler.*`, commons-cli's parent never forked Error
Prone's javac and the build "passed" with no diagnostic: build.sh now exits 2 when javac with Error Prone never ran. A
project that targets .NET 10 under SDK 9 exits 1 with no SARIF: skipped.

This rewrites spec 308, stopped after three builds without a landing: its builds' code is this diff, whole. Their two
gates went red on tests/test_stops.py and tests/test_plan_tick.py walks running past the 60 s unit bound on boxes at load
60-110, not on a fault of the branch: serially on one box those walks take 25-40 s on main and on the branch alike (main
38, 29, 26, 25 s; the branch 40, 32, 27, 25 s).

The change, as 308's builds left it (its locked walk, `test_a_truncated_download_skips_the_tool` beside it, and the
review's fixes: a pinned archive that does not unpack, an unpacking kept past a new pin, one unread output dropping every
finding, an output the keep left out read as clean, a truncated download, an absolute SARIF URI), renumbered 309 and
trial-built on main 20fabc69 in localhost/agent-base:pinned with `--network none`: the Acceptance's suites 32 passed;
`just check` 497 passed (`FLEET_UNIT_SECONDS=300`, the box at load 60); ruff and privacy clean. 309's review then found
two holes, mended in the diff below: a base run read in part let a finding its unread output held read as new (`_built`
now skips the tool), and Roslyn built the first root solution alone (build.sh now builds every solution, else every
project, and `_boxed` reads a result two builds gave once). The diff also drops a third test,
`test_an_absolute_uri_under_a_base_is_read_as_itself`: a spec locks at most two (CLAUDE.md). The mended diff applies to
main f9f0ec1c; there the Acceptance's suites 31 passed, ruff 0.16.10 is clean, and shellcheck gives only its two infos on
build.sh lines that were already there. The Roslyn loop was not re-run on a .NET project. Exactly:

```diff
diff --git a/README.md b/README.md
index 2bf8742e..315c5394 100644
--- a/README.md
+++ b/README.md
@@ -113,7 +113,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | Plug-in | What it adds | Its settings |
 |---|---|---|
 | `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. |
-| `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. |
+| `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. Error Prone, SpotBugs and Roslyn's analysers build the branch, so they run only in the gate's sandbox, with no network; a box without one, a failed build or one past the gate's minutes skips them with a note. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. For those three the project's `from` names an image with its JDK and Maven or Gradle, or its .NET SDK, and its `setup` fills `$RUDNIK_DEPS/m2` or `$RUDNIK_DEPS/gradle`, or restores its NuGet packages into `$RUDNIK_DEPS`. |
 | `plugins/board`, `plugins/looks` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. A spec's `**you:**` box that names a page (`/thing at 375px`) gets that page's shots taken in the gate's sandbox by the project's own browser and kept for the owner. | looks: `[looks] command`: `command = "just shots"` under `[looks]` in `.rudnik.toml`, writing PNG files into `.rudnik-looks/`. `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
 | `plugins/gpu`, `plugins/bench` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. One whose `## Needs` has `- bench:<name>` gets that bench measured on main and on the branch in the gate's sandbox: slower past the threshold blocks, else a note names both medians. | gpu: none; bench: `[bench] command`: `command = "just bench"` and `[bench] threshold`: `threshold = 5` (percent), under `[bench]` in `.rudnik.toml`. |
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
diff --git a/plugins/analysers/rudnik_analysers/__init__.py b/plugins/analysers/rudnik_analysers/__init__.py
index 4568abc1..8c676770 100644
--- a/plugins/analysers/rudnik_analysers/__init__.py
+++ b/plugins/analysers/rudnik_analysers/__init__.py
@@ -1,9 +1,11 @@
 """The analysers judge (spec 90): static analysers read the branch before the review; only a finding the branch added, of
 a rule that names a flaw by definition, blocks. Every other new finding is a note, and so is a tool that cannot run. A
 finding is matched by what it says, not by its line, so an edit above an old finding leaves it old. The tools: ruff,
-shellcheck, basedpyright, and PMD and CPD for Java (spec 171), which run no build: Error Prone, Infer and SpotBugs would
-run the branch's code outside the sandbox. cpd reads every Java file, as basedpyright does: a copy shows only among those.
-gitleaks names a secret in a changed file and osv-scanner a known vulnerability of a changed lockfile's packages (spec 279).
+shellcheck, basedpyright, and PMD and CPD for Java (spec 171), which run no build. cpd reads every Java file, as basedpyright
+does: a copy shows only among those. gitleaks names a secret in a changed file and osv-scanner a known vulnerability of a
+changed lockfile's packages (spec 279). Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code, so
+a `sandbox` table runs only in the gate's sandbox (spec 309): the project's setup with the network, the build with none, its
+pinned `fetch` downloads mounted read-only; with no sandbox, or a build that fails or runs out of time, it is skipped in one line.
 
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
 """
@@ -11,22 +13,43 @@ Install it beside the core: `uv tool install --force <checkout> --with <checkout
 import fnmatch
 import functools
 import hashlib
+import http.client
 import json
+import os
+import posixpath
+import re
+import shlex
 import shutil
 import subprocess
+import tarfile
 import tempfile
 import tomllib
+import urllib.request
 from collections import defaultdict
 from collections.abc import Callable
 from dataclasses import dataclass
 from pathlib import Path
-from urllib.parse import unquote, urlparse
+from urllib.parse import unquote, urljoin, urlparse
 from xml.etree import ElementTree  # expat: no external entity, expansion capped
 
-from rudnik import conf, project
+from rudnik import cli, conf, gate, project, sandbox
 
 TOOLS = Path(__file__).with_name("tools.toml")
+BUILD_SCRIPT = Path(__file__).with_name("build.sh")
 TIMEOUT_SECONDS = 300
+FETCH_SECONDS = 300
+BUILT = ".rudnik-analysers"  # what a sandbox table's run writes in the gate's tree, kept (spec 309)
+TEMP = ".rudnik-"  # a download or unpacking not yet in place, which no other judge's pruning removes
+# The check's line in the gate's sandbox: the tool's words with RUDNIK_TOOLS (the fetched folder, build.sh in it) on PATH,
+# writing into RUDNIK_OUT; the names of what it wrote and its exit are kept beside, so a failed build is read, not a red
+# gate, and a file the gate's keep left out is known.
+BUILD = (
+    f'rm -rf {BUILT}; export RUDNIK_OUT="$PWD/{BUILT}/out" PATH="$RUDNIK_TOOLS:$PATH"; mkdir -p "$RUDNIK_OUT" || exit; '
+    f'{{words}}; code=$?; (cd "$RUDNIK_OUT" && find . -type f -print0) > {BUILT}/made; echo "$code" > {BUILT}/exit'
+)
+JAVAC = re.compile(
+    r"^(.+\.java):(\d+): (?:error|warning): \[([A-Z]\w*)\] (.+)$", re.MULTILINE
+)
 MAX_NOTES = 20
 SYMBOL_STARTS = ("def ", "class ", "async def ")
 FILES = "{files}"
@@ -61,6 +84,8 @@ class Tool:
     exits: tuple[int, ...]
     whole: bool
     each: bool
+    sandbox: bool
+    fetch: dict[str, str]
 
 
 def ruff_json(output: str) -> list[Said]:
@@ -124,12 +149,22 @@ def basedpyright_json(output: str) -> list[Said]:
 
 
 def sarif(output: str) -> list[Said]:
-    """Read SARIF 2.1.0's results, a `file:` URI (PMD writes absolute ones) as a path."""
+    """Read SARIF 2.1.0's results, a `file:` URI (PMD writes absolute ones) as a path, one under a `uriBaseId` its run's
+    `originalUriBaseIds` names resolved against that base (SpotBugs': the source folder); a result at no location says no line."""
     try:
         found: list[Said] = []
-        for item in (i for r in json.loads(output)["runs"] for i in r["results"]):
+        runs = json.loads(output)["runs"]
+        for bases, item in (
+            (r.get("originalUriBaseIds") or {}, i) for r in runs for i in r["results"]
+        ):
+            if not item.get("locations"):
+                continue
             at = item["locations"][0]["physicalLocation"]
-            uri = str(at["artifactLocation"]["uri"])
+            uri, base = (
+                str(at["artifactLocation"]["uri"]),
+                at["artifactLocation"].get("uriBaseId"),
+            )
+            uri = urljoin(str(bases[base]["uri"]), uri) if base in bases else uri
             name = unquote(urlparse(uri).path) if uri[:5].lower() == "file:" else uri
             rule, text = str(item["ruleId"]), str(item["message"]["text"])
             found.append((rule, name, int(at["region"]["startLine"]), text))
@@ -208,6 +243,15 @@ def osv_json(output: str) -> list[Said]:
         raise CouldNotRunError(f"its output is not osv-scanner's JSON: {err}") from err
 
 
+def javac_text(output: str) -> list[Said]:
+    """javac's diagnostics of Error Prone's checks, `<file>:<line>: warning: [Check] message`; javac's own (`[deprecation]`,
+    an error with no check) are not Error Prone's."""
+    return [
+        (rule, path, int(line), text)
+        for path, line, rule, text in JAVAC.findall(output)
+    ]
+
+
 READERS: dict[str, Callable[[str], list[Said]]] = {
     "ruff_json": ruff_json,
     "shellcheck_json1": shellcheck_json1,
@@ -216,6 +260,7 @@ READERS: dict[str, Callable[[str], list[Said]]] = {
     "cpd_xml": cpd_xml,
     "gitleaks_json": gitleaks_json,
     "osv_json": osv_json,
+    "javac_text": javac_text,
 }
 
 
@@ -246,8 +291,19 @@ def _tool(name: str, table: object) -> Tool:
         raise CouldNotRunError(f"its reader {reader!r} is none of {sorted(READERS)}")
     command, files = _words(table, "command"), _words(table, "files")
     whole, each = table.get("whole", False), table.get("each", False)
-    if not isinstance(whole, bool) or not isinstance(each, bool):
-        raise CouldNotRunError("its whole or each is not a boolean")
+    boxed, fetch = table.get("sandbox", False), table.get("fetch", [])
+    if not (
+        isinstance(whole, bool) and isinstance(each, bool) and isinstance(boxed, bool)
+    ):
+        raise CouldNotRunError("its whole, each or sandbox is not a boolean")
+    pairs: list[object] = fetch if isinstance(fetch, list) else [None]  # pyright: ignore[reportUnknownVariableType] -- TOML's list
+    pins = [
+        p
+        for p in pairs
+        if isinstance(p, list) and len(p) == 2 and all(isinstance(w, str) for w in p)
+    ]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType] -- checked
+    if len(pins) != len(pairs):
+        raise CouldNotRunError("its fetch is not a list of [URL, sha256] pairs")
     return Tool(
         name,
         command,
@@ -257,6 +313,8 @@ def _tool(name: str, table: object) -> Tool:
         _exits(table),
         whole,
         each,
+        boxed,
+        {str(url): str(pin) for url, pin in pins},  # pyright: ignore[reportUnknownVariableType] -- two strings each
     )
 
 
@@ -272,6 +330,8 @@ def unset() -> str | None:
             tool = _tool("unset", table)
         except CouldNotRunError:
             continue  # the judge names a broken table itself, as a note
+        if tool.sandbox:
+            continue  # its words run in the project's image, never on this box
         wanted = held is None or _matching(tool, held)
         if wanted and shutil.which(tool.command[0]) is None:
             words.add(tool.command[0])
@@ -377,14 +437,14 @@ def _run(tool: Tool, root: Path, paths: list[str]) -> list[Finding]:
         raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s") from err
     except OSError as err:
         raise CouldNotRunError(str(err)) from err
-    return _findings(tool, root, output)
+    return _findings(tool, root, tool.reader(output))
 
 
-def _findings(tool: Tool, root: Path, output: str) -> list[Finding]:
-    """The tool's output read into findings, each with its symbol and line text from root's files."""
+def _findings(tool: Tool, root: Path, said: list[Said]) -> list[Finding]:
+    """What the tool's reader read, as findings, each with its symbol and line text from root's files."""
     texts: dict[str, list[str]] = {}
     found: list[Finding] = []
-    for rule, filename, line, message, *about in tool.reader(output):
+    for rule, filename, line, message, *about in said:
         path = _relative(root, filename)
         if path not in texts:
             texts[path] = _lines(root / path)
@@ -479,22 +539,229 @@ def judge(
     project_name: str, spec: str, tree: Path, base: str, head: str
 ) -> tuple[list[str], list[str]]:
     """Spec 89's judge: the blocking lines (a new finding of a blocking rule) and the notes."""
-    del project_name, spec  # one judging for any project and spec
     names = _git(tree, "diff", "--name-only", "-z", base, head, "--").split("\0")
     changed = [name for name in names if name and (tree / name).is_file()]
     blocking: list[Finding] = []
     others: list[Finding] = []
     failed: list[str] = []
+    boxed: list[Tool] = []
     with tempfile.TemporaryDirectory(prefix="rudnik-analysers-") as scratch:
         base_root = functools.cache(lambda: _unpack(tree, base, Path(scratch)))
+        found: list[tuple[Tool, list[Finding]]] = []
         for name, table in _tables().items():
             try:
                 tool = _tool(name, table)
-                new = _judge_tool(tool, tree, base, head, changed, base_root)
+                if tool.sandbox:
+                    boxed += [tool] if _matching(tool, changed) else []
+                    continue
+                found.append(
+                    (tool, _judge_tool(tool, tree, base, head, changed, base_root))
+                )
             except CouldNotRunError as err:
                 failed.append(f"analyser {name} could not run: {err}")
-                continue
-            for finding in sorted(new, key=lambda f: (f.path, f.line)):
-                ruled = "*" in tool.blocks or finding.rule in tool.blocks
-                (blocking if ruled else others).append(finding)
+        why = _no_sandbox() if boxed else None
+        if why is not None:
+            named = ", ".join(tool.name for tool in boxed)
+            failed.append(
+                f"analysers {named} skipped: they build the branch, which runs its code, so only in the gate's sandbox, and {why}"
+            )
+            boxed = []
+        for tool in boxed:
+            try:
+                at = (project_name, spec, tree, base, head)
+                new, gaps = _built(tool, at, changed, base_root)
+                found.append((tool, new))
+                failed += [f"analyser {tool.name} read in part: {gap}" for gap in gaps]
+            except (CouldNotRunError, OSError) as err:  # never a failed judge
+                failed.append(f"analyser {tool.name} skipped: {err}")
+    for tool, new in found:
+        for finding in sorted(new, key=lambda f: (f.path, f.line)):
+            ruled = "*" in tool.blocks or finding.rule in tool.blocks
+            (blocking if ruled else others).append(finding)
     return [_line(finding) for finding in blocking], _notes(others) + failed
+
+
+def _no_sandbox() -> str | None:
+    """Why this box has no sandbox for the branch's build, or None when its container runtime is on PATH."""
+    if conf.load().get("sandbox") == "none":
+        return 'config.toml says sandbox = "none", which runs every command on this machine'
+    try:
+        runtime = sandbox.machine_runtime("")
+    except cli.Refused as err:
+        return str(err)
+    return None if shutil.which(runtime) else f"{runtime} is not on PATH"
+
+
+def _built(
+    tool: Tool,
+    at: tuple[str, str, Path, str, str],
+    changed: list[str],
+    scratch: Callable[[], Path],
+) -> tuple[list[Finding], list[str]]:
+    """A sandbox table's new findings on the changed files and what of its output went unread: its build on head in the
+    gate's sandbox, then on base only when head gave one. A base run that fails or leaves a gap raises, naming the base:
+    a finding its unread output held would read as new."""
+    project_name, spec, tree, base, head = at
+    tools = _fetched(tool)
+    wanted = set(changed)
+    run = functools.partial(_boxed, tool, project_name, spec, tree, tools=tools)
+    found, gaps = run(head, base, tree)
+    heads = [f for f in found if f.path in wanted]
+    if not heads:
+        return [], gaps
+    try:
+        found, lost = run(base, base, scratch())
+    except CouldNotRunError as err:
+        raise CouldNotRunError(f"on the base {base[:12]}, {err}") from err
+    if lost:  # what the base's unread output held cannot be told old
+        raise CouldNotRunError(
+            f"on the base {base[:12]}, read in part: {'; '.join(lost)}"
+        )
+    bases = [f for f in found if f.path in wanted]
+    return _new(heads, bases), gaps
+
+
+def _boxed(
+    tool: Tool,
+    project_name: str,
+    spec: str,
+    tree: Path,
+    commit: str,
+    base: str,
+    root: Path,
+    *,
+    tools: Path,
+) -> tuple[list[Finding], list[str]]:
+    """The tool's findings on commit and what of its output went unread, its words run by gate.check in place of the
+    check, tools mounted; root holds commit's files to read each line from. Every kept file the reader reads is read; one
+    it cannot, or one the gate's keep left out, is a gap. A run that wrote no finding and exited non-zero, or left a gap,
+    gave none: it raises."""
+    folder = conf.state_dir() / project_name / "analysers" / spec / tool.name
+    folder.mkdir(parents=True, exist_ok=True)
+    log = folder / gate.LOG
+    start = log.stat().st_size if log.exists() else 0
+    words = shlex.join(word for word in tool.command if word != FILES)
+    try:
+        line = gate.check(
+            project_name,
+            tree,
+            commit,
+            base,
+            folder,
+            command=BUILD.format(words=words),
+            keep=BUILT,
+            tools=tools,
+        )
+    except cli.Refused as err:  # no image for the project, say
+        line = f"cannot {err}"
+    if line != "green":
+        raise CouldNotRunError(f"the gate's sandbox gave: {line}")
+    kept, written = folder / BUILT, folder / BUILT / "out"
+    try:
+        code = int((kept / "exit").read_text(encoding="utf-8"))
+        listed = (kept / "made").read_text(encoding="utf-8", errors="replace")
+        made = set(listed.split("\0")) - {""}
+    except (OSError, ValueError) as err:
+        raise CouldNotRunError("its run in the sandbox left no exit status") from err
+    outputs = sorted(p for p in written.rglob("*") if p.is_file())
+    held = {f"./{p.relative_to(written).as_posix()}" for p in outputs}
+    gaps: list[str] = []
+    if made - held:  # past the gate's keep, which copies no file over its room
+        mib = gate.KEEP_BYTES >> 20
+        gaps.append(
+            f"the gate kept {len(made & held)} of its {len(made)} output files, {mib} MiB in all"
+        )
+    said: list[Said] = []
+    unread: list[str] = []
+    for p in outputs:
+        try:
+            said += tool.reader(p.read_text(encoding="utf-8", errors="replace"))
+        except CouldNotRunError as err:
+            unread.append(str(err))
+    if unread:
+        gaps.append(
+            f"{len(unread)} of its {len(outputs)} output files unread: {unread[0]}"
+        )
+    if not said and gaps and code == 0:
+        raise CouldNotRunError("; ".join(gaps))
+    if code != 0 and not said:
+        with log.open("rb") as out:
+            _ = out.seek(start)
+            tail = [
+                row
+                for row in out.read().decode(errors="replace").splitlines()
+                if row.strip()
+            ]
+        raise CouldNotRunError(
+            f"its build exited {code} in the gate's sandbox: {tail[-1].strip() if tail else 'no output'}"
+        )
+    once = dict.fromkeys(_in_work(each) for each in said)  # a project two builds read
+    return _findings(tool, root, list(once)), gaps
+
+
+def _in_work(said: Said) -> Said:
+    """said with its file as the tree's path: one under the sandbox's /work made relative, as the build saw the tree there."""
+    folded = posixpath.normpath(said[1])
+    work = sandbox.WORK + "/"
+    name = folded.removeprefix(work)
+    return (said[0], name, *said[2:])  # pyright: ignore[reportReturnType] -- four or five fields, as said had
+
+
+def _fetched(tool: Tool) -> Path:
+    """The state's folder of the sandbox tables' tools: build.sh, and each of tool's `fetch` URLs saved by its name in a
+    folder named for the tool, kept while its sha256 is the pinned one; a .tgz is unpacked once beside it, as
+    `<name>.<sha256>.d`. Whatever else the tool's folder holds, an older pin's, goes: build.sh's globs find these alone."""
+    root = conf.state_dir() / "analysers-tools"
+    script = root / BUILD_SCRIPT.name
+    root.mkdir(parents=True, exist_ok=True)
+    if not script.is_file() or script.read_bytes() != BUILD_SCRIPT.read_bytes():
+        _publish(script, BUILD_SCRIPT.read_bytes())
+    script.chmod(0o755)
+    folder = root / tool.name
+    pinned = {url.rsplit("/", 1)[-1]: pin for url, pin in tool.fetch.items()}
+    names = {*pinned, *(f"{name}.{pin}.d" for name, pin in pinned.items())}
+    for old in sorted(folder.iterdir()) if folder.is_dir() else []:
+        if old.name not in names and not old.name.startswith(TEMP):
+            if old.is_dir() and not old.is_symlink():
+                shutil.rmtree(old)
+            else:
+                old.unlink()
+    for url, pin in tool.fetch.items():
+        saved = folder / url.rsplit("/", 1)[-1]
+        if not saved.is_file() or hashlib.sha256(saved.read_bytes()).hexdigest() != pin:
+            try:
+                with urllib.request.urlopen(url, timeout=FETCH_SECONDS) as answer:
+                    data: bytes = answer.read()
+            except (OSError, ValueError, http.client.HTTPException) as err:
+                raise CouldNotRunError(f"{url} could not be fetched: {err}") from err
+            got = hashlib.sha256(data).hexdigest()
+            if got != pin:
+                raise CouldNotRunError(f"{url} has sha256 {got}, not the pinned {pin}")
+            saved.parent.mkdir(parents=True, exist_ok=True)
+            _publish(saved, data)
+        unpacked = saved.with_name(f"{saved.name}.{pin}.d")
+        if saved.name.endswith((".tgz", ".tar.gz")) and not unpacked.is_dir():
+            made = tempfile.mkdtemp(dir=saved.parent, prefix=TEMP)
+            try:
+                with tarfile.open(saved) as archive:
+                    archive.extractall(made, filter="data")
+                os.replace(made, unpacked)
+            except tarfile.TarError as err:  # pinned, yet no safe archive
+                shutil.rmtree(made)
+                raise CouldNotRunError(
+                    f"{url} could not be unpacked: {cli.one_line(str(err))}"
+                ) from err
+            except OSError:  # another judge unpacked it first, or the disk said no
+                shutil.rmtree(made)
+                if not unpacked.is_dir():
+                    raise
+    return root
+
+
+def _publish(path: Path, data: bytes) -> None:
+    """path holding data, whole or not at all: another judge may read it at once."""
+    with tempfile.NamedTemporaryFile(
+        dir=path.parent, prefix=TEMP, delete=False
+    ) as file:
+        _ = file.write(data)
+    os.replace(file.name, path)
diff --git a/plugins/analysers/rudnik_analysers/build.sh b/plugins/analysers/rudnik_analysers/build.sh
new file mode 100644
index 00000000..5093621f
--- /dev/null
+++ b/plugins/analysers/rudnik_analysers/build.sh
@@ -0,0 +1,65 @@
+#!/bin/sh
+# The build-running analysers (spec 309), run in the gate's sandbox with no network, in the tree's root: $1 names the tool.
+# Each writes what its reader reads into $RUDNIK_OUT; the folder this file is in holds the fetched tools. The project's setup
+# has filled $RUDNIK_DEPS: Maven's repository in m2, Gradle's home in gradle, NuGet's packages as its restore left them.
+# Exit 2 is a build that could not analyse: the judge names the tool skipped, never the code clean.
+tools=$(cd "$(dirname "$0")" && pwd) tool=${1:-} out=${RUDNIK_OUT:?} java=${JAVA_HOME:+$JAVA_HOME/bin/}
+work=$(mktemp -d) || exit 2
+trap 'rm -rf "$work"' EXIT
+if [ -f pom.xml ]; then  # a policy plugin judges the project, not the change
+    set -- mvn -B -q -o "-Dmaven.repo.local=$RUDNIK_DEPS/m2" -Drat.skip -Dcheckstyle.skip -Denforcer.skip -Dspotless.check.skip
+elif [ -f build.gradle ] || [ -f build.gradle.kts ]; then
+    export GRADLE_USER_HOME="$RUDNIK_DEPS/gradle"
+    if [ -x gradlew ]; then set -- ./gradlew -q --offline --no-daemon; else set -- gradle -q --offline --no-daemon; fi
+else
+    set --
+fi
+case $tool in
+error-prone)
+    [ $# -gt 0 ] || { echo "build.sh: no pom.xml or build.gradle to build" >&2; exit 2; }
+    # javac with Error Prone's plug-in, which the build forks for every compile; its diagnostics go to javac.txt as well
+    {
+        echo '#!/bin/sh'
+        printf 'exec %sjavac' "$java"
+        for p in api file main model parser processing tree util; do printf ' -J--add-exports=jdk.compiler/com.sun.tools.javac.%s=ALL-UNNAMED' "$p"; done
+        printf ' -J--add-opens=jdk.compiler/com.sun.tools.javac.code=ALL-UNNAMED -J--add-opens=jdk.compiler/com.sun.tools.javac.comp=ALL-UNNAMED'
+        printf ' -XDcompilePolicy=simple --should-stop=ifError=FLOW -XDaddTypeAnnotationsToSymbol=true'
+        printf ' -processorpath "%s" -Xplugin:ErrorProne "$@" 2>> "%s/javac.txt"\n' "$(printf '%s:' "$tools"/error-prone/*.jar)" "$out"
+    } > "$work/javac-ep" && chmod +x "$work/javac-ep" || exit 2
+    if [ -f pom.xml ]; then  # Apache Commons' parent forks by its own commons.compiler.* properties, which beat maven.compiler.*
+        "$@" compile -Dmaven.compiler.fork=true -Dmaven.compiler.showWarnings=true "-Dmaven.compiler.executable=$work/javac-ep" \
+            -Dcommons.compiler.fork=true "-Dcommons.compiler.javac=$work/javac-ep" >&2
+    else
+        echo 'allprojects { tasks.withType(JavaCompile).configureEach { options.fork = true; options.forkOptions.executable = System.getenv("JAVAC_EP") } }' > "$work/ep.gradle"
+        JAVAC_EP="$work/javac-ep" "$@" -I "$work/ep.gradle" classes >&2
+    fi
+    code=$?
+    [ -f "$out/javac.txt" ] || { echo "build.sh: the build never ran javac with Error Prone" >&2; exit 2; }
+    exit "$code" ;;
+spotbugs)
+    [ $# -gt 0 ] || { echo "build.sh: no pom.xml or build.gradle to build" >&2; exit 2; }
+    if [ -f pom.xml ]; then "$@" compile >&2; else "$@" classes >&2; fi || exit 2
+    find . \( -path '*/target/classes' -o -path '*/build/classes/java/main' \) -type d > "$work/classes"
+    [ -s "$work/classes" ] || { echo "build.sh: the build left no classes" >&2; exit 2; }
+    sources=$(find . -path '*/src/main/java' -type d | tr '\n' ':')
+    set -- "$tools"/spotbugs/*.d/spotbugs-*/lib/spotbugs.jar
+    [ $# -eq 1 ] && [ -f "$1" ] || { echo "build.sh: not one spotbugs.jar among the fetched tools" >&2; exit 2; }
+    tr '\n' '\0' < "$work/classes" | xargs -0 "${java}java" -jar "$1" -textui -quiet -effort:max -sourcepath "$sources" -sarif="$out/spotbugs.sarif" >&2 ;;
+roslyn)
+    # every project's own SARIF log, by a props file MSBuild reads before each project's
+    printf '%s\n' '<Project><PropertyGroup><ErrorLog>$(RudnikOut)/$(MSBuildProjectName).$([System.Guid]::NewGuid().ToString("N")).sarif,version=2.1</ErrorLog></PropertyGroup></Project>' > "$work/roslyn.props"
+    # every solution in the tree, else every C# project: a changed file may belong to any one of them
+    find . \( -name bin -o -name obj -o -name .git \) -prune -o \( -name '*.sln' -o -name '*.slnx' \) -type f -print | sort > "$work/targets"
+    [ -s "$work/targets" ] || find . \( -name bin -o -name obj -o -name .git \) -prune -o -name '*.csproj' -type f -print | sort > "$work/targets"
+    [ -s "$work/targets" ] || { echo "build.sh: no solution or C# project to build" >&2; exit 2; }
+    code=0
+    while IFS= read -r target; do
+        dotnet build "$target" --no-restore --no-incremental -p:EnableNETAnalyzers=true -p:AnalysisLevel=latest-recommended \
+            -p:TreatWarningsAsErrors=false -p:WarningsAsErrors= "-p:CustomBeforeMicrosoftCommonProps=$work/roslyn.props" \
+            "-p:RudnikOut=$out" >&2 || code=$?
+    done < "$work/targets"
+    exit "$code" ;;
+*)
+    echo "build.sh: no tool ${tool:-named}: error-prone, spotbugs or roslyn" >&2
+    exit 2 ;;
+esac
diff --git a/plugins/analysers/rudnik_analysers/tools.toml b/plugins/analysers/rudnik_analysers/tools.toml
index 4631d65f..563256a2 100644
--- a/plugins/analysers/rudnik_analysers/tools.toml
+++ b/plugins/analysers/rudnik_analysers/tools.toml
@@ -28,8 +28,8 @@ exits = [0, 1]
 whole = true
 blocks = ["reportUndefinedVariable", "reportPossiblyUnboundVariable"]
 
-# PMD and CPD read the Java files they are given and run no build; Error Prone, Infer and SpotBugs run the project's build,
-# which executes the branch's code, so they stay in the project's own check. PMD 7 takes its files after `-d`.
+# PMD and CPD read the Java files they are given and run no build; Error Prone and SpotBugs run the project's build,
+# which executes the branch's code, so they are sandbox tables (below). PMD 7 takes its files after `-d`.
 [pmd]
 command = ["pmd", "check", "--no-progress", "--no-fail-on-violation", "--format", "sarif", "--rulesets", "rulesets/java/quickstart.xml", "-d", "{files}"]
 files = ["*.java"]
@@ -47,7 +47,7 @@ whole = true
 blocks = []
 
 # semgrep reads the files it is given, one registry config a language; it blocks nothing until a measured precision pass says
-# a rule may. Roslyn's analysers and InspectCode run restore and the build, which executes the branch, so they stay out.
+# a rule may. Roslyn's analysers build the branch, so theirs is a sandbox table (below).
 [semgrep-csharp]
 command = ["semgrep", "scan", "--sarif", "--metrics=off", "--disable-version-check", "--config", "p/csharp", "{files}"]
 files = ["*.cs"]
@@ -100,3 +100,35 @@ files = [
 reader = "osv_json"
 exits = [0, 1, 128]
 blocks = ["*"]
+
+# Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
+# in the gate's sandbox, through gate.check, with the project's own image (`from`: a JDK and Maven or Gradle, or the .NET SDK)
+# and what its setup put in $RUDNIK_DEPS (m2, gradle, its NuGet restore); never on this machine. Its words run with the
+# folder of build.sh and of the `fetch` downloads ([URL, sha256] pairs, fetched here, mounted read-only) first on PATH,
+# writing into $RUDNIK_OUT. A box with no sandbox skips them in one line; a build that fails or outlasts the gate is skipped.
+# They block nothing until a measured precision pass says a rule may.
+[error-prone]
+command = ["build.sh", "error-prone"]
+files = ["*.java"]
+reader = "javac_text"
+sandbox = true
+blocks = []
+fetch = [
+    ["https://repo1.maven.org/maven2/com/google/errorprone/error_prone_core/2.52.0/error_prone_core-2.52.0-with-dependencies.jar", "3efb5a1d65ebcb68dd8dfb228f0c05943a551b5d740455bf166df6e0e302b6bb"],
+    ["https://repo1.maven.org/maven2/io/github/eisop/dataflow-errorprone/3.41.0-eisop1/dataflow-errorprone-3.41.0-eisop1.jar", "10434fba4e53f55fa9c76904cde414b918932548c9dfc4e2d634ac05ff7a7d10"],
+]
+
+[spotbugs]
+command = ["build.sh", "spotbugs"]
+files = ["*.java"]
+reader = "sarif"
+sandbox = true
+blocks = []
+fetch = [["https://github.com/spotbugs/spotbugs/releases/download/4.9.8/spotbugs-4.9.8.tgz", "2eb8e0f2b223c22ffa2ce0c1cf1be4127dde19d240b8f7ce69a5fd3ad5c36ff3"]]
+
+[roslyn]
+command = ["build.sh", "roslyn"]
+files = ["*.cs"]
+reader = "sarif"
+sandbox = true
+blocks = []
diff --git a/rudnik/gate.py b/rudnik/gate.py
index 1560cc67..6a5194ab 100644
--- a/rudnik/gate.py
+++ b/rudnik/gate.py
@@ -127,10 +127,12 @@ def check(
     only: Sequence[str] = (),
     command: str | None = None,
     keep: str = "",
+    tools: Path | None = None,
 ) -> str:
     """The gate's line on commit of repo, cloned into folder/tree and set up into folder/deps, as the gate does; command,
     when given, runs in place of the project's check (spec 287), in the same sandbox; keep, when given, names a folder
-    of the tree whose files the run made are copied to folder/keep before the tree goes (spec 291)."""
+    of the tree whose files the run made are copied to folder/keep before the tree goes (spec 291); tools, when given, is
+    mounted read-only in the check's sandbox (spec 309)."""
     state = conf.state_dir().resolve()
     home, tree = state / project_name, folder / "tree"
     if home.parent != state or not folder.resolve().is_relative_to(home):
@@ -142,8 +144,12 @@ def check(
         return f"cannot {', '.join(linked)} is a link, not inside {home}"
     if keep and (Path(keep).name != keep or keep in (".", "..")):
         return f"cannot keep {keep!r} is not one folder name"
+    if tools is not None and conf.load().get("sandbox") == "none":
+        return 'cannot tools are mounted only in a container, and sandbox = "none" runs none'
     try:
-        return _set_up_and_check(project_name, repo, base, commit, *at, only, command)
+        return _set_up_and_check(
+            project_name, repo, base, commit, *at, only, command, tools
+        )
     finally:
         if keep:
             _kept(tree / keep, folder / keep)
@@ -259,6 +265,7 @@ def _set_up_and_check(
     log: Path,
     only: Sequence[str] = (),
     command: str | None = None,
+    tools: Path | None = None,
 ) -> str:
     """Clone repo at commit into tree, set it up into deps with the network, then run the check in it with none."""
     try:
@@ -282,6 +289,7 @@ def _set_up_and_check(
             env=env,
             deps=deps,
             project=project_name,
+            tools=tools,
         )
     except sandbox.Cannot as err:
         return f"cannot {cli.one_line(str(err))}"
diff --git a/rudnik/mounts.py b/rudnik/mounts.py
index 313dd2c9..edb98ab8 100644
--- a/rudnik/mounts.py
+++ b/rudnik/mounts.py
@@ -22,6 +22,9 @@ CSV_SPECIAL = (",", '"', "\n", "\r")
 # A mount's source is the kit's own link to the folder, named by hex alone: a folder's name is text the runtime's
 # parser would read (docker refuses a value that ends in a space), so it never reaches the runtime.
 MOUNT_LINKS = "rudnik-mounts-{uid}"
+TOOLS = (
+    "/opt/rudnik-tools"  # where a run sees the kit's tools folder, read-only (spec 309)
+)
 MOUNT_LINK_HEX = 32
 CONTAINER_FILE_TYPE = "container_file_t"
 PRIVATE_MODE_BITS = 0o077
@@ -136,6 +139,18 @@ def _cdi_names_nvidia() -> bool:
     return False
 
 
+def tools_args(runtime: str, tools: Path | None) -> list[str]:
+    """The options that mount tools, a folder inside the state, read-only at TOOLS and name it by RUDNIK_TOOLS (spec 309);
+    none when tools is None. A run with no container (sandbox = "none") is never given tools: gate.check refuses it."""
+    if tools is None:
+        return []
+    real, state = tools.resolve(), conf.state_dir().resolve()
+    if real == state or not real.is_relative_to(state):
+        raise ValueError(f"{tools}: a sandbox mounts only a folder inside {state}")
+    mount = _mount(runtime, real, TOOLS, read_only=True)
+    return ["--mount", mount, "--env", f"RUDNIK_TOOLS={TOOLS}"]
+
+
 def _mount(runtime: str, folder: Path, target: str, *, read_only: bool) -> str:
     """A bind mount of folder as `--mount` takes it, its source the kit's link to folder, never folder's own name.
 
diff --git a/rudnik/sandbox.py b/rudnik/sandbox.py
index de808fdc..9d821cfc 100644
--- a/rudnik/sandbox.py
+++ b/rudnik/sandbox.py
@@ -14,7 +14,7 @@ from collections.abc import Callable, Iterator
 from contextlib import contextmanager, suppress
 from pathlib import Path
 
-from rudnik import call, cli, conf, reach
+from rudnik import call, cli, conf, mounts, reach
 from rudnik.mounts import (  # DEFAULT_BASE, base_of, gives_gpu and node_of are read as sandbox.<name> too
     DEFAULT_BASE,  # noqa: F401
     _gpu,  # pyright: ignore[reportPrivateUsage]
@@ -101,10 +101,11 @@ def run(
     home: Path | None = None,
     deps: Path | None = None,
     project: str | None = None,
+    tools: Path | None = None,
 ) -> int:
     """Run cmd in its container with output appended to log, and return its exit; 124 at timeout, HUNG when silent.
 
-    The container runs project's image when project is given, else the image of the project tree lies under.
+    The container runs project's image when project is given, else the image of the project tree lies under, tools too.
 
     However it is left, the client's process group is killed and waited for first, then the container is
     ended by its name, so the client cannot create the container after it was ended.
@@ -118,6 +119,7 @@ def run(
         return _spawn(_bare_line(cmd, tree, deps), tree, bare_env, timeout, log)
     name = _name(kind)
     line = _container(runtime, cmd, tree, kind, env, home, deps, name, project)
+    line[2:2] = mounts.tools_args(runtime, tools)  # options after `run`
     _ = _sweep(runtime)
     try:
         code = _spawn(line, None, _client_env(env), timeout, log)
diff --git a/tests/grants/309-the-build-running-analysers-run-in-the-gates-sandbox.txt b/tests/grants/309-the-build-running-analysers-run-in-the-gates-sandbox.txt
new file mode 100644
index 00000000..74802b9f
--- /dev/null
+++ b/tests/grants/309-the-build-running-analysers-run-in-the-gates-sandbox.txt
@@ -0,0 +1 @@
+rudnik +25 the gate's sandbox mounts the analysers' tools folder read-only
diff --git a/tests/test_analysers.py b/tests/test_analysers.py
index 0dbed3d0..fe1c8dec 100644
--- a/tests/test_analysers.py
+++ b/tests/test_analysers.py
@@ -417,6 +417,13 @@ def _judge_with(
             monkeypatch.delenv(name)
     for name, value in env.items():
         monkeypatch.setenv(name, value)
+    # Spec 309's sandbox tables build the branch in the gate's sandbox: these walks read the files on this machine alone.
+    config = Path(env["RUDNIK_CONFIG"])
+    config.mkdir(exist_ok=True)
+    off = "".join(
+        f"[analysers.{n}]\nfiles = []\n" for n in ("error-prone", "spotbugs", "roslyn")
+    )
+    _ = (config / "config.toml").write_text(off, encoding="utf-8")
     stand_in = tmp_path / "bin"
     monkeypatch.setenv("PATH", os.pathsep.join([str(stand_in), str(programs)]))
     stand_in.mkdir(exist_ok=True)
diff --git a/tests/test_analysers_sandbox.py b/tests/test_analysers_sandbox.py
new file mode 100644
index 00000000..9c3fbb57
--- /dev/null
+++ b/tests/test_analysers_sandbox.py
@@ -0,0 +1,256 @@
+"""The build-running analysers (spec 309): a `sandbox` table of the analysers plug-in runs only in the gate's sandbox, its
+words through `gate.check` in place of the check with its pinned downloads mounted read-only, and never on this machine.
+
+The walk reuses spec 022's project (tests/test_gate.py): the kit's home, a project brought in by `rudnik add` from the kit's
+remote and its two hands. Its runtime is a stand-in podman that records each call and runs a `run`'s command here, in the
+folder mounted at /work, its mounts' targets read as their sources; the shipped error-prone table's words are a stand-in
+build that writes javac's diagnostics, as Error Prone's javac does, for each `// dead` line of App.java."""
+
+import hashlib
+import http.client
+import importlib
+import json
+import sys
+import tomllib
+import urllib.request
+from importlib.metadata import entry_points
+from pathlib import Path
+from types import ModuleType
+from typing import Self
+
+import pytest
+
+from rudnik import cli, conf, feature, mounts, project, sandbox
+
+walk = importlib.import_module("test_gate")
+
+SPEC = walk.SPEC
+PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "analysers"
+# A runtime that runs: each call recorded, `ps` listing no container, and a `run`'s command run in the folder mounted at
+# /work with the environment it was given (a bare `--env NAME` from this one), every mount target in a word or a PATH
+# entry read as its source.
+RUNTIME = """#!{python}
+import json, os, subprocess, sys
+args = sys.argv[1:]
+with open({calls!r}, "a", encoding="utf-8") as out:
+    out.write(json.dumps(args) + "\\n")
+if args[:1] == ["ps"]:
+    print("[]")
+if args[:1] != ["run"]:
+    sys.exit(0)
+valued = {{"--name", "--cap-drop", "--security-opt", "--pids-limit", "--memory", "--cpus", "--label", "--mount",
+          "--workdir", "--network", "--env", "--user"}}
+at, mounts, env = 1, {{}}, {{}}
+while args[at].startswith("-"):
+    if args[at] == "--mount":
+        fields = dict(part.partition("=")[::2] for part in args[at + 1].split(","))
+        mounts[fields["target"]] = os.path.realpath(fields["source"])
+    if args[at] == "--env":
+        key, eq, value = args[at + 1].partition("=")
+        env[key] = value if eq else os.environ[key]
+    at += 2 if args[at] in valued else 1
+def here(text):
+    return ":".join(next((s + p[len(t):] for t, s in mounts.items() if p == t or p.startswith(t + "/")), p)
+                    for p in text.split(":"))
+command = [here(word) for word in args[at + 1:]]
+sys.exit(subprocess.run(command, cwd=mounts["/work"], env={{k: here(v) for k, v in env.items()}}).returncode)
+"""
+# A build: javac's line for each `// dead` line of App.java, at its path in the sandbox, and exit 1 as a build failed by an
+# Error Prone error does; `// broken` fails it with no diagnostic, `// slow` outlasts the gate. It notes that it ran, and
+# what it found of the pinned download.
+BUILD = """import os, pathlib, sys, time
+with open(sys.argv[1], "a", encoding="utf-8") as ran:
+    jar = pathlib.Path(os.environ["RUDNIK_TOOLS"], "error-prone", "ep.jar")
+    ran.write(jar.read_text(encoding="utf-8") if jar.is_file() else "no jar")
+text = open("App.java", encoding="utf-8").read()
+if "// broken" in text:
+    sys.exit("BUILD FAILURE: cannot find symbol")
+if "// slow" in text:
+    time.sleep(60)
+said = [f"/work/App.java:{n}: error: [DeadException] Exception created but not thrown"
+        for n, line in enumerate(text.splitlines(), start=1) if "// dead" in line]
+with open(os.path.join(os.environ["RUDNIK_OUT"], "javac.txt"), "w", encoding="utf-8") as out:
+    out.write("".join(line + "\\n" for line in said) + "1 error\\n")
+sys.exit(1 if said else 0)
+"""
+APP = 'class App {\n    void old() {\n        new IllegalStateException("old"); // dead\n    }\n}\n'
+NEW = APP.replace(
+    "}\n}\n",
+    '}\n    void added() {\n        new IllegalStateException("new"); // dead\n    }\n}\n',
+)
+
+
+def test_a_build_running_analyser_runs_only_in_the_gates_sandbox(
+    tmp_path: Path,
+    capsys: pytest.CaptureFixture[str],
+    monkeypatch: pytest.MonkeyPatch,
+) -> None:
+    files = {
+        "justfile": walk.JUSTFILE,
+        ".rudnik.toml": walk._settings("true"),
+        "specs/ORDER.md": walk.ORDER,
+        "App.java": APP,
+    }
+    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
+    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
+    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
+    f = feature.start(name, SPEC, sha, walk.CLAIM)
+    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
+    (tmp_path / "site").mkdir()
+    assert (
+        walk.kit.plugin("analysers", tmp_path / "site", monkeypatch)
+        == "rudnik_analysers"
+    )
+    (entry,) = [
+        e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "analysers"
+    ]
+    judge = entry.load().judge
+    calls, ran, jar = (
+        tmp_path / "calls.jsonl",
+        tmp_path / "ran.txt",
+        tmp_path / "ep.jar",
+    )
+    _ = jar.write_text("the pinned jar", encoding="utf-8")
+    pin = hashlib.sha256(jar.read_bytes()).hexdigest()
+    _ = (tmp_path / "build.py").write_text(BUILD, encoding="utf-8")
+    fake = tmp_path / "bin" / "podman"
+    _ = fake.write_text(
+        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
+    )
+    fake.chmod(0o755)
+    shipped = tomllib.loads(
+        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
+    )
+    assert {"error-prone", "spotbugs", "roslyn"} <= {
+        n for n, t in shipped.items() if t.get("sandbox")
+    }
+
+    def configured(more: str = "", sha256: str = pin) -> None:
+        """Every shipped table but error-prone reads no file; error-prone's words are the stand-in build and its
+        download the local jar."""
+        off = "".join(
+            f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "error-prone"
+        )
+        words = json.dumps([sys.executable, str(tmp_path / "build.py"), str(ran)])
+        mine = f'{more}{off}[analysers.error-prone]\ncommand = {words}\nfetch = [["{jar.as_uri()}", "{sha256}"]]\n'
+        conf.write_atomic(conf.mine_path(), mine)
+
+    def judged(app: str) -> list[str]:
+        head = hands.head(sha, {"App.java": app})
+        project.fetch(name)
+        blocking, notes = judge(name, SPEC, hands.branch_work, sha, head)
+        assert blocking == [], blocking
+        return notes
+
+    # No sandbox: one plain line, and the build never ran here.
+    configured('sandbox = "none"\n')
+    assert judged(NEW) == [
+        (
+            "analysers error-prone skipped: they build the branch, which runs its code, so only in the gate's sandbox,"
+            ' and config.toml says sandbox = "none", which runs every command on this machine'
+        )
+    ]
+    assert not ran.exists() and not calls.exists()
+
+    # A runtime: the build runs in the gate's container, with no network, no home, no credential and the pinned jar
+    # mounted read-only; only the finding the branch added is a note (the old one is the base's too), at its tree path.
+    conf.write_found(
+        {
+            "image": "rudnik:test",
+            "image_from": "debian:stable-slim",
+            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
+            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
+        }
+    )
+    configured()
+    for variable in walk.CREDENTIALS:
+        monkeypatch.setenv(variable, walk.SECRET)
+    assert judged(NEW) == [
+        "App.java:6 ANALYSER error-prone DeadException Exception created but not thrown"
+    ]
+    assert ran.read_text(encoding="utf-8") == "the pinned jar" * 2  # head, then base
+    runs = [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]
+    runs = [argv for argv in runs if argv[:1] == ["run"]]
+    assert len(runs) == 2, runs
+    tools = conf.state_dir() / "analysers-tools"
+    assert (tools / "error-prone" / "ep.jar").read_bytes() == jar.read_bytes()
+    assert (tools / "build.sh").read_bytes() == (
+        PLUGIN / "rudnik_analysers" / "build.sh"
+    ).read_bytes()
+    for argv in runs:
+        assert argv[argv.index("--network") + 1] == "none", argv
+        (mount,) = [m for m in argv if f"target={mounts.TOOLS}" in m]
+        source = dict(part.partition("=")[::2] for part in mount.split(","))["source"]
+        assert (
+            "readonly" in mount.split(",") and Path(source).resolve() == tools.resolve()
+        ), mount
+        passed = {
+            argv[i + 1].partition("=")[0] for i, a in enumerate(argv) if a == "--env"
+        }
+        assert "HOME" not in passed and not passed & set(walk.CREDENTIALS), passed
+        assert walk.SECRET not in json.dumps(argv)
+    folder = conf.state_dir() / name / "analysers" / SPEC / "error-prone"
+    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))
+
+    # A head with no finding needs no build of the base.
+    _ = calls.unlink()
+    assert judged(APP.replace("// dead", "// thrown")) == []
+    assert (
+        len(
+            [
+                c
+                for c in calls.read_text(encoding="utf-8").splitlines()
+                if c.startswith('["run"')
+            ]
+        )
+        == 1
+    )
+
+    # A build that fails, one that outlasts the gate, and a download that is not the pinned one: skipped, never a block.
+    assert judged(NEW + "// broken\n") == [
+        "analyser error-prone skipped: its build exited 1 in the gate's sandbox: BUILD FAILURE: cannot find symbol"
+    ]
+    configured("[limits.gate]\nminutes = 0.02\n")
+    assert judged(NEW + "// slow\n") == [
+        "analyser error-prone skipped: the gate's sandbox gave: wait - out-of-time the check ran past its 0.02 minutes"
+    ]
+    configured(sha256="0" * 64)
+    assert judged(NEW) == [
+        f"analyser error-prone skipped: {jar.as_uri()} has sha256 {pin}, not the pinned {'0' * 64}"
+    ]
+
+
+def _plugin(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
+    monkeypatch.syspath_prepend(str(PLUGIN))
+    return importlib.import_module("rudnik_analysers")
+
+
+def test_a_truncated_download_skips_the_tool(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """A server that closes before its Content-Length is a download that failed, not a crashed judge."""
+    analysers = _plugin(monkeypatch)
+    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
+
+    class Truncated:
+        def __enter__(self) -> Self:
+            return self
+
+        def __exit__(self, *_: object) -> None:
+            return None
+
+        def read(self) -> bytes:
+            raise http.client.IncompleteRead(b"part", 10)
+
+    url = "https://example.invalid/ep.jar"
+    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: Truncated())
+    table = {
+        "reader": "javac_text",
+        "command": ["build"],
+        "files": ["*.java"],
+        "blocks": [],
+        "sandbox": True,
+    }
+    tool = analysers._tool("error-prone", {**table, "fetch": [[url, "0" * 64]]})
+    with pytest.raises(analysers.CouldNotRunError, match="could not be fetched"):
+        analysers._fetched(tool)
```

## Acceptance
- [x] Test first: tests/test_analysers_sandbox.py `test_a_build_running_analyser_runs_only_in_the_gates_sandbox` and
      `test_a_truncated_download_skips_the_tool`, exactly as in the diff above. On main both fail (the first at its assert
      of the shipped tables: no table says `sandbox`).
- [x] `uv run pytest tests/test_analysers_sandbox.py tests/test_analysers.py tests/test_bench.py tests/test_looks.py
      tests/test_gate.py tests/test_gate_edges.py tests/test_doctor_misses.py tests/test_readme.py tests/test_module_budget.py
      tests/test_build_size.py -x` passes (31 passed in the trial). tests/test_analysers.py's walks pass with their findings unchanged: `_judge_with` turns
      the three sandbox tables off, as those walks read files on this machine alone.
- [x] `uv run just check` is green; `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff
      0.16.10, and `python3 tools/privacy.py` passes.

## Inputs
- what: the changed Java and C# files of a review; the project's image, setup and deps; the pinned downloads
- from: the review's scratch clone; the project's settings at origin/main; Maven Central and GitHub releases, each by sha256

## Files
- rudnik/gate.py
- rudnik/mounts.py
- rudnik/sandbox.py
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- plugins/analysers/rudnik_analysers/build.sh
- tests/test_analysers_sandbox.py
- tests/test_analysers.py
- tests/grants/309-the-build-running-analysers-run-in-the-gates-sandbox.txt
- README.md

## Depends on
-

## Size: ~390 lines
Net code, as the kit counts a build (tests, specs and documents not counted), by `git diff --numstat` of the diff above: +25
lines in rudnik/ (granted by tests/grants/309-the-build-running-analysers-run-in-the-gates-sandbox.txt; sandbox.py stays at
its 400-line ceiling) and the plug-in +364 (the judge +267 net, build.sh 65, tools.toml +32). Not counted: the two walks 256
and the helper +7, one README row line changed (README.md stays 152 lines).

## Out of scope
- Infer: no table in this plug-in runs it today; it would be a fourth sandbox table and its own measured spec.
- Blocking: every sandbox table blocks nothing until a measured precision pass on real bugs names a rule.
- A JDK or .NET SDK in core's default image: the project's own image holds its toolchain, as it holds its browser (spec 291).
- Building each tool once for head and base together, or sharing one build between Error Prone and SpotBugs: each table is
  its own gate run.
