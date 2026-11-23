# A spec that names a bench gets it measured on main and on the branch

## What
Nothing in a build measures speed: a spec that promises a faster parse, or must not make one slower, is judged by the
reviewer's reading of the diff. After this spec a spec whose `## Needs` has a line `- bench:<name>` (one word, as `## Needs`
lines are: plugins/gpu `_needs`) gets the bench measured before the review, by a new judge plug-in plugins/bench (spec 89's
`rudnik.judges` hook):

- The project names its bench command under `[bench]` in .rudnik.toml at origin/main (`command = "just bench"`, and
  `threshold = 5`, percent, the default). The command prints one JSON object a line, `{"bench": "<name>", "unit": "s" | "ms" |
  "allocs", "samples": [<number>, ...]}`, at least five samples a bench; other lines are its own talk. It gets the asked
  names in `RUDNIK_ONLY`, joined by one space, as a gate part's units are (spec 93).
- The judge runs the command twice, on the base and on the head, each through `gate.check` (spec 93): cloned into
  `<state>/<project>/bench/<spec>/tree`, set up with the network, run with none in the project's own image, the tree gone
  after. The bench runs the branch's code, so it runs only in the gate's sandbox, never on the host. `gate.check` gains one
  argument, `command`: when given it runs in place of the project's check (rudnik/gate.py `check` and `_set_up_and_check`,
  +3 lines). The judge reads the samples from the lines the run appended to that folder's gate.log.
- Verdict per name: a time median slower by more than the threshold, or a count median any higher, with a one-sided
  Mann-Whitney p under 0.01 (normal approximation, ties a half), is a blocking line, since the spec asked for the bench;
  anything else is a note naming both medians, the change and p, which the review's model reads (spec 89 puts notes in
  its prompt): `bench rows: median 10.035 ms on main, 10.235 ms here (+2.0 %, Mann-Whitney p = 0.0005, 8 and 8 samples)`.
  A run that is not green, a bench with no samples on both sides, or a project with no `[bench] command` is a note and
  never blocks.
- A spec that also needs `- gpu` is taken only by a box with one (spec 108), so a GPU bench runs on a GPU: plan.md row 34
  (GPU perf) is this. The gpu hold leaves a word with a colon to another plug-in (`needs = [word for word in needs if ":" not in
  word]`); before, `- bench:rows` held the spec on every box (`needs bench:rows, which no box is known to have`).
- The README's gpu row becomes the gpu and bench row (README.md stays 152 lines, which tests/test_creds.py and
  tests/test_hold.py pin).

The change, exactly as trial-built (`uv run just check`: 475 passed):

