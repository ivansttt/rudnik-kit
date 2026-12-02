# 315 — a cut names a file an open spec holds only when it needs that spec

## What
A cut that runs while another spec is open can leave the owner's plan line half done, and still tick it. In a trial on
1 Dec 2026, the plan line "words.py prints its counts in colour" was cut while 002-lower-case-words, still open, named
words.py. The cut's bound in `rudnik/plan.py` `_prompt` ("It names no file an open spec ... names") and the check in
`rudnik/plancheck.py` `_bounds` ("names {p}, which an open spec names as ...") left the planner one way through: a spec
for a new module, colour.py, whose What said "a later spec can call it from words.py". No later spec was cut. The
mark named only that spec, so when it landed `rudnik/ticks/plan.py` `_tick_lines` ticked the line, and words.py never
printed a colour.

A spec that needs an open spec is taken only once that spec lands (`rudnik/take.py` `_free` reads its `## Depends on`),
so it can name that spec's files without the two building at once. After this spec:
- `plan.taken(read, held)` returns a `dict[str, set[str]]`: each file an open spec names, with every open spec naming
  it (two open specs may name one file; neither hides the other). Its callers (`_Run.take`, `_Run.land`,
  `rudnik/split.py` `_without`, `rudnik/verbs/push.py`) pass it on as they do today.
- `plancheck.check(answer, order, taken)` and `_bounds` take that mapping, or a bare set of paths (no holder known; the
  tests that pass `set()` are unchanged). The new `_held` merges the spellings of one file (`./words.py`, `words.py`)
  and the holders of each. A file in it is a fault unless the spec naming it needs every open spec holding it. A need
  that is an id of the answer is that answer's spec (`named` resolves it so), never the open spec of the same name, so
  it frees nothing. The fault names the holders it lacks: `spec 'a' names words.py, which an open spec names as
  words.py: it needs 006-lower-words to name it`. A file another spec of the same answer names stays a fault, as today.
- The cut's prompt says the new rule and asks for the whole line: "It names a file open specs name only when it needs
  each of them: it is built once they land." and "Cut the whole line: when its change reaches a file an open spec
  names, one spec needs that open spec." Its `Files open specs name:` line, and the split's (`rudnik/split.py`), name
  each file's holders, as `words.py (002-lower-case-words)`, through the new `plan.holding`.

rudnik/ grows 35 lines (55 added, 20 removed, after `just fmt`), so the spec carries the grant
tests/grants/315-<slug>.txt, `rudnik +35`.

The change is exactly the diff below. It was tried on rudnik-core bb5d1b30. The new test fails at the base
(`plan.taken` returns a set) and passes with the change. tests/test_plan*.py, test_split*.py, test_push*.py,
test_role_cut_off.py, test_module_budget.py and test_privacy*.py pass (82). ruff check and format are clean; basedpyright
finds no error in the changed files.

## Acceptance
- [x] tests/test_plan_check.py's new `test_a_spec_names_a_file_an_open_spec_names_only_when_it_needs_that_spec`
  passes. With 006-lower-words (words.py), 007-colour-module and 008-words-help (./words.py) ready and 004-old landed,
  `plan.taken` gives each file of 006, 007 and 008 mapped to the set of its spec's name, and nothing of 004. A spec
  naming words.py that needs all three has no fault. The same spec without 006-lower-words has a fault naming words.py
  and 006-lower-words; without 008-words-help, a fault naming 008-words-help. With an answer spec whose id is
  006-lower-words beside it, the spec needing all three has a fault naming words.py and 006-lower-words. A spec that
  needs 006-lower-words but names colour.py has a fault. It fails at the base.
- [x] tests/test_plan_check.py's `test_a_spec_past_the_bounds_and_an_answer_off_its_shape_are_faults` and
  tests/test_plan_faults.py pass unchanged: a bare set of taken files is a fault for every spec, as today.
- [x] tests/test_module_budget.py passes with the grant.

## Files
rudnik/plan.py
rudnik/plancheck.py
rudnik/split.py
tests/test_plan_check.py
tests/grants/315-a-cut-names-a-file-an-open-spec-holds-only-when-it-needs-that-spec.txt

