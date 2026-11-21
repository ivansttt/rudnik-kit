# 193 — Doctor proves a headless rootless box, and prints the one fix for each miss

## What
20 Nov 2026: a team runs about ten headless Arch boxes. On them `rudnik run` dies at logout, because `service install`
only warns about linger (rudnik/verbs/service.py). Nothing checks the subordinate ID ranges or cgroup memory delegation. After
this change, doctor checks a box that runs a rootless podman sandbox the way a team's boxes are set up. Each miss fails with
its own fix line, which the owner can paste as it is. `service install` will not install without linger. The GPU half of the
owner's ask (an iGPU is not a gpu) is moved to the spec that follows this one, because it changes spec 108's walk.

Build from main. An earlier branch of this spec (head 958901b9) cannot be reached from the sandbox, so do not look for it.
Everything it held is written out below. Its builds went red for three reasons, and none of them was the feature. Two were
whole-tree line counts, which spec 191 has since fixed. The third was `tests/test_privacy.py`: the doctor walk's fake user name
and one of its docstrings used a word on the release's private list. See "The walk's names" below.

- **The user.** One helper in doctor names the user: `$USER`, else `$LOGNAME`, else
  `pwd.getpwuid(os.getuid()).pw_name`. If even that raises `KeyError` (a uid with no passwd entry), the helper returns
  `str(os.getuid())`. An empty variable counts as unset. Every fix line below uses the helper's answer as `<user>`.
- **Three new checks**, in this order right after `found` and before `image`, each a line of `doctor.checks()`:
  - `linger`: `loginctl show-user <user> --property=Linger --value` says `yes`. A miss reads
    `lingering is off, so the loop stops at logout: sudo loginctl enable-linger <user>`, with the real user name.
    Where `loginctl` is not on PATH (no logind, nothing ends at logout) the check is ok and says so.
  - `subids`: both `SUBUID` (`/etc/subuid`) and `SUBGID` (`/etc/subgid`) hold a line `<user or uid>:<start>:<count>` with
    count >= 65536. A miss in either file (missing file, no line, a short range) is one miss with one line:
    `sudo usermod --add-subuids <a>-<b> --add-subgids <a>-<b> <user> && podman system migrate`. Here `<a>` is the larger of
    100000 and the highest `start + count` over every well-formed line of both files that belongs to someone else (the user's
    own lines and malformed lines are skipped), and `<b>` is `<a> + 65535`. So the pasted range never overlaps another
    user's range. A box with no other lines gets `100000-165535`.
  - `cgroup`: `CGROUP / "user.slice/user-<uid>.slice/user@<uid>.service/cgroup.controllers"` (`CGROUP` is
    `/sys/fs/cgroup`) names `memory`. A missing file or no `memory` is a miss with one line:
    `sudo mkdir -p /etc/systemd/system/user@.service.d && printf '[Service]\nDelegate=cpu cpuset io memory pids\n' | sudo tee /etc/systemd/system/user@.service.d/delegate.conf >/dev/null && sudo systemctl daemon-reload`,
    then `log out and back in`.
  - `subids` and `cgroup` apply only where `sandbox` is not `"none"` and the found machine's `runtime` is `podman`.
    Anywhere else each is ok with `not a rootless podman box`.
  - `SUBUID`, `SUBGID` and `CGROUP` are module constants of doctor, so a walk can point them at its own files.
- **One linger reading.** Doctor owns the linger reading and the user helper. `service install` calls them (service already
  calls `doctor._push`). service.py's own `_lingering` goes.
- **service install refuses.** With linger off, `service install` raises `cli.Refused` (exit 2) with the same
  `sudo loginctl enable-linger <user>` line before anything else runs. It writes no unit, runs no daemon-reload and enables
  nothing. With linger on it installs as it does now, without the old warning print.
