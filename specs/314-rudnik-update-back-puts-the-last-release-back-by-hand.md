# 314 — rudnik update --back puts the last release back by hand

## What
The update plug-in (plugins/update, specs 112, 115, 273 and 275) proves a release, switches the loop to it when idle,
and leaves `<state>/update/back.sh` for rudnik-back.service when the switched kit cannot start. It has no way back from
a switched kit that starts and then misbehaves, say a fault an hour in: `rudnik update` takes only no argument or
`--one`. The owner has to find the old tree and write the `uv tool install` by hand.

After this spec, `rudnik update --back` does that put-back, under the same update lock as any pass (`_guarded`, now with
`back=True`, calls the new `_put_back` in place of `_pass`). `_put_back` reads `<state>/update/log.jsonl`, skipping any
line that is not a JSON object (an append cut short, say by a power cut, must not stop the way back), and takes the last
entry whose result is `switched` or `put-back` (the moves: a switch, back.sh's put-back, an earlier `--back`). Only when
that last move is `switched` with `to` `v<running>` (running is `declared_version()`) is there anything to put back: its
`from` is the release the box switched from, and its tree is `<state>/update/v<from>/tree`, the worktree `_switch` left
with `_worktree(checkout, folder / old, old)`. So a put-back is done once: after A→B→C and a `--back` from C to B, the
last move is that put-back, and `--back` on B refuses rather than reaching past it to the A→B switch. With no such move,
or no such tree, the pass is refused: `update: nothing to put back: no tree of a release this box switched to v<running>
from`, exit 2, nothing installed, rejected or logged. Otherwise:
- The tree is held to what the switch holds a tree it reuses to (spec 119): `_worktree(tree, folder / old, old, what)`
  fetches origin's tag and requires the tree's HEAD at it and `git status --porcelain --untracked-files=normal
  --ignore-submodules=none` empty. `_worktree` gains a `what` parameter naming the tree in its two refusals, defaulting to
  today's `the running kit's checkout`, so the switch's lines (tests/test_update_putback.py) are unchanged; `--back` names
  it `the tree of v<from>`. A tree that fails, or a git step that fails (origin unreachable), refuses the pass with
  `update: put back refused: <why>` (as `update: put back refused: the tree of v0.1.0 <path> has local changes`), exit 2,
  nothing installed, rejected or logged.
- `_install(tree, _carried(checkout))`: one `uv tool install --force <tree>` with `--with <tree>/<plug-in>` for the
  carried plug-ins, the same call back.sh makes. When it fails the pass is refused with
  `update: put back failed: <why>`, exit 2, and nothing is rejected or logged.
- `_reject(folder, f"v{running}")`, so the loop never switches to that release again.
- `_say` logs result `put-back` with `from` the release put back (as `0.1.0`) and `to` the rejected tag (as
  `v0.2.0`), the orientation back.sh logs. `_say` starts its entry on a line of its own: when log.jsonl's last byte is
  not a newline (an append cut short mid-line), it writes one first, so the put-back's entry is not joined to the
  fragment and skipped with it.
- It prints one line: `update: v<from> put back and v<running> rejected; restart the loop to run it: systemctl --user
  restart rudnik.service`. `rudnik.service` is the loop's unit, `rudnik/verbs/service.py`'s `UNIT`. The plug-in does
  not restart the loop itself: `--back` is run from a shell, often while the loop runs, and the loop is the service's.

The usage line is `usage: rudnik update [--one | --back]`. The module docstring and the README's Plug-ins row for
plugins/update name the verb. The plug-in lives under plugins/, which tests/test_module_budget.py does not count, so
the spec carries no grant.

The change is exactly the diff below (tried on rudnik-core c8ee9170; tests/test_update_byhand_back.py fails at the base,
fails with the change but `_say` unchanged (the put-back's entry joins the fragment), and passes with the change; tests/test_update_*.py, test_readme.py, test_service.py and test_module_budget.py pass,
ruff check and format clean, `tools/privacy.py` clean on the three files the diff touches).

## Acceptance
- [x] tests/test_update_byhand_back.py's new
  `test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_running_one` passes. Before any switch,
  `rudnik update --back` exits 2 with `update: nothing to put back`, and makes no uv call, no rejected line and no log
  line. After the loop's tick switches v0.1.0 to v0.2.0 and the running kit is v0.2.0 installed from
  `<state>/update/v0.2.0/tree`: with the v0.1.0 tree moved away it exits 2 with `update: nothing to put back`. With an
  untracked `stray.py` in the v0.1.0 tree it exits 2 with `update: put back refused: the tree of v0.1.0 <tree> has local
  changes` and makes no uv call. With `uv tool install` failing, it exits 2 with
  `update: put back failed: uv: kit-fails tool install`, and nothing is rejected or logged. With a cut-short last log line with no
  newline (`{"at": "2026-12-01T03:`) and the tree clean, it exits 0 and prints `v0.1.0 put back` and `systemctl --user restart
  rudnik.service`. It makes exactly one uv call, `tool install` naming the v0.1.0 tree, with `--with` only the v0.1.0
  tree's plugins/extra, and not naming the v0.2.0 tree. `rejected` holds `v0.2.0` alone. The log gains one line after the
  fragment's, result `put-back`, from `0.1.0`, to `v0.2.0`. os.execv was called once, by the switch. A second `--back` then exits 2 with
  `update: nothing to put back`, with no uv call and rejected and the log unchanged. It fails at the base.
- [x] tests/test_update_back.py, test_update_switch.py, test_update_release.py, test_update_trial.py and
  test_update_putback.py pass unchanged.
- [x] tests/test_readme.py passes with the README row that names `rudnik update --back`.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: `<state>/update/log.jsonl` as the switch writes it, the trees under `<state>/update/`, the temp origin's tags,
  and the running kit's version and dist-info (`declared_version()`, `_checkout()`, `_carried()`). In the test,
  tests/test_update_release.py's `Box` and `Stand`, with the stand-in `rudnik` and `rudnik-extra` dist-infos'
  direct_url.json and `version.CHECKOUT_PYPROJECT` pointed at the v0.2.0 tree, as a `uv tool install` of that tree leaves
  them.

## Files
plugins/update/rudnik_update/__init__.py
tests/test_update_byhand_back.py
README.md

## Depends on
-

## Out of scope
- Restarting the loop from `--back`. The owner restarts the service; on a Mac, where the loop is a launchd agent
  (spec 289), the printed systemctl line does not apply.
- A put-back across more than one switch. `--back` puts back the release the running one was switched from, once; after
  it, or after back.sh's put-back, the last move is a put-back and `--back` refuses.
- Mending a log line cut short: it is skipped, not rewritten; `_say` only starts its own entry on a fresh line after it.
  back.sh's printf append is unchanged.
- Changing back.sh, rudnik-back.service or the loop's own put-back.

## Exactly
```diff
diff --git a/README.md b/README.md
index 3dcd4bf..d0a90a9 100644
--- a/README.md
+++ b/README.md
@@ -119,7 +119,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
 | `plugins/settings` | Opt-in: your `~/.claude` (CLAUDE.md, settings.json, skills, agents, commands; never a login) kept the same on each of your boxes from a git repository you name; a line that looks like a token stops it. | `[settings] repo`: `repo = "<git url>"` under `[settings]` in `config.toml`. |
-| `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. | none |
+| `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. `rudnik update --back` puts back the release this box last switched from. | none |
 | `plugins/workers` | A gate's tests are spread over idle boxes; with reach, a gate runs only the units a branch's files reach by imports and named files (a change it cannot follow runs them all) and the night's whole check finds the rest. | `[workers] units`: `units = "<glob>"` and `[workers] parts`: `parts = 4` and `[workers] reach`: `reach = true`, under `[workers]` in `.rudnik.toml`. |
 ```sh
 uv tool install --force . --with ./plugins/board --with ./plugins/night   # the kit with two plug-ins
diff --git a/plugins/update/rudnik_update/__init__.py b/plugins/update/rudnik_update/__init__.py
index 253ecb1..c476f46 100644
--- a/plugins/update/rudnik_update/__init__.py
+++ b/plugins/update/rudnik_update/__init__.py
@@ -2,7 +2,8 @@
 
 The loop's tick also switches the box to a proved release when it is idle, and puts the running release back when the
 new one fails (spec 115). With other boxes on the board, one box goes first (spec 273): the rest switch once its
-cards have shown the release an hour clean.
+cards have shown the release an hour clean. `rudnik update --back` puts back by hand the release this box last switched
+from, for a switched kit that started and then misbehaved (spec 314).
 """
 
 import fcntl
@@ -51,8 +52,12 @@ class NotYet(Exception):
 
 
 def main(args: list[str]) -> int:
-    if args not in ([], ["--one"]):
-        raise cli.Refused(f"usage: rudnik update [--one], got {' '.join(args)!r}")
+    if args not in ([], ["--one"], ["--back"]):
+        raise cli.Refused(
+            f"usage: rudnik update [--one | --back], got {' '.join(args)!r}"
+        )
+    if args == ["--back"]:
+        return _guarded(in_loop=False, back=True)
     if args:
         _folder().mkdir(parents=True, exist_ok=True)
         (_folder() / ONE).touch()
@@ -72,7 +77,7 @@ def tick(_project: str) -> None:
     _ = _guarded(in_loop=True, switch=sys.argv[1:2] == ["run"])
 
 
-def _guarded(in_loop: bool, switch: bool = False) -> int:
+def _guarded(in_loop: bool, switch: bool = False, back: bool = False) -> int:
     """One pass under the update lock, stamped; with the lock held, by hand it is refused and in the loop it does nothing."""
     try:
         checkout = _checkout()
@@ -86,7 +91,10 @@ def _guarded(in_loop: bool, switch: bool = False) -> int:
                     return 0
                 raise CannotRun("another pass is running") from err
             (folder / "stamp").touch()
-            _pass(checkout, folder, switch)
+            if back:
+                _put_back(checkout, folder)
+            else:
+                _pass(checkout, folder, switch)
     except CannotRun as why:
         print(f"update: {why}")
         return cli.EXIT_REFUSED
@@ -139,12 +147,56 @@ def _pass(checkout: Path, folder: Path, switch: bool) -> None:
     _say(folder, running, tag, result, line)
 
 
+def _put_back(checkout: Path, folder: Path) -> None:
+    """Spec 314: when the last switch or put-back in log.jsonl is the switch to the running release, the release it came from
+    installed again from the tree the switch left (standing at its tag with no local changes) with the carried plug-ins, and
+    the running release rejected; logged `put-back` from and to as back.sh logs it, so a second --back finds none."""
+    running = f"v{declared_version()}"
+    path = folder / "log.jsonl"
+    text = path.read_text(encoding="utf-8") if path.is_file() else ""
+    moves = [e for e in _entries(text) if e.get("result") in ("switched", "put-back")]
+    last = moves[-1] if moves else {}
+    old = f"v{last.get('from')}"
+    tree = folder / old / "tree"
+    switched = (last.get("result"), last.get("to")) == ("switched", running)
+    if not switched or not tree.is_dir():
+        raise CannotRun(
+            f"nothing to put back: no tree of a release this box switched to {running} from"
+        )
+    try:
+        _worktree(tree, folder / old, old, f"the tree of {old}")
+    except NotYet as why:
+        raise CannotRun(f"put back refused: {why}") from why
+    failed = _install(tree, _carried(checkout))
+    if failed is not None:
+        raise CannotRun(f"put back failed: {failed}")
+    _reject(folder, running)
+    line = f"{old} put back and {running} rejected; restart the loop to run it: systemctl --user restart rudnik.service"
+    _say(folder, str(last["from"]), running, "put-back", line)
+
+
+def _entries(text: str) -> list[dict[str, object]]:
+    """log.jsonl's entries; a line that is not a JSON object (an append cut short) is skipped."""
+    found: list[dict[str, object]] = []
+    for line in text.splitlines():
+        try:
+            entry: object = json.loads(line)
+        except ValueError:
+            continue
+        if isinstance(entry, dict):
+            found.append({str(key): value for key, value in entry.items()})
+    return found
+
+
 def _say(folder: Path, running: str, tag: str | None, result: str, line: str) -> None:
-    """The pass's line printed and its result appended to log.jsonl."""
+    """The pass's line printed and its result appended to log.jsonl, on a line of its own after an append cut short."""
     print(f"update: {line}")
     entry = {"at": datetime.now(UTC).isoformat(), "from": running, "to": tag}
-    with open(folder / "log.jsonl", "a", encoding="utf-8") as log:
-        _ = log.write(json.dumps({**entry, "result": result}) + "\n")
+    with open(folder / "log.jsonl", "ab+") as log:
+        _ = log.seek(max(log.seek(0, os.SEEK_END) - 1, 0))
+        fresh = log.read(1) in (b"", b"\n")
+        text = ("" if fresh else "\n") + json.dumps({**entry, "result": result}) + "\n"
+        _ = log.write(text.encode("utf-8"))
 
 
 def _tags(checkout: Path) -> set[str]:
@@ -219,18 +271,21 @@ def _notes(tree: Path, tag: str) -> list[str]:
     return notes
 
 
-def _worktree(checkout: Path, home: Path, tag: str) -> None:
+def _worktree(
+    checkout: Path, home: Path, tag: str, what: str = "the running kit's checkout"
+) -> None:
     """Origin's tag checked out afresh as a worktree at home/tree; the tree the running kit was installed from (a release the
-    loop switched to) is only read, never changed or deleted, and must stand at the tag with no local changes."""
+    loop switched to), or the tree --back puts back, named what, is only read, never changed or deleted, and must stand at
+    the tag with no local changes."""
     if checkout.is_relative_to(home):
         _ = _git(checkout, "fetch", "--no-tags", "origin", f"refs/tags/{tag}")
         at = _git(checkout, "rev-parse", "HEAD^{commit}", "FETCH_HEAD^{commit}")
         if checkout != home / "tree" or len(set(at.stdout.split())) != 1:
-            raise NotYet(f"the running kit's checkout {checkout} is not {tag}")
+            raise NotYet(f"{what} {checkout} is not {tag}")
         # The flags override any status.showUntrackedFiles or status.ignoreSubmodules in the user's git config.
         status = ["--porcelain", "--untracked-files=normal", "--ignore-submodules=none"]
         if _git(checkout, "status", *status).stdout.strip():
-            raise NotYet(f"the running kit's checkout {checkout} has local changes")
+            raise NotYet(f"{what} {checkout} has local changes")
         return
     shutil.rmtree(home, ignore_errors=True)
     _ = _git(checkout, "worktree", "prune")
diff --git a/tests/test_update_byhand_back.py b/tests/test_update_byhand_back.py
new file mode 100644
index 0000000..c93e229
--- /dev/null
+++ b/tests/test_update_byhand_back.py
@@ -0,0 +1,141 @@
+"""A switched kit that started and then misbehaves is put back by hand: `rudnik update --back` (spec 314).
+
+The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's switch is
+the plug-in's `update` tick in a process whose sys.argv is `rudnik run`, os.execv stubbed as in tests/test_update_back.py. The
+switched kit then runs: the stand-in `rudnik` dist-info, the carried plug-in's and the version's pyproject.toml name the
+v0.2.0 tree the switch installed from, as `uv tool install` of that tree would leave them."""
+
+import json
+import os
+import sys
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
+    EXTRA,
+    PROVED,
+    Box,
+    mentioned,
+)
+from test_update_switch import withs  # pyright: ignore[reportImplicitRelativeImport]
+
+from rudnik import cli
+from rudnik.verbs import version
+
+PROJECT = "demo"
+NOTHING = "update: nothing to put back"
+
+
+def test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_running_one(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    box = Box(tmp_path, monkeypatch)
+    stand = box.stand
+    tools = (box.tmp / "tools").resolve()
+    tools.mkdir()
+    box.env["UV_TOOL_BIN_DIR"] = str(tools)
+    execs: list[str] = []
+    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
+    main = box.state / PROJECT / "main"
+    main.mkdir(parents=True)
+    _ = box.git(main, "init", "-q")
+
+    def back() -> tuple[int, str]:
+        """`rudnik update --back` by hand: its exit and what it printed."""
+        _ = capsys.readouterr()
+        with box.use():
+            code = cli.main(["update", "--back"])
+        said = capsys.readouterr()
+        return code, said.out + said.err
+
+    # Nothing was switched: refused, nothing installed, nothing rejected or logged.
+    code, said = back()
+    assert code == 2 and NOTHING in said, said
+    assert stand.uv_calls() == [] and box.rejected() == [] and box.log() == [], said
+
+    # v0.2.0 proved by hand, the loop's tick switches to it and leaves the v0.1.0 tree.
+    code, said = box.update(capsys)
+    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
+    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
+    then = (box.updates / "stamp").stat().st_mtime - 3660
+    os.utime(box.updates / "stamp", (then, then))
+    _ = capsys.readouterr()
+    with box.use():
+        found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
+        found[0].load().tick(PROJECT)
+    said = capsys.readouterr().out
+    assert "-> v0.2.0" in said and len(execs) == 1, said
+    old = (box.updates / "v0.1.0" / "tree").resolve()
+    new = (box.updates / "v0.2.0" / "tree").resolve()
+    assert old.is_dir() and new.is_dir(), said
+
+    # The switched kit runs: installed from the v0.2.0 tree with its carried plug-in.
+    site = box.tmp / "site"
+    Box._direct_url(site / "rudnik-0.1.0.dist-info", new)  # pyright: ignore[reportPrivateUsage]
+    Box._direct_url(site / "rudnik_extra-0.1.dist-info", new / EXTRA)  # pyright: ignore[reportPrivateUsage]
+    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", new / "pyproject.toml")
+
+    # With the tree of the release it switched from gone, it is refused as well.
+    old.rename(old.with_name("gone"))
+    code, said = back()
+    assert code == 2 and NOTHING in said, said
+    old.with_name("gone").rename(old)
+
+    # A tree with a file the switch did not leave is refused as the switch refuses it, and nothing is installed.
+    (old / "stray.py").write_text("print('edited')\n", encoding="utf-8")
+    calls = len(stand.uv_calls())
+    code, said = back()
+    refused = f"update: put back refused: the tree of v0.1.0 {old} has local changes"
+    assert code == 2 and refused in said and len(stand.uv_calls()) == calls, said
+    (old / "stray.py").unlink()
+
+    # A put-back whose install fails is refused with why, and rejects and logs nothing.
+    lines = len(box.log())
+    stand.fail("tool", "install")
+    code, said = back()
+    assert (
+        code == 2 and "update: put back failed: uv: kit-fails tool install" in said
+    ), said
+    assert box.rejected() == [] and len(box.log()) == lines, box.log()
+    (stand.folder / "fails").unlink()
+
+    # An append cut short leaves a last line that is not JSON and has no newline: it is skipped, and the put-back's entry
+    # starts a line of its own after it.
+    path = box.updates / "log.jsonl"
+    with open(path, "a", encoding="utf-8") as log:
+        _ = log.write('{"at": "2026-12-01T03:')
+    lines += 1
+
+    # By hand, v0.1.0 is put back from its tree with the carried plug-in, v0.2.0 rejected and the put-back logged as back.sh does.
+    calls = len(stand.uv_calls())
+    code, said = back()
+    assert code == 0, said
+    assert (
+        "v0.1.0 put back" in said and "systemctl --user restart rudnik.service" in said
+    ), said
+    (install,) = stand.uv_calls()[calls:]
+    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
+    assert old in mentioned(install) and withs(install) == {old / EXTRA}, install
+    assert new not in mentioned(install), install
+    assert box.rejected() == ["v0.2.0"], box.rejected()
+    text = path.read_text(encoding="utf-8").splitlines()
+    assert len(text) == lines + 1, text
+    entry = json.loads(text[-1])
+    assert (entry["result"], entry["from"], entry["to"]) == (
+        "put-back",
+        "0.1.0",
+        "v0.2.0",
+    ), entry
+    assert len(execs) == 1, execs
+
+    # The last move in the log is now that put-back: a second --back finds no switch to put back, installs nothing, rejects nothing.
+    calls = len(stand.uv_calls())
+    code, said = back()
+    assert code == 2 and NOTHING in said, said
+    assert len(stand.uv_calls()) == calls and box.rejected() == ["v0.2.0"], said
+    assert len(path.read_text(encoding="utf-8").splitlines()) == lines + 1
```
