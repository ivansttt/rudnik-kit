# 333 — the tools that update themselves are upgraded once a day

## What
The board plug-in (plugins/board/rudnik_board/tools.py, spec 290) reads the versions of the CLIs the kit runs, names a
box that runs a tool older than another live box, and has `rudnik doctor` print the one command that levels it, but
nothing ever runs that command: a box runs the `claude` it was set up with until someone updates it by hand, and the
analysers `uv tool install` put on a box (`ruff`, `basedpyright`, README.md's analysers line) never move. A three-box
fleet's kit upgraded its tools by itself, each box when it was behind.

After this spec, a new core tick, rudnik/ticks/upgrade.py `tick`, which the loop runs with every module of rudnik.ticks
(rudnik/loop.py `_extensions`), runs each tool's own updater at most once a day per box: `UPDATERS` maps `claude` to
`claude update`, `uv` to `uv self update`, and `ruff` and `basedpyright` to `uv tool upgrade <tool>`, run in that order.
- Once a day, per box: the stamp `<state>/upgraded` (`STAMP`); when its mtime is less than `DAY` (86400 s) old the tick
  returns. The check and the touch happen together under `conf.locked(stamp)` (the flock on `<state>/upgraded.lock`),
  and the touch comes before any updater: of a box's loops ticking at once, the first to hold the lock claims the day and
  every other finds the fresh stamp, so no updater runs twice in a day. The lock is let go before the updaters run.
- Only a tool on PATH (`shutil.which`) whose path lies inside the home (`Path.is_relative_to(Path.home())`) is upgraded:
  one outside it is a system package, the system's to move (`uv self update` refuses one anyway), and a tool not on PATH
  is never installed.
- A seat switched off is never run (spec 143): a tool whose seat config.toml's own `[seats.<tool>] use = false` turns off
  (`detect.off(tool, "file")`, as rudnik/creds.py asks it) is skipped; `[seats.claude] use = false` means no
  `claude update`. The analysers are no seats, so `detect.off` is false for them.
- Each updater runs with its output captured as text decoded with `errors="replace"` (a byte the locale cannot decode
  is U+FFFD, never a `UnicodeDecodeError`), bounded to `UPGRADE_SECONDS = 600`. A non-zero exit is one stderr line
  `rudnik: <project>: upgrade: <argv> failed: <the last 200 characters of its stderr, else stdout>` (`take.say`); one
  that cannot start or times out is `upgrade: <argv>: <error>`. Either way the next updater runs and the day stands: a
  broken updater is tried again the next day, not every tick.

The board tools.py docstring's "Nothing is upgraded by itself" is replaced by a line naming this tick.

The change adds 51 lines under rudnik/, granted by `tests/grants/333-the-tools-that-update-themselves-are-upgraded-once-a-day.txt`.

The change is exactly the diff below (tried on rudnik-core 0fd966d0; tests/test_upgrade_tick.py fails at the base with
`ModuleNotFoundError: No module named 'rudnik.ticks.upgrade'` and passes with the change; tests/test_loop.py,
test_board_tools.py and test_module_budget.py pass; ruff check and format clean; `tools/privacy.py` clean on the files
the diff touches).

## Acceptance
- [x] tests/test_upgrade_tick.py's new `test_each_self_updating_tool_in_the_home_runs_its_updater_once_a_day` passes. The
  box is tests/test_steps.py's `_home`; PATH is the home's `.local/bin`, holding stand-ins `claude`, `uv` and `ruff`, and
  a folder outside the home holding `basedpyright`; each stand-in logs its name and arguments. The first
  `upgrade.tick("demo")` runs exactly `claude update`, `uv self update`, `uv tool upgrade ruff`, in that order;
  `tick("other")` the same day runs nothing; with the stamp aged a day and `claude` exiting 1 writing the byte 0xff then
  `update server unreachable` to stderr, the tick runs the same three and stderr holds
  `rudnik: demo: upgrade: claude update failed: ` and `update server unreachable`; with the stamp aged a day again and
  config.toml's `[seats.claude] use = false`, the tick runs exactly `uv self update`, `uv tool upgrade ruff`. It fails at
  the base.
- [x] tests/test_loop.py, tests/test_board_tools.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the tools on the loop's PATH; config.toml's `[seats.<name>] use`; the exit and output of `claude update`,
  `uv self update` and `uv tool upgrade`.

## Files
- rudnik/ticks/upgrade.py
- plugins/board/rudnik_board/tools.py
- tests/test_upgrade_tick.py
- tests/grants/333-the-tools-that-update-themselves-are-upgraded-once-a-day.txt

## Depends on
-

## Out of scope
- codex and gemini (installed by npm, mise or a package, with no updater of their own that moves them in place), the
  other analysers (pmd, gitleaks, osv-scanner, shellcheck: release archives and system packages) and the kit itself
  (the update plug-in's).
- Following the fleet: taking the version another box runs, holding a release back with a pin, or proving a new
  model CLI with a probe before using it, as the board's levelling (spec 290) names but does not run.
- Waiting for an idle box: an updater replaces a tool's files while a running step keeps the copy it started.
- A setting that turns the tick off.

## Exactly
```diff
diff --git i/plugins/board/rudnik_board/tools.py w/plugins/board/rudnik_board/tools.py
index d171e4d..4a6b053 100644
--- i/plugins/board/rudnik_board/tools.py
+++ w/plugins/board/rudnik_board/tools.py
@@ -1,9 +1,9 @@
 """The tools a box runs, kept level (spec 290): each card carries the versions of the CLIs the kit runs, the board names a
 tool a box runs older than another live box, and `rudnik doctor` says the one command that levels it here.
 
-Nothing is upgraded by itself: a user's tools are theirs. The versions are read at most once an hour (`<tool> --version`,
-the first version in what it prints) and kept in <state>/board/tools.json; a tool not on PATH, or that gives no version, is
-no entry."""
+The board upgrades nothing; the daily upgrade tick (rudnik/ticks/upgrade.py, spec 333) runs the updaters. The versions
+are read at most once an hour (`<tool> --version`, the first version in what it prints) and kept in
+<state>/board/tools.json; a tool not on PATH, or that gives no version, is no entry."""
 
 import json
 import os
diff --git i/rudnik/ticks/upgrade.py w/rudnik/ticks/upgrade.py
new file mode 100644
index 0000000..90c3b7b
--- /dev/null
+++ w/rudnik/ticks/upgrade.py
@@ -0,0 +1,51 @@
+"""Once a day, each tool the kit runs that updates itself takes its newest release with its own updater (spec 333): `claude
+update`, `uv self update`, and `uv tool upgrade` of the analysers uv installs. Only a tool on PATH from inside the home is
+upgraded: one outside it is a system package, the system's to move; a seat config.toml switches off is not run (spec 143).
+A failed upgrade is one line, and the day stands."""
+
+import shutil
+import subprocess
+import time
+from pathlib import Path
+
+from rudnik import conf, detect, take
+
+DAY, UPGRADE_SECONDS = 86400, 600
+STAMP = "upgraded"  # <state>/upgraded: its mtime is this box's last daily upgrade
+UPDATERS = {
+    "claude": ["claude", "update"],
+    "uv": ["uv", "self", "update"],
+    "ruff": ["uv", "tool", "upgrade", "ruff"],
+    "basedpyright": ["uv", "tool", "upgrade", "basedpyright"],
+}
+
+
+def tick(name: str) -> None:
+    stamp = conf.state_dir() / STAMP
+    with conf.locked(stamp):  # one loop claims the day; the rest find the stamp
+        if stamp.is_file() and 0 <= time.time() - stamp.stat().st_mtime < DAY:
+            return
+        stamp.touch()
+    for tool, argv in UPDATERS.items():
+        found = shutil.which(tool)
+        if (
+            found is None
+            or not Path(found).is_relative_to(Path.home())
+            or detect.off(tool, "file")
+        ):
+            continue
+        try:
+            done = subprocess.run(
+                argv,
+                capture_output=True,
+                text=True,
+                errors="replace",
+                check=False,
+                timeout=UPGRADE_SECONDS,
+            )
+        except (OSError, subprocess.SubprocessError) as err:
+            take.say(name, f"upgrade: {' '.join(argv)}: {err}")
+            continue
+        if done.returncode != 0:
+            said = (done.stderr or done.stdout).strip()[-200:]
+            take.say(name, f"upgrade: {' '.join(argv)} failed: {said}")
diff --git i/tests/grants/333-the-tools-that-update-themselves-are-upgraded-once-a-day.txt w/tests/grants/333-the-tools-that-update-themselves-are-upgraded-once-a-day.txt
new file mode 100644
index 0000000..60930ed
--- /dev/null
+++ w/tests/grants/333-the-tools-that-update-themselves-are-upgraded-once-a-day.txt
@@ -0,0 +1 @@
+rudnik +51 the daily upgrade tick
diff --git i/tests/test_upgrade_tick.py w/tests/test_upgrade_tick.py
new file mode 100644
index 0000000..83ca498
--- /dev/null
+++ w/tests/test_upgrade_tick.py
@@ -0,0 +1,88 @@
+"""The daily upgrade tick (spec 333): each tool that updates itself, on PATH from inside the home, runs its updater once a
+day; a tool outside the home, or a seat config.toml switches off, is left as it is, and a failed updater is one line on
+stderr, however it spells it.
+
+The box is tests/test_steps.py's `_home` (HOME the walk's own), with PATH the walk's two folders: the home's
+.local/bin and a system folder outside the home. Every stand-in is a /bin/sh script that appends its name and
+arguments to one log; `claude` fails, saying why on stderr after a byte no locale decodes, while a `fail` file stands
+beside the log."""
+
+import importlib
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
+from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]
+
+from rudnik import conf
+
+STAND = """#!/bin/sh
+echo "${{0##*/}} $*" >> {log}
+{extra}exit 0
+"""
+FAILS = (
+    "[ -e {fail} ] && {{ printf '\\377 update server unreachable\\n' >&2; exit 1; }}\n"
+)
+
+
+def test_each_self_updating_tool_in_the_home_runs_its_updater_once_a_day(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    tmp = tmp_path.resolve()
+    _ = _home(tmp, monkeypatch)
+    mine, system = Path.home() / ".local" / "bin", tmp / "system"
+    log, fail = tmp / "ran.log", tmp / "fail"
+    for folder, tool in (
+        (mine, "claude"),
+        (mine, "uv"),
+        (mine, "ruff"),
+        (system, "basedpyright"),
+    ):
+        folder.mkdir(parents=True, exist_ok=True)
+        extra = FAILS.format(fail=fail) if tool == "claude" else ""
+        _ = (folder / tool).write_text(
+            STAND.format(log=log, extra=extra), encoding="utf-8"
+        )
+        (folder / tool).chmod(0o755)
+    monkeypatch.setenv("PATH", os.pathsep.join([str(mine), str(system)]))
+    upgrade = importlib.import_module("rudnik.ticks.upgrade")
+    stamp = conf.state_dir() / "upgraded"
+
+    def ran() -> list[str]:
+        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
+        log.unlink(missing_ok=True)
+        return lines
+
+    def a_day_on() -> None:
+        then = stamp.stat().st_mtime - 86460
+        os.utime(stamp, (then, then))
+
+    # The first tick: claude, uv and the uv-installed ruff updated; basedpyright, outside the home, left as it is.
+    upgrade.tick("demo")
+    assert ran() == ["claude update", "uv self update", "uv tool upgrade ruff"]
+
+    # Another project's tick the same day runs nothing.
+    upgrade.tick("other")
+    assert ran() == []
+
+    # A day on, claude's updater fails with a byte no locale decodes: one line naming it, and the rest still run.
+    a_day_on()
+    fail.touch()
+    _ = capsys.readouterr()
+    upgrade.tick("demo")
+    assert ran() == ["claude update", "uv self update", "uv tool upgrade ruff"]
+    said = capsys.readouterr().err
+    assert "rudnik: demo: upgrade: claude update failed: " in said, said
+    assert "update server unreachable" in said, said
+
+    # A day on with config.toml switching the claude seat off: claude is not run, the rest are.
+    _ = conf.mine_path().write_text("[seats.claude]\nuse = false\n", encoding="utf-8")
+    a_day_on()
+    upgrade.tick("demo")
+    assert ran() == ["uv self update", "uv tool upgrade ruff"]
```
