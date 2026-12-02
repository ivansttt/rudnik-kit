# 354 — the analysers block a live secret and note copied code

## What
A three-box fleet's gate runs trufflehog on each changed file (a key its provider accepts blocks) and jscpd on every
stack's files (copied code is a note); the analysers plug-in runs neither. gitleaks says a key is shaped like a secret,
not that it works, and cpd (spec 325) reads Java alone, so a live key a branch adds is one block among gitleaks' many, and
a block of TypeScript or Python copied into a second file reaches the review unnamed.

After this spec `plugins/analysers/rudnik_analysers/tools.toml` has two more reading tables, each run in its sandbox
(spec 324):
- `[trufflehog]`: `trufflehog filesystem --json --no-update --results=verified,unknown {files}` on every changed file
  (`files = ["*"]`), `network = true` (it asks each secret's provider, as osv-scanner reaches its database), blocking
  `trufflehog-verified` alone. Its pinned download (spec 339's `fetch`) is the v3.99.9 linux amd64 and arm64 tarballs
  with the sha256 the fleet pins, `bin = { trufflehog = "*.d/trufflehog" }`. Exits stay the default (1 is a fatal error,
  never a finding).
- `[jscpd]`: jscpd writes its report to a file in a folder, never to stdout, so the table is a `sh -c` script: it exits
  123 (NOT_FOUND) with no jscpd on PATH, as SHELL does, runs `jscpd --silent --reporters json --output .rudnik-jscpd
  "$@"` with its chatter on stderr, and prints `.rudnik-jscpd/jscpd-report.json`. Its files are `*.py *.sh *.js *.ts
  *.tsx *.cs *.sql`, `whole` (a copy shows only among every file), `blocks = []`. Java is not among them: cpd notes Java's
  copies, so no copy is two notes. It is npm's package, the image's own (no `fetch`).

`__init__.py`'s READERS gains two readers:
- `trufflehog_json`: one finding a JSON line, at `SourceMetadata.Data.Filesystem.file` and `.line`, rule
  `trufflehog-verified` when `Verified` is true and `trufflehog-unknown` when it is false, message `<DetectorName>: live
  (secret sha256 <12 hex>)` or `<DetectorName>: unchecked (secret sha256 <12 hex>)`, the key named by its sha256 as
  gitleaks_json names it, so a key swapped for another on its line is new (the judge pairs an unmatched finding by its
  message, and two live keys of one detector would otherwise say the same). Neither the key (`Raw`) nor trufflehog's
  `VerificationError` (which may quote the key) is read into a finding, so neither is in a note or log. A nonblank line
  that is not a JSON object with those fields (`null`, `[]`, `{}`, `0`, a `Verified` that is not true or false) is "could
  not run: its output is not trufflehog's JSON", never a clean scan.
- `jscpd_json`: each `duplicates` record a finding (rule `duplicate`) at each of its two places (`firstFile` and
  `secondFile`, `name` and `start`), its message `<lines> lines (<tokens> tokens) also at <other>:<line>`, as cpd's; the
  whole-revision filter keeps the one at a changed file.

`_contained` says "jscpd is not on PATH" for a `sh -c` table (its fourth word, the script's `$0`), where it said "sh".

The change is in plugins/ alone (no grant), with tests/test_analysers.py.

The change is exactly the diff below (tried on rudnik-core ecccab02: the new test fails there with `AssertionError: []`,
`assert [] == ['deploy.env:...d3538a0619e)']`, and passes with the change; tests/test_analysers.py,
tests/test_analysers_sandbox.py, tests/test_doctor.py, tests/test_doctor_misses.py and tests/test_module_budget.py pass;
ruff check and format clean; `null`, `[]`, `{}`, `false`, `0` and `""` lines each give the could-not-run note).
trufflehog's line shape and the tarballs' sums are checked by hand on a box; jscpd's report shape is the one the fleet's
own reader reads.

## Acceptance
- [x] tests/test_analysers.py's new `test_a_live_secret_blocks_and_a_copy_the_branch_made_is_a_note` passes. With a
  stand-in trufflehog (a verified secret for each `LIVE-<word>`, an unchecked one for each `ODD-<word>` whose
  VerificationError quotes its key) and a stand-in jscpd (a report in its `--output` folder, a pair for two lines with
  the same `# COPY` marker), a branch that keeps an old live key in `deploy.env` (moved down a line), adds a live and an
  unchecked one, swaps `prod.env`'s live key for another on its line, and copies a line of the unchanged `web/a.ts` into
  `web/b.ts` beside an old copy: the judge blocks exactly `deploy.env:3 ... trufflehog-verified AWS: live (secret sha256
  7917bae94d9c)` and `prod.env:1 ... AWS: live (secret sha256 1d3538a0619e)`, notes exactly the unchecked one at
  `deploy.env:4` and the copy at `web/b.ts:3`, and no finding holds a key (`LIVE-` or `ODD-`). With jscpd gone, a note
  says "analyser jscpd could not run: jscpd is not on PATH". It fails at the base.
- [x] The walks' fixture (`_judge_with`) turns off a spec 354 table it gives no stand-in, as spec 325's and 353's, so the
  other walks are as before: tests/test_analysers.py, tests/test_analysers_sandbox.py and tests/test_doctor_misses.py
  pass.
- [x] `ruff check` and `ruff format --check` are clean on the touched files.

## Inputs
- what: trufflehog's `--json` lines and jscpd's `jscpd-report.json`, for the files each is given, in the revision's copy
  (spec 324); trufflehog reaches each secret's provider from its sandbox.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Depends on
- 353-the-analysers-note-import-cycles-dead-code-and-complexity

## Out of scope
- doctor's unset tables: it looks a table's first word up, `sh` for jscpd, so a box with no jscpd is not named there;
  the gate's note still says so.
- A pinned jscpd download: an npm package needs node and its dependencies, which `fetch` and `bin` have not.
- trufflehog's history scan (`git` source) and its own detector list: here it reads the changed files' text alone.
- infer and inspectcode (a follow-up sandbox spec, as spec 309's), semgrep's own rules.

## Exactly
```diff
diff --git a/plugins/analysers/rudnik_analysers/__init__.py b/plugins/analysers/rudnik_analysers/__init__.py
index c07858b..a500c30 100644
--- a/plugins/analysers/rudnik_analysers/__init__.py
+++ b/plugins/analysers/rudnik_analysers/__init__.py
@@ -340,6 +340,53 @@ def lizard_warnings(output: str) -> list[Said]:
     ]
 
 
+def trufflehog_json(output: str) -> list[Said]:
+    """trufflehog's `--json` lines, each a secret: rule trufflehog-verified for a key its provider accepted, a live one, and
+    trufflehog-unknown for one it could not check. The message names the detector and the key by the first 12 hex digits
+    of its sha256, as gitleaks_json's, so a key swapped for another on its line is new; neither the key nor trufflehog's
+    VerificationError, which may quote it, is read into a finding (spec 354)."""
+    try:
+        found: list[Said] = []
+        for row in output.splitlines():
+            if not row.strip():
+                continue
+            item: object = json.loads(row)
+            if not isinstance(item, dict):
+                raise TypeError(f"a line is {type(item).__name__}, not an object")
+            at = _dig(item, "SourceMetadata.Data.Filesystem")
+            live = _dig(item, "Verified")
+            if not isinstance(live, bool):
+                raise TypeError("Verified is not true or false")
+            key = hashlib.sha256(str(_dig(item, "Raw")).encode("utf-8")).hexdigest()
+            said = f"{_dig(item, 'DetectorName')}: {'live' if live else 'unchecked'} (secret sha256 {key[:12]})"
+            rule = "trufflehog-verified" if live else "trufflehog-unknown"
+            found.append(
+                (rule, str(_dig(at, "file")), int(str(_dig(at, "line"))), said)
+            )
+        return found
+    except (ValueError, LookupError, TypeError, RecursionError) as err:
+        raise CouldNotRunError(f"its output is not trufflehog's JSON: {err}") from err
+
+
+def jscpd_json(output: str) -> list[Said]:
+    """jscpd's json report: a finding at each place of a copy, naming the other, as cpd_xml's (spec 354)."""
+    try:
+        found: list[Said] = []
+        for copy in _records(json.loads(output), "duplicates.*"):
+            at = [
+                (str(_dig(copy, f"{k}.name")), int(str(_dig(copy, f"{k}.start"))))
+                for k in ("firstFile", "secondFile")
+            ]
+            size = f"{_dig(copy, 'lines')} lines ({_dig(copy, 'tokens')} tokens)"
+            for (path, line), (other, there) in zip(at, at[::-1], strict=True):
+                found.append(
+                    ("duplicate", path, line, f"{size} also at {other}:{there}")
+                )
+        return found
+    except (ValueError, LookupError, TypeError, RecursionError) as err:
+        raise CouldNotRunError(f"its output is not jscpd's JSON: {err}") from err
+
+
 def _records(
     node: object, path: str, outer: dict[str, object] | None = None
 ) -> list[object]:
@@ -405,6 +452,8 @@ READERS: dict[str, Callable[[str], list[Said]]] = {
     "pylint_json": pylint_json,
     "vulture_text": vulture_text,
     "lizard_warnings": lizard_warnings,
+    "trufflehog_json": trufflehog_json,
+    "jscpd_json": jscpd_json,
     "actionlint_json": _json_reader(
         "actionlint", "*", "filepath", "line", "kind", "message"
     ),
@@ -663,7 +712,9 @@ def _contained(tool: Tool, words: list[str], root: Path, project_name: str) -> s
     except (cli.Refused, sandbox.Cannot, OSError) as err:
         raise CouldNotRunError(f"its sandbox gave: {cli.one_line(str(err))}") from err
     if code == NOT_FOUND:
-        raise CouldNotRunError(f"{words[0]} is not on PATH")
+        # a `sh -c` table's script exits so too, naming its tool as its $0 (spec 354)
+        named = words[3] if words[:2] == ["sh", "-c"] and len(words) > 3 else words[0]
+        raise CouldNotRunError(f"{named} is not on PATH")
     if code == sandbox.TIMED_OUT:
         raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s")
     if code not in tool.exits:  # a crash, a signal, or a hung run
diff --git a/plugins/analysers/rudnik_analysers/tools.toml b/plugins/analysers/rudnik_analysers/tools.toml
index 23265a1..e695fcb 100644
--- a/plugins/analysers/rudnik_analysers/tools.toml
+++ b/plugins/analysers/rudnik_analysers/tools.toml
@@ -216,6 +216,29 @@ reader = "lizard_warnings"
 exits = [0, 1]
 blocks = []
 
+# Spec 354: trufflehog asks each secret's provider whether it works, so it has the network, as osv-scanner. A verified one,
+# a live key, blocks; one it could not check (no network, its provider down) is a note, and gitleaks still blocks every
+# secret. --no-update: the pinned build never replaces itself. Exit 1 is a fatal error, never a finding.
+[trufflehog]
+command = ["trufflehog", "filesystem", "--json", "--no-update", "--results=verified,unknown", "{files}"]
+files = ["*"]
+reader = "trufflehog_json"
+network = true
+blocks = ["trufflehog-verified"]
+bin = { trufflehog = "*.d/trufflehog" }
+fetch.x86_64 = [["https://github.com/trufflesecurity/trufflehog/releases/download/v3.99.9/trufflehog_3.99.9_linux_amd64.tar.gz", "12050095c8063bf4d34f9f6cbce6ba9fa8d0deea9d503d0570364feba093658e"]]
+fetch.aarch64 = [["https://github.com/trufflesecurity/trufflehog/releases/download/v3.99.9/trufflehog_3.99.9_linux_arm64.tar.gz", "778b1913196dc9b9234e8fd366f64387efeb08c01930a1d2110dcb2ffd07e68b"]]
+
+# Copied code in every stack but Java, whose copies cpd notes, so no file gives two copy notes: jscpd reads every file of its
+# globs (a copy shows only among those), at its default 50 tokens. It is npm's, the image's own; it writes its report to a
+# folder alone, so its script prints that file and sends its own chatter to stderr; one with no jscpd exits as SHELL does.
+[jscpd]
+command = ["sh", "-c", "command -v jscpd > /dev/null || exit 123; jscpd --silent --reporters json --output .rudnik-jscpd \"$@\" >&2 && cat .rudnik-jscpd/jscpd-report.json", "jscpd", "{files}"]
+files = ["*.py", "*.sh", "*.js", "*.ts", "*.tsx", "*.cs", "*.sql"]
+reader = "jscpd_json"
+whole = true
+blocks = []
+
 # Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
 # in the gate's sandbox, through gate.check, with the project's own image (`from`: a JDK and Maven or Gradle, or the .NET SDK)
 # and what its setup put in $RUDNIK_DEPS (m2, gradle, its NuGet restore); never on this machine. Its words run with the
diff --git a/tests/test_analysers.py b/tests/test_analysers.py
index aa50ea1..e008c51 100644
--- a/tests/test_analysers.py
+++ b/tests/test_analysers.py
@@ -36,7 +36,9 @@ FLEET_TOOLS = (
     "pylint",
     "vulture",
     "lizard",
-)  # spec 325, spec 353
+    "trufflehog",
+    "jscpd",
+)  # spec 325, spec 353, spec 354
 ANALYSERS = (
     "ruff",
     "shellcheck",
@@ -433,7 +435,7 @@ def _judge_with(
     # this machine (spec 324).
     config = Path(env["RUDNIK_CONFIG"])
     config.mkdir(exist_ok=True)
-    # Spec 325's and 353's tables read only where a walk gives their stand-in.
+    # Spec 325's, 353's and 354's tables read only where a walk gives their stand-in.
     unread = [
         n
         for n in ("error-prone", "spotbugs", "roslyn", *FLEET_TOOLS)
@@ -987,3 +989,80 @@ def test_pylint_output_that_is_not_its_json_list_is_a_could_not_run_note(
         assert said[0].startswith(
             "analyser pylint could not run: its output is not pylint's JSON: "
         ), (printed, notes)
+
+
+# A stand-in trufflehog: a `--json` line for each `LIVE-<word>` (a key its provider accepts) and `ODD-<word>` (one it
+# could not check, its VerificationError quoting the key) on a line of the files it is given, as the real one, the key in
+# Raw; it exits 0 with its secrets. A stand-in jscpd: like the real one it writes its json report to jscpd-report.json in
+# the --output folder alone, one pair for every two lines carrying the same `# COPY <name>` marker, and prints its chatter.
+TRUFFLEHOG = """#!{python}
+import json, re, sys
+for name in [a for a in sys.argv[1:] if not a.startswith("-") and a != "filesystem"]:
+    for row, line in enumerate(open(name, encoding="utf-8"), start=1):
+        for kind, key in re.findall(r"(LIVE|ODD)-([a-z]+)", line):
+            said = {{"SourceMetadata": {{"Data": {{"Filesystem": {{"file": name, "line": row}}}}}}, "DetectorName": "AWS",
+                    "Verified": kind == "LIVE", "Raw": kind + "-" + key}}
+            if kind == "ODD":
+                said["VerificationError"] = "403 for " + said["Raw"]
+            print(json.dumps(said))
+"""
+JSCPD = """#!{python}
+import json, os, sys
+args = sys.argv[1:]
+out = args[args.index("--output") + 1]
+marks = {{}}
+for name in [a for a in args if os.path.isfile(a)]:
+    for row, line in enumerate(open(name, encoding="utf-8"), start=1):
+        if "# COPY " in line:
+            marks.setdefault(line.split("# COPY ")[1].strip(), []).append({{"name": name, "start": row, "end": row}})
+pairs = [{{"format": "typescript", "lines": 12, "tokens": 80, "firstFile": a, "secondFile": b}}
+         for at in marks.values() for a, b in zip(at, at[1:])]
+os.makedirs(out, exist_ok=True)
+json.dump({{"duplicates": pairs, "statistics": {{}}}}, open(os.path.join(out, "jscpd-report.json"), "w"))
+print("Detection time: 1ms")
+"""
+
+
+def test_a_live_secret_blocks_and_a_copy_the_branch_made_is_a_note(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """Spec 354: trufflehog on each changed file blocks a verified secret the branch added and notes one it could not
+    check, naming neither key; one the base held stays old, and one swapped for another on its line is new. jscpd reads
+    every file of its globs, so a copy the branch made of a file it left alone is a note at the changed file alone, and an
+    old copy stays old.
+    Without jscpd its `sh -c` script says jscpd is not on PATH."""
+    judge = _judge_with(
+        tmp_path, monkeypatch, gitleaks=NO_LEAKS, trufflehog=TRUFFLEHOG, jscpd=JSCPD
+    )
+    tree = tmp_path / "tree"
+    base, head = _base_and_head(
+        tree,
+        {
+            "deploy.env": "KEY=LIVE-old\n",
+            "prod.env": "KEY=LIVE-old\n",
+            "web/a.ts": "let a = 1; # COPY sum\nlet b = 1; # COPY old\n",
+            "web/b.ts": "let b = 1; # COPY old\n",
+        },
+        {
+            "deploy.env": "# keys\nKEY=LIVE-old\nNEW=LIVE-new\nTRY=ODD-one\n",
+            "prod.env": "KEY=LIVE-swap\n",
+            "web/b.ts": "\nlet b = 1; # COPY old\nlet a = 1; # COPY sum\n",
+        },
+    )
+
+    blocking, notes = judge("kit-project", "secrets-and-copies", tree, base, head)
+    live = "ANALYSER trufflehog trufflehog-verified AWS: live (secret sha256"
+    assert sorted(blocking) == [
+        f"deploy.env:3 {live} 7917bae94d9c)",
+        f"prod.env:1 {live} 1d3538a0619e)",
+    ], blocking
+    assert sorted(notes) == [
+        "deploy.env:4 ANALYSER trufflehog trufflehog-unknown AWS: unchecked (secret sha256 02de58b4a4c8)",
+        "web/b.ts:3 ANALYSER jscpd duplicate 12 lines (80 tokens) also at web/a.ts:1",
+    ], notes
+    said = "".join(blocking + notes)
+    assert "LIVE-" not in said and "ODD-" not in said, (blocking, notes)
+
+    (tmp_path / "bin" / "jscpd").unlink()
+    _, notes = judge("kit-project", "secrets-and-copies", tree, base, head)
+    assert "analyser jscpd could not run: jscpd is not on PATH" in notes, notes
```
