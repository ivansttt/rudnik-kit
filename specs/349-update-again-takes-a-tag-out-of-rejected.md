# 349 — rudnik update --again takes a tag out of rejected

## What
The update plug-in (plugins/update/rudnik_update) writes a tag to `<state>/update/rejected` when its proof is red
(`_prove`), its switch's doctor is red (`_restart`), back.sh puts it back (spec 275) or `rudnik update --back` puts it
back (spec 314), and `_newest` never picks a rejected tag again. A tag rejected by a fault that says nothing of the
release (a seat, a network, a busy box) stays out for good: the owner has to find the state folder and delete its line by
hand, and a tag rejected at its switch also keeps its `<tag>/proved` marker, so deleting the line alone sends it straight
to the switch without a new proof.

After this spec `rudnik update --again <tag>` does it. The verb's flags are parsed in the plug-in's own `main` (not in
rudnik/cli.py or rudnik/verbs/): `main` takes `["--again", <tag>]` (exactly two arguments) to the new `_again(tag)`;
any other arguments are refused as today, the usage line now `usage: rudnik update [--one | --back | --again <tag>], got
'<args>'`. `_again`:
- A tag that is not a release tag (`RELEASE.fullmatch`, `v<n>.<n>.<n>`, so `0.2.0`, `v0.2`, `v0.2.0-rc1` and `../x`
  fail) is refused through `cli.Refused`: one line `rudnik: --again takes a release tag such as v0.2.13, got '<tag>'`,
  exit 2, nothing read or written.
