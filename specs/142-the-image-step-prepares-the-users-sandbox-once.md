# The image step prepares the user's sandbox once, so doctor's proof never meets a minutes-long first start

## What
Owner, 17 Nov 2026: rudnik-core goes to strangers from the README alone. The rehearsal of 17 Nov on 97ab9cb passed on Ubuntu 24.04,
Fedora 43 and Arch, but on Ubuntu and Fedora `rudnik doctor` said `FAIL sandbox: `true` in a gate sandbox did not finish in 120 s on a
second run (its first start took over 120 s): (said nothing)`, and minutes later `ok sandbox: ... exited 0`. The sandbox runs with
`--userns=keep-id` (`rudnik/sandbox.py`); a podman without idmapped mounts makes a re-owned copy of the image for the user on its first
such container, minutes for this image and silent. Arch's newer podman does not. Spec 139's retry within 120 s cannot outwait it.

- `doctor`'s image step (`_image` in `rudnik/verbs/doctor.py`), after `image.ensure()`, prepares the image once: it builds the gate
  sandbox's own line with `sandbox.command(["true"], tree, "gate")` in a scratch tree under the state dir and runs that line itself
  (subprocess, output to a log in the scratch folder, stdin closed, its process group killed if it is left) with a bound of
  `PREPARE_SECONDS = 1200.0`, not the proof's 120 s. It does not go through `sandbox.run`: the sandbox proof and spec 139's retry stay
  exactly as they are, and so do their locked tests (`test_doctor_runs_the_sandbox_proof_once_more_when_its_first_start_is_cold`,
  `test_doctor_waits_out_a_cold_first_sandbox_and_names_both_runs_of_one_that_fails`), whose stand-in `sandbox.run` sees the proof's
  starts alone. Those two tests are not edited.
- Before it runs, it says on stderr `image: preparing it for your user, once (minutes on some podman versions)`.
- What it records is the image's ID, not its name: the `Id` of `<runtime> image inspect <name>` (the JSON array podman and docker print;
  a helper `image.identity(name)` in `rudnik/image.py` beside `_has`), kept in found.toml as `prepared`. A doctor whose image's ID
  equals `prepared` prepares nothing. A rebuild under the same tag (the user removed the runtime's images; `image.ensure()` builds the
  deterministic tag again) has a new ID, so it is prepared again: a record by name could not tell.
- With no runtime (`sandbox = "none"`) there is nothing to prepare and nothing is recorded.
- A preparation that exits non-zero, that the runtime cannot start, or that passes 1200 s is the image check's MISS, saying which
  (`exited N` with the log's last line, or `did not finish in 1200 s`), and nothing is recorded; the sandbox proof does not run, as today
  after an image miss.
- The gate's growth bar moves to this spec, as spec 140 moved it: `tests/test_module_budget.py` still counts from 140's baseline
  (`RUDNIK_LINES_BEFORE_140 = 9937`, `<= 25`), and main already stands at 9962, so it leaves 142 no line. The constant becomes
  `RUDNIK_LINES_BEFORE_142 = 9962`, main's count (every file under `rudnik/`, as that test counts) when this spec was mended, its comment
  names 142, and the bar stays `<= 25`. Nothing else in that test changes.

## Acceptance
- [x] Test first: one new test in `tests/test_doctor.py`, through the fake podman. Extend `FAKE_PODMAN` with two things no existing
  test meets: `image inspect` reports an `Id` that changes each time a tag is built (a build count, not the fixed `"f" * 64`); and while
  a `run-first-sleeps` file exists, a `run` sleeps that many seconds and only then removes the file and runs on (a run killed in its
  sleep leaves the file, as a podman killed mid-copy leaves the copy undone). With `PROOF_SECONDS` 2 and `run-first-sleeps` 4: doctor
  says the preparing line, the image is ok, the sandbox is ok with no `cold` in it, PASS; calls.jsonl shows the preparing `run` before
  the proof's. A second doctor runs one container (the proof) and says no preparing line. After images.json is removed (doctor rebuilds
  the tag, a new ID) a third doctor prepares again. With `run-fails` on a box not yet prepared, the image check is the MISS naming the
  preparation. On the kit as it is the first doctor fails (both 2 s starts are killed in the sleep).
- [ ] The two spec-139 tests and `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot` pass unedited.
- [ ] Bounded growth: `rudnik/` grows by no more than 25 lines over 9962, its count on main when this spec was mended. The gate measures
  this in `tests/test_module_budget.py`, with the constant renamed `RUDNIK_LINES_BEFORE_142 = 9962`, its comment naming 142, and the bar
  `<= 25`. Nothing else in that test changes.
- [ ] you: after landing, the next rehearsal: does doctor say `ok sandbox` on Ubuntu and Fedora the first time it runs?

## Files
- rudnik/verbs/doctor.py
- rudnik/image.py
- tests/test_doctor.py
- tests/test_module_budget.py

## Size
~25 lines in rudnik/, ~60 in the test and the fake podman, 4 changed in tests/test_module_budget.py
