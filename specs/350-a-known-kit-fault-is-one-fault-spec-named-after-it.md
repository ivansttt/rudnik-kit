# 350 — a known kit fault is one fault spec named after it

## What
A `kit` stop cuts a fault spec (spec 320, rudnik/faults.py `record`), one spec a shape of fault: `signature(step, spec,
why)` is the step and why's first line with names, numbers and paths dropped. A fault the box knows by its cause is said
in many words: a full disk is `git: write error: No space left on device` on one feature and `podman: ... ENOSPC` on the
next, at any step, so ten stops of one full disk cut up to ten fault specs, each a box takes and builds, for one cause.

After this spec rudnik/faults.py holds `KNOWN`, a small table of the kit faults whose cause lives in rudnik-core, each a
name and a regex searched over the stop's whole why (every line, not the first alone):
- `disk-full`: `No space left on device`, `ENOSPC`, `disk quota exceeded`;
- `git-objects`: an empty or corrupt loose git object (the older kit's second known fault, a write cut short);
- `podman-storage`: `containers/storage`, or podman with `storage` or `overlay`;
- `seat-login`: `401 Unauthorized`, `not logged in`, `invalid api key`, `run /login`;
- `network`: `could not resolve host`, a `name resolution` failure, `network is unreachable`.

`signature` returns the first known fault's name whose regex is found in why, in the table's order, so a full disk that
breaks podman's storage is `disk-full`; any other why keeps spec 320's shape. With the name as the signature,
`record` does the rest unchanged: while an open fault spec holds the line `Fault: <name>`, a stop of that known fault
adds nothing; else it adds `<n>-fault-<name> ready`, titled `# <n> — fault: <name>`, its `## What` the first stop's
words. A known name holds no `:`, and every shape spec 320 cuts starts `<step>:`, so the two never meet.

No fault is injected: a variable such as `RUDNIK_FAULT_INJECT` would be read in rudnik/loop.py `settle` (the one place a
step's answer turns into a stop), a shared file near its 400-line cap, and while set it stops every feature's next step
on the box, not one; a fleet test forces a kit stop as tests/test_fault_specs.py does, by `stops.stop(f, "kit", why)`
with a known fault's words. It is left out of this spec.

The change adds 13 lines under rudnik/, granted by `tests/grants/350-a-known-kit-fault-is-one-fault-spec-named-after-it.txt`.

The change is exactly the diff below (tried on rudnik-core 3c11e697; tests/test_fault_specs.py's extended test fails at
the base with `AssertionError: ['006-fault-building-git-write-error-no-space-left-on-device-w',
'007-fault-building-podman-copying-the-image-layer-failed-wit', '003-fault-npm']` and passes with the change;
tests/test_fault_specs.py, test_fault_take.py, test_stops.py, test_unfinished_stops.py, test_module_budget.py,
test_privacy*.py and test_spec*.py pass with the spec file present (49 passed); `ruff check` and `ruff format --check`
clean on rudnik/faults.py and the test; `tools/privacy.py` clean on the four files).

## Acceptance
- [x] tests/test_fault_specs.py's `test_an_open_fault_spec_holds_back_its_shape_at_120_characters_from_any_path`, extended,
  passes. On tests/test_loop.py's `_Box` with `[faults] project` the box's project, an open `003-fault-npm` and four
  features taken by `take._take_one`: the two npm-cache stops add no spec, as before; then `004-a-fourth-feature` stops
  with code `kit` and `git: write error: No space left on device while writing objects for 004-a-fourth-feature`, and
  `005-a-fifth-feature` with `podman: copying the image layer failed with ENOSPC after 12 s` and a second line `its
  storage was full`. Each line reads stopped, and the order on the remote holds exactly the fault specs `003-fault-npm`
  and `006-fault-disk-full` (ready), whose spec on main starts `# 006 — fault: disk-full`, holds the line
  `Fault: disk-full` and the first stop's words. It fails at the base (two shape specs `006-fault-building-git-…`
  and `007-fault-building-podman-…`).
- [x] tests/test_fault_specs.py, tests/test_fault_take.py, tests/test_stops.py, tests/test_unfinished_stops.py and
  tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean on the files this spec changes.

## Inputs
- what: the why of a `kit` stop, every line of it, and `[faults] project` from the box's config.toml, as for spec 320.

## Files
- rudnik/faults.py
- tests/test_fault_specs.py
- tests/grants/350-a-known-kit-fault-is-one-fault-spec-named-after-it.txt

## Depends on
-

## Out of scope
- A known fault's fix done at once before any spec (the older kit's `known(rec)`): rudnik/stops.py `KNOWN`/`_fixed` mends the
  npm cache only; fixes for `git-objects` (remove the empty loose objects, the older kit's `empty_objects_removed`) and
  `disk-full` (the daily tidy at once) are follow-ups, one spec each.
- Forcing a kit stop by an environment variable for a fleet test (see What).
- Adding a later stop's words to the open known fault spec (the older kit's `spec_for` appends `Also on <box>`), and holding a
  stopped feature until its known fault's spec lands (the older kit's `mended`).
