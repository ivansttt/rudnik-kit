# 320 — a kit stop becomes a fault spec the fleet can take

## What
A feature stops with code `kit` when what runs its steps broke rather than the feature (rudnik/loop.py `STOPPING`, a
reviewer's `kit` verdict in rudnik/review.py). Today that stop is all there is: its status, its order line and its
ledger record (rudnik/stops.py `stop`). The only fault the box mends by itself is the npm cache (`KNOWN`, `_fixed`); any
other kit fault waits for someone to read the stop, and the same fault on the next feature stops it again with nothing
written down that a box could build.

After this spec, `stops._record_stop`, once it has written the `stop` record of a stop whose code is `kit`, calls the new
`_fault(f, why)` with the stop's own why, which asks the new rudnik/faults.py `record(f, why)` for a fault spec and says
on stderr which spec it cut. `_record_stop` is where every stop's record is written: by `stops.stop`, and by
`stops._unfinished` when a later tick finishes a stop whose order push or ledger append failed, so a recovered kit stop
cuts its fault spec too, and a stop whose record the ledger already holds cuts none again. A fault spec that cannot be
written (`cli.Refused`, `OSError`, `subprocess.SubprocessError`) is one stderr line, and the stop stands as before.
- `record` reads `[faults] project` from the config (`conf.load()`). With no such key, or a project not added on this
  box (no `<state>/<project>/main/.git`), it cuts nothing: the stop is today's stop.
- `signature(step, spec, why)` is one shape of fault whatever feature or number it hit: the feature's step, then the first
  line of why with the feature's own name replaced by `<feature>`, each path cut to its last two parts (`PATHS`), numbers
  dropped (`NUMBERS`: whole, decimal `1.5`, grouped `1,234`, dates and times `2026-12-01T10:00:00Z`; a number a word,
  a path or a dotted name holds, `v1.2` or `file.12`, stays) and hex runs of 16 or more dropped, spaces collapsed, at
  most 120 characters.
- In one `order.commit` on that project's main, with that project's git environment (`project.env(name)`, its
  `tokens/<project>` header when it has one, as `add` and `push` commit), `record` looks at every order line whose name
  holds `-fault-` and is neither `landed` nor `withdrawn`; when its spec file on main holds the line
  `Fault: <signature>`, nothing is added. Else `Order.add("fault-<slug>")` adds `<n>-fault-<slug> ready` (the slug is
  the signature, lowercase, runs of other characters as `-`, cut to 50) and the commit writes `specs/<n>-fault-<slug>.md`
  from `SPEC`: `# <n> — fault: <signature>`, a `## What` with why indented four spaces and the line
  `Fault: <signature>`, one open `## Acceptance` box (a test that reproduces the fault fails at the base and passes with
  the fix), `## Files` `-` and `## Depends on` `-`, so any box can take it. The commit message is
  `a kit fault became a spec: <signature, 60 characters>`.
- A fault spec that landed or was withdrawn holds back nothing: the same fault later is cut again.

The change adds 83 lines under rudnik/, granted by `tests/grants/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.txt`.

The change is exactly the diff below (tried on rudnik-core 0fd966d0; tests/test_fault_specs.py fails at the base with
`assert {} == {'004-fault-building-the-sandbox-left-files-in-deps-npm-cache': ['ready']}`, fails with the hook in
`stops.stop` instead of `_record_stop` (the same assert after the recovered stop), fails with `NUMBERS` keeping
decimals (a second spec `005-fault-…` for `after 9.5 s`), and passes with the change; tests/test_fault_specs.py,
test_stops.py, test_unfinished_stops.py, test_module_budget.py, test_privacy*.py and test_spec*.py pass (46 passed);
`ruff check` and `ruff format --check` clean on rudnik/ and the test; `tools/privacy.py` clean on the four files).

## Acceptance
- [x] tests/test_fault_specs.py's new `test_a_kit_stop_becomes_one_ready_fault_spec_and_its_shape_again_adds_none`
  passes. On tests/test_loop.py's `_Box` three features are taken by `take._take_one` and each stopped by `stops.stop`
  with code `kit` and the words `the sandbox left <n> files in /tmp/rudnik-mounts-1000/<feature>/deps/npm-cache after
  <s> s`. With no `[faults] project` the first stop's line reads stopped and the order holds no fault spec. With
  `[faults] project` the box's project, the second stop's ledger append fails (`stops._log_stop` raises `OSError`):
  `stops.stop` raises, its line reads stopped and no fault spec is cut; then `stops._unfinished`, as the loop's tick
  calls it, finishes the stop and adds exactly `004-fault-building-the-sandbox-left-files-in-deps-npm-cache ready` to
  the order on the remote; its spec on main starts `# 004 — fault: building:the sandbox left files in deps/npm-cache
  after s`, holds that `Fault:` line and the stop's own words, names no file and no dependency, and `take._free` lets it
  be taken. The third stop, other feature and other numbers (`after 9.5 s`, a decimal), adds no spec. It fails at the
  base.
- [x] tests/test_stops.py, tests/test_unfinished_stops.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean on the files this spec changes.

## Inputs
- what: the why of a `kit` stop (one or more lines, as rudnik/loop.py `settle` passes it), the feature's step and name,
  and `[faults] project` from the box's config.toml.

## Files
- rudnik/faults.py
- rudnik/stops.py
- tests/test_fault_specs.py
- tests/grants/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.txt

## Depends on
-

## Out of scope
- A full box taking a fault spec: spec 321.
- Faults outside a `kit` stop (a tick that raises, a gate that cannot run its check), a known fix done before cutting
  (the older kit's `known`), adding a later occurrence's words to an open fault spec, and holding a stopped feature until
  its fault spec lands (the older kit's `mended`).
- Trying again a fault spec that could not be written once the stop's record is: the stderr line is all, and the same
  fault on a later stop cuts it.
- Numbers glued to a unit (`12s`, `40ms`) stay in the signature as written.
- The words of why are written as the stop gave them: a host or a path a project's privacy list forbids is not taken
  out here.

## Exactly
```diff
diff --git i/rudnik/faults.py w/rudnik/faults.py
new file mode 100644
index 00000000..732b3dcb
--- /dev/null
+++ w/rudnik/faults.py
@@ -0,0 +1,71 @@
+"""A stop at a fault of the kit becomes a spec the fleet can take (spec 320), one spec a shape of fault."""
+
+import re
+from collections.abc import Callable
+
+from rudnik import cli, conf, order, project
+from rudnik.feature import Feature
+
+PATHS = re.compile(r"(?:/[^\s'/]+)+/([^\s'/]+/[^\s'/]+)")
+NUMBERS = re.compile(
+    r"(?<![A-Za-z0-9/._-])[0-9]+(?:[-:T.,][0-9]+)*Z?(?![A-Za-z0-9/_-]|[.,][A-Za-z0-9])"
+    r"|(?<![A-Za-z0-9])[0-9a-fA-F]{16,}(?![A-Za-z0-9])"
+)
+SPEC = """# {number} — fault: {sig}
+
+## What
+A feature stopped at a fault of the kit (stop code `kit`, spec 320). What the stop said:
+
+{why}
+
+Fault: {sig}
+
+## Acceptance
+- [ ] a new test reproduces the fault: it fails at the base and passes with the fix
+
+## Files
+-
+
+## Depends on
+-
+"""
+
+
+def signature(step: str, spec: str, why: str) -> str:
+    """One shape of fault whatever feature or number it hit: step, then why's first line with the feature's name,
+    numbers and long hex dropped and each path cut to its last two parts."""
+    line = (why.strip().splitlines() or [""])[0].replace(spec, "<feature>")
+    line = NUMBERS.sub("", PATHS.sub(r"\1", line))
+    return f"{step}:{' '.join(line.split())[:120]}"
+
+
+def record(f: Feature, why: str) -> str | None:
+    """The fault spec of f's stop, added ready to the project `[faults] project` names when that project is added here
+    and no open fault spec holds its `Fault:` line; the spec added, else None."""
+    faults = conf.load().get("faults")
+    name = faults.get("project") if conf.is_table(faults) else None
+    if not isinstance(name, str) or not (project.main(name) / ".git").is_dir():
+        return None
+    sig = signature(str(f.status.get("step")), f.spec, why)
+    added: list[str] = []
+
+    def make(read: Callable[[str], str | None]) -> dict[str, str] | None:
+        added.clear()
+        if (text := read(order.ORDER)) is None:
+            raise cli.Refused(f"{name}: origin/main has no {order.ORDER}")
+        lines = order.Order(text)
+        for each, words in lines.specs().items():
+            body = read(f"specs/{each}.md") if "-fault-" in each else None
+            stands = words[:1] not in (["landed"], ["withdrawn"])
+            if stands and f"\nFault: {sig}\n" in (body or ""):
+                return None
+        slug = re.sub(r"[^a-z0-9]+", "-", sig.lower()).strip("-")[:50].rstrip("-")
+        added.append(lines.add(f"fault-{slug}"))
+        held = "\n".join(f"    {line}" for line in why.strip().splitlines())
+        number = added[0].split("-")[0]
+        spec = SPEC.format(number=number, sig=sig, why=held)
+        return {order.ORDER: lines.text(), f"specs/{added[0]}.md": spec}
+
+    said = f"a kit fault became a spec: {sig[:60]}"
+    _ = order.commit(project.main(name), make, said, project.env(name))
+    return added[0] if added else None
diff --git i/rudnik/stops.py w/rudnik/stops.py
index 07466bc8..1711cc93 100644
--- i/rudnik/stops.py
+++ w/rudnik/stops.py
@@ -8,7 +8,7 @@ import time
 from collections.abc import Callable
 from datetime import UTC, datetime, timedelta
 
-from rudnik import conf, feature, order, project, role, route
+from rudnik import cli, conf, faults, feature, order, project, role, route
 from rudnik.children import end
 from rudnik.feature import Feature, Status
 from rudnik.ledger import CAPS, STOPS, WAIT_HOURS, WAITS
@@ -219,6 +219,15 @@ def stop(f: Feature, code: str, why: str) -> None:
     _record_stop(f, claim, stopped)
 
 
+def _fault(f: Feature, why: str) -> None:
+    """A kit stop's fault spec (spec 320); one that cannot be written leaves the stop as it stands."""
+    try:
+        if (cut := faults.record(f, why)) is not None:
+            say(f.project, f"{f.spec}: its kit fault is spec {cut}")
+    except (cli.Refused, OSError, subprocess.SubprocessError) as err:
+        say(f.project, f"{f.spec}: no fault spec: {err}")
+
+
 def end_ending(f: Feature) -> None:
     """End the child a stop by hand moved to `ending`, then drop `ending`; when the end raises, `ending` stays."""
     ending = f.status.get("ending")
@@ -299,7 +308,7 @@ def _unfinished(
 
 
 def _record_stop(f: Feature, claim: str, stopped: dict[str, object]) -> None:
-    """The one `stop` record of stopped, unless the ledger holds it."""
+    """The one `stop` record of stopped, unless the ledger holds it; a `kit` stop's fault spec once it is written."""
     # The check and the append under the feature's status lock: two stops of one feature never both find no record.
     with conf.locked(f.work / feature.STATUS):
         written = (
@@ -309,8 +318,11 @@ def _record_stop(f: Feature, claim: str, stopped: dict[str, object]) -> None:
             and record.get("stopped") == stopped.get("at")
             for record in feature.records(f.project)
         )
-        if not any(written):
-            _log_stop(f, stopped)
+        if any(written):
+            return
+        _log_stop(f, stopped)
+    if stopped.get("code") == "kit":
+        _fault(f, str(stopped.get("why")))
 
 
 def _log_stop(f: Feature, stopped: Status) -> None:
diff --git i/tests/grants/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.txt w/tests/grants/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.txt
new file mode 100644
index 00000000..637c4253
--- /dev/null
+++ w/tests/grants/320-a-kit-stop-becomes-a-fault-spec-the-fleet-can-take.txt
@@ -0,0 +1 @@
+rudnik +83 a kit stop records a fault spec the fleet can take
diff --git i/tests/test_fault_specs.py w/tests/test_fault_specs.py
new file mode 100644
index 00000000..20143cfa
--- /dev/null
+++ w/tests/test_fault_specs.py
@@ -0,0 +1,95 @@
+"""A kit stop records a fault spec the fleet can take (spec 320).
+
+The box is tests/test_loop.py's `_Box`; its features are taken as the loop takes one, by `take._take_one`, and
+stopped as the loop stops one, by `stops.stop`."""
+
+import functools
+import sys
+import tomllib
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_loop import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
+    BOX,
+    JUSTFILE,
+    _Box,
+    _git,
+)
+
+from rudnik import conf, order, project, spec, stops, take
+from rudnik.feature import Feature
+
+FEATURES = ("001-a-first-feature", "002-a-second-feature", "003-a-third-feature")
+WHY = "the sandbox left {n} files in /tmp/rudnik-mounts-1000/{spec}/deps/npm-cache after {s} s"
+SIGNATURE = "building:the sandbox left files in deps/npm-cache after s"
+
+
+def test_a_kit_stop_becomes_one_ready_fault_spec_and_its_shape_again_adds_none(
+    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
+) -> None:
+    files = {
+        "justfile": JUSTFILE,
+        ".rudnik.toml": 'check = "true"\n',
+        order.ORDER: "next 4\n" + "".join(f"{s} ready\n" for s in FEATURES),
+        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in FEATURES},
+    }
+    box = _Box(tmp_path, files, capsys, monkeypatch)
+    for each in FEATURES:
+        take._take_one(box.name, each, "origin/main", BOX)  # pyright: ignore[reportPrivateUsage]
+
+    def faults() -> dict[str, list[str]]:
+        text = _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}")
+        return {s: w for s, w in order.Order(text).specs().items() if "-fault-" in s}
+
+    # No `[faults] project`: the kit stop stands as before, and no spec is cut.
+    first = FEATURES[0]
+    stops.stop(Feature(box.name, first), "kit", WHY.format(n=3, spec=first, s=12))
+    assert (box.line(first) or [])[1:2] == ["stopped"], box.line(first)
+    assert faults() == {}
+
+    # The project named, the stop's ledger append fails: the stop raises and stands, and no spec is cut yet.
+    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
+    mine["faults"] = {"project": box.name}
+    conf.write_atomic(conf.mine_path(), conf.dump(mine))
+    second = FEATURES[1]
+    with monkeypatch.context() as broken:
+
+        def full(*_: object) -> None:
+            raise OSError("no space left on the ledger")
+
+        broken.setattr(stops, "_log_stop", full)
+        with pytest.raises(OSError):
+            stops.stop(
+                Feature(box.name, second), "kit", WHY.format(n=7, spec=second, s=40)
+            )
+    assert (box.line(second) or [])[1:2] == ["stopped"], box.line(second)
+    assert faults() == {}
+
+    # The next tick finishes the stop as the loop does, by `stops._unfinished`: its record is written, and its fault is
+    # one ready spec on main, its Fault: line the stop's signature.
+    project.fetch(box.name)
+    held = order.read(project.main(box.name)).held(second)
+    assert held is not None, second
+    f = Feature(box.name, second)
+    stops._unfinished(f, held, f.status.get("stopped"), set())  # pyright: ignore[reportPrivateUsage]
+    cut = "004-fault-building-the-sandbox-left-files-in-deps-npm-cache"
+    assert faults() == {cut: ["ready"]}, faults()
+    project.fetch(box.name)
+    read = functools.cache(functools.partial(project.show, box.name))
+    text = read(f"specs/{cut}.md") or ""
+    assert text.startswith(f"# 004 — fault: {SIGNATURE}\n"), text
+    assert f"\nFault: {SIGNATURE}\n" in text and "after 40 s" in text, text
+    assert spec.files(text) == [] and spec.depends(text) == [], text
+    assert take._free(cut, order.read(project.main(box.name)), read)  # pyright: ignore[reportPrivateUsage]
+
+    # The same shape of fault on another feature, other numbers, a decimal among them: its spec stands open, and none
+    # is added.
+    third = FEATURES[2]
+    stops.stop(Feature(box.name, third), "kit", WHY.format(n=2, spec=third, s=9.5))
+    assert (box.line(third) or [])[1:2] == ["stopped"], box.line(third)
+    assert faults() == {cut: ["ready"]}, faults()
```
