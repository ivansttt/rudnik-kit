# 324 — every analyser runs in a sandbox, none over the branch's tree on this machine

## What
The analysers plug-in (`plugins/analysers/rudnik_analysers/__init__.py`) runs only its `sandbox` tables (Error Prone,
SpotBugs, Roslyn; spec 309) in the gate's sandbox. Every other table goes `judge` → `_judge_tool` → `_run` → `_call`: a
plain subprocess on this machine, as the kit's user, with its home, credentials and network, in the branch's own tree (the
head) or a scratch unpacking (the base). None of those tools is provably inert on a branch's files: basedpyright runs an
interpreter to find its search paths and reads the branch's pyproject.toml, shellcheck follows a script's `source` lines,
ruff's `extend` reads any file the branch names, osv-scanner resolves a pom's repositories. So no host path is kept: the
rule that what runs on the branch's code runs only in a sandbox holds for every table.

After this spec:
- `judge` unpacks each revision it reads (head and base, once each, `_unpack` by `git archive`) into a throwaway copy
  under `<state>/<project>/analysers/<spec>/copies-*`, removed when the judge returns; the branch's tree is only read by
  git (`ls-tree`, `diff`). `_judge_tool(tool, at, changed, copy)` takes `(project_name, tree, base, head)` and the copy
  maker in place of `tree, base, head, scratch`, and runs head and base in their copies.
- `_run(tool, root, paths, project_name)` hands its words to the new `_contained`, and maps a `/work/...` path the tool
  prints back to the copy (`_in_work`).
- `_contained` runs `sh -c 'command -v "$1" > /dev/null || exit 123; exec "$@" > .rudnik-analysers.out' sh <words>`
  through `sandbox.run(..., root, kind, project=project_name)`: kind `gate` (no network, no home, no credential, the gate's
  limits) or, for a table with the new `network = true` (`Tool.network`, parsed and checked as a boolean in `_tool`), kind
  `build`; osv-scanner's shipped table sets it. A missing first word exits 123 (`NOT_FOUND`), not the shell's 127, which
  `sandbox.run` reads as its runtime failing (125 to 127) and raises `sandbox.Cannot`. 123 is "<word> is not on PATH",
  `sandbox.TIMED_OUT` is "over 300 s", any status not in `exits` is "it exited with status N", and
  `cli.Refused`/`sandbox.Cannot`/`OSError` (the revision's own `.rudnik-analysers.out` removed first: a folder of that name
  is an `OSError`) is "its sandbox gave: ...": each a could-not-run note, never a block, as before.
- The sandboxed run can replace its output with a link to a file of this machine, so `_output` opens it with `O_NOFOLLOW`
  (and `O_NONBLOCK`, so a FIFO cannot hang it) and reads it only if `fstat` says a regular file: a link or anything else is
  "its output .rudnik-analysers.out is not a file", a note; no output file is no output.
- With `sandbox = "none"` in config.toml, `sandbox.run` runs the words bare on this machine; `_contained` passes it this
  process's PATH, as the gate does.

The change is in plugins/ alone (no grant). It is exactly the diff below (tried on rudnik-core 5919d9cc; the new test
fails at the base (no `run` reached the runtime: shellcheck ran here), and with the first draft of this diff on the folder
case (`IsADirectoryError` out of the judge), and passes with the change;
tests/test_analysers.py, tests/test_analysers_sandbox.py, tests/test_doctor_misses.py, test_module_budget.py, the privacy
and spec tests pass; ruff check and format clean; `tools/privacy.py` clean on the five files).