```diff
diff --git i/README.md w/README.md
index c627b046..c76fab9c 100644
--- i/README.md
+++ w/README.md
@@ -116,7 +116,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. |
 | `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. |
 | `plugins/board` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. | `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
-| `plugins/gpu` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. | none |
+| `plugins/gpu`, `plugins/bench` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. One whose `## Needs` has `- bench:<name>` gets that bench measured on main and on the branch in the gate's sandbox: slower past the threshold blocks, else a note names both medians. | gpu: none; bench: `[bench] command`: `command = "just bench"` and `[bench] threshold`: `threshold = 5` (percent), under `[bench]` in `.rudnik.toml`. |
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
 | `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. | none |
diff --git i/plugins/bench/pyproject.toml w/plugins/bench/pyproject.toml
new file mode 100644
index 00000000..7e6165d6
--- /dev/null
+++ w/plugins/bench/pyproject.toml
@@ -0,0 +1,17 @@
+[project]
+name = "rudnik-bench"
+version = "0.1.0"
+description = "A rudnik judge: a spec whose ## Needs names a bench gets it measured on main and on the branch, in the gate's sandbox."
+license = "MIT"
+requires-python = ">=3.11"
+dependencies = ["rudnik"]
+
+[project.entry-points."rudnik.judges"]
+bench = "rudnik_bench"
+
+[build-system]
+requires = ["hatchling>=1.27"]
+build-backend = "hatchling.build"
+
+[tool.hatch.build.targets.wheel]
+packages = ["rudnik_bench"]
diff --git i/plugins/bench/rudnik_bench/__init__.py w/plugins/bench/rudnik_bench/__init__.py
new file mode 100644
index 00000000..7e3ec1d7
--- /dev/null
+++ w/plugins/bench/rudnik_bench/__init__.py
@@ -0,0 +1,128 @@
+"""The bench judge (spec 287): a spec whose `## Needs` has a line `- bench:<name>` gets that bench measured on the base and
+on the branch's head, each in the gate's sandbox (`gate.check` with the project's `[bench] command` in place of its check,
+the names as `RUDNIK_ONLY`), and the two compared. The command prints one JSON object a line,
+`{"bench": "<name>", "unit": "s" | "ms" | "allocs", "samples": [<number>, ...]}`; any other line is the bench's own talk.
+A time median slower by more than `threshold` percent (default 5), or a count any higher, with a one-sided Mann-Whitney
+p under 0.01, blocks: the spec asked for the bench. Anything else is a note that names both medians, so the reviewer sees
+the number. A bench that cannot run, or that names no samples, is a note and never blocks. A spec that also needs `- gpu`
+is taken by a box with one (spec 108), so a GPU bench runs on a GPU.
+
+Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/bench`.
+"""
+
+import json
+import math
+import statistics
+from pathlib import Path
+
+from rudnik import conf, gate, project, spec
+
+NEED = "bench:"
+UNITS = {"s": "time", "ms": "time", "allocs": "count"}
+DEFAULT_THRESHOLD = 5.0  # percent
+P = 0.01
+FEWEST_SAMPLES = 5
+
+
+def judge(
+    project_name: str, spec_name: str, tree: Path, base: str, head: str
+) -> tuple[list[str], list[str]]:
+    """Spec 89's judge: a blocking line for each asked bench the head made worse, a note for each other one."""
+    try:
+        text = (tree / "specs" / f"{spec_name}.md").read_text(encoding="utf-8")
+    except OSError:
+        return [], []
+    words = [line.split() for line in spec.section(text, "Needs")]
+    names = sorted(
+        {
+            w[1][len(NEED) :]
+            for w in words
+            if len(w) == 2 and w[0] == "-" and w[1].startswith(NEED)
+        }
+        - {""}
+    )
+    if not names:
+        return [], []
+    table = project.settings(project_name).get("bench")
+    table = table if conf.is_table(table) else {}
+    command, threshold = table.get("command"), table.get("threshold", DEFAULT_THRESHOLD)
+    if not isinstance(command, str) or not command.strip():
+        return [], [
+            f"bench: {', '.join(names)} asked for, and .rudnik.toml has no [bench] command"
+        ]
+    if isinstance(threshold, bool) or not isinstance(threshold, int | float):
+        return [], [f"bench: [bench] threshold {threshold!r} is not a number"]
+    folder = conf.state_dir() / project_name / "bench" / spec_name
+    folder.mkdir(parents=True, exist_ok=True)
+    measured: dict[str, dict[str, tuple[str, list[float]]]] = {}
+    for side, commit in (("main", base), ("here", head)):
+        log = folder / gate.LOG
+        start = log.stat().st_size if log.exists() else 0
+        line = gate.check(project_name, tree, commit, base, folder, names, command)
+        if line != "green":
+            return [], [f"bench: no verdict, the run on {side} gave: {line}"]
+        measured[side] = _read(log.read_bytes()[start:].decode(errors="replace"))
+    blocking: list[str] = []
+    notes: list[str] = []
+    for name in names:
+        was, now = measured["main"].get(name), measured["here"].get(name)
+        if was is None or now is None or was[0] != now[0]:
+            notes.append(
+                f"bench {name}: no verdict, it gave no samples of one unit on both main and here"
+            )
+            continue
+        said, slower = _compared(name, was[0], was[1], now[1], float(threshold))
+        (blocking if slower else notes).append(said)
+    return blocking, notes
+
+
+def _read(output: str) -> dict[str, tuple[str, list[float]]]:
+    """Each bench's unit and samples from the lines of the contract; a bench with too few samples is left out."""
+    found: dict[str, tuple[str, list[float]]] = {}
+    for line in output.splitlines():
+        try:
+            said = json.loads(line)
+            name, unit, samples = said["bench"], said["unit"], said["samples"]
+        except (ValueError, TypeError, KeyError):
+            continue
+        numbers = (
+            [float(x) for x in samples if type(x) in (int, float)]
+            if isinstance(samples, list)
+            else []
+        )
+        if (
+            isinstance(name, str)
+            and unit in UNITS
+            and len(numbers) == len(samples) >= FEWEST_SAMPLES
+        ):
+            found[name] = (unit, numbers)
+    return found
+
+
+def _compared(
+    name: str, unit: str, was: list[float], now: list[float], threshold: float
+) -> tuple[str, bool]:
+    """The line naming both medians, and whether the head is worse: slower past threshold or a higher count, at p < P."""
+    before, after = statistics.median(was), statistics.median(now)
+    change = (
+        (after - before) / before * 100
+        if before
+        else math.inf
+        if after > before
+        else 0.0
+    )
+    p = mann_whitney(now, was)
+    worse = (change > threshold if UNITS[unit] == "time" else after > before) and p < P
+    said = (
+        f"bench {name}: median {before:g} {unit} on main, {after:g} {unit} here ({change:+.1f} %, "
+        f"Mann-Whitney p = {p:.4f}, {len(was)} and {len(now)} samples)"
+    )
+    return said, worse
+
+
+def mann_whitney(head: list[float], base: list[float]) -> float:
+    """The one-sided p that head runs higher than base, by the normal approximation with ties counted a half."""
+    u = sum((h > b) + (h == b) / 2 for h in head for b in base)
+    n, m = len(head), len(base)
+    mean, spread = n * m / 2, math.sqrt(n * m * (n + m + 1) / 12)
+    return 0.5 * math.erfc((u - 0.5 - mean) / spread / math.sqrt(2))
diff --git i/plugins/gpu/rudnik_gpu/__init__.py w/plugins/gpu/rudnik_gpu/__init__.py
index 21949e3d..2ec01ab7 100644
--- i/plugins/gpu/rudnik_gpu/__init__.py
+++ w/plugins/gpu/rudnik_gpu/__init__.py
@@ -14,6 +14,8 @@ def hold(project_name: str, spec_name: str) -> str | None:
     needs = _needs(spec.section(text, "Needs")) if text is not None else []
     if isinstance(needs, str):
         return needs
+    # A word with a colon is another plug-in's need, as `bench:<name>` is the bench judge's (spec 287).
+    needs = [word for word in needs if ":" not in word]
     unknown = [word for word in needs if word not in KNOWN]
     if unknown:
         return f"needs {unknown[0]}, which no box is known to have"
diff --git i/rudnik/gate.py w/rudnik/gate.py
index 0361b854..9a7badd1 100644
--- i/rudnik/gate.py
+++ w/rudnik/gate.py
@@ -122,8 +122,10 @@ def check(
     base: str,
     folder: Path,
     only: Sequence[str] = (),
+    command: str | None = None,
 ) -> str:
-    """The gate's line on commit of repo, cloned into folder/tree and set up into folder/deps, as the gate does."""
+    """The gate's line on commit of repo, cloned into folder/tree and set up into folder/deps, as the gate does; command,
+    when given, runs in place of the project's check (spec 287), in the same sandbox."""
     state = conf.state_dir().resolve()
     home, tree = state / project_name, folder / "tree"
     if home.parent != state or not folder.resolve().is_relative_to(home):
@@ -134,7 +136,7 @@ def check(
     if linked:
         return f"cannot {', '.join(linked)} is a link, not inside {home}"
     try:
-        return _set_up_and_check(project_name, repo, base, commit, *at, only)
+        return _set_up_and_check(project_name, repo, base, commit, *at, only, command)
     finally:
         _remove(tree)
 
@@ -247,6 +249,7 @@ def _set_up_and_check(
     setup_log: Path,
     log: Path,
     only: Sequence[str] = (),
+    command: str | None = None,
 ) -> str:
     """Clone repo at commit into tree, set it up into deps with the network, then run the check in it with none."""
     try:
@@ -262,7 +265,7 @@ def _set_up_and_check(
         minutes = _minutes()
         start = log.stat().st_size if log.exists() else 0
         code = sandbox.run(
-            ["sh", "-c", str(project.settings(project_name)["check"])],
+            ["sh", "-c", command or str(project.settings(project_name)["check"])],
             tree,
             "gate",
             timeout=minutes * 60,
diff --git i/tests/grants/287-a-spec-that-names-a-bench-gets-it-measured.txt w/tests/grants/287-a-spec-that-names-a-bench-gets-it-measured.txt
new file mode 100644
index 00000000..ff2f91b2
--- /dev/null
+++ w/tests/grants/287-a-spec-that-names-a-bench-gets-it-measured.txt
@@ -0,0 +1 @@
+rudnik +3 the gate's check runs a plug-in's command in its place
diff --git i/tests/test_bench.py w/tests/test_bench.py
new file mode 100644
index 00000000..47d01446
--- /dev/null
+++ w/tests/test_bench.py
@@ -0,0 +1,110 @@
+"""The bench judge (spec 287): a spec whose `## Needs` names `bench:<name>` gets the project's `[bench] command` run on the
+base and on the head through `gate.check`, in place of the check, and a slower head past the threshold blocks.
+
+The walk reuses spec 022's project (tests/test_gate.py): the kit's home, a project brought in by `rudnik add` from the kit's
+remote, its two hands, and the gate's sandbox set to none, as that walk does."""
+
+import importlib
+import json
+from importlib.metadata import entry_points
+from pathlib import Path
+
+import pytest
+
+from rudnik import cli, conf, feature, project, sandbox
+
+walk = importlib.import_module("test_gate")
+
+SPEC = walk.SPEC
+# The bench: for each name RUDNIK_ONLY gives, eight samples a little apart around the number in speed.txt, in ms.
+BENCH = """import json, os
+speed = float(open("speed.txt").read())
+for name in os.environ.get("RUDNIK_ONLY", "").split():
+    print(json.dumps({"bench": name, "unit": "ms", "samples": [speed + n / 100 for n in range(8)]}))
+print("the bench's own talk")
+"""
+NEEDS = "# A faster parse\n\n## Needs\n- bench:rows\n\n## What\nParse rows.\n"
+
+
+def _settings(command: str | None) -> str:
+    table = f"\n[bench]\ncommand = {json.dumps(command)}\n" if command else ""
+    return walk._settings("true") + table
+
+
+def test_a_spec_that_names_a_bench_gets_it_measured_on_main_and_here(
+    tmp_path: Path,
+    capsys: pytest.CaptureFixture[str],
+    monkeypatch: pytest.MonkeyPatch,
+) -> None:
+    files = {
+        "justfile": walk.JUSTFILE,
+        ".rudnik.toml": _settings("python3 bench.py"),
+        "specs/ORDER.md": walk.ORDER,
+        f"specs/{SPEC}.md": NEEDS,
+        "bench.py": BENCH,
+        "speed.txt": "10\n",
+    }
+    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
+    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
+    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
+    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
+    f = feature.start(name, SPEC, sha, walk.CLAIM)
+    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
+    (tmp_path / "site").mkdir()
+    assert walk.kit.plugin("bench", tmp_path / "site", monkeypatch) == "rudnik_bench"
+    (entry,) = [e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "bench"]
+    judge = entry.load().judge
+    tree = hands.branch_work
+
+    def judged(changes: dict[str, str | None]) -> tuple[list[str], list[str]]:
+        head = hands.head(sha, changes)
+        project.fetch(name)
+        return judge(name, SPEC, tree, sha, head)
+
+    # Twice as slow: the bench the spec asked for blocks, naming both medians; its run left the state folder's tree.
+    blocking, notes = judged({"speed.txt": "20\n"})
+    assert (blocking, notes) == (
+        [
+            "bench rows: median 10.035 ms on main, 20.035 ms here (+99.7 %, Mann-Whitney p = 0.0005, 8 and 8 samples)"
+        ],
+        [],
+    ), (blocking, notes)
+    folder = conf.state_dir() / name / "bench" / SPEC
+    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))
+
+    # Within the threshold (5 % by default): a note with the numbers, so the reviewer sees them; nothing blocks.
+    blocking, notes = judged({"speed.txt": "10.2\n"})
+    assert (blocking, notes) == (
+        [],
+        [
+            "bench rows: median 10.035 ms on main, 10.235 ms here (+2.0 %, Mann-Whitney p = 0.0005, 8 and 8 samples)"
+        ],
+    ), (blocking, notes)
+
+    # A threshold of 1 % in .rudnik.toml at main makes the same head block.
+    _ = hands.main({".rudnik.toml": _settings("python3 bench.py") + "threshold = 1\n"})
+    project.fetch(name)
+    assert (
+        judge(name, SPEC, tree, sha, hands.head(sha, {"speed.txt": "10.2\n"}))[0] != []
+    )
+
+    # A bench that fails, or a project with no [bench] command: a note, never a block.
+    _ = hands.main({".rudnik.toml": _settings("exit 3")})
+    blocking, notes = judged({"speed.txt": "20\n"})
+    assert blocking == [] and len(notes) == 1, notes
+    assert notes[0].startswith("bench: no verdict, the run on main gave: red"), notes
+    _ = hands.main({".rudnik.toml": _settings(None)})
+    assert judged({"speed.txt": "20\n"}) == (
+        [],
+        ["bench: rows asked for, and .rudnik.toml has no [bench] command"],
+    )
+
+    # The gpu hold (spec 108) leaves a `bench:` need to this judge: a spec that needs a bench is taken by any box.
+    assert walk.kit.plugin("gpu", tmp_path / "site", monkeypatch) == "rudnik_gpu"
+    (hold,) = [e for e in entry_points(group=cli.PLUGIN_HOLDS) if e.name == "gpu"]
+    assert hold.load().hold(name, SPEC) is None
+
+    # A spec whose ## Needs names no bench is not measured.
+    assert judged(
+        {"speed.txt": "20\n", f"specs/{SPEC}.md": "# Plain\n\n## What\nIt.\n"}
+    ) == ([], [])
```

## Acceptance
- [x] Test first: tests/test_bench.py `test_a_spec_that_names_a_bench_gets_it_measured_on_main_and_here`, exactly as in the
  diff above. On main it fails at `kit.plugin("bench", ...)` (no plugins/bench); with the plug-in but without `command` in
  `gate.check` the judge raises a TypeError; without the gpu line it fails at `hold(name, SPEC) is None`.
- [x] tests/test_gate.py `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` passes unchanged (a check with no
  `command` runs the project's check).
- [x] `pytest tests/test_bench.py tests/test_gate.py tests/test_gpu.py tests/test_readme.py tests/test_creds.py
  tests/test_module_budget.py -x` passes and `uv run just check` is green.

## Inputs
- what: the spec's `## Needs` lines at the branch's head; the project's `[bench]` table at origin/main; the JSON lines the
  bench command prints in the gate's sandbox
