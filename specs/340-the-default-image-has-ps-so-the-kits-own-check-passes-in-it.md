# 340 — the default image has ps, so the kit's own check passes in it

## What
The default sandbox image (rudnik/image.py `DISTRIBUTION`, built by `image.ensure()` from `debian:stable-slim`) installs
git, curl, ca-certificates, python3, python3-venv, python3-pip, just, nodejs and npm. It has no `ps`: debian:stable-slim
ships without procps. The kit's loop lists its children with `ps -A -ww -o ...` (rudnik/children.py `_ps`), and the kit's
own tests walk the loop, so rudnik-core's `just check` is red when it runs in that image. A project whose check walks a
process listing, rudnik-core first among them, cannot be gated in the image the kit gives it by default.

It was tried in the real default image, built by `image.ensure()` with podman (the text `image.containerfile({})`, no
seat CLI), and run with `sandbox.run`: first `python3 -m pip install -q -e . pytest pytest-xdist ruff` in a "setup" sandbox
with the network and /deps, then `sh -c "just check"` in a "gate" sandbox (`--userns=keep-id`, so the box's own user;
`--network none`; `--cap-drop ALL`; the gate's memory and cpus limits; the tree at /work and /deps mounted). The setup
exited 0; `just check` stopped red (`-x`: 7 failed, 155 passed). Run whole (without `-x`), 34 of 506 failed, every one on
`FileNotFoundError: 'ps'` (`rudnik.children.Cannot: ps -A -o pid=,stat=,lstart=,args=`, or a walk's tick saying `no
feature is touched: ps -A -o ...`): the walks of tests/test_loop.py, test_loop_in_process.py, test_known.py, test_beat.py,
test_gpu.py, test_hand.py, test_report.py, test_plan_tick.py, test_unfinished_stops.py, test_confirm.py, test_creds.py,
test_waits.py, test_workers.py, test_workers_spread.py, test_workers_parts.py, test_note.py, test_red_judge.py,
test_remove.py, test_spec_read.py, test_ledger_contract.py, test_stops.py, test_stop_by_hand.py, test_withdraw.py and
test_split.py. Nothing failed on the user, the home or the missing network.

After this spec `DISTRIBUTION` installs `procps` too, after `npm`. In the image built from that text the same whole run
passed, 506 of 506, and `just check` itself passed 2 of 4 runs (see Out of scope for the other two). The image's text
changes, so its tag does: the next `rudnik doctor` (its image step, `image.ensure()`, spec 142) builds the new image.

The change adds 1 line under rudnik/, granted by
`tests/grants/340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it.txt`.

The change is exactly the diff below (tried on rudnik-core 26f51fe4: tests/test_image.py's
`test_the_image_text_follows_the_seats_and_is_built_once` fails at the base with `AssertionError: ('\\bprocps\\b', 'FROM
debian:stable-slim ...` and passes with the change; tests/test_image.py, test_image_edges.py, test_module_budget.py,
test_privacy*.py and test_spec*.py pass; ruff check and format clean; `tools/privacy.py` clean on the files the diff
touches).

## Acceptance
- [x] tests/test_image.py's `test_the_image_text_follows_the_seats_and_is_built_once` passes with its word list grown by
  `\bprocps\b`: the default image's text (`image.containerfile(found)`, `FROM debian:stable-slim`) installs procps
  beside python3, venv, just and npm. It fails at the base.
- [x] tests/test_image.py (its Node walk still finds `nodejs npm` before `latest-v22.x`), tests/test_image_edges.py,
  tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the default image's text as `image.containerfile` makes it and `rudnik image` prints it, in tests/test_image.py's
  `box` (the kit's home with a fake podman).

## Files
- rudnik/image.py
- tests/test_image.py
- tests/grants/340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it.txt

## Depends on

## Out of scope
- The gate's cpu share. The gate sandbox is given `--cpus` of half the box's cores (rudnik/detect.py `limits`), and
  `just check` starts half the affinity set as workers (16 on a 32-core box): as many workers as the quota has cpus, each
  walk's loop and its children sharing one. With procps, 2 of 4 runs of `just check` in the gate sandbox (on a box busy
  with other work) stopped red on units over the 60 s bound (tests/test_loop.py's two walks, test_hand.py's retry with a
  note, test_lock.py's tests-first walk: 61 to 88 s, 20 to 30 s on their own) or on a walk's deadline
  (test_red_judge.py); one stopped on tests/test_board.py's `test_logs_follow_keeps_a_character_split_across_reads_whole`,
  which passed 3 of 3 runs on its own. With `PYTEST_XDIST_AUTO_NUM_WORKERS=8` (half the quota) it passed 2 of 2; on the
  box itself, 16 workers on 32 cores passed. A follow-up makes the justfile's check count the cgroup's cpu quota
  (/sys/fs/cgroup/cpu.max) with the affinity set, half the smaller, with tests/test_real_recipes.py's workers walk.
- A seat's CLI in the image: the image was tried without one (`image.containerfile({})`); a seat's line installs an npm
  package and changes no tool the check runs.
- A release proof that runs rudnik-core's check in the default image, and a project file naming rudnik-core's setup and
  check: neither is on main; this spec only makes the image able to pass that check.
- Giving rudnik-core an image of its own.

## Exactly
```diff
diff --git i/rudnik/image.py w/rudnik/image.py
index 720b407b..ad42a234 100644
--- i/rudnik/image.py
+++ w/rudnik/image.py
@@ -16,9 +16,10 @@ from pathlib import Path
 from rudnik import cli, conf, sandbox, seats
 
 BASE = sandbox.DEFAULT_BASE
+# procps is `ps`, which the loop's child listing runs (rudnik/children.py), so the kit's own check passes here (spec 340).
 DISTRIBUTION = (
     "RUN apt-get update && apt-get install -y --no-install-recommends"
-    " git curl ca-certificates python3 python3-venv python3-pip just nodejs npm"
+    " git curl ca-certificates python3 python3-venv python3-pip just nodejs npm procps"
     " && rm -rf /var/lib/apt/lists/*"
 )
 # A project's Node (spec 276): the newest release of its major from nodejs.org, its sum checked, ahead of Debian's on PATH.
diff --git i/tests/grants/340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it.txt w/tests/grants/340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it.txt
new file mode 100644
index 00000000..de8a6c3d
--- /dev/null
+++ w/tests/grants/340-the-default-image-has-ps-so-the-kits-own-check-passes-in-it.txt
@@ -0,0 +1 @@
+rudnik +1 the default image installs procps, the ps the loop runs
diff --git i/tests/test_image.py w/tests/test_image.py
index 5b58d094..9b5fce7b 100644
--- i/tests/test_image.py
+++ w/tests/test_image.py
@@ -256,7 +256,8 @@ def test_the_image_text_follows_the_seats_and_is_built_once(
     # Ready claude and codex, and two key seats that run claude: one line a binary, sorted, at the host's version.
     text = image.containerfile(found)
     assert text.startswith("FROM debian:stable-slim"), text
-    for word in (r"\bpython3\b", r"\bvenv\b", r"\bjust\b", r"\bnpm\b"):
+    # procps brings `ps`, which the kit's own walks of the loop run (spec 340).
+    for word in (r"\bpython3\b", r"\bvenv\b", r"\bjust\b", r"\bnpm\b", r"\bprocps\b"):
         assert re.search(word, text), (word, text)
     assert text.count(CLAUDE_LINE) == 1, text
     assert text.count(CODEX_LINE) == 1, text
```
