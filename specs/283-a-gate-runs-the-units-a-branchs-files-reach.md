# A gate runs the units a branch's files reach

## What
A gate runs a project's whole check on every branch (rudnik/gate.py), or, with the workers plug-in and `units`/`parts` under
`[workers]` in .rudnik.toml, deals every unit into parts over idle boxes (spec 118, plugins/workers/rudnik_workers/spread.py
`run` and `_split`). On a big suite most of those units cannot fail on a given branch: its files never reach them.

After this spec a project that sets `reach = true` under `[workers]` gets a gate that runs only the units the branch's files
reach, through `RUDNIK_ONLY` (spec 93) as a spread part already does; the night plug-in's daily check on main
(plugins/night: `gate.check` with no units) still runs every unit, so a reading this misses is found within a day and blamed on
its landing as today. Without `reach = true`, or with a project whose `units` glob is missing, nothing changes.

How a unit reaches a file, read from the merge's own files with no network and no run (a new module
plugins/workers/rudnik_workers/reach.py, `units`):
- the file is the unit, or the unit imports it, itself or through what it imports (`import a.b`, `from a import b`,
  `from . import b`; a module is known by its path's dotted name and every shorter tail, so `import kit` finds tests/kit.py and
  `import app` finds src/app/__init__.py; importing a.b.c imports a and a.b);
- or a Python file on that path has a string, or a `/`-separated piece of one, that names the changed file (`_names`): a file
  that is not Python by its name or its folder's (`"page.html"`, `ROOT / "tests" / "grants"`), a module loaded by name by its
  stem (`cli.main(["note", ...])`), a package's `__init__.py` by the folder above the package (`kit.plugin("board", ...)`).
- A changed `.md` that no Python file names is words for people and asks for no unit.

Anything it cannot follow runs every unit, exactly as without reach (and spread as without reach when there are enough): a
changed file named in `WHOLE_NAMES` (conftest.py, pyproject.toml, setup.py, setup.cfg, tox.ini, pytest.ini, justfile,
Justfile, Makefile, .rudnik.toml, uv.lock, requirements*.txt), a deleted file, a changed file no unit reaches, a spec with
`## Needs` (as `_split` already does), a git failure, or a reached unit whose name `UNIT` refuses. Four or more reached units
with `parts = 2` are still spread (`_split` deals the reached units instead of every unit); fewer run on this box.