- from: the review's scratch clone; the project's remote as fetched; the project's own bench command

## Files
- rudnik/gate.py
- plugins/bench/pyproject.toml
- plugins/bench/rudnik_bench/__init__.py
- plugins/gpu/rudnik_gpu/__init__.py
- tests/test_bench.py
- tests/grants/287-a-spec-that-names-a-bench-gets-it-measured.txt
- README.md

## Depends on
# README.md is also in 281's and 283's ## Files: each changes a different row; whichever lands later merges.

## Size
+3 lines in rudnik/ (granted by tests/grants/287-a-spec-that-names-a-bench-gets-it-measured.txt), a new plug-in of 145 lines, +2 in the gpu plug-in, one README
row line, +110 in the walk. The diff only grows: nothing measures speed today; it reuses `gate.check` (spec 93) and the
judges hook (spec 89).

## Out of scope
- SQL migrations on a throwaway PostgreSQL (the kit's core/migrate.py): the gate's check already runs on the branch merged
  with main, so a project whose check applies its migrations to a throwaway database in its own image (`from`) finds the same
  failures; core's default image holds no PostgreSQL. No plug-in.
- Keeping main's measurement for later branches (the kit's per-main cache): each judging runs the base again.
- A bench of a project with no `[bench] command`: only a note says it was asked for.