- **report.py** gets the three check codes `linger`, `subids` and `cgroup`.
- **The walk's names.** The doctor walk's fake user is `kit-user`. Its names, comments and docstrings say "a rootless box",
  never who runs such boxes, so `tests/test_privacy.py` passes. The walk asserts nothing about line counts or about
  `tests/test_module_budget.py`.
- **README.** The Arch line, after the pacman line, names `sudo loginctl enable-linger $USER`. It also names the analyser
  binaries that `plugins/analysers/rudnik_analysers/tools.toml` runs: `ruff`, `shellcheck`, `basedpyright`, `pmd`, `semgrep`.
  For each one it gives the Arch way to get it (pacman, AUR, or `uv tool install`).

## Acceptance
- [ ] Test first: extend `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot` in `tests/test_doctor.py`. `_box` sets `USER=kit-user`, points `SUBUID`, `SUBGID` and `CGROUP` at good files in tmp (each subid file holds only `kit-user:100000:65536`), and puts a fake `loginctl` that says `yes` on PATH. So every walk of the file sees a rootless box that passes. The walk then breaks one thing at a time and, after each, puts it back: linger `no`; no line for the user in the subuid file; a subuid line but no subgid line; a controllers file without `memory`. Each time doctor exits 1, and its `FAIL` line holds that check's fix line above with `kit-user`. The two subid misses name `100000-165535`. Next, both subid files hold `other:100000:65536` and no line for the user: the fix names `165536-231071`. Next, with `USER` and `LOGNAME` both empty, the linger fix names the passwd name of the running uid. With `sandbox = "none"` and the controllers file still without `memory`, `subids` and `cgroup` are ok. On the kit as it is, linger off passes.
- [ ] Change `test_the_service_is_a_user_unit_that_never_cuts_a_running_step` in `tests/test_service.py`. Its fake `loginctl` says `yes` while a file in its folder exists, so the install walk runs as it does now with linger on. With linger off, `service install` exits 2, names `sudo loginctl enable-linger <user>`, writes no unit file, and makes no `daemon-reload` or `enable` call to the fake systemctl. On the kit as it is, linger off installs.
- [ ] README.md's Arch section names `sudo loginctl enable-linger` and the five analyser binaries, with how to get each on Arch.
- [ ] Bounded growth: `rudnik/` ends no more than 70 lines above the origin/main it merges onto, counted as
      `tests/test_module_budget.py` counts it. `RUDNIK_LINES_BEFORE_143` there rises by 70 from the value main holds (10426 on
      20 Nov 2026, after Land 191, so 10496), with the comment line `# owner, 20 Nov 2026, doctor proves a headless rootless box (193): +70.`
      above it, after the ones there. If main has moved the constant, add 70 to main's value. The `<= 20` cap stays.
- [ ] `tests/test_doctor.py`, `tests/test_service.py`, `tests/test_report.py`, `tests/test_module_budget.py` and
      `tests/test_privacy.py` pass.

## Files
- rudnik/verbs/doctor.py
- rudnik/verbs/service.py
- rudnik/verbs/report.py
- tests/test_doctor.py
- tests/test_service.py
- tests/test_module_budget.py
- README.md

## Size
~170 lines, measured against main at da83c0c7. doctor.py is about 60 (three checks, the constants, the user helper, the
linger reading and the free-range scan); it is 250 lines today and stays under the 400 cap after. service.py is about 4 net
(the refusal, minus `_lingering` at service.py:128 and the warning print at service.py:43). report.py is 3 (the check codes).
test_doctor.py is about 60 (the `_box` fakes, four misses, the occupied range, the empty user, the none case).
test_service.py is about 25 (the switchable fake and the refusal). README is about 3; the budget is 2 lines. The earlier
branch measured +57 in rudnik/ without the user fallback or the free-range scan, which is why the bar is 70.

## Depends on
- 191-a-hung-step-is-named-a-ghost-claim-is-freed-and-a-dead-git-lock-is-cleared
