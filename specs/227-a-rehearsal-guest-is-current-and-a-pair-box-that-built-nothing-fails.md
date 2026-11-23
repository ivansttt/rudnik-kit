# A rehearsal's guest is brought up to date before its session, and a pair box that built nothing fails

## What
21 Nov 2026, the pair rehearsal on two Arch VMs (`tools/rehearse.py --pair`). Arch's "latest" cloud image ran kernel 7.3.4 while
the mirror held 7.3.5. The README's `pacman -Syu` replaced the running kernel's modules, podman's bridge network could not load,
and both sessions stopped to ask for a reboot. A box a person keeps runs the kernel its packages hold. Only the cloud image lags,
so the rehearsal brings its guest up to date before the session, as cloud-init would on a kept box. Spec 226 has doctor name the
reboot for real users.

The same run marked arch-2 `PASS` although it never added the remote or built anything. Only the pair row failed, because spec
174 judges a pair's landings together and a pair system was never judged alone. Each system's report also printed "The plan line
was cut into: no spec found", which a pair system never cuts.

In tools/rehearse.py, tools/rehearse_vm.py and tools/rehearse_judge.py:
- A step `_current(vm, until)` runs in `_rehearse` between `_space` and `_prepare`, inside the setup deadline. It lives in
  tools/rehearse.py (tools/rehearse_vm.py is at 385 lines and stays at or under the 400-line cap of tests/test_module_budget.py).
  It runs the guest's own upgrade, `UPGRADE[<system>]`: `sudo apt-get update -q && sudo DEBIAN_FRONTEND=noninteractive apt-get
  -yq upgrade`, `sudo dnf -yq upgrade`, `sudo pacman -Syu --noconfirm`. Then, when `test -d /usr/lib/modules/$(uname -r)` fails
  in the guest, it reboots the guest:
  - before the reboot it reads the guest's `cat /proc/sys/kernel/random/boot_id`;
  - it runs `sudo systemctl reboot` (the SSH drop is not an error);
  - it then asks `cat /proc/sys/kernel/random/boot_id` every `SSH_RETRY_SECONDS` until the guest answers with a boot id other
    than the one read before. An answer with the old boot id (the old SSH server still up) or no answer counts as not yet back;
  - only then it runs `_ready(vm, until)` again, so the `cloud-init status --wait` is the new boot's.
  An upgrade that exits non-zero, or a guest that does not answer with a new boot id within the setup deadline, is a `Setup`
  error that names the step (`the guest's upgrade ...` / `the guest did not come back from its reboot ...`).
- In `_judge_landing`'s pair branch (`system.task`), a system whose ledger holds no record of kind `take` gets the reason `this
  box took nothing from the shared remote`.
- The report prints the "plan line was cut into" row only for a system without a task.
- tests/test_module_budget.py's tools/ sum bar moves from 1867 to 1897, with the comment line `# Spec 227's guest upgrade and
  pair verdict grow tools/ by +30 at most: 1867 + 30.` The 400-line cap per module stays as it is.

## Acceptance
- [x] `test_rehearse_uses_only_the_readme_on_three_fresh_systems` (tests/test_rehearse.py) is extended. The stand-in guest
  answers each system's `UPGRADE` command and `cat /proc/sys/kernel/random/boot_id`, whose answer changes at `systemctl reboot`.
  For the Arch guest, a world flag makes the upgrade remove the running kernel's modules folder, so the test of
  `/usr/lib/modules/$(uname -r)` fails until a reboot, and the stand-in answers the old boot id once more after the reboot. In
  the passing three-system walk, the stand-in's log shows each system's upgrade before its session, and only the Arch guest gets
  a `systemctl reboot`, then a boot id read that answers the new id, then a second `cloud-init status` wait, all before the
  bootstrap; no `cloud-init status` wait falls between the reboot and the new boot id. An upgrade the stand-in fails makes that
  system's report say `setup:` and name the upgrade.
- [x] Same walk, spec 174's `both` pair case: the box that took nothing has `Verdict: FAIL` and the reason `this box took nothing
  from the shared remote`. In the `pass` case both systems have `Verdict: PASS`, and no pair system's section holds `The plan line
  was cut into`.
- [x] tests/test_rehearse.py, tests/test_rehearse_plea_judged.py and tests/test_module_budget.py pass.

## Files
- tools/rehearse.py
- tools/rehearse_vm.py
- tools/rehearse_judge.py
- tests/test_rehearse.py
- tests/test_module_budget.py

## Depends on
-

## Size
about +30 lines in tools/ (tools/ is outside the rudnik/ budget; its own sum bar in tests/test_module_budget.py moves +30 to
1897 with this spec), about +45 in the walk's stand-in and asserts, +2 in tests/test_module_budget.py.

## Out of scope
- doctor's kernel check and the README line: spec 226.
- Answering a session that asks to reboot: with the guest up to date, an honest README never needs one mid-session.
- The init/config.toml wording for a metered seat set in both files: init already marks the line `(config.toml)`.
- Shrinking other tools/ modules to make room.