## Acceptance
- [x] tests/test_analysers_sandbox.py's new `test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree`
  passes. Spec 022's walk project with a `run.sh` holding one `# SC2086` line, the runtime the file's stand-in podman,
  every shipped table off but shellcheck, whose words are a stand-in that prints json1 for each `# SC2086` line and logs
  where it ran and its variables, and every credential variable set: after the branch adds a second such line the judge
  gives only that line's note, no block; the runtime got exactly two `run`s (head, base), each `--network none`, its
  `/work` mount a folder under `<state>/<project>/analysers/<spec>`, no `HOME` nor credential passed, the secret in no
  word; the stand-in ran in those folders without them; and the folder is empty after the judge. Then each of these is
  one could-not-run note and no block, the folder empty after: a head holding `.rudnik-analysers.out/keep` ("its sandbox
  gave: "); a head whose `# LINK <path>` line makes the stand-in swap its output for a link to a file here naming a
  finding, which is never read ("its output .rudnik-analysers.out is not a file"); and a command `no-shellcheck`
  ("no-shellcheck is not on PATH", through the stand-in runtime). It fails at the base.
- [x] tests/test_analysers.py's walks (now `sandbox = "none"`, so on this machine; basedpyright's head and base runs both
  in copies, never in the tree), tests/test_analysers_sandbox.py and tests/test_doctor_misses.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the judge's (project, spec, tree, base, head), config.toml's `sandbox` and `[analysers.*]` tables, found.toml's
  runtime and image.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py
- tests/test_analysers_sandbox.py

## Depends on
-

## Out of scope
- Getting the tools into the container. The project's image holds none of ruff, shellcheck, basedpyright, pmd, gitleaks,
  osv-scanner: until a follow-up gives each table pinned per-machine `fetch` downloads on the sandbox's PATH (as spec 309's
  tables have), a box with a runtime notes "could not run: ruff is not on PATH" where it ran ruff here before. A project
  whose image has them is judged as before.
- doctor's `plugin-analysers` line (spec 272) still looks for each command on this machine's PATH; it should look in the
  image or the fetched downloads.
- Running a box's analysers with no sandbox other than by `sandbox = "none"`.

