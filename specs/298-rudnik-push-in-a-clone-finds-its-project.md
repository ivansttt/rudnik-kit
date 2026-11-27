# rudnik push in a clone finds its project by the clone's origin

## What
README.md, "Your first feature", says: "`rudnik push` in your clone gates its `HEAD` merged with `main` and pushes it when green."
On a fresh box that ran `rudnik demo` and then `rudnik add <url>` (the README's own order), `rudnik push` in the clone of the added
repository refuses with `rudnik: push needs a project's name: this box holds rudnik-demo, toy` (exit 2): `push.main` passes the empty
name list to `plan.chosen`, which only picks a box's one project. Seen on fresh Ubuntu 24.04, Fedora 43 and Arch VMs on 26 Nov 2026
(SHIP1, kit v0.2.1).

After this change, `rudnik push` with no project named, run in a git clone whose `remote.origin.url` ends in the name of a project this
box holds (the name `rudnik add` gives a url: `add._name`), pushes that project, as if it were named. Everything else is unchanged: a
name given still wins, a box of one project still takes it, and a folder that is no such clone (no origin, another name, an origin
`add._name` refuses) still gets `push needs a project's name: this box holds ...`. `rudnik push <file.md>...` (specs by hand) is unchanged.

The origin lookup runs before `_commit`'s `subprocess.TimeoutExpired` handler, and `cli.main` catches only `cli.Refused`. So a lookup that
cannot run (no git: `OSError`) or stalls past `project.GIT_TIMEOUT_SECONDS` (`subprocess.TimeoutExpired`) counts as no such clone. It gets
the same `push needs a project's name: this box holds ...` refusal (exit 2) and never a traceback.

Apply exactly this diff (paths from the repository root, against main 71489d24):
```diff
diff --git c/rudnik/verbs/push.py i/rudnik/verbs/push.py
index 86df3a8..d8d0d28 100644
--- c/rudnik/verbs/push.py
+++ i/rudnik/verbs/push.py
@@ -5,6 +5,7 @@ import sys
 from pathlib import Path
 
 from rudnik import cli, conf, gate, order, plan, plancheck, project, spec
+from rudnik.verbs import add
 from rudnik.verbs.plan import chosen
 
 HELD = "refs/rudnik/push"  # a commit pushed by hand, held in the kit's clone (spec 250)
@@ -96,10 +97,28 @@ def _land(name: str, here: Path, folder: Path) -> int:
     raise order.Busy(f"{name}: main moved under each of {order.ATTEMPTS} pushes")
 
 
+def _here(here: Path) -> list[str]:
+    """The held project the clone here pushes to, by its origin url's name, when the box holds more than one; else none."""
+    held = project.projects()
+    try:
+        url = subprocess.run(
+            ["git", "-C", str(here), "config", "--get", "remote.origin.url"],
+            capture_output=True,
+            text=True,
+            check=False,
+            timeout=project.GIT_TIMEOUT_SECONDS,
+        ).stdout.strip()
+        name = add._name(url) if url and len(held) > 1 else ""  # pyright: ignore[reportPrivateUsage]
+    # no git, a stalled one (no traceback past _commit's handler), an origin that ends in no name: no such clone
+    except (OSError, subprocess.TimeoutExpired, cli.Refused):
+        return []
+    return [name] if name in held else []
+
+
 def main(args: list[str]) -> int:
     names = [arg for arg in args if not arg.endswith(".md")]
     if len(names) == len(args):
-        return _commit(chosen("push", names), Path.cwd())
+        return _commit(chosen("push", names or _here(Path.cwd())), Path.cwd())
     if args[: len(names)] != names:
         raise cli.Refused("push takes [project] <file.md>...: the project first")
     name, paths = chosen("push", names), [Path(arg) for arg in args[len(names) :]]
diff --git c/tests/grants/298-rudnik-push-in-a-clone-finds-its-project.txt i/tests/grants/298-rudnik-push-in-a-clone-finds-its-project.txt
new file mode 100644
index 0000000..dfb93c1
--- /dev/null
+++ i/tests/grants/298-rudnik-push-in-a-clone-finds-its-project.txt
@@ -0,0 +1 @@
+rudnik +19 rudnik push in a clone finds its project by the clone's origin
diff --git c/tests/test_push_here.py i/tests/test_push_here.py
new file mode 100644
index 0000000..bec24df
--- /dev/null
+++ i/tests/test_push_here.py
@@ -0,0 +1,71 @@
+"""`rudnik push` with no project named, in a clone whose origin ends in a held project's name, pushes that project (spec 298);
+anywhere else on a box of two projects it still asks for the name."""
+
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+ROOT = Path(__file__).resolve().parent.parent
+if str(ROOT) not in sys.path:
+    sys.path.insert(0, str(ROOT))
+
+from rudnik import cli, project
+from rudnik.verbs import push
+
+# The source this file tests, opened at collection: the gate's load record names only what was opened.
+SOURCE_TEXT = (ROOT / "rudnik/verbs/push.py").read_text(encoding="utf-8")
+
+
+def _clone(folder: Path, origin: str | None) -> Path:
+    _ = subprocess.run(["git", "init", "-q", str(folder)], check=True)
+    if origin is not None:
+        _ = subprocess.run(
+            ["git", "-C", str(folder), "remote", "add", "origin", origin], check=True
+        )
+    return folder
+
+
+def _stalled(*args: object, **kwargs: object) -> object:
+    raise subprocess.TimeoutExpired(["git"], project.GIT_TIMEOUT_SECONDS)
+
+
+def test_push_with_no_name_in_a_clone_lands_its_project_and_elsewhere_asks_for_the_name(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    monkeypatch.setattr(project, "projects", lambda: ["rudnik-demo", "toy"])
+    landed: list[tuple[str, Path]] = []
+    monkeypatch.setattr(
+        push, "_commit", lambda name, here: landed.append((name, here)) or 0
+    )
+    mine = _clone(
+        tmp_path / "mine", "git@example.invalid:team/toy"
+    )  # any url form: the name decides
+    monkeypatch.chdir(mine)
+    assert cli.main(["push"]) == 0
+    assert landed == [("toy", mine)]
+
+    elsewhere = _clone(tmp_path / "elsewhere", None)
+    monkeypatch.chdir(elsewhere)
+    _ = capsys.readouterr()
+    assert cli.main(["push"]) == cli.EXIT_REFUSED
+    assert (
+        "push needs a project's name: this box holds rudnik-demo, toy"
+        in capsys.readouterr().err
+    )
+    assert landed == [("toy", mine)]
+
+    # A name given still wins over the clone's origin.
+    monkeypatch.chdir(mine)
+    assert cli.main(["push", "rudnik-demo"]) == 0
+    assert landed[-1] == ("rudnik-demo", mine)
+
+    # A stalled git reading the origin is no such clone: the same refusal, no traceback.
+    monkeypatch.setattr(push.subprocess, "run", _stalled)
+    assert cli.main(["push"]) == cli.EXIT_REFUSED
+    assert (
+        "push needs a project's name: this box holds rudnik-demo, toy"
+        in capsys.readouterr().err
+    )
+    assert len(landed) == 2
```

## Acceptance
- [x] `uv run pytest tests/test_push_here.py` passes (1 walk). On main 71489d24's rudnik/verbs/push.py it fails (`assert 2 == 0`:
      `rudnik push` with no name, in a clone whose origin is `git@example.invalid:team/toy`, on a box of two projects refuses); proven on the board's own box, 26 Nov 2026.
