# The rehearsal box runs rootless podman

## Size: ~70 lines, the existing create, bootstrap and cleanup paths and one extended gate walk

## What
Found 15 Nov 2026 at 03:30 by `just rehearse` after spec 81 landed, on a test box with rootless outer podman. All three sessions installed git, python3, podman, uv, Codex CLI and Rudnik from the README, then `rudnik doctor` failed. Ubuntu reported `newuidmap: write to uid_map failed: Operation not permitted`; Arch reported `newuidmap: Could not set caps`. Spec 80's flags are not enough. At 03:35, the setup below was proven by hand on each system on a test box: as the sudo user, `podman run --rm docker.io/library/alpine true` printed OK. Each part was needed; `--privileged` was not.

1. **The outer box.** In `NESTED_PODMAN`, podman's create flags are `--device /dev/fuse --device /dev/net/tun --security-opt label=disable --security-opt unmask=ALL --cap-add SYS_ADMIN`. `_start` passes them before the image, together with `--volume <name>-home:/home`, where `<name>` is the container's own per-run name (`rudnik-rehearsal-<system>-<hex>`), so the volume is new for every system and every run. Without `SYS_ADMIN`, uid_map fails; without `/dev/net/tun`, slirp4netns fails; without a volume at `/home`, nested storage fails with `"'overlay' is not supported over overlayfs"`. The hand proof used an anonymous volume; a named volume is the same runtime-local volume storage (not overlayfs), and its known name lets cleanup remove it (point 4). The volume is fresh container storage, never a host home bind mount: its source is a bare name, never a path. Add the same `--device /dev/net/tun` and `--cap-add SYS_ADMIN` to the Docker entry, preserving its existing flags; Docker gets the same `/home` volume from `_start`. Docker as the outer runtime was not tested; say so in the comment. Replace spec 80's now-wrong comment at `NESTED_PODMAN` with the evidence and reasons dated 15 Nov 2026. This changes the rehearsal box, not Rudnik's sandbox.

2. **Mapped subordinate ids.** In `BOOTSTRAP`, after `useradd`, obtain the created user's uid and write its entries in `/etc/subuid` and `/etc/subgid` as `<user>:1:<uid-1>` and `<user>:<uid+1>:<65535-uid>`, computing the numbers from that uid. Both files must give this user those two ranges, replacing its default entries. These ranges fit the outer rootless namespace's 65536 ids and leave out the user's own uid; useradd's default 100000+ range is not mapped. A comment dated 15 Nov 2026 explains why the default cannot work here.

3. **Restore the images' shadow helpers.** Arch and Fedora ship shadow with `newuidmap`/`newgidmap` file capabilities stripped by the image layers; the package's own install restores them. In the `SYSTEMS` packages line, Arch reinstalls with `pacman -S --noconfirm shadow` (not `--needed`), and Fedora with `dnf reinstall -y shadow-utils`, after their existing transport package commands. Ubuntu's `newuidmap` is setuid and needs no restoration. Comments dated 15 Nov 2026 explain the image defect and why these commands restore it. This is not a new README prerequisite: keep `PREINSTALLED` and its assertion exactly as they are. The reader still installs podman from the README; the harness installs none of git, Python, podman, uv, Codex CLI or Rudnik.

4. **The volume goes with its box.** The `/home` volume holds the copied credentials and the nested container storage, so it must not outlive the rehearsal. In the per-system `finally` (tools/rehearse.py, today's `rm -f <name>`), after the container's `rm -f`, run `<rt> volume rm -f <name>-home` with the existing `CLEANUP_SECONDS` and `check=False`, the same way the container removal is run. It runs on every path the container removal runs on today: pass, setup failure, interruption, and a container created just as a signal came. Removing a volume that was never created is harmless. A comment dated 15 Nov 2026 says why it is removed.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`, using its existing stand-in runtime, recorded create argv, recorded calls and bootstrap execs.
  - In the existing Podman case, assert all five flag/value pairs in point 1 before the image, the `--volume <name>-home:/home` whose source is the container's own `--name` plus `-home` (a name, not a path, and different for each system), and no `--privileged`. In the existing Docker case, assert its two additions and the same `/home` volume, and retain the existing flag checks. This checks Docker's argv only, not a real Docker run.
  - For every system and both runtimes, assert a recorded `volume rm -f <name>-home` call naming that system's volume, after that container's `rm`, alongside the existing check that every container is removed.
  - For every system, inspect the recorded bootstrap script text: after `useradd`, it obtains that user's uid and writes both computed ranges from point 2 to both `/etc/subuid` and `/etc/subgid`, replacing the user's defaults. Check the uid lookup, arithmetic and writes; the stand-in does not execute bootstrap shell commands.
  - Assert the Arch bootstrap reinstalls `shadow` with `pacman -S --noconfirm shadow`, and the Fedora bootstrap reinstalls `shadow-utils` with `dnf reinstall -y shadow-utils`; Ubuntu needs neither. Keep `PREINSTALLED` and its assertion exactly as they are, and keep the assertions forbidding prerequisite installation, host home mounts and credential leaks.
  - The extension fails on main before the fix. It uses stand-ins only, with no podman or network. The stand-in may learn `volume rm` (it records every call already). This is the only locked test: add no test file and no other test.
- [x] By source inspection, the flags, the per-run `/home` volume and its removal, computed subordinate-id ranges and shadow restoration match points 1–4; comments carry their reasons and the date, replace spec 80's incorrect `NESTED_PODMAN` explanation, and explicitly mark Docker untested. `PREINSTALLED` and its assertion are unchanged. Add no timeout, sleep or retry (the volume removal reuses `CLEANUP_SECONDS`); `DEFAULT_DEADLINE_SECONDS` stays 7200 and `SETUP_SECONDS` stays 1800. This check needs no podman or network.
- [x] Affected suites `tests/test_rehearse.py` and `tests/test_rehearse_plea_judged.py` are green using their stand-ins, with no podman or network. The gate does not run a real rehearsal; the session proves the result afterwards with `just rehearse` on the equipped box.

## Files
- tools/rehearse.py
- tests/test_rehearse.py

## Depends on
- 80-the-rehearsal-box-has-what-the-readme-asks
- 81-the-readme-gets-a-session-from-a-bare-box-to-the-demo

## Out of scope
- README or installer changes, prerequisite installation by the harness, new credentials or CLI bootstrap paths, and changes to Rudnik's sandbox.
- Changing the session's task, guidance, judgment or reporting, adding `--privileged`, or any timeout, sleep or retry change.
- Treating stand-ins as proof of a real nested runtime, claiming Docker was tested, or making a real `just rehearse` run a gate acceptance condition.
