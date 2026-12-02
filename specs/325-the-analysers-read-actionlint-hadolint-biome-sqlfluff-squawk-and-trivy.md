# 325 — the analysers read actionlint, hadolint, biome, sqlfluff, squawk and trivy

## What
A three-box fleet's gate runs 27 analysers; the analysers plug-in ships 10 (ruff, shellcheck, basedpyright, pmd, cpd,
gitleaks, osv-scanner, error-prone, spotbugs, roslyn). Six of the missing ones read a branch's files, build nothing and
print JSON or SARIF: a GitHub workflow, a Dockerfile, JavaScript and TypeScript, SQL, a migration and infrastructure
config go unread today.

After this spec, `plugins/analysers/rudnik_analysers/tools.toml` has six more tables, their `files` the fleet's detect
globs (a bare `Dockerfile` also in a folder, since `_matching` matches the whole path), each run in its sandbox (spec 324):
- `[actionlint]` on `.github/workflows/*.yml|yaml`, `[hadolint]` on Dockerfiles and Containerfiles, `[biome]` (`lint
  --reporter=rdjson`) on `*.ts *.tsx *.js *.mjs`, `[sqlfluff]` (`--dialect ansi`) on `*.sql`, `[squawk]` on
  `migrations/*.sql` at the root or in a folder: exits `[0, 1]`, blocking nothing (notes only), as the fleet has them.
- `[trivy]` (`config --format sarif --quiet .`), `whole` (it takes a folder, never files) with `network = true` (it
  fetches its checks), read by the existing `sarif` reader; every new finding blocks (`blocks = ["*"]`), as the fleet's.

`__init__.py` gains one JSON reader maker in place of five hand-written readers: `_json_reader(name, records, file, line,
rule, message, first=1)` reads the records at a dotted path (`_records`, `*` each item of a list) and each field at its
dotted path (`_dig`), a line counted from `first`; a bad shape is "could not run: its output is not <name>'s JSON". A record
also holds the fields of the records it sits in (its own win), so a sqlfluff violation, under its file's record, reads that
file's `filepath`. READERS gains `actionlint_json`, `hadolint_json`, `biome_rdjson`, `sqlfluff_json` and `squawk_json`
(its lines from 0).

The change is in plugins/ alone (no grant). It is exactly the diff below, on main with spec 324 landed (tried on
rudnik-core ae7d2c2d: the new test fails there with `assert [] == ['deploy/compose.yaml:2 ANALYSER trivy KSV017 runs as
root']`, and with the earlier `_records` that kept no enclosing field with sqlfluff's "could not run" note in place of its
finding; it passes with the change; tests/test_analysers.py, tests/test_analysers_sandbox.py, tests/test_doctor_misses.py,
test_module_budget.py, the privacy and spec tests pass; ruff check and format clean; basedpyright 0 errors on
`__init__.py`; `tools/privacy.py` clean on the three files).

## Acceptance
- [x] tests/test_analysers.py's new `test_the_fleets_other_reading_tools_note_and_block_only_what_the_branch_added`
  passes. With stand-ins (`READS`) printing hadolint's JSON, squawk's (lines from 0), sqlfluff's (a record per file, its
  violations under it, no `filepath` of their own) and trivy's SARIF for marked lines, a branch that moves an old finding
  down and adds a new one in `app/Dockerfile`, `db/migrations/001.sql`, `db/report.sql` and `deploy/compose.yaml`, and
  leaves `other.yaml`'s alone: the judge blocks on trivy's new finding alone and notes hadolint's, squawk's and sqlfluff's
  new ones at their head lines. It fails at the base.
- [x] The walks' fixture (`_judge_with`) turns off a spec 325 table it gives no stand-in, so the other walks are as before;
  tests/test_analysers.py, tests/test_analysers_sandbox.py and tests/test_doctor_misses.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the tools' JSON (actionlint's `{{json .}}` list, hadolint's list, biome's rdjson, sqlfluff's per-file
  violations, squawk's list) and trivy's SARIF 2.1.0.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Depends on
- 324-every-analyser-runs-in-a-sandbox-none-over-the-branchs-tree-here

## Out of scope
- The other gate tools, each a follow-up: pylint's cyclic imports (exits 0-31) and vulture (exits 0 and 3, a text
  reader, skipping unused imports); gdlint (stderr, text); lizard (`--xml`, a CCN over 15); jscpd (whole, its report file's
  duplicates); trufflehog (JSON lines, network, its verified secrets blocking). cite is the fleet's own tool, godot needs
  the project's Godot, infer and inspectcode build the branch (a `sandbox` table each, as spec 309's), and semgrep went with
  spec 310.