- [x] The same walk proves a stalled origin lookup (`subprocess.TimeoutExpired` from `git config`) exits 2 with
      `push needs a project's name: this box holds rudnik-demo, toy`, not a traceback.
- [x] `uv run pytest tests/test_push_commit.py tests/test_readme.py tests/test_module_budget.py` passes: the README line stays as it
      is, and the grant file covers rudnik/'s +19.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial on a copy of main on the board's own box, 26 Nov 2026: the four test files above 6 passed, ruff clean, privacy passed.)

## Inputs
- what: the folder `rudnik push` runs in (a git clone or not) and this box's held projects
- from: the user's shell; `project.projects()`

## Files
- rudnik/verbs/push.py
- tests/test_push_here.py
- tests/grants/298-rudnik-push-in-a-clone-finds-its-project.txt

## Depends on
-

## Size
rudnik/ +19 lines (`_here`, its timeout-safe lookup and its import). Tests +72 (the new file and the grant).

## Out of scope
- Matching by the whole url: a clone made from another form of the same url (ssh against https, a path against `file://`) must
  still find its project, so the name decides, as it decides the state folder.
- README.md: its sentence becomes true as written; no text changes here.
- Saying in the refusal that the origin lookup stalled: a stalled `git config` in the user's own clone is no such clone, as no origin is.