## Depends on
-

## Out of scope
- Unticking a line whose spec landed before this change: the colour line of that trial stays ticked; the owner reopens it.
- Ticking a line by what the planner wrote in a spec's What: the tick stays "every spec in the mark landed".
- Taking a spec before the spec it needs lands: `take._free` is unchanged.
- Refusing an answer id that repeats an open spec's name: it stays allowed; it only frees no file of that open spec.

## Exactly
```diff
diff --git a/rudnik/plan.py b/rudnik/plan.py
index d4c50c4..68374ff 100644
--- a/rudnik/plan.py
+++ b/rudnik/plan.py
@@ -166,17 +166,26 @@ def _release(held: Order, claim: str) -> bool:
     return bool(mine)
 
 
-def taken(read: Read, held: Order) -> set[str]:
-    """Every file an open spec of the order names: the one reader of them, for a cut and a push."""
-    paths: set[str] = set()
+def taken(read: Read, held: Order) -> dict[str, set[str]]:
+    """Every file an open spec of the order names, with each open spec naming it: the one reader of them, for a cut and a push."""
+    paths: dict[str, set[str]] = {}
     for name, words in held.specs().items():
         text = read(f"specs/{name}.md")
         if words[0] not in ("landed", "withdrawn") and text is not None:
-            paths.update(spec.files(text))
+            for path in spec.files(text):
+                paths.setdefault(path, set()).add(name)
     return paths
 
 
-def _prompt(plan: str, at: int, line: str, held: Order, paths: set[str]) -> str:
+def holding(paths: dict[str, set[str]]) -> str:
+    """The files open specs name, each with the specs naming it, for a prompt."""
+    shown = [f"{p} ({', '.join(sorted(paths[p]))})" for p in sorted(paths)]
+    return ", ".join(shown) or "(none)"
+
+
+def _prompt(
+    plan: str, at: int, line: str, held: Order, paths: dict[str, set[str]]
+) -> str:
     names = [f"{name} {words[0]}" for name, words in held.specs().items()]
     return "\n".join(
         [
@@ -187,9 +196,11 @@ def _prompt(plan: str, at: int, line: str, held: Order, paths: set[str]) -> str:
             SHAPES,
             "",
             f"Bounds: a spec names at most {MAX_FILES} files and {MAX_TESTS} tests, and runs to at most {MAX_LINES} lines.",
-            "It names no file an open spec or another spec of the answer names, and needs only ids of the answer or open specs.",
+            "It names no file another spec of the answer names, and needs only ids of the answer or open specs.",
+            "It names a file open specs name only when it needs each of them: it is built once they land.",
+            "Cut the whole line: when its change reaches a file an open spec names, one spec needs that open spec.",
             f"The specs of the order: {', '.join(names) or '(none)'}",
-            f"Files open specs name: {', '.join(sorted(paths)) or '(none)'}",
+            f"Files open specs name: {holding(paths)}",
         ]
     )
 
@@ -232,7 +243,7 @@ class _Run:
         self.prompt: str = ""
         # The order and the files open specs name as the claim found them: what the ask's check sees.
         self.held: Order = Order("")
-        self.taken: set[str] = set()
+        self.taken: dict[str, set[str]] = {}
         self.ended: Cut | None = None
         self.asks: int = 0
 
diff --git a/rudnik/plancheck.py b/rudnik/plancheck.py
index 02fa645..ca16a61 100644
--- a/rudnik/plancheck.py
+++ b/rudnik/plancheck.py
@@ -2,6 +2,8 @@
 
 import posixpath
 import re
+from collections.abc import Mapping
+from collections.abc import Set as AbstractSet
 from pathlib import PurePosixPath
 from typing import NamedTuple
 
@@ -127,7 +129,22 @@ def _path(path: str) -> str:
     return posixpath.normpath(path)
 
 
-def _bounds(planned: Planned, taken: set[str], others: set[str]) -> list[str]:
+# The files open specs name: each with the open specs naming it (plan.taken), or a bare set when none is known.
+Taken = Mapping[str, AbstractSet[str]] | AbstractSet[str]
+
+
+def _held(taken: Taken) -> dict[str, tuple[str, set[str]]]:
+    """Each spelling of a file open specs name, as one of them names it, with every open spec naming it."""
+    holders = taken if isinstance(taken, Mapping) else {p: set[str]() for p in taken}
+    held: dict[str, tuple[str, set[str]]] = {}
+    for p, who in sorted(holders.items()):
+        held.setdefault(_path(p), (p, set()))[1].update(who)
+    return held
+
+
+def _bounds(
+    planned: Planned, taken: Taken, others: set[str], ids: set[str]
+) -> list[str]:
     lines, sid, paths, tests = (
         planned.text.splitlines(),
         planned.id,
@@ -137,12 +154,17 @@ def _bounds(planned: Planned, taken: set[str], others: set[str]) -> list[str]:
     headings = spec.headings(planned.text)
     missing = [name for name in SECTIONS if name not in headings]
     faults = [f"spec {sid!r} has no ## {name}" for name in missing]
-    open_paths = {_path(p): p for p in sorted(taken)}
-    faults += [
-        f"spec {sid!r} names {p}, which an open spec names as {open_paths[_path(p)]}"
-        for p in paths
-        if _path(p) in open_paths
-    ]
+    # A spec that needs every open spec naming a file is taken only once they land (take._free), so it may name it.
+    # A need that is an id of this answer is that spec, never the open spec of the same name (named).
+    held, needed = _held(taken), set(planned.needs) - ids
+    for p in paths:
+        shown, who = held.get(_path(p), ("", set()))
+        missing = ", ".join(sorted(who - needed))
+        if shown and (not who or missing):
+            needs = f": it needs {missing} to name it" if missing else ""
+            faults.append(
+                f"spec {sid!r} names {p}, which an open spec names as {shown}{needs}"
+            )
     faults += [
         f"spec {sid!r} names {p}, which another spec of this answer names"
         for p in paths
@@ -194,18 +216,18 @@ def _parsed(items: object) -> tuple[list[Planned], set[str], list[str]]:
     return specs, _given_ids(listed), faults
 
 
-def _specs(items: object, order: Order, taken: set[str]) -> list[str]:
+def _specs(items: object, order: Order, taken: Taken) -> list[str]:
     specs, ids, faults = _parsed(items)
     faults += _references(specs, ids, order)
     for planned in specs:
         others = {
             _path(p) for s in specs if s is not planned for p in spec.files(s.text)
         }
-        faults += _bounds(planned, taken, others)
+        faults += _bounds(planned, taken, others, ids)
     return faults
 
 
-def check(answer: object, order: Order, taken: set[str]) -> list[str]:
+def check(answer: object, order: Order, taken: Taken) -> list[str]:
     """Every fault of the answer, one line each; [] when it is well formed. Changes nothing."""
     fields = _fields(answer)
     if fields is None:
diff --git a/rudnik/split.py b/rudnik/split.py
index 1568614..e8e28fd 100644
--- a/rudnik/split.py
+++ b/rudnik/split.py
@@ -40,7 +40,9 @@ def due(name: str) -> str | None:
     )
 
 
-def _without(read: plan.Read, stopped: str) -> tuple[order.Order, set[str], Seen]:
+def _without(
+    read: plan.Read, stopped: str
+) -> tuple[order.Order, dict[str, set[str]], Seen]:
     """The order with stopped withdrawn, the files its open specs name (stopped's own left out, no other's), and
     stopped's line and text as they were: what an answer is checked against, on each main it may land on."""
     held = plan.order_of(read)
@@ -56,7 +58,7 @@ def split(name: str, stopped: str) -> plan.Cut:
     whys = reversed(_stops(name)[0].get(stopped, [])[-STOPS:])
     bounds = f"Bounds: a spec names at most {MAX_FILES} files and {MAX_TESTS} tests, and runs to at most {MAX_LINES} lines."
     needs = "It needs only ids of the answer or open specs, never this spec: the same commit withdraws it."
-    files = f"Files open specs name: {', '.join(sorted(taken)) or '(none)'}"
+    files = f"Files open specs name: {plan.holding(taken)}"
     prompt = "\n".join(
         [SPLIT, *whys, "", plan.SHAPES, bounds, needs, files, "", seen[1] or ""]
     )
diff --git a/tests/grants/315-a-cut-names-a-file-an-open-spec-holds-only-when-it-needs-that-spec.txt b/tests/grants/315-a-cut-names-a-file-an-open-spec-holds-only-when-it-needs-that-spec.txt
new file mode 100644
index 0000000..1a252f0
--- /dev/null
+++ b/tests/grants/315-a-cut-names-a-file-an-open-spec-holds-only-when-it-needs-that-spec.txt
@@ -0,0 +1 @@
+rudnik +35 a cut names a file an open spec holds only when it needs that spec
diff --git a/tests/test_plan_check.py b/tests/test_plan_check.py
index f327132..b566cc5 100644
--- a/tests/test_plan_check.py
+++ b/tests/test_plan_check.py
@@ -192,3 +192,61 @@ def test_a_spec_past_the_bounds_and_an_answer_off_its_shape_are_faults() -> None
     assert faults({**question, "options": ["disk"]}), "a question with one option"
     fifth = {**one(good)["specs"][0], "files": good}
     assert faults({"specs": [fifth]}), "a spec with a fifth key"
+
+
+def test_a_spec_names_a_file_an_open_spec_names_only_when_it_needs_that_spec() -> None:
+    plan = importlib.import_module("rudnik.plan")
+    order_mod = importlib.import_module("rudnik.order")
+
+    order = order_mod.Order(
+        ORDER + "006-lower-words ready\n007-colour-module ready\n008-words-help ready\n"
+    )
+    texts = {
+        "specs/006-lower-words.md": _text(
+            "lower-words", ["words.py", "tests/test_words.py"]
+        ),
+        "specs/007-colour-module.md": _text(
+            "colour-module", ["colour.py", "tests/test_colour.py"]
+        ),
+        "specs/008-words-help.md": _text(
+            "words-help", ["./words.py", "tests/test_help.py"]
+        ),
+        "specs/004-old.md": _text("old", ["old.py", "tests/test_old.py"]),
+    }
+    taken = plan.taken(texts.get, order)
+    assert taken == {
+        "words.py": {"006-lower-words"},
+        "./words.py": {"008-words-help"},
+        "tests/test_words.py": {"006-lower-words"},
+        "colour.py": {"007-colour-module"},
+        "tests/test_colour.py": {"007-colour-module"},
+        "tests/test_help.py": {"008-words-help"},
+    }, "each open spec's files, with its name; a landed spec holds none"
+
+    def faults(*specs: dict) -> list[str]:
+        return _faults(plan, {"specs": list(specs)}, order, taken)
+
+    files = ["words.py", "tests/test_words_colour.py"]
+    every = ["006-lower-words", "007-colour-module", "008-words-help"]
+    assert faults(_spec("a", "colour-wiring", every, files)) == []
+    unneeded = faults(_spec("a", "colour-wiring", every[1:], files))
+    assert (
+        unneeded and "words.py" in unneeded[0] and "006-lower-words" in unneeded[0]
+    ), unneeded
+    one_holder = faults(_spec("a", "colour-wiring", every[:2], files))
+    assert one_holder and "008-words-help" in one_holder[0], (
+        "a file two open specs name, spelt two ways, needs both of them"
+    )
+    shadow = _spec(
+        "006-lower-words", "lower-shadow", [], ["shadow.py", "tests/test_s.py"]
+    )
+    shadowed = faults(shadow, _spec("a", "colour-wiring", every, files))
+    assert any("words.py" in f and "006-lower-words" in f for f in shadowed), (
+        "a need that is an id of the answer is no need of the open spec of that name"
+    )
+    elsewhere = _spec(
+        "a", "colour-wiring", ["006-lower-words"], ["colour.py", "tests/test_x.py"]
+    )
+    assert faults(elsewhere), (
+        "needing one open spec frees only the files that spec names"
+    )
```