- sqlfluff's dialect from the project's engine and squawk kept to PostgreSQL projects: both read every project as the
  fleet reads one with no engine.
- Getting each tool into the sandbox (spec 324's follow-up) and doctor naming them.

## Exactly
```diff
diff --git i/plugins/analysers/rudnik_analysers/__init__.py w/plugins/analysers/rudnik_analysers/__init__.py
index da2850c..b035b99 100644
--- i/plugins/analysers/rudnik_analysers/__init__.py
+++ w/plugins/analysers/rudnik_analysers/__init__.py
@@ -275,6 +275,59 @@ def javac_text(output: str) -> list[Said]:
     ]
 
 
+def _records(
+    node: object, path: str, outer: dict[str, object] | None = None
+) -> list[object]:
+    """The items at path in a JSON document, `*` each item of a list; each item also holds the fields of the records it
+    sits in, as a sqlfluff violation its file's `filepath` (spec 325)."""
+    outer = outer or {}
+    if not path:
+        return [{**outer, **node} if isinstance(node, dict) else node]  # pyright: ignore[reportUnknownArgumentType] -- JSON's object
+    key, _, rest = path.partition(".")
+    if key != "*" and isinstance(node, dict):
+        outer = {**outer, **{k: v for k, v in node.items() if k != key}}  # pyright: ignore[reportUnknownVariableType] -- JSON's object
+    items = node if key == "*" else [node[key]]  # pyright: ignore[reportIndexIssue] -- a bad shape is caught
+    if not isinstance(items, list):
+        raise TypeError(f"{key} is not a list")
+    return [r for item in items for r in _records(item, rest, outer)]  # pyright: ignore[reportUnknownVariableType] -- JSON's list
+
+
+def _dig(record: object, path: str) -> object:
+    for key in path.split("."):
+        record = record[key]  # pyright: ignore[reportIndexIssue] -- a bad shape is caught
+    return record
+
+
+def _json_reader(
+    name: str, records: str, *fields: str, first: int = 1
+) -> Callable[[str], list[Said]]:
+    """A reader of a tool's JSON: each record at records gives (file, line, rule, message) at its fields, its line counted
+    from first (spec 325)."""
+
+    def read(output: str) -> list[Said]:
+        try:
+            return [
+                (
+                    str(_dig(r, rule)),
+                    str(_dig(r, file)),
+                    int(str(_dig(r, line))) + 1 - first,
+                    str(_dig(r, text)),
+                )
+                for r in _records(json.loads(output or "[]"), records)
+                for file, line, rule, text in [fields]
+            ]
+        except (
+            ValueError,
+            LookupError,
+            TypeError,
+            OverflowError,
+            RecursionError,
+        ) as err:
+            raise CouldNotRunError(f"its output is not {name}'s JSON: {err}") from err
+
+    return read
+
+
 READERS: dict[str, Callable[[str], list[Said]]] = {
     "ruff_json": ruff_json,
     "shellcheck_json1": shellcheck_json1,
@@ -284,6 +337,24 @@ READERS: dict[str, Callable[[str], list[Said]]] = {
     "gitleaks_json": gitleaks_json,
     "osv_json": osv_json,
     "javac_text": javac_text,
+    "actionlint_json": _json_reader(
+        "actionlint", "*", "filepath", "line", "kind", "message"
+    ),
+    "hadolint_json": _json_reader("hadolint", "*", "file", "line", "code", "message"),
+    "biome_rdjson": _json_reader(
+        "biome",
+        "diagnostics.*",
+        "location.path",
+        "location.range.start.line",
+        "code.value",
+        "message",
+    ),
+    "sqlfluff_json": _json_reader(
+        "sqlfluff", "*.violations.*", "filepath", "start_line_no", "code", "description"
+    ),
+    "squawk_json": _json_reader(
+        "squawk", "*", "file", "line", "rule_name", "message", first=0
+    ),
 }
 
 
diff --git i/plugins/analysers/rudnik_analysers/tools.toml w/plugins/analysers/rudnik_analysers/tools.toml
index c8e5e72..2b32c18 100644
--- i/plugins/analysers/rudnik_analysers/tools.toml
+++ w/plugins/analysers/rudnik_analysers/tools.toml
@@ -90,6 +90,59 @@ exits = [0, 1, 128]
 network = true
 blocks = ["*"]
 
+# Spec 325: the rest of a three-box fleet's gate tools that read a branch's files and build nothing, each finding new
+# only where the branch added it. Their files are the fleet's detect globs, a bare name at the root or in a folder.
+# A GitHub Actions workflow's mistakes (a bad expression, an unknown action input). Exit 1 is findings.
+[actionlint]
+command = ["actionlint", "-format", "{{json .}}", "{files}"]
+files = [".github/workflows/*.yml", ".github/workflows/*.yaml"]
+reader = "actionlint_json"
+exits = [0, 1]
+blocks = []
+
+# A Dockerfile's or Containerfile's mistakes and unsafe habits.
+[hadolint]
+command = ["hadolint", "--format", "json", "{files}"]
+files = ["Dockerfile", "*/Dockerfile", "Containerfile", "*/Containerfile", "*.Dockerfile", "*.Containerfile"]
+reader = "hadolint_json"
+exits = [0, 1]
+blocks = []
+
+# JavaScript and TypeScript lints; rdjson is Reviewdog's format, stable and 1-based (biome's own json is experimental).
+[biome]
+command = ["biome", "lint", "--reporter=rdjson", "{files}"]
+files = ["*.ts", "*.tsx", "*.js", "*.mjs"]
+reader = "biome_rdjson"
+exits = [0, 1]
+blocks = []
+
+# SQL's linter, read as ANSI SQL: the fleet's engine detection, which names the dialect, is not ported.
+[sqlfluff]
+command = ["sqlfluff", "lint", "--format", "json", "--dialect", "ansi", "{files}"]
+files = ["*.sql"]
+reader = "sqlfluff_json"
+exits = [0, 1]
+blocks = []
+
+# A migration's locking and unsafe DDL (written for PostgreSQL); squawk counts its lines from 0.
+[squawk]
+command = ["squawk", "--reporter", "json", "{files}"]
+files = ["migrations/*.sql", "*/migrations/*.sql"]
+reader = "squawk_json"
+exits = [0, 1]
+blocks = []
+
+# Infrastructure config's misconfigurations (Kubernetes, Terraform, compose, Dockerfiles): `trivy config` takes one folder,
+# never a list of files, so it reads the whole revision; it fetches its checks, so it has the network. Its SARIF says
+# error for HIGH and CRITICAL, and each new one blocks (a container run as root, a public bucket).
+[trivy]
+command = ["trivy", "config", "--format", "sarif", "--quiet", "."]
+files = ["*.tf", "*.tf.json", "*.yaml", "*.yml", "*.json", "Dockerfile", "*/Dockerfile", "Containerfile", "*/Containerfile"]
+reader = "sarif"
+whole = true
+network = true
+blocks = ["*"]
+
 # Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
 # in the gate's sandbox, through gate.check, with the project's own image (`from`: a JDK and Maven or Gradle, or the .NET SDK)
 # and what its setup put in $RUDNIK_DEPS (m2, gradle, its NuGet restore); never on this machine. Its words run with the
diff --git i/tests/test_analysers.py w/tests/test_analysers.py
index d47b20a..7ef4450 100644
--- i/tests/test_analysers.py
+++ w/tests/test_analysers.py
@@ -26,6 +26,14 @@ import kit
 
 JUDGES = "rudnik.judges"
 COULD_NOT_RUN = "analyser ruff could not run: "
+FLEET_TOOLS = (
+    "actionlint",
+    "hadolint",
+    "biome",
+    "sqlfluff",
+    "squawk",
+    "trivy",
+)  # spec 325
 ANALYSERS = (
     "ruff",
     "shellcheck",
@@ -34,6 +42,7 @@ ANALYSERS = (
     "semgrep",
     "gitleaks",
     "osv-scanner",
+    *FLEET_TOOLS,
 )
 NO_LEAKS = "#!/bin/sh\necho '[]'\n"
 
@@ -421,8 +430,14 @@ def _judge_with(
     # this machine (spec 324).
     config = Path(env["RUDNIK_CONFIG"])
     config.mkdir(exist_ok=True)
+    # Spec 325's tables read only where a walk gives their stand-in.
+    unread = [
+        n
+        for n in ("error-prone", "spotbugs", "roslyn", *FLEET_TOOLS)
+        if n not in scripts
+    ]
     off = 'sandbox = "none"\n' + "".join(
-        f"[analysers.{n}]\nfiles = []\n" for n in ("error-prone", "spotbugs", "roslyn")
+        f"[analysers.{n}]\nfiles = []\n" for n in unread
     )
     _ = (config / "config.toml").write_text(off, encoding="utf-8")
     stand_in = tmp_path / "bin"
@@ -724,6 +739,89 @@ os.execv(sys.argv[0] + "-real", [sys.argv[0] + "-real", *sys.argv[1:]])
 """
 
 
+# A stand-in for spec 325's readers, by the name it runs as: for each line of a file it reads holding its name in capitals
+# and a rule (`HADOLINT DL3007`), a finding in its output's shape: hadolint's JSON list, squawk's (its lines from 0),
+# sqlfluff's (a record per file, its violations under it) and trivy's SARIF, which reads every file under the folder it is
+# given, never a list.
+READS = """#!{python}
+import json, os, sys
+tool = os.path.basename(sys.argv[0])
+names = [a for a in sys.argv[1:] if os.path.isfile(a)]
+if tool == "trivy":
+    names = [os.path.relpath(os.path.join(d, f)) for d, _, fs in os.walk(sys.argv[-1]) for f in fs]
+mark = tool.upper() + " "
+hits = [(p, n, line.split(mark)[1].strip()) for p in names
+        for n, line in enumerate(open(p, encoding="utf-8"), start=1) if mark in line]
+if tool == "hadolint":
+    out = [{{"file": p, "line": n, "code": r, "level": "warning", "message": "pin the image"}} for p, n, r in hits]
+elif tool == "squawk":
+    out = [{{"file": p, "line": n - 1, "rule_name": r, "level": "Warning", "message": "locks the table"}} for p, n, r in hits]
+elif tool == "sqlfluff":
+    out = [{{"filepath": p, "violations": [{{"start_line_no": n, "code": r, "description": "keywords in capitals"}}
+            for q, n, r in hits if q == p]}} for p in names]
+else:
+    out = {{"version": "2.1.0", "runs": [{{"results": [
+        {{"ruleId": r, "level": "error", "message": {{"text": "runs as root"}},
+          "locations": [{{"physicalLocation": {{"artifactLocation": {{"uri": p}}, "region": {{"startLine": n}}}}}}]}}
+        for p, n, r in hits]}}]}}
+print(json.dumps(out))
+sys.exit(1 if hits and tool != "trivy" else 0)
+"""
+
+
+def test_the_fleets_other_reading_tools_note_and_block_only_what_the_branch_added(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """Spec 325: hadolint on a Dockerfile in a folder, squawk on a migration (its lines from 0), sqlfluff (its violations
+    under their file's record) and trivy (the whole revision, SARIF) each give only the finding the branch added:
+    hadolint's, squawk's and sqlfluff's a note, trivy's a block; an old one that moved down stays old, and trivy's finding
+    in a file the branch left alone is not read."""
+    judge = _judge_with(
+        tmp_path,
+        monkeypatch,
+        gitleaks=NO_LEAKS,
+        hadolint=READS,
+        squawk=READS,
+        sqlfluff=READS,
+        trivy=READS,
+    )
+    docker = "FROM debian # HADOLINT DL3007\n"
+    migration = "ALTER TABLE t ADD COLUMN a int; -- SQUAWK adding-required-field\n"
+    compose = "user: root # TRIVY KSV012\n"
+    query = "SELECT a FROM t; -- SQLFLUFF LT01\n"
+    tree = tmp_path / "tree"
+    base, head = _base_and_head(
+        tree,
+        {
+            "app/Dockerfile": docker,
+            "db/migrations/001.sql": migration,
+            "db/report.sql": query,
+            "deploy/compose.yaml": compose,
+            "other.yaml": compose,
+        },
+        {
+            "app/Dockerfile": "# a comment\n"
+            + docker
+            + "FROM alpine # HADOLINT DL3006\n",
+            "db/migrations/001.sql": "\n"
+            + migration
+            + "CREATE INDEX i ON t (a); -- SQUAWK require-concurrent-index\n",
+            "db/report.sql": "\n" + query + "select b from t; -- SQLFLUFF CP01\n",
+            "deploy/compose.yaml": compose + "privileged: true # TRIVY KSV017\n",
+        },
+    )
+
+    blocking, notes = judge("kit-project", "readers", tree, base, head)
+    assert blocking == ["deploy/compose.yaml:2 ANALYSER trivy KSV017 runs as root"], (
+        blocking
+    )
+    assert sorted(notes) == [
+        "app/Dockerfile:3 ANALYSER hadolint DL3006 pin the image",
+        "db/migrations/001.sql:3 ANALYSER squawk require-concurrent-index locks the table",
+        "db/report.sql:3 ANALYSER sqlfluff CP01 keywords in capitals",
+    ], notes
+
+
 def test_a_changed_path_that_looks_like_an_option_is_still_read(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
```
