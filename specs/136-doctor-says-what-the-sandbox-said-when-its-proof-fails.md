# Doctor says what the sandbox said when its proof fails, and that a timeout is one

## Size: ~10 lines
Bounded growth: rudnik/verbs/doctor.py grows by at most 6 lines; nothing else in the core changes. Main already holds the line this
spec asks for (b5d5f18, then spec 139's retry on top of it), so the build may well change no code at all.

## What
Owner, 17 Nov 2026, on publishing rudnik-core: "just goooo", and the code "tight robust nonslop ... like written by an
extremely capable principal engineer". The README promises that `rudnik doctor` "proves the box can build and land".

17 Nov 2026 rehearsal (origin/main 28c497d), on fresh Ubuntu 24.04 (podman 4.9.3, rootless, cgroup v2, netavark) and
Fedora 43: right after doctor built `rudnik:555e6b87798e`, both said `MISS sandbox: `true` in a gate sandbox exited 124`
and nothing else. Neither session could find out why. Ubuntu's ran `podman run --rm rudnik:555e6b87798e true` (exit 0),
then with `--network none` and with `--cap-drop ALL --security-opt no-new-privileges --pids-limit 256` (both exit 0), and
ended "I haven't found the cause"; Fedora's ended "I haven't diagnosed it". The line doctor runs differs from those by
`--userns=keep-id`, `--memory`, `--cpus`, the `--mount ...,relabel=shared` of the tree and `--interactive`. Nobody knew which
one hung, because doctor's `_sandbox` read only the exit code and deleted `sandbox.log` along with its temporary
folder. 124 is `sandbox.TIMED_OUT`: the container did not finish in `PROOF_SECONDS`, which the line did not say.
A runtime that refuses outright is already named in its own words (`sandbox.Cannot`, "could not run ..."); every other
failure was a bare number.

After this, `_sandbox` reads the log before its folder goes, and a failed proof says:
- on 124: "`true` in a gate sandbox did not finish in <PROOF_SECONDS, `%g`> s<retry>: <the log's last line>";
- on any other non-zero exit: "`true` in a gate sandbox exited <code><retry>: <the log's last line>".
`<retry>` is spec 139's `RETRIED` clause (" on a second run (its first start took over <PROOF_SECONDS> s)"). It is there
only when the first run timed out and the proof ran again, and it is how the line names both runs. 139's wording and its
locked walk `test_doctor_waits_out_a_cold_first_sandbox_and_names_both_runs_of_one_that_fails` stay exactly as they are on main.
The last line is doctor's own `_last_line`: blank lines are skipped, and an empty log gives "(said nothing)". A passing proof
(including 139's "...: a cold podman") and the `Cannot` path are unchanged.

## Acceptance
- [x] Test first: extend `tests/test_doctor.py::test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot`
  with two runs of its fake podman. In the first, `run` prints `kit-podman: copying the image's layers` and then sleeps past
  `doctor.PROOF_SECONDS` (monkeypatched to 2). The `sandbox` line is `MISS` and holds `did not finish in 2 s` and that
  printed line, and doctor's last line holds the same text. In the second, `run` prints `kit-podman: no cgroup cpu here` and
  exits 3. The line holds `exited 3` and the printed line. On the code before b5d5f18, neither line holds the printed words (the
  test fails).
- [ ] `pytest tests/test_doctor.py tests/test_doctor_misses.py` passes, including 139's
  `test_doctor_waits_out_a_cold_first_sandbox_and_names_both_runs_of_one_that_fails` unchanged.
- [ ] **you:** after 142 lands, the next rehearsal: when doctor's sandbox line on Ubuntu or Fedora still misses, does it
  name the cause, and is that cause a spec of its own?

## Files
- rudnik/verbs/doctor.py
- tests/test_doctor.py

## Depends on
-

## Out of scope
The hang's cause in a fresh VM (spec 142: podman's one-time re-owned image copy under `--userns=keep-id`, which is silent,
so this line can only say "(said nothing)" for it); spec 139's retry and its wording; `PROOF_SECONDS`; the sandbox line
itself (rudnik/sandbox.py, specs 129 and 130).

## Owner
- 2026-11-17: the look was wrong. Recorded by the owner's session: rehearsal of 17 Nov on 97ab9cb (139 in): Ubuntu and Fedora doctor say 'did not finish in 120 s on a second run (its first start took over 120 s): (said nothing)', no cause named; minutes later the sandbox exits 0. Cause (likely): podman --userns=keep-id's one-time re-owned image copy on a podman without idmapped mounts. Its fix is spec 142.