- With no `rejected` file it prints `update: <tag> is not rejected` and exits 0.
- Otherwise it takes the update lock as a pass does (`<state>/update/lock`, `fcntl.flock` non-blocking); held by another
  pass it prints `update: another pass is running` and exits 2. Under the lock it reads `rejected`, drops every line whose
  stripped text is the tag (a tag rejected twice has two lines; both go) and keeps every other line byte for byte, its
  newline or lack of one included. When no line was dropped it prints `update: <tag> is not rejected` and exits 0, the
  file unwritten. Else it first deletes `<state>/update/<tag>/proved` if there is one, then writes the kept lines back
  with `conf.write_atomic` (keeping the file's mode), and prints `update: <tag> taken out of rejected; the next pass
  proves it again`, exit 0. The order is the point: an unlink that fails, or a stop between the two, leaves the tag still
  rejected (and a second `--again` finishes the job), never out of rejected with its old proof, which the loop's next
  idle pass would switch without proving it again.
- It needs no checkout and no uv, does not touch `<state>/update/stamp` (so the loop's next hourly pass is not put off)
  and logs nothing to log.jsonl.

The next pass (`rudnik update` by hand or the loop's) then sees the tag as never rejected: `_newest` may pick it and,
with no `proved` marker, `_prove` proves it again (doctor and the release's own tests); a red proof rejects it again as
before. README.md's `plugins/update` row gains one sentence naming `--again`.

The change is under plugins/, which tests/test_module_budget.py does not count: no grant.

The change is exactly the diff below (tried on rudnik-core 3c11e697, and with the marker deleted before the rewrite on
b2c8c962, where the plug-in and the test file are unchanged since: tests/test_update_byhand_back.py's new
`test_by_hand_again_takes_a_rejected_tag_out_and_the_next_pass_proves_it` fails at the base with `AssertionError: rudnik:
usage: rudnik update [--one | --back], got '--again 0.2.0'` and passes with the change; tests/test_update_*.py,
tests/test_plugins.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass; ruff check and
format clean).

## Acceptance
- [x] tests/test_update_byhand_back.py's `test_by_hand_again_takes_a_rejected_tag_out_and_the_next_pass_proves_it`, on
  tests/test_update_release.py's `Box`: a pass with a red doctor rejects v0.2.0; `rejected` is then `v0.1.5`, `v0.2.0`,
  `v0.0.3  ` (trailing blanks) and v0.2.0 has a `proved` marker. `--again 0.2.0` exits 2 with `rudnik: --again takes a
  release tag such as v0.2.13, got '0.2.0'`; `--again v0.2.9` exits 0 with `update: v0.2.9 is not rejected`; the file is
  byte for byte unchanged by both. `--again v0.2.0` exits 0 with `update: v0.2.0 taken out of rejected; the next pass
  proves it again`, leaves exactly `v0.1.5\nv0.0.3  \n`, deletes v0.2.0's `proved`, leaves `stamp`'s mtime and
  log.jsonl as they were; a second `--again v0.2.0` says it is not rejected. The next pass, doctor green, runs the doctor
  once more and says `update: v0.2.0 proved; the loop switches it`. It fails at the base.
- [x] tests/test_update_*.py, tests/test_plugins.py, tests/test_module_budget.py, tests/test_privacy*.py and
  tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: `rudnik update --again <tag>` typed by the owner; `<state>/update/rejected` as the plug-in and back.sh write it
  (one tag and a newline per line), possibly edited by hand.

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_byhand_back.py
- README.md

## Depends on

## Out of scope
- The loop taking a tag out of rejected by itself: a tag leaves rejected only by hand (spec 345 keeps seat-only misses
  from rejecting at all).
- `--again` for more than one tag at once, or for every rejected tag.
- Logging the un-rejection to log.jsonl or the board's card.
- Putting the release back or switching to it: `--again` only makes the tag a candidate; the next pass decides.

## Exactly
```diff
diff --git i/README.md w/README.md
index d0a90a9f..2f5f1816 100644
--- i/README.md
+++ w/README.md
@@ -119,7 +119,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
 | `plugins/settings` | Opt-in: your `~/.claude` (CLAUDE.md, settings.json, skills, agents, commands; never a login) kept the same on each of your boxes from a git repository you name; a line that looks like a token stops it. | `[settings] repo`: `repo = "<git url>"` under `[settings]` in `config.toml`. |
-| `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. `rudnik update --back` puts back the release this box last switched from. | none |
+| `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. `rudnik update --back` puts back the release this box last switched from. `rudnik update --again <tag>` takes a tag out of this box's rejected ones, so the next pass proves it again. | none |
 | `plugins/workers` | A gate's tests are spread over idle boxes; with reach, a gate runs only the units a branch's files reach by imports and named files (a change it cannot follow runs them all) and the night's whole check finds the rest. | `[workers] units`: `units = "<glob>"` and `[workers] parts`: `parts = 4` and `[workers] reach`: `reach = true`, under `[workers]` in `.rudnik.toml`. |
 ```sh
 uv tool install --force . --with ./plugins/board --with ./plugins/night   # the kit with two plug-ins
diff --git i/plugins/update/rudnik_update/__init__.py w/plugins/update/rudnik_update/__init__.py
index e4157dc9..4d5f62a5 100644
--- i/plugins/update/rudnik_update/__init__.py
+++ w/plugins/update/rudnik_update/__init__.py
@@ -7,6 +7,7 @@ from, for a switched kit that started and then misbehaved (spec 314). Each of th
 rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316). A release is
 proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341). A switched kit whose loop
 faults soon after the switch is put back by the loop itself (spec 342).
+`rudnik update --again <tag>` takes a rejected tag out of rejected, so the next pass proves it again (spec 349).
 """
 
 import fcntl
@@ -72,9 +73,11 @@ class NotYet(Exception):
 
 
 def main(args: list[str]) -> int:
+    if args[:1] == ["--again"] and len(args) == 2:
+        return _again(args[1])
     if args not in ([], ["--one"], ["--back"]):
         raise cli.Refused(
-            f"usage: rudnik update [--one | --back], got {' '.join(args)!r}"
+            f"usage: rudnik update [--one | --back | --again <tag>], got {' '.join(args)!r}"
         )
     if args == ["--back"]:
         return _guarded(in_loop=False, back=True)
@@ -123,6 +126,32 @@ def _guarded(in_loop: bool, switch: bool = False, back: bool = False) -> int:
     return 0
 
 
+def _again(tag: str) -> int:
+    """Spec 349: tag's proved marker deleted first, then its lines taken out of <state>/update/rejected (the others kept
+    as they were): a stop between the two leaves it rejected, never eligible on its old proof. Under the lock, unstamped."""
+    if not RELEASE.fullmatch(tag):
+        raise cli.Refused(f"--again takes a release tag such as v0.2.13, got {tag!r}")
+    path = _folder() / "rejected"
+    if not path.is_file():
+        print(f"update: {tag} is not rejected")
+        return 0
+    with open(_folder() / "lock", "a", encoding="utf-8") as lock:
+        try:
+            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
+        except BlockingIOError:
+            print("update: another pass is running")
+            return cli.EXIT_REFUSED
+        lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
+        kept = [line for line in lines if line.strip() != tag]
+        if len(kept) == len(lines):
+            print(f"update: {tag} is not rejected")
+            return 0
+        (_folder() / tag / "proved").unlink(missing_ok=True)
+        conf.write_atomic(path, "".join(kept), path.stat().st_mode & 0o777)
+    print(f"update: {tag} taken out of rejected; the next pass proves it again")
+    return 0
+
+
 def _folder() -> Path:
     """<state>/update by its absolute path: git and uv run it from other folders."""
     return conf.state_dir().resolve() / "update"
diff --git i/tests/test_update_byhand_back.py w/tests/test_update_byhand_back.py
index c787eac0..5223e5e0 100644
--- i/tests/test_update_byhand_back.py
+++ w/tests/test_update_byhand_back.py
@@ -1,4 +1,5 @@
-"""A switched kit that started and then misbehaves is put back by hand: `rudnik update --back` (spec 314).
+"""A switched kit that started and then misbehaves is put back by hand: `rudnik update --back` (spec 314). A rejected tag
+is taken out of rejected by hand: `rudnik update --again <tag>` (spec 349).
 
 The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's switch is
 the plug-in's `update` tick in a process whose sys.argv is `rudnik run`, os.execv stubbed as in tests/test_update_back.py. The
@@ -19,6 +20,7 @@ if str(HERE) not in sys.path:
 from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
     EXTRA,
     PROVED,
+    RED_LINE,
     Box,
     mentioned,
 )
@@ -142,3 +144,62 @@ def test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_run
     assert code == 2 and NOTHING in said, said
     assert len(stand.uv_calls()) == calls and box.rejected() == ["v0.2.0"], said
     assert len(path.read_text(encoding="utf-8").splitlines()) == lines + 1
+
+
+def test_by_hand_again_takes_a_rejected_tag_out_and_the_next_pass_proves_it(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    box = Box(tmp_path, monkeypatch)
+    stand = box.stand
+
+    def again(tag: str) -> tuple[int, str]:
+        """`rudnik update --again <tag>` by hand: its exit and what it printed."""
+        _ = capsys.readouterr()
+        with box.use():
+            code = cli.main(["update", "--again", tag])
+        said = capsys.readouterr()
+        return code, said.out + said.err
+
+    # A red proof rejects v0.2.0; the file also holds other tags, one with trailing blanks, and v0.2.0 a proved marker as a
+    # tag rejected at its switch or put back keeps.
+    stand.doctor("red")
+    code, said = box.update(capsys)
+    assert code == 0 and f"update: v0.2.0 rejected: {RED_LINE}" in said, said
+    path = box.updates / "rejected"
+    rest = b"v0.1.5\nv0.0.3  \n"
+    _ = path.write_bytes(b"v0.1.5\n" + path.read_bytes() + b"v0.0.3  \n")
+    _ = (box.updates / "v0.2.0" / "proved").write_text("tests\n", encoding="utf-8")
+    stamp, lines = (box.updates / "stamp").stat().st_mtime_ns, len(box.log())
+
+    # A tag that is not a release tag is refused on one line; one not rejected is said so. Neither changes the file.
+    code, said = again("0.2.0")
+    assert (
+        code == 2
+        and "rudnik: --again takes a release tag such as v0.2.13, got '0.2.0'" in said
+    ), said
+    code, said = again("v0.2.9")
+    assert code == 0 and "update: v0.2.9 is not rejected" in said, said
+    assert path.read_bytes() == b"v0.1.5\nv0.2.0\nv0.0.3  \n", path.read_bytes()
+
+    # v0.2.0's line alone is taken out, its proved marker deleted; nothing is logged or stamped, and a second time it is not rejected.
+    code, said = again("v0.2.0")
+    assert (
+        code == 0
+        and "update: v0.2.0 taken out of rejected; the next pass proves it again"
+        in said
+    ), said
+    assert path.read_bytes() == rest, path.read_bytes()
+    assert not (box.updates / "v0.2.0" / "proved").exists()
+    assert (box.updates / "stamp").stat().st_mtime_ns == stamp and len(
+        box.log()
+    ) == lines
+    code, said = again("v0.2.0")
+    assert code == 0 and "update: v0.2.0 is not rejected" in said, said
+
+    # The next pass proves v0.2.0 again through its doctor and tests, and it is proved.
+    stand.doctor("green")
+    runs = len(stand.doctor_runs())
+    code, said = box.update(capsys)
+    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
+    assert len(stand.doctor_runs()) == runs + 1 and path.read_bytes() == rest
+    assert (box.updates / "v0.2.0" / "proved").is_file()
```
