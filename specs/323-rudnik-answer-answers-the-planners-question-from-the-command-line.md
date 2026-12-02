# 323 — `rudnik answer` answers the planner's question from the command line

## What
When the planner cannot cut a plan line it writes one question under it (`plan._comment`, `<!-- rudnik asks: ... -->`).
Spec 240 lets the board page answer it: `rudnik_board.answer(name, text, asks, said)` writes `(answer: <said>)` into the
line and drops the comment through `order.commit`. Off the page there is no way but editing PLAN.md on main by hand:
the alerts plug-in's message for a question says `rudnik status`, and no verb answers it.

After this spec the board plug-in registers a verb `answer` (`plugins/board/pyproject.toml`,
`answer = "rudnik_board.asks"`; the module is not named answer.py, which would shadow the function `answer` on the
package). `rudnik_board.asks.main(args)`:
- `rudnik answer <project>` lists the project's open questions, from `entry(name)["plan"]` (the plan lines whose `asks`
  is set, in PLAN.md's order, as the board shows them), one line each: `<n>. <line text>: <asks>`, numbered from 1, or
  `<project>: no open question`; exit 0.
- `rudnik answer <project> [--line N] <words...>` answers question N, or the only one when one is open and no
  `--line` is given, with the words joined by spaces, through `answer(name, text, asks, words)`, and prints
  `<project>: answered <line text>`. `answer`'s own checks hold (no `<!--` or `-->`, the line still read with that
  question under it, else it refuses and nothing moves).
- Refused (exit 2, main unmoved): no project, or `--line` without a number of one to six ASCII digits and words after it
  (the usage line: a bare `--line`, `--line ²`, a 5,000-digit `--line` are refused so, never a traceback); a project not
  here (`<project>: no such project`); words with no open question (`<project>: no open question`); words with more than
  one open and no `--line`, or a `--line` out of range (`<project>: <k> questions are open; \`rudnik answer <project>\`
  lists them, --line N answers one`).

No line under rudnik/ changes: the verb lives in the plug-in, which tests/test_module_budget.py does not count. The board's
`__init__.py` and page.html are unchanged.

The change is exactly the diff below (tried on rudnik-core 0fd966d0; the new test fails at the base with `rudnik answer`
refused as no verb (`2 == 0`), and passes with the change; tests/test_board.py, test_plugins.py, test_plugins_skipped.py,
test_cli.py, test_cli_verbs.py and test_readme.py pass; ruff check and format clean; `tools/privacy.py` clean on the
files the diff touches and this spec).

## Acceptance
- [x] tests/test_board_answer.py's new `test_rudnik_answer_lists_the_open_questions_and_answers_the_one_it_is_told`
  passes. A clone commits PLAN.md with two open lines, each with `plan._comment`'s question under it. `rudnik answer
  <project>` prints exactly two lines, `1. <first line>: Which store keeps the data? (a) sqlite...` and `2. <second
  line>: Which port? (a) 8787...`, neither holding `-->` or `Change the line`. `rudnik answer <project> sqlite` (two
  open), `--line 3 sqlite`, a project that is not here, a bare `--line`, `--line ² sqlite` and a 5,000-digit `--line`
  each exit 2 and leave main where it was, none with a traceback, the first saying
  `2 questions are open`. `--line 2 8080` then `plain files` (one left, no `--line`) exit 0, and main's PLAN.md holds
  `- [ ] <second line> (answer: 8080)` and `- [ ] <first line> (answer: plain files)` and no `<!-- rudnik asks:` line. A
  last `rudnik answer <project> sqlite` exits 2 saying `no open question`. It fails at the base.
- [x] tests/test_board.py passes unchanged.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the owner's command line on a box with the board plug-in, and the project's PLAN.md on origin/main as the
  planner writes it (`plan._comment`).

## Files
- plugins/board/pyproject.toml
- plugins/board/rudnik_board/asks.py
- tests/test_board_answer.py

## Depends on
-

## Out of scope
- Answering by an option's letter (`rudnik answer demo b` for the option's words): the words are written as given.
- The alerts plug-in's message for a question (`_message` says `rudnik status`), and a board link in it.
- README and docs/plugins.md lines for the verb.

## Exactly
```diff
diff --git a/plugins/board/pyproject.toml b/plugins/board/pyproject.toml
index 103b8e36..e53f30b2 100644
--- a/plugins/board/pyproject.toml
+++ b/plugins/board/pyproject.toml
@@ -13,6 +13,7 @@ board = "rudnik_board"
 board = "rudnik_board"
 show = "rudnik_board.show"
 logs = "rudnik_board.logs"
+answer = "rudnik_board.asks"
 
 [build-system]
 requires = ["hatchling>=1.27"]
