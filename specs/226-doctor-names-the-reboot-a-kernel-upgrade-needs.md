# doctor names the reboot a kernel upgrade needs

## What
21 Nov 2026, the pair rehearsal on two fresh Arch VMs: the README's `sudo pacman -Syu ...` upgraded the kernel from 7.3.4 to 7.3.5.
pacman removed the running kernel's modules, so `bridge` and `veth` could not load. Every model call's podman network then failed
with `netavark: create bridge ... Operation not supported`, and doctor reported it as two failed seats (`seat-claude`,
`seat-deepseek`). Both sessions spent minutes running lsmod and modprobe before they found the cause. A box in this state needs one
thing, a reboot, and doctor should say so first, in one line.

In rudnik/verbs/doctor.py:
- A constant `MODULES = Path("/usr/lib/modules")`, with a comment saying why (this spec's rehearsal).
- A proof `_kernel()`. It fails when MODULES holds at least one folder and none of them is named `os.uname().release`. Its text is
  `kernel <release> is running but /usr/lib/modules holds only <names, sorted, comma-separated>: an upgrade replaced it; reboot,
  then rudnik doctor`. Otherwise it holds, with the text `kernel <release> has its modules`, also when MODULES is missing or empty
  (WSL, a container, a kernel built without modules).
- `_checks` yields `_proof("kernel", _kernel)` directly after `hosts` and before `found`, so a box missing found.toml still sees
  it. A failed kernel check does not stop the later checks.

In rudnik/verbs/report.py, `CHECKS` gains `"kernel"` directly after `"hosts"`, so `rudnik report` names the new check by its code
(not `other`): tests/test_report.py::test_a_report_tells_how_it_went_and_names_nobody asserts every doctor check's code is on a
report line, and it must keep passing unchanged.

In README.md, the Arch line (line 22) gains, after `(Arch's `python` provides `python3`)`: `; if it upgraded the kernel (rudnik
doctor says so), reboot before going on`.

## Acceptance
- [x] `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot` (tests/test_doctor.py) is extended.
  Its box sets `doctor.MODULES` to a tmp folder that holds one folder named `os.uname().release`, and the passing run's check
  lines include `kernel` as OK. Beside the walk's loop of misses (linger, subids, cgroup), and in the same style: the tmp folder
  then holds only `0.0.0-old`. `doctor --no-calls` exits 1, the `kernel` check is a MISS, and its FAIL line holds
  `0.0.0-old` and `reboot, then rudnik doctor`. The folder is put back and the walk goes on as before.
- [x] Same walk: with the tmp folder empty, the `kernel` check is OK.
- [x] rudnik/verbs/report.py's `CHECKS` holds `"kernel"` directly after `"hosts"`.
- [x] README.md's Arch install line holds `reboot before going on`.
- [x] tests/test_module_budget.py raises `RUDNIK_LINES_BEFORE_143` by the lines rudnik/ grows (at most 13), with the line
  `# doctor names the reboot a kernel upgrade needs (226): +<n>.` directly above it.
- [x] tests/test_doctor.py, tests/test_doctor_misses.py, tests/test_report.py and tests/test_module_budget.py pass.

## Files
- rudnik/verbs/doctor.py
- rudnik/verbs/report.py
- README.md
- tests/test_doctor.py
- tests/test_module_budget.py

## Depends on
219-a-joined-box-is-told-each-plug-ins-settings
# 219 takes the budget's last 20 lines and writes the grant line directly above RUDNIK_LINES_BEFORE_143; this one goes above it.

## Size
about +10 lines in doctor.py, +1 in report.py, +1 in README.md, about +12 in the walk.

## Out of scope
- Rebooting for the user: doctor names the fix, as every other check does.
- Changing tests/test_report.py: it already walks every doctor check; report.py's CHECKS is what keeps it green.
- The rehearsal's own guest preparation: spec 227.
