# The rehearsal box builds images: /var/tmp on a volume of its own

## Size: ~20 lines, one more per-run volume and its removal, one bootstrap line, one walk stand-in

## What
Found 15 Nov 2026 at 04:24 by `just rehearse` after spec 83 landed (a test box, rootless outer podman). On Ubuntu `rudnik doctor`
passed its image and sandbox checks. On Fedora and Arch (newer podman) the sandbox image would not build: `podman build` failed with
`mounting an overlay over build context directory: creating overlay scaffolding for build context directory: mount overlay:/var/tmp/buildah-context-…`,
while `podman run` worked. Buildah puts the build context's overlay under `/var/tmp`. In the rehearsal container that is still the
container's own overlay root, and overlay cannot be mounted over overlay.

Proven by hand on a test box at 04:30: with spec 83's flags plus an anonymous volume at `/var/tmp` (mode 1777), a trivial Containerfile
builds and `podman run --rm docker.io/library/alpine true` passes as the sudo user on Arch and Fedora. Ubuntu already passed.

1. `_start` gives the container a second per-run named volume, `<name>-tmp:/var/tmp`, beside spec 83's `<name>-home:/home`, for both
   outer runtimes. It is removed with the container exactly as `<name>-home` is.
2. `BOOTSTRAP` carries the line `chmod 1777 /var/tmp` after the packages and before `useradd`, because a fresh volume does not get the
   image's mode on every runtime.
3. The comment beside the volumes says why, with the date. Nothing else in `tools/rehearse.py` changes: PREINSTALLED and its assertion
   stay as they are, and the reader still installs podman from the README.
4. The walk runs the recorded bootstrap on the test host (`tests/test_rehearse.py::_subordinate`), which moves only `/etc` and `/home`
   under its tmp dir. `BOOT_STUBS` therefore gains a `chmod` stand-in. It appends its arguments as one line to `{root}/chmod.log`, exits 0
   and touches no path, so the walk never changes the host's `/var/tmp`, whatever the runner's privileges. The bootstrap uses no other
   `chmod`; the test's own `Path.chmod` calls are Python and are not affected.

The session proves it afterwards with `just rehearse`. The gate never runs a real rehearsal.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` (spec 83's walk), using its
  existing stand-ins plus the `chmod` stand-in. For both runtimes the create argv carries `--volume <name>-tmp:/var/tmp` before the
  image. The recorded calls hold a `volume rm -f <name>-tmp` after that container's `rm`. For every system, the `chmod.log` that
  `_subordinate`'s run of the bootstrap leaves has the line `1777 /var/tmp`. It fails on main before the fix, and the walk leaves the
  host's `/var/tmp` mode as it found it. This extension is the only locked test.
- [x] Affected suites `tests/test_rehearse.py` and `tests/test_rehearse_plea_judged.py` are green with their stand-ins, no podman or network.

## Files
- tools/rehearse.py
- tests/test_rehearse.py

## Depends on
- 83-the-rehearsal-box-runs-rootless-podman

## Out of scope
- README or installer changes, prerequisite installation by the harness, credentials, timeouts, sleeps or retries, Rudnik's sandbox.
