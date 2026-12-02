# 353 — the analysers note import cycles, dead code and complexity

## What
A three-box fleet's gate reads every Python file with pylint (cyclic-import alone) and vulture (dead code at 60%), and
every stack's functions with lizard (cyclomatic complexity over 15); the analysers plug-in runs none of them. A function the
branch added that nothing calls, a new import cycle between two modules, or a function grown past lizard's bar reaches the
review unnamed: ruff reads one file at a time and sees none of the three.

After this spec `plugins/analysers/rudnik_analysers/tools.toml` has three more reading tables, each run in its sandbox
(spec 324) by the image's own tool (`fetch` names none: each is a PyPI package with its dependencies, which no one pinned
download holds, as sqlfluff), blocking nothing (`blocks = []`: every new finding is a note):
- `[pylint]`: `pylint --disable=all --enable=cyclic-import --output-format=json {files}` on `*.py`, `whole` (a cycle runs
  through files the branch did not change), exits 0 to 31 (pylint's exit is a mask of the kinds of message it printed; 32,
  its usage error, is a crash note).
- `[vulture]`: `vulture --min-confidence 60 {files}` on `*.py`, `whole` (a function the branch added is dead only against
  every file, the ones it left alone too; as every whole table's, its notes are in the changed files alone), exits `[0, 3]` (3 is dead code found; 1, a file it could not read, is a crash note).
- `[lizard]`: `lizard --warnings_only -C 15 -L 1000000 -a 1000000 {files}` on `*.py *.java *.cs *.ts *.tsx *.js`, the
  changed files alone, exits `[0, 1]` (1 is a warning); its length and argument bars are set past any function, so only
  complexity warns.

`__init__.py`'s READERS gains three readers:
- `pylint_json`: pylint says a cycle, "Cyclic import (pkg.a -> pkg.b)", once, at the module it read last, which is
  usually a file the branch left alone, so `_judge_tool`'s whole-revision filter would drop it. The reader puts a
  finding (rule `cyclic-import`, line 0, the message as pylint says it) at each module of the cycle, with the cycle as its
  symbol (the fifth field of `Said`, as osv-scanner's package), so the same cycle on the base is old and a changed cycle
  is new. A module's file is under the source root of the module pylint named (its `path` less its dotted `module`:
  `src/pkg/__init__.py` with module `pkg.__init__` gives `src/`), as `<root><a>/<b>.py` and as a package's
  `<root><a>/<b>/__init__.py`; the name no file has is never a changed file, so the judge drops it. Any other pylint
  message (a file it could not parse) is skipped; a bad shape is "could not run: its output is not pylint's JSON".
- `vulture_text`: each `<file>:<line>: <kind> <what> '<name>' (<n>% confidence)` line, its rule `<kind>-<what>`
  (`unused-function`, `unused-variable`, ...), its message the text after the line number; an unused import is skipped
  (ruff's F401 says it: one flaw, one note). It matches by regex `VULTURE`: a line of another shape is not a finding.
- `lizard_warnings`: each `<file>:<line>: warning: <name> has <n> NLOC, <ccn> CCN, ...` line (regex `LIZARD`) as rule
  `CCN`, message `<name> has cyclomatic complexity <ccn>`; old and new pair by the def line's text first, as every finding.

The change is in plugins/ alone
(no grant), with tests/test_analysers.py.

The change is exactly the diff below (tried on rudnik-core 3c11e697: the new test fails there with `AssertionError: []`,
`assert [] == ['src/shop/cart.py:0 ANALYSER pylint cyclic-import Cyclic import (shop.cart -> shop.price)', ...]`, and
passes with the change; tests/test_analysers.py, tests/test_analysers_sandbox.py, tests/test_doctor_misses.py,
tests/test_module_budget.py, the privacy and spec tests pass; ruff check and format clean; basedpyright 0 errors on
`__init__.py`; vulture's tools.toml comment since narrowed to what the judge notes, a comment alone). The readers' shapes are what pylint 4.0, vulture 2.14 and lizard 1.17 print, checked by hand on a box.

## Acceptance
- [x] tests/test_analysers.py's new `test_import_cycles_dead_code_and_complexity_the_branch_added_are_notes` passes. With
  one stand-in (`PYTHON_READS`) run as pylint (a cycle for each `# CYCLE` line, said once at the last file it read,
  `src/shop/zz.py`, which the branch leaves alone, by its module under `src/`), vulture (an unused function for each
  `# DEAD` line, an unused import for each `# IMPORT` line) and lizard (a warning for each `// TANGLED` line), a branch
  that adds the cycle `shop.cart -> shop.price`, keeps an old cycle in an edited `src/shop/a.py`, moves an old dead
  function down, adds a dead function and an unused import, and adds a complex function to `web/report.ts`: the judge
  blocks nothing and notes exactly the cycle at `src/shop/cart.py:0` and `src/shop/price.py:0`, vulture's
  `unused-function` for `fresh` at `src/shop/cart.py:7`, and lizard's `CCN` at `web/report.ts:2`. It fails at the base.
- [x] The walks' fixture (`_judge_with`) turns off a spec 353 table it gives no stand-in, as spec 325's, so the other walks
  are as before: tests/test_analysers.py, tests/test_analysers_sandbox.py and tests/test_doctor_misses.py pass.
- [x] `ruff check` and `ruff format --check` are clean on the touched files.

## Inputs
- what: pylint's `--output-format=json` list (`path`, `module`, `symbol`, `message`), vulture's text lines and lizard's
  `--warnings_only` lines, as each prints them for the files it is given, in the revision's copy (spec 324).

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Depends on
-

## Out of scope
- Pinned downloads of the three (spec 339's `fetch`): a PyPI wheel needs an unpacker and a Python to run it, which
  `_fetched` and `bin` have not; until then each runs where the image has it, and is a "not on PATH" note where it has not.
- A cycle whose modules sit under another source root than the module pylint named (a `src/shop` and a `tools` root):
  its findings name files that do not exist, and the cycle is not noted. The fleet maps each module by the tracked file
  Python imports it from; that needs the revision's file list in the reader.
- lizard's "a change that made a function more complex is new where its complexity rose": here a function over the bar is
  old while its def line is unchanged.
- A helper in a file the branch left alone that the branch made dead by removing its last caller elsewhere:
  `_judge_tool` keeps a whole table's findings in the changed files alone (`__init__.py`'s `wanted` filter), and this spec
  leaves that filter as it is. Noting it needs a table key that lets a finding in an unchanged file through: a follow-up.
- Blocking on any of them: a measured precision pass's work.
- jscpd and trufflehog (spec 354), infer and inspectcode (a follow-up), semgrep's own rules.

## Exactly
```diff
diff --git i/plugins/analysers/rudnik_analysers/__init__.py w/plugins/analysers/rudnik_analysers/__init__.py
index 5d6fd1a5..3863565a 100644
--- i/plugins/analysers/rudnik_analysers/__init__.py
+++ w/plugins/analysers/rudnik_analysers/__init__.py
@@ -68,6 +68,10 @@ BUILD = (
 JAVAC = re.compile(
     r"^(.+\.java):(\d+): (?:error|warning): \[([A-Z]\w*)\] (.+)$", re.MULTILINE
 )
+VULTURE = re.compile(r"^(.+?):(\d+): ((\S+) (\S+) .*)$", re.MULTILINE)  # spec 353
+LIZARD = re.compile(
+    r"^(.+?):(\d+): warning: (.+?) has \d+ NLOC, (\d+) CCN", re.MULTILINE
+)
 MAX_NOTES = 20
 SYMBOL_STARTS = ("def ", "class ", "async def ")
 FILES = "{files}"
@@ -279,6 +283,50 @@ def javac_text(output: str) -> list[Said]:
     ]
 
 
+def pylint_json(output: str) -> list[Said]:
+    """pylint's cyclic-import, "Cyclic import (pkg.a -> pkg.b)", which it says at the module it read last: a finding at each
+    module of the cycle, the cycle its symbol, at line 0 (spec 353). A module's file is under the source root of the one
+    pylint named, as `<root><pkg>/<a>.py` or a package's `<root><pkg>/<a>/__init__.py`: a name no file has is never a
+    changed file, so it is dropped."""
+    try:
+        found: list[Said] = []
+        items: list[dict[str, object]] = json.loads(output or "[]")
+        for item in items:
+            if item["symbol"] != "cyclic-import":
+                continue  # a file pylint could not parse is said too
+            stem = str(item["path"]).removesuffix(".py").removesuffix("/__init__")
+            named = str(item["module"]).removesuffix(".__init__").replace(".", "/")
+            root = stem.removesuffix(named) if stem.endswith(named) else ""
+            message = str(item["message"])
+            cycle = message.removeprefix("Cyclic import (").removesuffix(")")
+            for module in cycle.split(" -> "):
+                at = root + module.replace(".", "/")
+                for path in (f"{at}.py", f"{at}/__init__.py"):
+                    found.append(("cyclic-import", path, 0, message, cycle))
+        return found
+    except (ValueError, LookupError, TypeError, AttributeError, RecursionError) as err:
+        raise CouldNotRunError(f"its output is not pylint's JSON: {err}") from err
+
+
+def vulture_text(output: str) -> list[Said]:
+    """vulture's `a.py:4: unused function 'dead' (60% confidence)`, its kind the rule (`unused-function`); an unused import
+    is ruff's F401, one flaw read once (spec 353)."""
+    return [
+        (f"{a}-{b}", path, int(line), text)
+        for path, line, text, a, b in VULTURE.findall(output)
+        if (a, b) != ("unused", "import")
+    ]
+
+
+def lizard_warnings(output: str) -> list[Said]:
+    """lizard's `--warnings_only` line for a function over its complexity bar, `a.py:1: warning: tangled has 36 NLOC, 18
+    CCN, ...`, as rule CCN (spec 353)."""
+    return [
+        ("CCN", path, int(line), f"{name} has cyclomatic complexity {ccn}")
+        for path, line, name, ccn in LIZARD.findall(output)
+    ]
+
+
 def _records(
     node: object, path: str, outer: dict[str, object] | None = None
 ) -> list[object]:
@@ -341,6 +389,9 @@ READERS: dict[str, Callable[[str], list[Said]]] = {
     "gitleaks_json": gitleaks_json,
     "osv_json": osv_json,
     "javac_text": javac_text,
+    "pylint_json": pylint_json,
+    "vulture_text": vulture_text,
+    "lizard_warnings": lizard_warnings,
     "actionlint_json": _json_reader(
         "actionlint", "*", "filepath", "line", "kind", "message"
     ),
diff --git i/plugins/analysers/rudnik_analysers/tools.toml w/plugins/analysers/rudnik_analysers/tools.toml
index 4b94f562..290ae960 100644
--- i/plugins/analysers/rudnik_analysers/tools.toml
+++ w/plugins/analysers/rudnik_analysers/tools.toml
@@ -182,6 +182,40 @@ bin = { trivy = "*.d/trivy" }
 fetch.x86_64 = [["https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-64bit.tar.gz", "bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf"]]
 fetch.aarch64 = [["https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-ARM64.tar.gz", "ab9d51f86e6a5fb936f605faff6b593ac51bc378fff4d3e8b9d58358b9c367c3"]]
 
+# Spec 353: a three-box fleet's Python reading tools and lizard, each the image's own (a PyPI package with its dependencies,
+# which no one pinned download holds, as sqlfluff), their output read as pylint 4.0, vulture 2.14 and lizard 1.17 print it.
+# Notes alone, until a measured precision pass says a rule may block.
+# An import cycle runs through modules no one-file linter reads together, so pylint reads every Python file, every checker
+# off but cyclic-import, which ruff has not. Its exit is a mask of the kinds of message it printed; 32 is its usage error.
+[pylint]
+command = ["pylint", "--disable=all", "--enable=cyclic-import", "--output-format=json", "{files}"]
+files = ["*.py"]
+reader = "pylint_json"
+exits = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31]
+whole = true
+blocks = []
+
+# A function the branch added is dead only against every file, the ones it left alone too, so vulture reads every Python
+# file; as every whole table, it notes in the changed files alone. At 60%, vulture's rating of every unused function, class,
+# method and variable; it reads the project's [tool.vulture] whitelist.
+# Exit 3 is dead code found, 1 a file it could not read.
+[vulture]
+command = ["vulture", "--min-confidence", "60", "{files}"]
+files = ["*.py"]
+reader = "vulture_text"
+exits = [0, 3]
+whole = true
+blocks = []
+
+# A function whose cyclomatic complexity is over 15, lizard's own bar, in any stack it reads; its length and argument bars
+# set past any function, so that only complexity warns. Exit 1 is a warning.
+[lizard]
+command = ["lizard", "--warnings_only", "-C", "15", "-L", "1000000", "-a", "1000000", "{files}"]
+files = ["*.py", "*.java", "*.cs", "*.ts", "*.tsx", "*.js"]
+reader = "lizard_warnings"
+exits = [0, 1]
+blocks = []
+
 # Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
 # in the gate's sandbox, through gate.check, with the project's own image (`from`: a JDK and Maven or Gradle, or the .NET SDK)
 # and what its setup put in $RUDNIK_DEPS (m2, gradle, its NuGet restore); never on this machine. Its words run with the
diff --git i/tests/test_analysers.py w/tests/test_analysers.py
index 7ef44504..2d0228d5 100644
--- i/tests/test_analysers.py
+++ w/tests/test_analysers.py
@@ -33,7 +33,10 @@ FLEET_TOOLS = (
     "sqlfluff",
     "squawk",
     "trivy",
-)  # spec 325
+    "pylint",
+    "vulture",
+    "lizard",
+)  # spec 325, spec 353
 ANALYSERS = (
     "ruff",
     "shellcheck",
@@ -430,7 +433,7 @@ def _judge_with(
     # this machine (spec 324).
     config = Path(env["RUDNIK_CONFIG"])
     config.mkdir(exist_ok=True)
-    # Spec 325's tables read only where a walk gives their stand-in.
+    # Spec 325's and 353's tables read only where a walk gives their stand-in.
     unread = [
         n
         for n in ("error-prone", "spotbugs", "roslyn", *FLEET_TOOLS)
@@ -872,3 +875,81 @@ def test_a_package_swapped_for_another_with_its_vulnerability_is_new(
         "requirements.txt:0 ANALYSER osv-scanner GHSA-old-1 flask 1.0.0: known flaw PYSEC-2020-31"
     ], blocking
     assert notes == [], notes
+
+
+# A stand-in for spec 353's readers, by the name it runs as. pylint names a cycle for each `# CYCLE <a> -> <b>` line of the
+# files it reads, once, as the real one does: at the last file it read, by its module under src/. vulture names an unused
+# function for each `# DEAD` line and an unused import for each `# IMPORT` line; lizard a function over its complexity bar
+# for each `// TANGLED` line. Each exits as its real one does on a finding: pylint 8, vulture 3, lizard 1.
+PYTHON_READS = """#!{python}
+import json, os, re, sys
+tool = os.path.basename(sys.argv[0])
+names = [a for a in sys.argv[1:] if os.path.isfile(a)]
+lines = [(p, n, line) for p in names for n, line in enumerate(open(p, encoding="utf-8"), start=1)]
+if tool == "pylint":
+    cycles = sorted({{line.split("# CYCLE ")[1].strip() for _, _, line in lines if "# CYCLE " in line}})
+    module = names[-1].removeprefix("src/").removesuffix(".py").replace("/", ".")
+    print(json.dumps([{{"type": "refactor", "module": module, "obj": "", "line": 1, "column": 0, "path": names[-1],
+        "symbol": "cyclic-import", "message": "Cyclic import (" + c + ")", "message-id": "R0401"}} for c in cycles]))
+    sys.exit(8 if cycles else 0)
+if tool == "vulture":
+    said = [p + ":" + str(n) + ": unused function '" + re.search(r"def (\\w+)", line).group(1) + "' (60% confidence)"
+            for p, n, line in lines if "# DEAD" in line]
+    said += [p + ":" + str(n) + ": unused import 'json' (90% confidence)" for p, n, line in lines if "# IMPORT" in line]
+    print("\\n".join(said))
+    sys.exit(3 if said else 0)
+said = [p + ":" + str(n) + ": warning: tangled has 20 NLOC, 18 CCN, 165 token, 1 PARAM, 20 length, 0 ND"
+        for p, n, line in lines if "// TANGLED" in line]
+print("\\n".join(said))
+sys.exit(1 if said else 0)
+"""
+
+
+def test_import_cycles_dead_code_and_complexity_the_branch_added_are_notes(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """Spec 353: pylint (every Python file; its cycle said at the file it read last, src/shop/zz.py, which the branch left
+    alone), vulture (every Python file) and lizard (a TypeScript file) each note only what the branch added, blocking
+    nothing: the new cycle at both its changed modules, an old cycle and an old dead function that moved down stay old, and
+    vulture's unused import is ruff's alone."""
+    judge = _judge_with(
+        tmp_path,
+        monkeypatch,
+        gitleaks=NO_LEAKS,
+        ruff=NO_LEAKS,
+        basedpyright="#!/bin/sh\necho '{{\"generalDiagnostics\": []}}'\n",
+        pylint=PYTHON_READS,
+        vulture=PYTHON_READS,
+        lizard=PYTHON_READS,
+    )
+    old = "def stale():  # DEAD\n    return 1\n"
+    tree = tmp_path / "tree"
+    base, head = _base_and_head(
+        tree,
+        {
+            "src/shop/__init__.py": "",
+            "src/shop/a.py": "from shop import b  # CYCLE shop.a -> shop.b\n",
+            "src/shop/cart.py": old,
+            "src/shop/price.py": "RATE = 2\n",
+            "src/shop/zz.py": "",
+            "web/report.ts": "export const x = 1;\n",
+        },
+        {
+            "src/shop/a.py": "\nfrom shop import b  # CYCLE shop.a -> shop.b\n",
+            "src/shop/cart.py": "import json  # IMPORT\nfrom shop import price  # CYCLE shop.cart -> shop.price\n\n"
+            + old
+            + "\ndef fresh():  # DEAD\n    return 2\n",
+            "src/shop/price.py": "from shop import cart\nRATE = 2\n",
+            "web/report.ts": "export const x = 1;\nfunction tangled(n: number) {} // TANGLED\n",
+        },
+    )
+
+    blocking, notes = judge("kit-project", "python-readers", tree, base, head)
+    assert blocking == [], blocking
+    cycle = "ANALYSER pylint cyclic-import Cyclic import (shop.cart -> shop.price)"
+    assert sorted(notes) == [
+        f"src/shop/cart.py:0 {cycle}",
+        "src/shop/cart.py:7 ANALYSER vulture unused-function unused function 'fresh' (60% confidence)",
+        f"src/shop/price.py:0 {cycle}",
+        "web/report.ts:2 ANALYSER lizard CCN tangled has cyclomatic complexity 18",
+    ], notes
```
