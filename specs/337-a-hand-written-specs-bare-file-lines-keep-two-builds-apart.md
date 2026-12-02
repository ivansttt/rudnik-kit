# 337 — a hand-written spec's bare file lines keep two builds apart

## What
`rudnik/spec.py` `_bullets(text, name)` reads only `- ` bullets, and `files()` and `depends()` use it. `take._free` uses
them to keep two builds off one file and to wait for a spec's dependencies. specs/TEMPLATE.md's `## Files` example shows
bare path lines (`src/thing.py`), and the hand-written specs follow it (311 to 317, 294). `spec.files()` gives [] for each of
them, so a ready hand-written spec is taken while another spec on the same file is building. Bare slug lines under
`## Depends on` (200, 225, 246, 253, 260 and more) are not read either.

After this spec `_bullets(text, name, bare)` also gives the first word of an unindented line that is not a bullet, backticks
removed, when the whole word matches `bare`. `files()` passes `_PATH = re.compile(r"\.?[\w*-]+(?:[./][\w*-]+)+/?")`: a
path with at least one `/` or `.` between two name parts (`rudnik/take.py`, `README.md`, `tests/grants/*.txt`).
`depends()` passes `_SLUG = re.compile(r"\d+-[a-z0-9-]+")`: a spec's slug. Prose stays ignored: `The paths below ...`,
`Spec 251 (landed)`, `158 (it extends ...)`, `2.` and `(`cli.one_line`),` match neither, and an indented line or a
`# ` comment line gives nothing. So a prose dependency never becomes a wait for a spec that never lands. Bullets are read
as before.

On main today the change fills 8 empty file lists (294, 311 to 317). It adds waits to 29 specs, and in 28 of them
every wait is a landed spec. The one exception is 258, which waits on 246; neither is a line in specs/ORDER.md. A bare line
in 251's code block (`2.`, `{files}`) gives nothing. specs/TEMPLATE.md is never parsed. Its `## Files` and
`## Depends on` examples become bullets (`- src/thing.py`, `- tests/test_thing.py`, `- NN-other`), and its prose says
"one `- ` bullet per line", so new specs are bullets anyway.

The change adds 5 lines under rudnik/, granted by `tests/grants/337-a-hand-written-specs-bare-file-lines-keep-two-builds-apart.txt`.

The change is exactly the diff below (tried on rudnik-core 26f51fe4: the new test fails at the base with
`assert not True` from `take._free`, and passes with the change; tests/test_spec.py, test_spec_headings.py,
test_spec_read.py, test_module_budget.py, test_privacy.py, test_privacy_specs.py, test_privacy_specs_folder.py,
test_privacy_edges.py, test_tree_take_refusals.py, test_plan_check.py, test_plan.py, test_status.py, test_push_here.py,
test_push_commit.py, test_lock.py, test_beat.py and test_loop.py pass; ruff check and format clean; `tools/privacy.py`
clean on the touched files).

## Acceptance
- [x] tests/test_spec.py's new `test_a_hand_written_spec_waits_for_a_building_spec_on_its_bare_file_lines` passes. A
  ready spec whose `## Files` holds a prose line and the bare lines `rudnik/shared.py` and `` `tests/test_shared.py` # its
  walk ``, and whose `## Depends on` holds the bare `101-the-landed-one   # ...` and the prose
  `Spec 99 (landed) changed this file first.`, is not free (`take._free`) while a building spec's bare `## Files` names
  `rudnik/shared.py`. It is free when the building spec names only `- rudnik/other.py` (the prose `Spec 99` is no wait),
  and not free when `101-the-landed-one` is ready instead of landed. `spec.files` gives exactly the two paths and
  `spec.depends` exactly `101-the-landed-one`. It fails at the base.
- [x] The existing `test_a_spec_gives_its_files_its_waits_its_size_and_its_boxes` passes unchanged (bullets read as before).
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the text of a spec under specs/, as `take._free`, `plan`, `plancheck`, `status`, `push` and the lock plug-in read it.

## Files
- rudnik/spec.py
- specs/TEMPLATE.md
- tests/test_spec.py
- tests/grants/337-a-hand-written-specs-bare-file-lines-keep-two-builds-apart.txt

## Depends on
-

## Out of scope
- rudnik/take.py (spec 321 builds there): `_free` is unchanged; it gets more from `spec.files` and `spec.depends`.
- Rewriting the old hand-written specs as bullets, and a check that refuses a bare line.
- A dependency named in prose (`Spec 251 (landed)`): it stays no wait. An author who means a wait writes the slug.

