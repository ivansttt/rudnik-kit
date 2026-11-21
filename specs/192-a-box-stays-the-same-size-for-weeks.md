# 192 — A box stays the same size for weeks

## What
20 Nov 2026: nothing ages out the logs, ledger.jsonl or the superseded sandbox images, so a box that works all day fills its disk. After this, a new tick module, `rudnik/ticks/tidy.py`, runs once a day per project and:
- deletes every `*.log` file under the project's state folder (`conf.state_dir() / <project>`, at any depth: cut.log, a stopped feature's work/step.log) whose mtime is older than 14 days, and empties (truncates to 0 bytes, never unlinks) one that is 14 days old or younger and past 50 MB, so a child still appending to it frees the disk too;
- drops from the project's ledger.jsonl every row whose `at` reads as an ISO-Z time older than 90 days;
- removes the sandbox images no longer recorded: every image the runtime lists as `rudnik:<hex>` or `localhost/rudnik:<hex>` that is neither found.toml's `image` nor any `images.<project>`. The runtime's own client in rudnik/sweep.py (`_ask`) asks the runtime; nothing of it is copied.

Once a day: the module keeps the time of its last tidy in the file `tidy` in the project's state folder; a tick runs the tidy when that file is missing or holds a time 24 hours or more before now, and writes the new time after the tidy, so two ticks in one day tidy once.

The ledger rewrite keeps every line it does not drop byte for byte, in order: a line that is not a JSON object, has no `at`, or has an `at` that does not read as an ISO-Z time is kept, and a torn last line is kept as it is. The rewrite is a new file renamed over ledger.jsonl under `conf.locked` on the ledger's path (the lock `feature.log` appends under), and is skipped when no row drops.

Images: the listing is one `<runtime> images --format {{.Repository}}:{{.Tag}}` call, the runtime `sandbox.machine_runtime` names; the removal is one `<runtime> rmi` call naming the unrecorded images, made only when there is one. An image a container still uses fails to go and is kept; an `rmi` that exits non-zero is one line said through `take.say`, never a raise. No runtime (machine_runtime refuses, or the runtime is not on PATH) skips the images, and logs and ledger are still tidied. A failure in the tidy is the module's own line, as every tick module's is (loop._extensions); the stamp is written only after a tidy that ran to its end.

## Acceptance
- [x] Test first: extend `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching` in `tests/test_loop.py`. After the landing, the walk writes into the project's state folder a log with mtime 15 days ago, a fresh log, a log of 51 MB, and appends to ledger.jsonl a row whose `at` is 91 days ago, a fresh row and a line that is not JSON; it puts first on PATH a fake `podman` (found.toml's machine runtime) that appends its argv to a file and lists `localhost/rudnik:aaaaaaaaaaaa` plus the walk's recorded image, then runs two ticks. After them the aged log and the aged row are gone, the fresh log, the fresh row and the non-JSON line stay, the 51 MB log is 0 bytes, the fake runtime was asked for its images once and `rmi` named `localhost/rudnik:aaaaaaaaaaaa` alone, once. On the kit as it is, all stay and the fake runtime is never asked.
- [x] Bounded growth: `rudnik/` grows by no more than 60 lines (main today: 0 for this feature).

## Files
- rudnik/ticks/tidy.py
- tests/test_loop.py

## Depends on
-

## Size
Measured against main (20 Nov 2026): a tick module is ~10 lines of frame (rudnik/ticks/probe.py is 23 lines whole); logs ~10, ledger rewrite ~15, images ~15, the stamp ~6: ~55 lines in rudnik/. The walk's arrange (three logs, three ledger lines, a fake runtime script) and its asserts are ~35 lines.

## Out of scope
- A stopped order line whose landing is already on main becoming `landed`: the spec split off from this one, which depends on it.
- Ending containers and their leftovers: rudnik/sweep.py `_sweep`, unchanged here; its one `ps` per call (tests/test_sandbox_sweep_empty.py) stays.
- Dangling layers (`image prune`): a removed tag's layers go with it; a runtime-wide prune would touch images that are not the kit's.
- The kit-wide logs outside a project's state folder (image-build.log).