- Known faults outside a `kit` stop (a tick that raises, a seat's own probe), and more table rows: each is one line of
  `KNOWN` in a later spec.

## Exactly
```diff
diff --git i/rudnik/faults.py w/rudnik/faults.py
index 6ba71e35..e3563eae 100644
--- i/rudnik/faults.py
+++ w/rudnik/faults.py
@@ -11,6 +11,15 @@ NUMBERS = re.compile(
     r"(?<![A-Za-z0-9/._-])[0-9]+(?:[-:T.,][0-9]+)*Z?(?![A-Za-z0-9/_-]|[.,][A-Za-z0-9])"
     r"|(?<![A-Za-z0-9])[0-9a-fA-F]{16,}(?![A-Za-z0-9])"
 )
+# The kit faults known by their words, whatever step or feature they hit (spec 350): a stop whose why says one is that
+# fault's one spec, named after it. A fault not here is its shape (`signature`).
+KNOWN = {
+    "disk-full": r"No space left on device|ENOSPC|[Dd]isk quota exceeded",
+    "git-objects": r"objects/\S+ is empty|loose object .* is corrupt",
+    "podman-storage": r"containers/storage|[Pp]odman.*\b(?:storage|overlay)\b",
+    "seat-login": r"(?i)401 unauthorized|not logged in|invalid api key|run /login",
+    "network": r"(?i)could not resolve host|name resolution|network is unreachable",
+}
 SPEC = """# {number} — fault: {sig}
 
 ## What
@@ -33,7 +42,10 @@ Fault: {sig}
 
 def signature(step: str, spec: str, why: str) -> str:
     """One shape of fault whatever feature or number it hit: step, then why's first line with the feature's name,
-    numbers and long hex dropped and each path cut to its last two parts."""
+    numbers and long hex dropped and each path cut to its last two parts; a known fault's name alone (spec 350)."""
+    for name, words in KNOWN.items():
+        if re.search(words, why):
+            return name
     line = (why.strip().splitlines() or [""])[0].replace(spec, "<feature>")
     line = NUMBERS.sub("", PATHS.sub(r"\1", line))
     return f"{step}:{' '.join(line.split())}"[:120].rstrip()
diff --git i/tests/grants/350-a-known-kit-fault-is-one-fault-spec-named-after-it.txt w/tests/grants/350-a-known-kit-fault-is-one-fault-spec-named-after-it.txt
new file mode 100644
index 00000000..130ba5f3
--- /dev/null
+++ w/tests/grants/350-a-known-kit-fault-is-one-fault-spec-named-after-it.txt
@@ -0,0 +1 @@
+rudnik +13 a known kit fault is one fault spec named after it
diff --git i/tests/test_fault_specs.py w/tests/test_fault_specs.py
index 6a71fe1d..40b47430 100644
--- i/tests/test_fault_specs.py
+++ w/tests/test_fault_specs.py
@@ -105,31 +105,56 @@ LONG = (
 )
 
 
+MORE = ("004-a-fourth-feature", "005-a-fifth-feature")
+DISK = (
+    "git: write error: No space left on device while writing objects for {spec}",
+    "podman: copying the image layer failed with ENOSPC after {s} s\nits storage was full",
+)
+
+
 def test_an_open_fault_spec_holds_back_its_shape_at_120_characters_from_any_path(
     tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
 ) -> None:
     # An open fault spec whose `Fault:` line, cut at 120 characters with the step, ends its file without a newline.
+    taken = (*FEATURES[:2], *MORE)
     files = {
         "justfile": JUSTFILE,
         ".rudnik.toml": 'check = "true"\n',
-        order.ORDER: "next 4\n"
+        order.ORDER: "next 6\n"
         + "".join(f"{s} ready\n" for s in FEATURES[:2])
-        + "003-fault-npm ready\n",
-        **{
-            f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in FEATURES[:2]
-        },
+        + "003-fault-npm ready\n"
+        + "".join(f"{s} ready\n" for s in MORE),
+        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in taken},
         "specs/003-fault-npm.md": f"# 003 — fault: {FAULT}\n\n## What\nFault: {FAULT}",
     }
     box = _Box(tmp_path, files, capsys, monkeypatch)
     mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
     mine["faults"] = {"project": box.name}
     conf.write_atomic(conf.mine_path(), conf.dump(mine))
+    for each in taken:
+        take._take_one(box.name, each, "origin/main", BOX)  # pyright: ignore[reportPrivateUsage]
+
+    def faults() -> list[str]:
+        text = _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}")
+        return [s for s in order.Order(text).specs() if "-fault-" in s]
+
     # The same cache under a path of two parts and of three: both are that open spec's fault, and none is added.
     for each, path in zip(FEATURES[:2], ("/tmp/cache", "/var/tmp/cache"), strict=True):
-        take._take_one(box.name, each, "origin/main", BOX)  # pyright: ignore[reportPrivateUsage]
         stops.stop(Feature(box.name, each), "kit", LONG.format(path=path))
         assert (box.line(each) or [])[1:2] == ["stopped"], box.line(each)
-    text = _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}")
-    assert [s for s in order.Order(text).specs() if "-fault-" in s] == [
-        "003-fault-npm"
-    ], text
+    assert faults() == ["003-fault-npm"]
+
+    # A known fault in other words on two features (spec 350): one spec, named after it, whatever its words.
+    for each, why in zip(MORE, DISK, strict=True):
+        stops.stop(Feature(box.name, each), "kit", why.format(spec=each, s=12))
+        assert (box.line(each) or [])[1:2] == ["stopped"], box.line(each)
+    assert sorted(faults()) == ["003-fault-npm", "006-fault-disk-full"], faults()
+    text = _git(
+        "--git-dir", str(box.remote), "show", "main:specs/006-fault-disk-full.md"
+    )
+    assert (
+        text.startswith("# 006 — fault: disk-full\n") and "\nFault: disk-full\n" in text
+    ), text
+    assert (
+        "No space left on device while writing objects for 004-a-fourth-feature" in text
+    ), text
```