## Exactly
```diff
diff --git i/rudnik/spec.py w/rudnik/spec.py
index 0c8d87f2..d8d21956 100644
--- i/rudnik/spec.py
+++ w/rudnik/spec.py
@@ -10,6 +10,8 @@ _SIZE = re.compile(rf"^## Size: ~(\d{{1,{_SIZE_DIGITS}}}) lines\b", re.MULTILINE
 _BOX = re.compile(r"^- \[([ xX])\] ?(.*)$")
 _TEST = re.compile(r"`(test_\w+)`")
 _YOURS = "**you:**"
+_PATH = re.compile(r"\.?[\w*-]+(?:[./][\w*-]+)+/?")
+_SLUG = re.compile(r"\d+-[a-z0-9-]+")
 _SIZE_NAME = "Size"
 
 
@@ -41,22 +43,25 @@ def section(text: str, name: str) -> list[str]:
     return lines
 
 
-def _bullets(text: str, name: str) -> list[str]:
-    """Each `- ` bullet's first word in a section, backticks removed; a lone `-`, or `- -` (none), gives nothing."""
+def _bullets(text: str, name: str, bare: re.Pattern[str]) -> list[str]:
+    """Each `- ` bullet's first word in a section, backticks removed; a lone `-`, or `- -` (none), gives nothing.
+    An unindented line whose first word is bare (a path, a slug) gives that word too; prose, nothing (spec 337)."""
     words: list[str] = []
     for line in section(text, name):
         parts = line.split()
         if len(parts) > 1 and parts[0] == "-" and parts[1] != "-":
             words.append(parts[1].strip("`"))
+        elif parts and line == line.lstrip() and bare.fullmatch(parts[0].strip("`")):
+            words.append(parts[0].strip("`"))
     return words
 
 
 def files(text: str) -> list[str]:
-    return _bullets(text, "Files")
+    return _bullets(text, "Files", _PATH)
 
 
 def depends(text: str) -> list[str]:
-    return _bullets(text, "Depends on")
+    return _bullets(text, "Depends on", _SLUG)
 
 
 def size(text: str) -> int | None:
diff --git i/specs/TEMPLATE.md w/specs/TEMPLATE.md
index ba21db81..57b1d595 100644
--- i/specs/TEMPLATE.md
+++ w/specs/TEMPLATE.md
@@ -68,15 +68,15 @@ source of yours produces, and a feature goes round review for days (02-mesh-chec
 - outputs: report.json, read by spec NN
 
 ## Files
-The paths this spec is expected to change, one per line, globs allowed. The
+The paths this spec is expected to change, one `- ` bullet per line, globs allowed. The
 reviewers read them as the footprint the change promised; a branch that reaches further says why
 in its commit. `-` means "anywhere".
 What a test loads (a capture scene, a stage, a fixture) lives in that test's own folder, beside it.
 In Godot that is `godot/test/<feature>/<name>_capture.tscn` next to `test_<name>.gd`.
-src/thing.py
-tests/test_thing.py
+- src/thing.py
+- tests/test_thing.py
 ## Depends on
-NN-other          # or: -
+- NN-other          # or: -
 # Every spec whose OUTPUT a box here needs; this one starts after it lands. A box that needs
 # another spec's output does one of three things:
 #   name that spec here, or a spec that names it here: the chain is followed;
diff --git i/tests/grants/337-a-hand-written-specs-bare-file-lines-keep-two-builds-apart.txt w/tests/grants/337-a-hand-written-specs-bare-file-lines-keep-two-builds-apart.txt
new file mode 100644
index 00000000..315b494e
--- /dev/null
+++ w/tests/grants/337-a-hand-written-specs-bare-file-lines-keep-two-builds-apart.txt
@@ -0,0 +1 @@
+rudnik +5 a spec's bare Files and Depends lines are read
diff --git i/tests/test_spec.py w/tests/test_spec.py
index fa4e6a5a..d529ffe9 100644
--- i/tests/test_spec.py
+++ w/tests/test_spec.py
@@ -87,3 +87,41 @@ def test_a_spec_gives_its_files_its_waits_its_size_and_its_boxes() -> None:
     assert "rudnik/reader.py" in files
     assert "this.py" not in files
     assert "not/this.py" in _joined(spec.section(SPEC, "Files and more"))
+
+
+HAND = """# A hand-written spec
+
+## Files
+The two paths below, one per line.
+rudnik/shared.py
+`tests/test_shared.py`   # its walk
+
+## Depends on
+101-the-landed-one   # it adds the reader
+Spec 99 (landed) changed this file first.
+"""
+
+
+def test_a_hand_written_spec_waits_for_a_building_spec_on_its_bare_file_lines() -> None:
+    spec = importlib.import_module("rudnik.spec")
+    take = importlib.import_module("rudnik.take")
+    order = importlib.import_module("rudnik.order")
+    ready = "102-a-hand-written-spec"
+
+    def lines(dep: str):
+        return order.Order(
+            f"next 103\n100-the-building-one box1 building c1\n101-the-landed-one {dep}\n{ready} ready\n"
+        )
+
+    def reader(building: str):
+        texts = {f"specs/{ready}.md": HAND, "specs/100-the-building-one.md": building}
+        return texts.get
+
+    shared = reader("# Building\n\n## Files\nrudnik/shared.py\n\n## Depends on\n-\n")
+    assert not take._free(ready, lines("landed abc123def456"), shared)
+    other = reader("# Building\n\n## Files\n- rudnik/other.py\n\n## Depends on\n-\n")
+    assert take._free(ready, lines("landed abc123def456"), other)
+    assert not take._free(ready, lines("ready"), other)
+
+    assert spec.files(HAND) == ["rudnik/shared.py", "tests/test_shared.py"]
+    assert spec.depends(HAND) == ["101-the-landed-one"]
```