Measured on rudnik-core's own last 30 landings (each `Land` merge against its first parent, `tests/test_*.py` as the units):
28 of 30 ran reached units only, 2861 units of 3890 in all (26 % fewer; most of rudnik-core's walks import its cli, so a suite
with less shared code saves more); the two whole ones changed pyproject.toml and a module no unit names. `units` took 0.45 s
a landing. Before strings counted (imports and a fixed list of files alone) every one of the 30 ran whole: each landing changes
a non-Python file (a spec's `.pick`, a grant file, page.html) or a module loaded by name.

The change, exactly as trial-built (`uv run just check`: 473 passed). The plug-in is not under rudnik/ or tools/: no line grant.

```diff
diff --git i/README.md w/README.md
index c627b046..d7789233 100644
--- i/README.md
+++ w/README.md
@@ -120,7 +120,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
 | `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. | none |
-| `plugins/workers` | A gate's tests are spread over idle boxes. | `[workers] units`: `units = "<glob>"` and `[workers] parts`: `parts = 4`, under `[workers]` in `.rudnik.toml`. |
+| `plugins/workers` | A gate's tests are spread over idle boxes; with reach, a gate runs only the units a branch's files reach by imports and named files (a change it cannot follow runs them all) and the night's whole check finds the rest. | `[workers] units`: `units = "<glob>"` and `[workers] parts`: `parts = 4` and `[workers] reach`: `reach = true`, under `[workers]` in `.rudnik.toml`. |
 ```sh
 uv tool install --force . --with ./plugins/board --with ./plugins/night   # the kit with two plug-ins
 ```
diff --git i/plugins/workers/rudnik_workers/reach.py w/plugins/workers/rudnik_workers/reach.py
new file mode 100644
index 00000000..2317e7cc
--- /dev/null
+++ w/plugins/workers/rudnik_workers/reach.py
@@ -0,0 +1,145 @@
+"""The units a branch's files reach (spec 283): opt-in by `reach = true` under `[workers]` in .rudnik.toml.
+
+A unit reaches a file when the file is the unit, or the unit imports it, itself or through the modules it imports, as the
+merge's own Python files say (`import a.b`, `from a import b`, `from . import b`; a module is known by its path's dotted
+name and by every shorter tail of it, so `import kit` finds tests/kit.py and `import app` finds src/app/__init__.py).
+Importing a.b.c imports a and a.b too. A Python file also reads a changed file when one of its strings, or a `/`-separated
+piece of one, names it (`_names`): a file that is not Python by its name or its folder's (`"page.html"`, `ROOT / "tests" /
+"grants"`), a module loaded by name by its stem (`cli.main(["note", ...])`), a plug-in loaded by its folder by that folder
+(`kit.plugin("board", ...)`). A changed `.md` no Python file names is words for people and asks for no unit.
+
+Anything this cannot follow makes the gate run every unit, as without reach: a file that sets up the whole run (WHOLE_NAMES,
+requirements*.txt), a deleted file, or a changed file no unit reaches. The night's whole check on main finds what a missed
+reading hides.
+"""
+
+import ast
+import subprocess
+from collections import defaultdict
+from fnmatch import fnmatch
+from pathlib import PurePosixPath
+
+from rudnik import project
+
+WHOLE_NAMES = (
+    "conftest.py",
+    "pyproject.toml",
+    "setup.py",
+    "setup.cfg",
+    "tox.ini",
+    "pytest.ini",
+    "justfile",
+    "Justfile",
+    "Makefile",
+    ".rudnik.toml",
+    "uv.lock",
+    "requirements*.txt",
+)
+WHOLE: tuple[str, ...] = ()  # RUDNIK_ONLY unset: every unit
+
+
+def units(
+    repo: str, merge: str, glob: str, every: list[str], changed: list[str]
+) -> tuple[str, ...]:
+    """The units among every (the merge's paths) matching glob that the changed paths reach; WHOLE when unsure."""
+    code = {p for p in changed if p}
+    present = set(every)
+    if any(
+        p not in present or any(fnmatch(PurePosixPath(p).name, n) for n in WHOLE_NAMES)
+        for p in code
+    ):
+        return WHOLE
+    sources = _sources(repo, merge, [p for p in every if p.endswith(".py")])
+    if sources is None:
+        return WHOLE
+    graph = _graph(sources, sorted(code))
+    named = {target for targets in graph.values() for target in targets}
+    code = {p for p in code if not p.endswith(".md") or p in named}
+    found = sorted(
+        unit for unit in every if fnmatch(unit, glob) and _closure(graph, unit) & code
+    )
+    reached = {p for unit in found for p in _closure(graph, unit)}
+    return tuple(found) if found and code <= reached else WHOLE
+
+
+def _closure(graph: dict[str, set[str]], start: str) -> set[str]:
+    seen, todo = {start}, [start]
+    while todo:
+        for target in graph.get(todo.pop(), set()) - seen:
+            seen.add(target)
+            todo.append(target)
+    return seen
+
+
+def _graph(sources: dict[str, str], others: list[str]) -> dict[str, set[str]]:
+    """Each Python path to the Python paths it imports and the paths of others (the changed ones) its strings name."""
+    known: defaultdict[str, set[str]] = defaultdict(set)
+    for path in sources:
+        parts = PurePosixPath(path).with_suffix("").parts
+        parts = parts[:-1] if parts[-1] == "__init__" else parts
+        for start in range(len(parts)):
+            known[".".join(parts[start:])].add(path)
+    graph: dict[str, set[str]] = {}
+    for path, text in sources.items():
+        package = list(PurePosixPath(path).parent.parts)
+        try:
+            tree = ast.parse(text)
+        except (SyntaxError, ValueError):
+            tree = ast.Module(body=[], type_ignores=[])
+        names: set[str] = set()
+        words: set[str] = set()
+        for node in ast.walk(tree):
+            if isinstance(node, ast.Import):
+                names |= {alias.name for alias in node.names}
+            elif isinstance(node, ast.ImportFrom):
+                up = package[: len(package) + 1 - node.level] if node.level else []
+                base = ".".join([*up, *([node.module] if node.module else [])])
+                names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
+            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
+                words |= {node.value, *node.value.split("/")}
+        dotted = {
+            ".".join(name.split(".")[:end])
+            for name in names
+            for end in range(1, name.count(".") + 2)
+        }
+        imported = {p for name in dotted for p in known.get(name, set())}
+        read = {p for p in others if _names(p) & words}
+        graph[path] = (imported | read) - {path}
+    return graph
+
+
+def _names(path: str) -> set[str]:
+    """The words that name path in a string: its name; a Python file's stem, or for a package's __init__.py the folder
+    above the package (a plug-in loaded by its folder's name); any other file's folder."""
+    at = PurePosixPath(path)
+    if at.suffix != ".py":
+        return {at.name, at.parent.name} - {""}
+    return {at.name, at.parent.parent.name if at.stem == "__init__" else at.stem} - {""}
+
+
+def _sources(repo: str, merge: str, paths: list[str]) -> dict[str, str] | None:
+    """Each path's text at merge, read in one `git cat-file --batch`; None when git fails."""
+    asked = "".join(f"{merge}:{path}\n" for path in paths).encode(
+        errors="surrogateescape"
+    )
+    done = subprocess.run(
+        ["git", "-C", repo, "cat-file", "--batch"],
+        input=asked,
+        capture_output=True,
+        check=False,
+        timeout=project.GIT_TIMEOUT_SECONDS,
+    )
+    if done.returncode != 0:
+        return None
+    out, at, texts = done.stdout, 0, {}
+    for path in paths:
+        header_end = out.index(b"\n", at)
+        header = out[at:header_end].split()
+        if len(header) != 3 or header[1] != b"blob":
+            return None
+        size = int(header[2])
+        texts[path] = out[header_end + 1 : header_end + 1 + size].decode(
+            errors="replace"
+        )
+        at = header_end + 1 + size + 1
+    return texts
diff --git i/plugins/workers/rudnik_workers/spread.py w/plugins/workers/rudnik_workers/spread.py
index b1786091..15c84da8 100644
--- i/plugins/workers/rudnik_workers/spread.py
+++ w/plugins/workers/rudnik_workers/spread.py
@@ -11,7 +11,7 @@ from pathlib import Path
 
 from rudnik import cli, conf, feature, gate, project
 
-from . import NAME, parts
+from . import NAME, parts, reach
 
 POLL_SECONDS: float = 10
 UNTAKEN_SECONDS: float = 60  # a part no box has taken by then runs here
@@ -33,25 +33,54 @@ def taken_seconds() -> float:
 
 
 def run(name: str, spec: str, merge: str, base: str, check: Check) -> str:
-    """The gate's one line on merge: part 0 checked here, the other parts posted for idle boxes, or the whole check here."""
-    claim = feature.Feature(name, spec).status.get("claim")
+    """The gate's one line on merge: part 0 checked here, the other parts posted for idle boxes, or the check here; with
+    `reach = true` (spec 283) the units the branch's files reach stand for the whole suite in either."""
+    f = feature.Feature(name, spec)
+    reached = _reached(name, spec, f.repo, base, merge)
+    claim = f.status.get("claim")
     if not isinstance(claim, str) or not NAME.fullmatch(claim):
-        return check(())
+        return check(reached)
     try:
         parts.clear(name, claim)
-        repo = feature.Feature(name, spec).repo  # gate.py makes the merge here alone
-        split = _split(name, spec, repo, merge)
+        # gate.py makes the merge in f.repo alone
+        split = _split(name, spec, f.repo, merge, reached)
         if not split:
-            return check(())
-        _hold(name, claim, repo, merge)
+            return check(reached)
+        _hold(name, claim, f.repo, merge)
         return _spread(name, claim, merge, base, split, check)
     finally:
         parts.clear(name, claim)
         _ = project.git(name, "update-ref", "-d", HELD + claim)
 
 
-def _split(name: str, spec: str, repo: Path, merge: str) -> list[list[str]]:
-    """The merge's units dealt into parts, unit i to part i % parts; none when the suite must run whole."""
+def _reached(
+    name: str, spec: str, repo: Path, base: str, merge: str
+) -> tuple[str, ...]:
+    """The units the change from base to merge reaches when the project asks for it; () (the whole check) else."""
+    table = project.settings(name).get("workers")
+    if not conf.is_table(table) or table.get("reach") is not True:
+        return reach.WHOLE
+    glob = table.get("units")
+    if (
+        not isinstance(glob, str)
+        or not glob
+        or NEEDS.search(_spec_text(spec, repo, merge))
+    ):
+        return reach.WHOLE
+    changed = _git_in(repo, "diff", "--name-only", "-z", "--no-renames", base, merge)
+    every = _paths(repo, merge)
+    found = reach.units(str(repo), merge, glob, every, (changed or "").split("\0"))
+    return (
+        found
+        if changed and all(UNIT.fullmatch(unit) for unit in found)
+        else reach.WHOLE
+    )
+
+
+def _split(
+    name: str, spec: str, repo: Path, merge: str, reached: Sequence[str] = ()
+) -> list[list[str]]:
+    """The merge's units (or the reached ones) dealt into parts, unit i to part i % parts; none when they must run whole."""
     table = project.settings(name).get("workers")
     if not conf.is_table(table):
         return []
@@ -62,7 +91,9 @@ def _split(name: str, spec: str, repo: Path, merge: str) -> list[list[str]]:
         return []
     if NEEDS.search(_spec_text(spec, repo, merge)):
         return []
-    units = sorted(path for path in _paths(repo, merge) if fnmatch(path, glob))
+    units = list(reached) or sorted(
+        path for path in _paths(repo, merge) if fnmatch(path, glob)
+    )
     if len(units) < FEWEST_UNITS_A_PART * count or not all(
         UNIT.fullmatch(unit) for unit in units
     ):
diff --git i/tests/test_workers_spread.py w/tests/test_workers_spread.py
index 719dacdb..ddd0f6c3 100644
--- i/tests/test_workers_spread.py
+++ w/tests/test_workers_spread.py
@@ -50,9 +50,28 @@ exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv
 """
 
 
-def _settings(parts: int) -> str:
-    """The project's .rudnik.toml: the check, and the units named as a glob split into parts."""
-    return f'check = {json.dumps(CHECK)}\n\n[workers]\nunits = "tests/unit_*.py"\nparts = {parts}\n'
+def _settings(parts: int, reach: bool = False) -> str:
+    """The project's .rudnik.toml: the check, and the units named as a glob split into parts (and reach asked for)."""
+    asked = "reach = true\n" if reach else ""
+    return f'check = {json.dumps(CHECK)}\n\n[workers]\nunits = "tests/unit_*.py"\nparts = {parts}\n{asked}'
+
+
+# Spec 283: Python a unit imports, itself or through another module, and what each unit imports; a fixture a unit names
+# by its folder and file, and a module a unit loads by its name.
+APP = {
+    "tests/data/rows.json": "[]\n",
+    "src/app/greet.py": "HELLO = 1\n",
+    "tests/unit_3.py": 'from pathlib import Path\nROWS = Path(__file__).parent / "data" / "rows.json"\n',
+    "tests/unit_4.py": 'import importlib\nGREET = importlib.import_module("app." + "greet")\n',
+    "src/app/__init__.py": "",
+    "src/app/core.py": "from . import util\n",
+    "src/app/util.py": "X = 1\n",
+    "src/app/other.py": "import os\n",
+    "tests/helper.py": "import app.other\n",
+    "tests/unit_0.py": "from app import core\n",
+    "tests/unit_1.py": "import helper\n",
+    "tests/unit_2.py": "from app.core import util\n",
+}
 
 
 EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
@@ -164,21 +183,34 @@ class Walk:
         _ = self.bare("update-ref", ref, commit)
         return commit
 
-    def new_main(self, parts: int) -> None:
-        """origin/main with `parts = <parts>` in its .rudnik.toml."""
+    def new_main(
+        self, parts: int, reach: bool = False, files: dict[str, str] | None = None
+    ) -> None:
+        """origin/main with `parts = <parts>` (and reach) in its .rudnik.toml, and files written."""
         _ = self.hand_git("checkout", "-q", "--detach", self.main)
-        _ = (self.hand / ".rudnik.toml").write_text(_settings(parts), encoding="utf-8")
+        for path, text in {
+            ".rudnik.toml": _settings(parts, reach),
+            **(files or {}),
+        }.items():
+            (self.hand / path).parent.mkdir(parents=True, exist_ok=True)
+            _ = (self.hand / path).write_text(text, encoding="utf-8")
+        _ = self.hand_git("add", "-A")
         _ = self.hand_git("commit", "-q", "-am", f"parts = {parts}")
         _ = self.hand_git("push", "-q", "origin", "HEAD:refs/heads/main")
         self.main = self.hand_git("rev-parse", "HEAD")
 
     def merge(
-        self, label: str, add: Sequence[str] = (), drop: Sequence[str] = ()
+        self,
+        label: str,
+        add: Sequence[str] = (),
+        drop: Sequence[str] = (),
+        note: str = "feature.txt",
     ) -> str:
         """The merge of a branch off main with main, as the gate makes it, on the remote as refs/heads/<label>."""
         _ = self.hand_git("checkout", "-q", "--detach", self.main)
-        for path in ("feature.txt", *add):
-            _ = (self.hand / path).write_text(f"{label}\n", encoding="utf-8")
+        for path in (note, *add):
+            text = f"{label}\n" if not path.endswith(".py") else f"LABEL = {label!r}\n"
+            _ = (self.hand / path).write_text(text, encoding="utf-8")
         for path in drop:
             (self.hand / path).unlink()
         _ = self.hand_git("add", "-A")
@@ -344,6 +376,64 @@ def _too_small_or_unsendable_runs_whole(walk: Walk) -> None:
     assert (line, calls) == ("green", [()]), ("parts = 1", line, calls)
 
 
+def _a_change_runs_the_units_it_reaches(walk: Walk) -> None:
+    """Spec 283: with `reach = true` the gate runs the units the branch's files reach: through imports and a helper, a
+    fixture a unit names, a module a unit loads by name; four or more are still spread; a change it cannot follow (a file
+    nothing names, a conftest.py) runs every unit, spread as without reach."""
+    walk.new_main(parts=2, reach=True, files=APP)
+    md, whole = "feature.md", [HERE_UNITS, FAR_UNITS]
+    cases: list[tuple[str, str, list[tuple[str, ...]]]] = [
+        (
+            "util, imported by core",
+            walk.merge("util", add=["src/app/util.py"], note=md),
+            [("tests/unit_0.py", "tests/unit_2.py")],
+        ),
+        (
+            "other through a helper, and a unit",
+            walk.merge("other", add=["src/app/other.py", "tests/unit_5.py"], note=md),
+            [("tests/unit_1.py", "tests/unit_5.py")],
+        ),
+        (
+            "four units, spread: part 1 runs here when no box takes it",
+            walk.merge(
+                "four",
+                add=["src/app/core.py", "tests/helper.py", "tests/unit_6.py"],
+                note=md,
+            ),
+            [
+                ("tests/unit_0.py", "tests/unit_2.py"),
+                ("tests/unit_1.py", "tests/unit_6.py"),
+            ],
+        ),
+        (
+            "a fixture named by a unit, a module loaded by its name",
+            walk.merge(
+                "named", add=["tests/data/rows.json", "src/app/greet.py"], note=md
+            ),
+            [("tests/unit_3.py", "tests/unit_4.py")],
+        ),
+        (
+            "a file nothing names",
+            walk.merge("text", add=["src/app/core.py"]),
+            whole,
+        ),
+        (
+            "a module no unit reaches",
+            walk.merge("lone", add=["src/app/lone.py"], note=md),
+            whole,
+        ),
+        (
+            "a conftest.py",
+            walk.merge("conf", add=["tests/conftest.py"], note=md),
+            whole,
+        ),
+    ]
+    for what, merge, wanted in cases:
+        walk.stale_done(CLAIM)
+        line, calls, _ = walk.run(merge, lambda _: "green", times=(0.5, LONG))
+        assert (line, calls) == ("green", wanted), (what, line, calls)
+
+
 def test_the_gate_spreads_its_units_and_joins_one_line(
     tmp_path: Path,
     capsys: pytest.CaptureFixture[str],
@@ -360,3 +450,4 @@ def test_the_gate_spreads_its_units_and_joins_one_line(
     _with_no_box_both_halves_run_here(walk, merge)
     _far_lines_join_into_one(walk, merge)
     _too_small_or_unsendable_runs_whole(walk)
+    _a_change_runs_the_units_it_reaches(walk)
```

## Acceptance
- [x] Test first: tests/test_workers_spread.py `test_the_gate_spreads_its_units_and_joins_one_line` ends with
  `_a_change_runs_the_units_it_reaches(walk)`, with `APP`, `_settings`'s `reach`, `Walk.new_main`'s `reach` and `files`, and
  `Walk.merge`'s `note`, exactly as in the diff above. On main it fails at the first case (`util, imported by core` gets every
  unit, spread in two parts).
- [x] The walk's earlier cases pass unchanged: spreading, joining and the whole-run cases of a project without `reach`.
- [x] README.md is 152 lines; `pytest tests/test_workers_spread.py tests/test_workers.py tests/test_workers_parts.py
  tests/test_readme.py -x` passes and `uv run just check` is green.

## Inputs
- what: the project's settings at origin/main (its `[workers]` table), and the merge's paths, changed paths and Python files
  as the gate's feature repository holds them
- from: the project's remote as fetched; the gate's merge of the branch with main

## Files
- plugins/workers/rudnik_workers/reach.py
- plugins/workers/rudnik_workers/spread.py
- tests/test_workers_spread.py
- README.md

## Depends on

## Size
+145 lines (a new module of the plug-in), +30 in spread.py, +90 in the walk, one README row line. Nothing under rudnik/ or
tools/. The diff only grows: no core mechanism chooses units today, and this reuses RUDNIK_ONLY and the spread's units.

## Out of scope
- Load records (what each unit loaded when it last ran): a reading this misses is found by the night's whole check.
- Languages other than Python: their changed files are reached only by a Python file's strings, else every unit runs.
- Reach without the workers plug-in: it is the gate's one runner; core's gate itself is unchanged.
