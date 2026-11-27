# The suite passes on a host with SELinux on

## What
On a stock Fedora 43 VM (SELinux enforcing), the README's Developing lines (`uv sync --group dev`, `uv run just check`) fail.
Run without `-x` on main 4a4e966b, the suite gives 11 failed, 480 passed. Ten failures are the suite's own fault: each walk's box
is a fake one, with stand-in binaries on its PATH, but `rudnik.mounts._label_for_containers` reads the host's real selinuxfs
(`mounts.SELINUX_FS`, `/sys/fs/selinux`), finds `enforce`, and then:
- 9 walks fail on `SELinux is on and no chcon is on PATH to label it for the container`, because the walk's PATH holds no chcon:
  test_doctor.py's `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot`,
  `test_a_seats_proof_goes_through_the_door_like_every_call`, `test_doctor_runs_the_sandbox_proof_once_more_when_its_first_start_is_cold`,
  `test_doctor_waits_out_a_cold_first_sandbox_and_names_both_runs_of_one_that_fails` and
  `test_doctor_prepares_the_image_for_the_user_once_per_image_id`; test_gemini_seat.py's
  `test_a_gemini_login_is_the_second_family_that_reviews_claudes_branch`; test_image.py's
  `test_the_image_text_follows_the_seats_and_is_built_once`, `test_a_node_project_runs_the_node_it_asks_for` and
  `test_a_step_builds_its_projects_image_from_the_main_it_fetched`.
- test_tree.py's `test_a_tree_the_host_may_not_search_is_a_refusal_in_take_log_not_a_crash` fails on the host's real chcon:
  `chcon: cannot read directory ...: Permission denied` on the tree the walk made unsearchable.
The eleventh, test_privacy_specs.py's `test_the_specs_name_no_box_of_ours`, was spec 298's text naming a box; the commit that
adds this spec rewords those two lines, so it passes on every host.

The product is right: on an SELinux box a mount's folder must get the container type, and `just real` (the real path in real
containers) passes on Fedora 43. The units simulate a box and must not read the host's SELinux, the way they already do not read
its cgroup (`_doctor_verb.CGROUP`) or devices (`mounts.DEVICE_ROOT`).

After this change, tests/conftest.py has an autouse fixture `_no_host_selinux`: for every walk outside `tests/real`, it sets
`rudnik.mounts.SELINUX_FS` to `Path(os.devnull) / "selinux"`, a path under which no `enforce` can exist. test_sandbox.py's
SELinux stand-in (spec 87) still sets its own selinuxfs inside its walk, so its SELinux cases are unchanged. `tests/real` keeps
the host's real selinuxfs. A new walk, tests/test_selinux_walks.py, proves the probe reads no host selinuxfs, and that a folder
is left alone with no chcon on PATH.

Apply exactly this diff (paths from the repository root, against main 4a4e966b; it carries no index lines, so apply it by content):
```diff
diff --git a/tests/conftest.py b/tests/conftest.py
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -4,6 +4,7 @@ needs another number states it in its justfile's check recipe. No plugin: a hook
 
 import os
 import sysconfig
+from pathlib import Path
 
 import pytest
 
@@ -16,6 +17,17 @@ os.environ["RUDNIK_PLUGINS_SKIP"] = os.pathsep.join(
 )
 
 BOUND = float(os.environ.get("FLEET_UNIT_SECONDS", "60"))
+REAL = Path(__file__).resolve().parent / "real"
+
+
+@pytest.fixture(autouse=True)
+def _no_host_selinux(
+    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    """A walk's box has SELinux off unless the walk turns it on (test_sandbox's stand-in): on a host where it is on, mounts
+    would label each walk's folders with the host's chcon, which a walk's own PATH lacks. tests/real labels for real."""
+    if REAL not in Path(request.node.path).resolve().parents:
+        monkeypatch.setattr("rudnik.mounts.SELINUX_FS", Path(os.devnull) / "selinux")
 
 
 @pytest.hookimpl(hookwrapper=True)
diff --git a/tests/test_selinux_walks.py b/tests/test_selinux_walks.py
new file mode 100644
--- /dev/null
+++ b/tests/test_selinux_walks.py
@@ -0,0 +1,23 @@
+"""Spec 302: a walk's box has SELinux off unless the walk turns it on (tests/conftest.py's _no_host_selinux), so a host with
+SELinux on, such as a stock Fedora, runs the units as any other host does; tests/real labels its folders for real."""
+
+from pathlib import Path
+
+import pytest
+
+from rudnik import mounts
+
+
+def test_a_walk_labels_nothing_whatever_the_hosts_selinux(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    # The probe reads a folder no host has, never the host's selinuxfs.
+    assert mounts.SELINUX_FS != Path("/sys/fs/selinux"), mounts.SELINUX_FS
+    assert not (mounts.SELINUX_FS / "enforce").exists(), mounts.SELINUX_FS
+    # A walk's PATH holds its own stand-ins and no chcon: its folder is left as it is, not refused for want of a label.
+    bare = tmp_path / "bin"
+    bare.mkdir()
+    monkeypatch.setenv("PATH", str(bare))
+    tree = tmp_path / "tree"
+    tree.mkdir()
+    mounts._label_for_containers(tree)  # pyright: ignore[reportPrivateUsage]
```

## Acceptance
- [x] `uv run pytest tests/test_selinux_walks.py tests/test_sandbox.py` passes. `test_a_walk_labels_nothing_whatever_the_hosts_selinux`
      fails with main's tests/conftest.py (`mounts.SELINUX_FS` is `/sys/fs/selinux`).
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial: on a fresh Fedora 43 VM with SELinux enforcing, the whole suite went from 11 failed to 493 passed (and `uv run just check` green) with this
      change, spec 298's reworded lines, and specs 301, 303 and 304 beside it; in localhost/agent-base:pinned, 493 passed.)

## Inputs
- what: the units' view of the host's SELinux
- from: the tree (`rudnik/mounts.py` `SELINUX_FS`, `_label_for_containers`)

## Files
- tests/conftest.py
- tests/test_selinux_walks.py

## Depends on
-

## Size
Tests +35 (the fixture and the new walk). No code.

## Out of scope
- On a real SELinux box, a builder that strips search permission from its own tree makes the gate's take stop on
  `chcon could not label it` rather than log a refused out.bundle (test_tree's case above, seen on the real chcon). That is the
  product's behaviour on such a box, named and not a crash; a spec of its own if it should be a refusal.
- `just real`, which already passes on Fedora 43.