## Exactly
```diff
diff --git i/plugins/analysers/rudnik_analysers/__init__.py w/plugins/analysers/rudnik_analysers/__init__.py
index c35ab65..10c43c7 100644
--- i/plugins/analysers/rudnik_analysers/__init__.py
+++ w/plugins/analysers/rudnik_analysers/__init__.py
@@ -6,6 +6,10 @@ does: a copy shows only among those. gitleaks names a secret in a changed file a
 changed lockfile's packages (spec 279). Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code, so
 a `sandbox` table runs only in the gate's sandbox (spec 309): the project's setup with the network, the build with none, its
 pinned `fetch` downloads mounted read-only; with no sandbox, or a build that fails or runs out of time, it is skipped in one line.
+Every other table builds nothing, yet its tool follows the branch's own config and paths (a `source` line, an `extend`, an
+interpreter to ask), so it too runs only in a sandbox, never over the branch's tree here (spec 324): `sandbox.run` in a
+container of the project's image with no network, no home and no credential, over a throwaway copy of the revision in the
+state; a `network` table (osv-scanner) has the network. With sandbox = "none" it runs here, as the gate does.
 
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
 """
@@ -20,6 +24,7 @@ import posixpath
 import re
 import shlex
 import shutil
+import stat
 import subprocess
 import tarfile
 import tempfile
@@ -40,6 +45,11 @@ TIMEOUT_SECONDS = 300
 FETCH_SECONDS = 300
 BUILT = ".rudnik-analysers"  # what a sandbox table's run writes in the gate's tree, kept (spec 309)
 TEMP = ".rudnik-"  # a download or unpacking not yet in place, which no other judge's pruning removes
+OUT = ".rudnik-analysers.out"  # where a reading table's run writes its output, in its copy (spec 324)
+# A reading table's line: its first word looked up first, so a missing tool exits NOT_FOUND, which no shipped table's
+# exits hold, where the shell's 127 would be read by sandbox.run as the runtime failing (125 to 127).
+NOT_FOUND = 123
+SHELL = f'command -v "$1" > /dev/null || exit {NOT_FOUND}; exec "$@" > {OUT}'
 # The check's line in the gate's sandbox: the tool's words with RUDNIK_TOOLS (the fetched folder, build.sh in it) on PATH,
 # writing into RUDNIK_OUT; the names of what it wrote and its exit are kept beside, so a failed build is read, not a red
 # gate, and a file the gate's keep left out is known.
@@ -86,6 +96,7 @@ class Tool:
     each: bool
     sandbox: bool
     fetch: dict[str, str]
+    network: bool
 
 
 def ruff_json(output: str) -> list[Said]:
@@ -299,10 +310,9 @@ def _tool(name: str, table: object) -> Tool:
     command, files = _words(table, "command"), _words(table, "files")
     whole, each = table.get("whole", False), table.get("each", False)
     boxed, fetch = table.get("sandbox", False), table.get("fetch", [])
-    if not (
-        isinstance(whole, bool) and isinstance(each, bool) and isinstance(boxed, bool)
-    ):
-        raise CouldNotRunError("its whole, each or sandbox is not a boolean")
+    network = table.get("network", False)
+    if not all(isinstance(b, bool) for b in (whole, each, boxed, network)):
+        raise CouldNotRunError("its whole, each, sandbox or network is not a boolean")
     pairs: list[object] = fetch if isinstance(fetch, list) else [None]  # pyright: ignore[reportUnknownVariableType] -- TOML's list
     pins = [
         p
@@ -322,6 +332,7 @@ def _tool(name: str, table: object) -> Tool:
         each,
         boxed,
         {str(url): str(pin) for url, pin in pins},  # pyright: ignore[reportUnknownVariableType] -- two strings each
+        network,
     )
 
 
@@ -396,7 +407,7 @@ def _git(tree: Path, *args: str) -> str:
 
 
 def _unpack(tree: Path, base: str, root: Path) -> Path:
-    """base's files unpacked into root, read from the repository alone; root."""
+    """The revision base's files unpacked into root, read from the repository alone; root."""
     try:
         archive = _call(["git", "-C", str(tree), "archive", "--format=tar", base])
         _ = _call(["tar", "-x", "-C", str(root)], data=archive)
@@ -427,24 +438,60 @@ def _lines(path: Path) -> list[str]:
         return []
 
 
-def _run(tool: Tool, root: Path, paths: list[str]) -> list[Finding]:
-    """The tool's findings on paths (relative to root), run in root: once a path for a tool that reads one (each)."""
+def _run(tool: Tool, root: Path, paths: list[str], project_name: str) -> list[Finding]:
+    """The tool's findings on paths (relative to root), run over root in its sandbox: once a path for a tool that reads one
+    (each)."""
     if tool.each and len(paths) > 1:
-        return [found for path in paths for found in _run(tool, root, [path])]
+        return [f for path in paths for f in _run(tool, root, [path], project_name)]
     # A path that starts with - is read as an option (a branch's `--help` file would stop the scan): ./ keeps it a path.
     named = [f"./{p}" if p.startswith("-") else p for p in paths]
     words = [w for word in tool.command for w in (named if word == FILES else [word])]
+    said = tool.reader(_contained(tool, words, root, project_name))
+    return _findings(tool, root, [_in_work(each) for each in said])
+
+
+def _contained(tool: Tool, words: list[str], root: Path, project_name: str) -> str:
+    """The words' output, run by sandbox.run over root, a copy inside the state (spec 324): kind gate (no network, no home,
+    no credential), or build for a `network` table; with sandbox = "none" on this machine, on its PATH."""
+    out, log = root / OUT, root.with_name(f"{root.name}.log")
+    here = conf.load().get("sandbox") == "none"
+    try:  # the revision's own output name goes first: a folder there is an OSError, a note
+        out.unlink(missing_ok=True)
+        code = sandbox.run(
+            ["sh", "-c", SHELL, "sh", *words],
+            root,
+            "build" if tool.network else "gate",
+            timeout=TIMEOUT_SECONDS,
+            log=log,
+            env={"PATH": os.environ.get("PATH", "")} if here else {},
+            project=project_name,
+        )
+    except (cli.Refused, sandbox.Cannot, OSError) as err:
+        raise CouldNotRunError(f"its sandbox gave: {cli.one_line(str(err))}") from err
+    if code == NOT_FOUND:
+        raise CouldNotRunError(f"{words[0]} is not on PATH")
+    if code == sandbox.TIMED_OUT:
+        raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s")
+    if code not in tool.exits:  # a crash, a signal, or a hung run
+        raise CouldNotRunError(f"it exited with status {code}")
+    return _output(out)
+
+
+def _output(out: Path) -> str:
+    """The run's output file, opened without following a link the sandboxed run left there, and read only if it is a
+    regular file; none is no output."""
     try:
-        output = _call(words, root, exits=tool.exits).decode(errors="replace")
-    except subprocess.CalledProcessError as err:  # a crash, or a signal (negative)
-        raise CouldNotRunError(f"it exited with status {err.returncode}") from err
-    except FileNotFoundError as err:
-        raise CouldNotRunError(f"{words[0]} is not on PATH") from err
-    except subprocess.TimeoutExpired as err:
-        raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s") from err
-    except OSError as err:
-        raise CouldNotRunError(str(err)) from err
-    return _findings(tool, root, tool.reader(output))
+        fd = os.open(out, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
+    except FileNotFoundError:
+        return ""
+    except OSError as err:  # a link (ELOOP), or what cannot be opened
+        raise CouldNotRunError(
+            f"its output {OUT} is not a file: {err.strerror}"
+        ) from err
+    with os.fdopen(fd, "rb") as read:
+        if not stat.S_ISREG(os.fstat(read.fileno()).st_mode):
+            raise CouldNotRunError(f"its output {OUT} is not a file")
+        return read.read().decode(errors="replace")
 
 
 def _findings(tool: Tool, root: Path, said: list[Said]) -> list[Finding]:
@@ -495,13 +542,13 @@ def _matching(tool: Tool, names: list[str]) -> list[str]:
 
 def _judge_tool(
     tool: Tool,
-    tree: Path,
-    base: str,
-    head: str,
+    at: tuple[str, Path, str, str],
     changed: list[str],
-    scratch: Callable[[], Path],
+    copy: Callable[[str], Path],
 ) -> list[Finding]:
-    """Compare whole revisions or changed files, retaining only the branch's new findings."""
+    """Compare whole revisions or changed files, retaining only the branch's new findings; each revision is read in its
+    copy (spec 324)."""
+    project_name, tree, base, head = at
     if tool.whole:
         paths = _matching(
             tool, _git(tree, "ls-tree", "-r", "-z", "--name-only", head).split("\0")
@@ -509,21 +556,21 @@ def _judge_tool(
         old = _matching(
             tool, _git(tree, "ls-tree", "-r", "-z", "--name-only", base).split("\0")
         )
-        heads = _run(tool, tree, paths) if paths else []
-        bases = _run(tool, scratch(), old) if old else []
+        heads = _run(tool, copy(head), paths, project_name) if paths else []
+        bases = _run(tool, copy(base), old, project_name) if old else []
         wanted = set(changed)
         return _new(
             [f for f in heads if f.path in wanted],
             [f for f in bases if f.path in wanted],
         )
     paths = _matching(tool, changed)
-    heads = _run(tool, tree, paths) if paths else []
+    heads = _run(tool, copy(head), paths, project_name) if paths else []
     flagged = sorted({f.path for f in heads} & set(paths))
     if not flagged:
         return heads
     listed = _git(tree, "ls-tree", "-r", "-z", "--name-only", base, "--", *flagged)
     old = sorted(set(flagged) & set(listed.split("\0")))
-    return _new(heads, _run(tool, scratch(), old) if old else [])
+    return _new(heads, _run(tool, copy(base), old, project_name) if old else [])
 
 
 def _line(finding: Finding) -> str:
@@ -552,8 +599,13 @@ def judge(
     others: list[Finding] = []
     failed: list[str] = []
     boxed: list[Tool] = []
-    with tempfile.TemporaryDirectory(prefix="rudnik-analysers-") as scratch:
-        base_root = functools.cache(lambda: _unpack(tree, base, Path(scratch)))
+    held = conf.state_dir() / project_name / "analysers" / spec
+    held.mkdir(parents=True, exist_ok=True)
+    with tempfile.TemporaryDirectory(prefix="copies-", dir=held) as scratch:
+        copy = functools.cache(
+            lambda rev: _unpack(tree, rev, Path(tempfile.mkdtemp(dir=scratch)))
+        )
+        base_root = functools.partial(copy, base)
         found: list[tuple[Tool, list[Finding]]] = []
         for name, table in _tables().items():
             try:
@@ -561,9 +613,8 @@ def judge(
                 if tool.sandbox:
                     boxed += [tool] if _matching(tool, names) else []  # a deletion too
                     continue
-                found.append(
-                    (tool, _judge_tool(tool, tree, base, head, changed, base_root))
-                )
+                at = (project_name, tree, base, head)
+                found.append((tool, _judge_tool(tool, at, changed, copy)))
             except CouldNotRunError as err:
                 failed.append(f"analyser {name} could not run: {err}")
         why = _no_sandbox() if boxed else None
diff --git i/plugins/analysers/rudnik_analysers/tools.toml w/plugins/analysers/rudnik_analysers/tools.toml
index 4a47470..c8e5e72 100644
--- i/plugins/analysers/rudnik_analysers/tools.toml
+++ w/plugins/analysers/rudnik_analysers/tools.toml
@@ -4,6 +4,7 @@
 # exits (default [0]): statuses whose output is read; any other exit, or a signal, is a crash and gives a note.
 # whole (default false): read each revision's matching files, retaining findings only on changed files.
 # each (default false): run the command once a file, for a tool that reads only the first path it is given.
+# network (default false): its sandbox has the network (spec 324); every table without `sandbox` runs in one with none.
 
 # --no-cache: the judge must not write the tree, and ruff writes .ruff_cache by default.
 [ruff]
@@ -86,6 +87,7 @@ files = [
 ]
 reader = "osv_json"
 exits = [0, 1, 128]
+network = true
 blocks = ["*"]
 
 # Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
diff --git i/tests/test_analysers.py w/tests/test_analysers.py
index 41478c7..d47b20a 100644
--- i/tests/test_analysers.py
+++ w/tests/test_analysers.py
@@ -417,10 +417,11 @@ def _judge_with(
             monkeypatch.delenv(name)
     for name, value in env.items():
         monkeypatch.setenv(name, value)
-    # Spec 309's sandbox tables build the branch in the gate's sandbox: these walks read the files on this machine alone.
+    # Spec 309's sandbox tables build the branch in the gate's sandbox: these walks read the files with no sandbox, so on
+    # this machine (spec 324).
     config = Path(env["RUDNIK_CONFIG"])
     config.mkdir(exist_ok=True)
-    off = "".join(
+    off = 'sandbox = "none"\n' + "".join(
         f"[analysers.{n}]\nfiles = []\n" for n in ("error-prone", "spotbugs", "roslyn")
     )
     _ = (config / "config.toml").write_text(off, encoding="utf-8")
@@ -537,23 +538,16 @@ def test_only_a_finding_the_branch_added_blocks(
     assert not any("semgrep" in note for note in notes), notes
     assert not scans.exists(), "semgrep ran"
 
-    # basedpyright reads the whole project: once in the tree on the head's .py files, once elsewhere (the unpacked base) on
-    # the base's, which name the deleted file the head's do not.
+    # basedpyright reads the whole project: once on the head's .py files, once on the base's, which name the deleted file
+    # the head's do not; each in a copy, never in the tree (spec 324).
     logged = [
         json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines()
     ]
-    at_head = [
-        run["files"] for run in logged if Path(run["cwd"]).resolve() == tree.resolve()
-    ]
-    at_base = [
-        run["files"] for run in logged if Path(run["cwd"]).resolve() != tree.resolve()
-    ]
-    assert [sorted(files) for files in at_head] == [
-        ["extra.py", "mod.py", "still.py", "typed.py"]
-    ], logged
-    assert [sorted(files) for files in at_base] == [
-        ["gone.py", "mod.py", "still.py", "typed.py"]
+    assert sorted(sorted(run["files"]) for run in logged) == [
+        ["extra.py", "mod.py", "still.py", "typed.py"],
+        ["gone.py", "mod.py", "still.py", "typed.py"],
     ], logged
+    assert all(Path(run["cwd"]).resolve() != tree.resolve() for run in logged), logged
 
     # A ruff that is not on PATH, or that prints no JSON, never blocks: one note says it could not run, beside the others'.
     for missing in (True, False):
diff --git i/tests/test_analysers_sandbox.py w/tests/test_analysers_sandbox.py
index d4b988d..ab43aed 100644
--- i/tests/test_analysers_sandbox.py
+++ w/tests/test_analysers_sandbox.py
@@ -221,6 +221,154 @@ def test_a_build_running_analyser_runs_only_in_the_gates_sandbox(
     ]
 
 
+# A shellcheck: json1's comment for each `# SC2086` line of each file it is given, and where it ran, with which variables.
+READER = """import json, os, sys
+with open(sys.argv[1], "a", encoding="utf-8") as ran:
+    ran.write(json.dumps([os.getcwd(), sorted(os.environ)]) + "\\n")
+said = [{"file": p, "line": n, "code": 2086, "message": "Double quote to prevent globbing."}
+        for p in sys.argv[2:] for n, line in enumerate(open(p, encoding="utf-8"), start=1) if "# SC2086" in line]
+for p in sys.argv[2:]:  # a branch's `# LINK <path>`: its output swapped for a link to a file of this machine
+    for line in open(p, encoding="utf-8"):
+        if line.startswith("# LINK "):
+            os.unlink(".rudnik-analysers.out")
+            os.symlink(line.split()[2], ".rudnik-analysers.out")
+print(json.dumps({"comments": said}))
+"""
+
+
+def test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree(
+    tmp_path: Path,
+    capsys: pytest.CaptureFixture[str],
+    monkeypatch: pytest.MonkeyPatch,
+) -> None:
+    """Spec 324: a table that builds nothing, shellcheck here, runs through sandbox.run in a container with no network, no
+    home and no credential, over a copy of each revision in the state that goes after the judge, never in the branch's
+    tree; only the finding the branch added is a note."""
+    script = "echo $a # SC2086\n"
+    files = {
+        "justfile": walk.JUSTFILE,
+        ".rudnik.toml": walk._settings("true"),
+        "specs/ORDER.md": walk.ORDER,
+        "run.sh": script,
+    }
+    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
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
+    calls, ran = tmp_path / "calls.jsonl", tmp_path / "ran.jsonl"
+    _ = (tmp_path / "reader.py").write_text(READER, encoding="utf-8")
+    fake = tmp_path / "bin" / "podman"
+    _ = fake.write_text(
+        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
+    )
+    fake.chmod(0o755)
+    conf.write_found(
+        {
+            "image": "rudnik:test",
+            "image_from": "debian:stable-slim",
+            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
+            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
+        }
+    )
+    shipped = tomllib.loads(
+        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
+    )
+    off = "".join(
+        f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "shellcheck"
+    )
+    words = json.dumps(
+        [sys.executable, str(tmp_path / "reader.py"), str(ran), "{files}"]
+    )
+    conf.write_atomic(
+        conf.mine_path(), f"{off}[analysers.shellcheck]\ncommand = {words}\n"
+    )
+    for variable in walk.CREDENTIALS:
+        monkeypatch.setenv(variable, walk.SECRET)
+
+    head = hands.head(sha, {"run.sh": script + "rm $b # SC2086\n"})
+    project.fetch(name)
+    blocking, notes = entry.load().judge(name, SPEC, hands.branch_work, sha, head)
+    assert (blocking, notes) == (
+        [],
+        ["run.sh:2 ANALYSER shellcheck SC2086 Double quote to prevent globbing."],
+    )
+
+    said = calls.read_text(encoding="utf-8") if calls.is_file() else ""
+    runs = [json.loads(line) for line in said.splitlines() if line.startswith('["run"')]
+    held = conf.state_dir() / name / "analysers" / SPEC
+    assert len(runs) == 2, runs  # head, then base
+    for argv in runs:
+        assert argv[argv.index("--network") + 1] == "none", argv
+        (mount,) = [m for m in argv if f"target={sandbox.WORK}," in m]
+        source = Path(
+            dict(part.partition("=")[::2] for part in mount.split(","))["source"]
+        ).resolve()
+        assert source.is_relative_to(held.resolve()), mount
+        passed = {
+            argv[i + 1].partition("=")[0] for i, a in enumerate(argv) if a == "--env"
+        }
+        assert "HOME" not in passed and not passed & set(walk.CREDENTIALS), passed
+        assert walk.SECRET not in json.dumps(argv)
+    seen = [json.loads(line) for line in ran.read_text(encoding="utf-8").splitlines()]
+    assert len(seen) == 2 and all(
+        Path(cwd).resolve().is_relative_to(held.resolve()) for cwd, _ in seen
+    ), seen
+    assert all(
+        "HOME" not in names and not set(names) & set(walk.CREDENTIALS)
+        for _, names in seen
+    ), seen
+    assert sorted(p.name for p in held.iterdir()) == [], "the copies outlived the judge"
+
+    # Each could-not-run is a note, never a block nor a crash: a revision holding the output's name as a folder; a run
+    # that swaps its output for a link to a file here (never read); a tool the sandbox's PATH lacks.
+    host = tmp_path / "host.json"
+    _ = host.write_text(
+        json.dumps(
+            {
+                "comments": [
+                    {"file": "run.sh", "line": 1, "code": 1, "message": "read here"}
+                ]
+            }
+        ),
+        encoding="utf-8",
+    )
+    cases = [
+        (
+            {"run.sh": script + "# x\n", ".rudnik-analysers.out/keep": ""},
+            "its sandbox gave: ",
+        ),
+        (
+            {"run.sh": script + f"# LINK {host}\n"},
+            "its output .rudnik-analysers.out is not a file",
+        ),
+    ]
+    # The folder the first case's keep goes in.
+    (hands.branch_work / ".rudnik-analysers.out").mkdir()
+    for changes, why in cases:
+        head = hands.head(sha, changes)
+        project.fetch(name)
+        blocking, notes = entry.load().judge(name, SPEC, hands.branch_work, sha, head)
+        assert blocking == [] and len(notes) == 1, notes
+        assert notes[0].startswith(f"analyser shellcheck could not run: {why}"), notes
+    conf.write_atomic(
+        conf.mine_path(),
+        f'{off}[analysers.shellcheck]\ncommand = ["no-shellcheck", "{{files}}"]\n',
+    )
+    assert entry.load().judge(name, SPEC, hands.branch_work, sha, head) == (
+        [],
+        ["analyser shellcheck could not run: no-shellcheck is not on PATH"],
+    )
+    assert sorted(p.name for p in held.iterdir()) == [], "the copies outlived the judge"
+
+
 def _plugin(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
     monkeypatch.syspath_prepend(str(PLUGIN))
     return importlib.import_module("rudnik_analysers")
```
