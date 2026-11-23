# Doctor names only the analysers a project on this box needs

## What
Since spec 272, `rudnik doctor` says which analysers this box cannot run: the analysers plug-in's `unset()` names the first
command word of EVERY table of plugins/analysers/rudnik_analysers/tools.toml (laid under config.toml's `[analysers.<tool>]`)
that `shutil.which` does not find. That is a fixed list: a box whose only project is Python is told `not on PATH, so never run:
pmd, semgrep; ...`, and its owner installs a Java runtime and PMD for files no project of theirs holds (the README's pmd line is
the hardest one to follow, spec 268). The judge itself already runs a tool only on changed files its `files` globs match.

After this spec the tools doctor names are chosen by what the projects on this box hold: `unset()` lists every file each project
holds at origin/main as last fetched (`git ls-tree -r -z --name-only origin/main` in the project's clone, through
`project.projects()` and `project.git`), and a table counts only when one of those files matches its `files` globs (the judge's
own `_matching`, fnmatchcase, so `*.py` matches `src/app.py`). With the shipped tables: a `*.py` or `*.pyi` counts ruff and
basedpyright, a `*.java` pmd, cpd and semgrep-java, a `*.sh` or `*.bash` shellcheck, a `*.cs` semgrep-csharp. A file no table's
globs match (README.md, pyproject.toml) counts nothing. Doctor matches the tables' globs and nothing else: it keeps no list of
its own.

When doctor cannot say what the projects hold, every table counts, as today, so it errs toward naming a tool, never toward
silence:
- no project yet (no state folder, or no clone in it): `./install.sh --join` before `rudnik add` still says what to install;
- any project's `git ls-tree` exits non-zero (a clone with no origin/main yet, a broken clone): `_held()` returns None for the
  whole box, the same as no project. Its stdout is never read on that path, so an unreadable tree is never an empty file list.

A table that `_tool` refuses (a bad reader, command or exits) is skipped, as a broken table already was: the judge names it
itself, as a note.

The change. The plug-in is not under rudnik/ or tools/: no line grant.

```diff
diff --git i/plugins/analysers/rudnik_analysers/__init__.py w/plugins/analysers/rudnik_analysers/__init__.py
--- i/plugins/analysers/rudnik_analysers/__init__.py
+++ w/plugins/analysers/rudnik_analysers/__init__.py
@@ -21,7 +21,7 @@ from pathlib import Path
 from urllib.parse import unquote, urlparse
 from xml.etree import ElementTree  # expat: no external entity, expansion capped
 
-from rudnik import conf
+from rudnik import conf, project
 
 TOOLS = Path(__file__).with_name("tools.toml")
 TIMEOUT_SECONDS = 300
@@ -204,20 +204,38 @@ def _tool(name: str, table: object) -> Tool:
 
 def unset() -> str | None:
     """The analysers this box cannot run, for doctor (spec 272): each table's first command word not on PATH, named once;
-    None when every one is found. A judge with a missing tool only notes it to the reviewer, so the owner learns it here."""
+    None when every one is found. A judge with a missing tool only notes it to the reviewer, so the owner learns it here.
+    Only a table whose files some project on this box holds at origin/main counts (spec 280): a Python project's box is
+    not told of pmd; a box with no project, or one whose tree doctor cannot read, hears of every table."""
+    held = _held()
     words: set[str] = set()
     for table in _tables().values():
         try:
-            first = _words(table, "command")[0] if conf.is_table(table) else None
+            tool = _tool("unset", table)
         except CouldNotRunError:
             continue  # the judge names a broken table itself, as a note
-        if first is not None and shutil.which(first) is None:
-            words.add(first)
+        wanted = held is None or _matching(tool, held)
+        if wanted and shutil.which(tool.command[0]) is None:
+            words.add(tool.command[0])
     if not words:
         return None
     return f"not on PATH, so never run: {', '.join(sorted(words))}; the README's analysers line says how to get each"
 
 
+def _held() -> list[str] | None:
+    """Every file the projects on this box hold at origin/main as last fetched; None when there is no project or any
+    project's tree cannot be read, so that every table counts."""
+    names = project.projects() if conf.state_dir().is_dir() else []
+    if not names:
+        return None
+    held: list[str] = []
+    for name in names:
+        done = project.git(name, "ls-tree", "-r", "-z", "--name-only", "origin/main")
+        if done.returncode != 0:
+            return None  # an unreadable tree is not an empty one: name every table
+        held += [path for path in done.stdout.split("\0") if path]
+    return held
+
+
 def _tables() -> conf.Table:
     shipped = tomllib.loads(TOOLS.read_text(encoding="utf-8"))
     mine = conf.load().get("analysers")
diff --git i/tests/test_doctor_misses.py w/tests/test_doctor_misses.py
--- i/tests/test_doctor_misses.py
+++ w/tests/test_doctor_misses.py
@@ -9,6 +9,7 @@
 import importlib
 import re
 import shlex
+import shutil
 import tomllib
 from pathlib import Path
@@ -150,3 +151,35 @@ def test_an_analyser_this_box_cannot_run_is_named_by_doctor_and_nothing_once_eac
     ), said
     _ = mine.write_text(before + tables("analyser-here"), encoding="utf-8")
     assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
+
+    # Spec 280: once the box has a project, only a table whose files it holds at origin/main counts: pmd reads Java, so a
+    # project of Python alone is not told of it; a project whose tree cannot be read names every table; once main holds a
+    # Java file, pmd is named.
+    _ = mine.write_text(before + tables("analyser-not-here"), encoding="utf-8")
+    named = [
+        (
+            "plugin-analysers",
+            True,
+            "not on PATH, so never run: analyser-not-here; the README's analysers line says how to get each",
+        )
+    ]
+    env = box.kit.home(tmp)
+    origin = box.kit.remote(tmp, {"app.py": "x = 1\n", "README.md": "shop\n"})
+    clone = box.kit.clone(origin, conf.state_dir() / "shop" / "main", env)
+    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
+    fresh = conf.state_dir() / "fresh" / "main"
+    box.kit._git(env, "init", "-q", str(fresh))  # a clone with no origin/main: ls-tree fails
+    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == named
+    shutil.rmtree(fresh.parent)
+    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
+    _ = (clone / "src").mkdir()
+    _ = (clone / "src" / "App.java").write_text("class App {}\n", encoding="utf-8")
+    for words in (
+        ["add", "-A"],
+        ["commit", "-qm", "java"],
+        ["push", "-q", "origin", "HEAD:main"],
+    ):
+        box.kit._git(env, "-C", str(clone), *words)
+    assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == named
```

The diff is the shape, not a byte-for-byte patch: `just fmt` may rewrap it, and the builder may fit the hunks to main as it is.

## Acceptance
- [x] Test first: tests/test_doctor_misses.py `test_an_analyser_this_box_cannot_run_is_named_by_doctor_and_nothing_once_each_is_found`
  goes on as in the diff above: a clone of a project holding only app.py and README.md under the state folder gives no
  `plugin-analysers` check; a second project `fresh` whose clone has no origin/main (its `git ls-tree` fails) brings the check
  back naming `analyser-not-here`; with `fresh` removed the check is gone again; then main gains src/App.java, pushed, and the
  check names `analyser-not-here`, pmd's command. On main it fails at the first new `== []` (the line still names
  `analyser-not-here`).
- [x] The walk's first half, the box with no project, passes unchanged: every table counts and the line names
  `analyser-not-here`, then nothing once every command is found.
- [x] `_held()` reads a project's ls-tree stdout only when it exited 0; any non-zero exit makes it return None (every table
  counts), never an empty or partial file list.
- [x] `pytest tests/test_doctor_misses.py tests/test_doctor.py tests/test_analysers.py -x` passes and `uv run just check` is
  green.

## Inputs
- what: the analysers' tables as the judge reads them; the paths each project's clone holds at origin/main as last fetched
- from: the plug-in's shipped tables and config.toml; the project clones under the state folder

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- tests/test_doctor_misses.py

## Depends on
# 279 changes the same plug-in file in other places (two tables, two readers, `each`); either lands first, the other merges.

## Size
About +27 lines and -5 in the plug-in, about +33 in the walk. Nothing under rudnik/ or tools/.

## Out of scope
- Choosing which tools the judge runs: it already runs a tool only on changed files its globs match.
- Installing a missing tool, or running the analysers in the gate's container so that no box needs them installed: their own
  specs.
- Fetching a project for doctor: it reads origin/main as the loop last fetched it.
- Saying which project's tree could not be read: doctor's push and fetch checks already name a broken clone.
