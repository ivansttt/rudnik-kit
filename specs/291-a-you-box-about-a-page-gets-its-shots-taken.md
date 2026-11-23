# A **you:** box about a page gets its shots taken and kept for the owner

## What
A `**you:**` box (specs/TEMPLATE.md: "screenshots of /thing at 1440px and 375px -- does it read as one calm page?") asks the
owner to look, and since spec 269 the board lists a landed spec's open ones under "Yours to judge". Nothing takes the
screenshots the box names: the owner must build and serve the branch to see it. After this spec a new judge plug-in,
plugins/looks (spec 89's `rudnik.judges` hook), takes them before each review:

- A box counts when it is open, yours, and names a page: a word starting `/` that no word character or `/` comes right
  before (`/thing`, `/a/b`; `art/state/x.json` is no page), its trailing `.` dropped. Its widths are its `<n>px` or
  `<n> px` numbers of three or four digits; none named: 1440 and 375 (a desk and a phone). Each page at each width is one
  unit `<page>:<width>`, in the boxes' order, each once.
- The project names its shooting command under `[looks]` in .rudnik.toml at origin/main (`command = "just shots"`): its own
  headless browser in its own image (`from`), so the shots are its pages as its users see them. The judge runs it through
  `gate.check` (spec 93), with the command in place of the check (spec 287's `command`) and the units in
  `RUDNIK_ONLY`: set up with the network, run with none, in `<state>/<project>/looks/<spec>/tree`. The command writes PNG
  files into `.rudnik-looks/` of its tree.
- `gate.check` gains `keep`: one folder name of the tree whose regular files the run made are copied to `folder/<keep>` before
  the tree is removed, in place of what that folder held (each build's shots replace the last), with no link (a link the
  untrusted run made, to a file outside, is not followed or kept), no empty folder, and at most `KEEP_BYTES` (20 MiB) in all.
  A keep that is not one folder name (`a/b`, `.`, `..`) answers `cannot` and runs nothing.
- It never blocks (a `**you:**` box never does): one note names the shots and where they are, which the review's model reads,
  `looks: 2 shots of /thing:1440 /thing:375 kept for the owner in <state>/<project>/looks/<spec>/.rudnik-looks: thing-1440.png,
  thing-375.png`; a run that kept no PNG, or a project with no `[looks] command`, is a note saying so.
- The README's board row becomes the board and looks row (README.md stays 152 lines, which tests pin).

The board's showing of the kept shots beside the box is its own spec.

The change, exactly as trial-built on this spec's dependency (`uv run just check`: 483 passed):

```diff
diff --git a/README.md b/README.md
index d214cad4..92e55b52 100644
--- a/README.md
+++ b/README.md
@@ -114,7 +114,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 |---|---|---|
 | `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. |
 | `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. |
-| `plugins/board` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. | `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
+| `plugins/board`, `plugins/looks` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. A spec's `**you:**` box that names a page (`/thing at 375px`) gets that page's shots taken in the gate's sandbox by the project's own browser and kept for the owner. | looks: `[looks] command`: `command = "just shots"` under `[looks]` in `.rudnik.toml`, writing PNG files into `.rudnik-looks/`. `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
 | `plugins/gpu`, `plugins/bench` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. One whose `## Needs` has `- bench:<name>` gets that bench measured on main and on the branch in the gate's sandbox: slower past the threshold blocks, else a note names both medians. | gpu: none; bench: `[bench] command`: `command = "just bench"` and `[bench] threshold`: `threshold = 5` (percent), under `[bench]` in `.rudnik.toml`. |
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
diff --git a/plugins/looks/pyproject.toml b/plugins/looks/pyproject.toml
new file mode 100644
index 00000000..a11de322
--- /dev/null
+++ b/plugins/looks/pyproject.toml
@@ -0,0 +1,17 @@
+[project]
+name = "rudnik-looks"
+version = "0.1.0"
+description = "A rudnik judge: a spec's **you:** box about a page gets that page's screenshots taken in the gate's sandbox and kept for the owner."
+license = "MIT"
+requires-python = ">=3.11"
+dependencies = ["rudnik"]
+
+[project.entry-points."rudnik.judges"]
+looks = "rudnik_looks"
+
+[build-system]
+requires = ["hatchling>=1.27"]
+build-backend = "hatchling.build"
+
+[tool.hatch.build.targets.wheel]
+packages = ["rudnik_looks"]
diff --git a/plugins/looks/rudnik_looks/__init__.py b/plugins/looks/rudnik_looks/__init__.py
new file mode 100644
index 00000000..d31c2ff1
--- /dev/null
+++ b/plugins/looks/rudnik_looks/__init__.py
@@ -0,0 +1,66 @@
+"""The looks judge (spec 291): a spec's open `**you:**` box that names a page (a word starting `/`, as `/thing`) gets that
+page's screenshots taken before the review, so the owner judges the box by looking. The project's `[looks] command` in
+.rudnik.toml (its own headless browser in its own image, `from`) runs in the gate's sandbox through `gate.check`, with
+one unit a page and width in `RUDNIK_ONLY` (`/thing:1440 /thing:375`: the box's `<n>px` widths, else WIDTHS), and writes
+PNG files into SHOTS in its tree; the gate keeps them in `<state>/<project>/looks/<spec>/.rudnik-looks/`, each build's in
+place of the last. It never blocks: a note names the shots, or why there are none.
+
+Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/looks`.
+"""
+
+import re
+from pathlib import Path
+
+from rudnik import conf, gate, project, spec
+
+SHOTS = ".rudnik-looks"
+WIDTHS = (1440, 375)  # a desk and a phone, when the box names none
+PAGE = re.compile(r"(?<![\w/])/[\w./~-]*")
+WIDTH = re.compile(r"\b(\d{3,4}) ?px\b")
+
+
+def judge(
+    project_name: str, spec_name: str, tree: Path, base: str, head: str
+) -> tuple[list[str], list[str]]:
+    """Spec 89's judge: never a blocking line; a note naming the shots kept for the owner, or why none were."""
+    try:
+        text = (tree / "specs" / f"{spec_name}.md").read_text(encoding="utf-8")
+    except OSError:
+        return [], []
+    units = _units(text)
+    if not units:
+        return [], []
+    table = project.settings(project_name).get("looks")
+    command = table.get("command") if conf.is_table(table) else None
+    if not isinstance(command, str) or not command.strip():
+        return [], [
+            f"looks: {' '.join(units)} asked for, and .rudnik.toml has no [looks] command"
+        ]
+    folder = conf.state_dir() / project_name / "looks" / spec_name
+    folder.mkdir(parents=True, exist_ok=True)
+    line = gate.check(project_name, tree, head, base, folder, units, command, SHOTS)
+    shots = sorted(
+        p.relative_to(folder / SHOTS).as_posix()
+        for p in (folder / SHOTS).rglob("*.png")
+    )
+    if not shots:
+        return [], [
+            f"looks: no shot of {' '.join(units)} was kept; the run gave: {line}"
+        ]
+    return [], [
+        f"looks: {len(shots)} shots of {' '.join(units)} kept for the owner in {folder / SHOTS}: {', '.join(shots)}"
+    ]
+
+
+def _units(text: str) -> list[str]:
+    """`<page>:<width>` for each page an open **you:** box names, at each width it names (WIDTHS when none), in order."""
+    units: list[str] = []
+    for ticked, yours, body in spec.boxes(text):
+        if ticked or not yours:
+            continue
+        widths = [int(w) for w in WIDTH.findall(body)] or list(WIDTHS)
+        for page in PAGE.findall(body):
+            units.extend(
+                u for w in widths if (u := f"{page.rstrip('.')}:{w}") not in units
+            )
+    return units
diff --git a/rudnik/gate.py b/rudnik/gate.py
index 4b586357..74ead870 100644
--- a/rudnik/gate.py
+++ b/rudnik/gate.py
@@ -39,6 +39,9 @@ FAILED, FAILED_BYTES, FAILED_UNITS = ".rudnik-failed", 64 * 1024, 100
 UNIT = re.compile(r"[^\s\x00-\x1f\x7f-\x9f]{1,200}")
 At = tuple[Path, Path, Path, Path]  # tree, deps, setup.log, gate.log
 NAMED = ("flaky", "main_red")
+KEEP_BYTES = (
+    20 * 1024 * 1024
+)  # what a run may leave to keep in all (spec 291): shots, never a build
 
 
 def run(f: feature.Feature) -> tuple[str, Record]:
@@ -123,9 +126,11 @@ def check(
     folder: Path,
     only: Sequence[str] = (),
     command: str | None = None,
+    keep: str = "",
 ) -> str:
     """The gate's line on commit of repo, cloned into folder/tree and set up into folder/deps, as the gate does; command,
-    when given, runs in place of the project's check (spec 287), in the same sandbox."""
+    when given, runs in place of the project's check (spec 287), in the same sandbox; keep, when given, names a folder
+    of the tree whose files the run made are copied to folder/keep before the tree goes (spec 291)."""
     state = conf.state_dir().resolve()
     home, tree = state / project_name, folder / "tree"
     if home.parent != state or not folder.resolve().is_relative_to(home):
@@ -135,9 +140,13 @@ def check(
     linked = [str(path) for path in at if path.is_symlink()]
     if linked:
         return f"cannot {', '.join(linked)} is a link, not inside {home}"
+    if keep and (Path(keep).name != keep or keep in (".", "..")):
+        return f"cannot keep {keep!r} is not one folder name"
     try:
         return _set_up_and_check(project_name, repo, base, commit, *at, only, command)
     finally:
+        if keep:
+            _kept(tree / keep, folder / keep)
         _remove(tree)
 
 
@@ -326,6 +335,22 @@ def _minutes() -> float:
     return float(minutes)
 
 
+def _kept(made: Path, to: Path) -> None:
+    """to holds made's regular files alone, as the untrusted run left them: no link, nothing past KEEP_BYTES in all."""
+    _remove(to)
+    room = KEEP_BYTES
+    for root, _, files in (
+        os.walk(made) if made.is_dir() and not made.is_symlink() else []
+    ):
+        for path in (Path(root) / name for name in sorted(files)):
+            size = path.lstat().st_size
+            if path.is_symlink() or not path.is_file() or size > room:
+                continue
+            room -= size
+            (to / path.relative_to(made)).parent.mkdir(parents=True, exist_ok=True)
+            _ = shutil.copyfile(path, to / path.relative_to(made))
+
+
 def _remove(scratch: Path) -> None:
     """Delete the scratch folder, a folder the check made read-only too, or a file; never following a link; none is no-op."""
     if scratch.is_symlink() or not scratch.is_dir():
diff --git a/tests/grants/291-a-you-box-about-a-page-gets-its-shots-taken.txt b/tests/grants/291-a-you-box-about-a-page-gets-its-shots-taken.txt
new file mode 100644
index 00000000..679d54c3
--- /dev/null
+++ b/tests/grants/291-a-you-box-about-a-page-gets-its-shots-taken.txt
@@ -0,0 +1 @@
+rudnik +25 a plug-in's run keeps the files it made
diff --git a/tests/test_looks.py b/tests/test_looks.py
new file mode 100644
index 00000000..141796dd
--- /dev/null
+++ b/tests/test_looks.py
@@ -0,0 +1,121 @@
+"""The looks judge (spec 291): a spec's open `**you:**` box naming a page gets the project's `[looks] command` run in the
+gate's sandbox, one `<page>:<width>` unit each in RUDNIK_ONLY, and the PNG files it writes kept for the owner.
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
+# A stand-in for a project's headless browser: a PNG a unit, its bytes naming the unit; and, as an untrusted run may, a link
+# to a file outside the tree among them.
+SHOOT = """import os, sys
+os.makedirs(".rudnik-looks", exist_ok=True)
+for unit in os.environ.get("RUDNIK_ONLY", "").split():
+    page, width = unit.rsplit(":", 1)
+    name = page.strip("/").replace("/", "_") or "home"
+    with open(f".rudnik-looks/{name}-{width}.png", "wb") as shot:
+        shot.write(b"\\x89PNG " + unit.encode())
+os.symlink(sys.argv[1], ".rudnik-looks/leak.png")
+"""
+
+
+def _spec(box: str) -> str:
+    return f"# A calm page\n\n## Acceptance\n- [x] GET /thing is 200\n- [ ] {box}\n\n## Files\n- x\n"
+
+
+def _settings(command: str | None) -> str:
+    table = f"\n[looks]\ncommand = {json.dumps(command)}\n" if command else ""
+    return walk._settings("true") + table
+
+
+def test_a_you_box_about_a_page_gets_its_shots_kept_for_the_owner(
+    tmp_path: Path,
+    capsys: pytest.CaptureFixture[str],
+    monkeypatch: pytest.MonkeyPatch,
+) -> None:
+    secret = tmp_path / "outside.png"
+    _ = secret.write_bytes(b"not the project's")
+    files = {
+        "justfile": walk.JUSTFILE,
+        ".rudnik.toml": _settings(f"python3 shoot.py {secret}"),
+        "specs/ORDER.md": walk.ORDER,
+        f"specs/{SPEC}.md": _spec(
+            "**you:** /thing at 1440px and 375 px: does it read as one calm page?"
+        ),
+        "shoot.py": SHOOT,
+    }
+    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
+    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
+    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
+    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
+    f = feature.start(name, SPEC, sha, walk.CLAIM)
+    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
+    (tmp_path / "site").mkdir()
+    assert walk.kit.plugin("looks", tmp_path / "site", monkeypatch) == "rudnik_looks"
+    (entry,) = [e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "looks"]
+    judge = entry.load().judge
+    folder = conf.state_dir() / name / "looks" / SPEC
+    kept = folder / ".rudnik-looks"
+
+    def judged(changes: dict[str, str | None]) -> tuple[list[str], list[str]]:
+        head = hands.head(sha, changes)
+        project.fetch(name)
+        return judge(name, SPEC, hands.branch_work, sha, head)
+
+    # The page at both widths the box names: two shots kept, and nothing else of the run (not its link, not its tree).
+    shots = "thing-1440.png, thing-375.png"
+    assert judged({}) == (
+        [],
+        [
+            f"looks: 2 shots of /thing:1440 /thing:375 kept for the owner in {kept}: {shots}"
+        ],
+    )
+    assert sorted(p.name for p in kept.rglob("*")) == [
+        "thing-1440.png",
+        "thing-375.png",
+    ]
+    assert (kept / "thing-375.png").read_bytes() == b"\x89PNG /thing:375"
+    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))
+
+    # The next build's shots replace the last: a box naming no width gets a desk and a phone.
+    box = "**you:** the page /a/b: does it read?"
+    assert judged({f"specs/{SPEC}.md": _spec(box)}) == (
+        [],
+        [
+            f"looks: 2 shots of /a/b:1440 /a/b:375 kept for the owner in {kept}: a_b-1440.png, a_b-375.png"
+        ],
+    )
+    assert sorted(p.name for p in kept.glob("*.png")) == ["a_b-1440.png", "a_b-375.png"]
+
+    # A run that writes no shot, and a project with no [looks] command: a note, never a block.
+    _ = hands.main({".rudnik.toml": _settings("exit 0")})
+    assert judged({})[1] == [
+        "looks: no shot of /thing:1440 /thing:375 was kept; the run gave: green"
+    ]
+    _ = hands.main({".rudnik.toml": _settings(None)})
+    assert judged({}) == (
+        [],
+        [
+            "looks: /thing:1440 /thing:375 asked for, and .rudnik.toml has no [looks] command"
+        ],
+    )
+
+    # A ticked **you:** box, or one that names no page, takes no shot.
+    assert judged({f"specs/{SPEC}.md": _spec("**you:** the colours: calm?")}) == (
+        [],
+        [],
+    )
+    ticked = _spec("**you:** /thing at 375px: calm?").replace(
+        "- [ ] **you:**", "- [x] **you:**"
+    )
+    assert judged({f"specs/{SPEC}.md": ticked}) == ([], [])
```

## Acceptance
- [x] Test first: tests/test_looks.py `test_a_you_box_about_a_page_gets_its_shots_kept_for_the_owner`, exactly as in the diff
  above. On main it fails at `kit.plugin("looks", ...)` (no plugins/looks); with the plug-in but without `keep` in
  `gate.check` the judge raises a TypeError.
- [x] tests/test_gate.py `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` passes unchanged (a check with no
  `keep` keeps nothing).
- [x] `pytest tests/test_looks.py tests/test_bench.py tests/test_gate.py tests/test_readme.py tests/test_creds.py
  tests/test_module_budget.py -x` passes and `uv run just check` is green.

## Inputs
- what: the spec's open **you:** boxes at the branch's head; the project's `[looks]` table at origin/main; the PNG files the
  project's own command writes in the gate's sandbox
- from: the review's scratch clone; the project's remote as fetched; the project's own shooting command

## Files
- rudnik/gate.py
- plugins/looks/pyproject.toml
- plugins/looks/rudnik_looks/__init__.py
- tests/test_looks.py
- tests/grants/291-a-you-box-about-a-page-gets-its-shots-taken.txt
- README.md

## Depends on
287-a-spec-that-names-a-bench-gets-it-measured
# gate.check's `command` argument comes from it. README.md is also in 281's and 283's ## Files: other rows.

## Size
+25 lines in rudnik/ (granted by tests/grants/291-a-you-box-about-a-page-gets-its-shots-taken.txt), a new plug-in of 83 lines, one README row line, +121 in the
walk. The diff only grows: nothing takes a shot today; it reuses `gate.check` (spec 93) and the judges hook (spec 89).

## Out of scope
- The board showing the shots beside the box (spec 269's list): its own spec, which reads this spec's folder.
- A browser in core's default image: the project's own image holds its browser, as it holds its other tools.
- Comparing shots between builds, or a model's opinion of them: the owner judges a **you:** box.