diff --git a/plugins/board/rudnik_board/asks.py b/plugins/board/rudnik_board/asks.py
new file mode 100644
index 00000000..8cba1967
--- /dev/null
+++ b/plugins/board/rudnik_board/asks.py
@@ -0,0 +1,38 @@
+"""Answer the planner's question from the command line (spec 323): `rudnik answer <project> [--line N] [words...]`.
+
+With no words it lists the project's open questions, numbered, as the board shows them. With words it answers question
+N, or the only one, as the board's answer button does (spec 240): the line takes `(answer: <words>)`, the comment goes."""
+
+import re
+
+from rudnik import cli, project
+
+from . import _tables, answer, entry  # pyright: ignore[reportPrivateUsage]
+
+USAGE = "usage: rudnik answer <project> [--line N] [words...]"
+
+
+def main(args: list[str]) -> int:
+    """List the project's open questions, or answer one with the words."""
+    name, rest = (args[0], args[1:]) if args else ("", [])
+    told = rest[:1] == ["--line"]
+    line, words = ("".join(rest[1:2]), rest[2:]) if told else ("", rest)
+    if not name or told and not (re.fullmatch(r"[0-9]{1,6}", line) and words):
+        raise cli.Refused(USAGE)
+    if name not in project.projects():
+        raise cli.Refused(f"{name}: no such project")
+    asked = [each for each in _tables(entry(name).get("plan")) if each.get("asks")]
+    if not words:
+        for number, each in enumerate(asked, 1):
+            print(f"{number}. {each['text']}: {each['asks']}")
+        if not asked:
+            print(f"{name}: no open question")
+        return 0
+    number = int(line) if line else 1 if len(asked) == 1 else 0
+    if not 1 <= number <= len(asked):
+        many = f"{len(asked)} questions are open; `rudnik answer {name}` lists them, --line N answers one"
+        raise cli.Refused(f"{name}: {many if asked else 'no open question'}")
+    chosen = asked[number - 1]
+    answer(name, str(chosen["text"]), str(chosen["asks"]), " ".join(words))
+    print(f"{name}: answered {chosen['text']}")
+    return 0
diff --git a/tests/test_board_answer.py b/tests/test_board_answer.py
new file mode 100644
index 00000000..f4fbe4c1
--- /dev/null
+++ b/tests/test_board_answer.py
@@ -0,0 +1,88 @@
+"""`rudnik answer` answers the planner's question from the command line (spec 323).
+
+The board plug-in installed as `uv tool install --with` would, and one home of tests/test_board.py's `_Home` on a kit
+remote; a clone commits two plan lines with the question plan.py writes under each, as the planner does."""
+
+import os
+import sys
+from collections.abc import Callable
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+import kit  # pyright: ignore[reportImplicitRelativeImport]
+from test_board import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
+    _git,
+    _Home,
+)
+
+from rudnik import cli, order, plan
+
+STORE = "A line about the store"
+PORT = "A line about the port"
+
+
+def test_rudnik_answer_lists_the_open_questions_and_answers_the_one_it_is_told(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    tmp = tmp_path.resolve()
+    site = tmp / "site"
+    site.mkdir()
+    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
+    remote = kit.remote(
+        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
+    )
+    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
+    store = plan._comment("Which store keeps the data?", ["sqlite", "plain files"])  # pyright: ignore[reportPrivateUsage]
+    port = plan._comment("Which port?", ["8787", "8080"])  # pyright: ignore[reportPrivateUsage]
+
+    def asked(read: Callable[[str], str | None]) -> dict[str, str]:
+        kept = read(plan.PLAN) or ""
+        return {plan.PLAN: f"{kept}- [ ] {STORE}\n{store}\n- [ ] {PORT}\n{port}\n"}
+
+    with home.use():
+        asker = kit.clone(remote, tmp / "asker", dict(os.environ))
+        assert order.commit(asker, asked, "plan: two lines the planner asked about")
+        _ = capsys.readouterr()
+
+        # No words: the open questions, numbered, without the comment's marks or hint.
+        assert cli.main(["answer", home.name]) == 0
+        listed = capsys.readouterr().out.splitlines()
+        assert len(listed) == 2, listed
+        assert listed[0].startswith(
+            f"1. {STORE}: Which store keeps the data? (a) sqlite"
+        )
+        assert listed[1].startswith(f"2. {PORT}: Which port? (a) 8787"), listed
+        assert all(
+            "-->" not in each and "Change the line" not in each for each in listed
+        )
+
+        # Refused, and main never moves: two are open and no --line, a --line past them, a project that is not here,
+        # a bare --line, a --line that is not ASCII digits, one too long to be a line.
+        before = _git(remote, "rev-parse", "main")
+        for args in (
+            [home.name, "sqlite"],
+            [home.name, "--line", "3", "sqlite"],
+            ["elsewhere", "sqlite"],
+            [home.name, "--line"],
+            [home.name, "--line", "\u00b2", "sqlite"],
+            [home.name, "--line", "9" * 5000, "sqlite"],
+        ):
+            assert cli.main(["answer", *args]) == cli.EXIT_REFUSED, args
+            assert _git(remote, "rev-parse", "main") == before, args
+        assert "2 questions are open" in capsys.readouterr().err
+
+        # --line 2 answers the second; the one left is then answered without --line.
+        assert cli.main(["answer", home.name, "--line", "2", "8080"]) == 0
+        assert cli.main(["answer", home.name, "plain", "files"]) == 0
+        lines = _git(remote, "show", f"main:{plan.PLAN}").splitlines()
+        assert f"- [ ] {PORT} (answer: 8080)" in lines, lines
+        assert f"- [ ] {STORE} (answer: plain files)" in lines, lines
+        assert not any(each.startswith(plan.ASKS) for each in lines), lines
+        _ = capsys.readouterr()
+        assert cli.main(["answer", home.name, "sqlite"]) == cli.EXIT_REFUSED
+        assert "no open question" in capsys.readouterr().err
```
