# Fedora's SELinux relabels the sandbox's mounts, and Arch's install line refreshes its packages

## Size: ~20 lines: the mount's relabel reaches the folder, one README line, one constant in the rehearsal walk, a walk's extension

## What
Found 15 Nov 2026 at 11:54 by `just rehearse` on a test box, the first run in VMs (spec 86). Ubuntu passed. Two systems failed on defects of
the product, not of the harness:

- Fedora 43 (SELinux enforcing): `rudnik doctor` failed its Codex seat with "Permission denied": the container could not write its home.
  `_mount` gives podman `relabel=shared` on the mount's source, and that source is the kit's link to the folder (`_link_to`, spec on
  MOUNT_LINKS: a folder's name never reaches the runtime's parser). Podman relabels the link, not the folder behind it, so the folder keeps
  its label. The session fixed it by hand with `chcon -R -t container_file_t ~/.local/state/rudnik`, a step the README does not give.
  The mounted folder itself must carry the container label when podman runs it, on every SELinux box, with no step by the user. How is the
  builder's choice; keep the link rule (a name never reaches the runtime's parser) and change no docker path. On a box without SELinux
  nothing is labelled and nothing fails.
- Arch (the official cloud image): the README's `sudo pacman -S git python podman` failed with 404s from the mirrors: a fresh Arch box's
  package database is stale, and Arch supports no partial upgrade. The README's Arch line becomes `sudo pacman -Syu --needed git python podman`.

This spec supersedes the Arch command named in spec 80 (its What and its README acceptance box) and in spec 81 (step 1's "keep the three
existing commands"): their Arch command is now `sudo pacman -Syu --needed git python podman`. Their apt and dnf commands, and every other
requirement of theirs, stand. The locked rehearsal walk's expectation follows: `PACKAGE_LINES` in `tests/test_rehearse.py` (spec 80's
constant) changes its Arch entry to the new line, and nothing else in that walk changes.

## Acceptance
- [x] Test first: extend `tests/test_sandbox.py::test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits`, the walk that
  builds podman and docker sandboxes through `_mount` (its `_volumes` helper keeps a `--mount` option only when it has no value, so
  `relabel=shared` is not asserted today; keep it as an option, do not drop it). Stand in for an SELinux box (stand in for whatever the fix
  probes and whatever does the labelling, recording each path labelled): after the build sandbox is made on podman, the tree, the home and
  the deps folders are recorded as labelled with the container type (the folders, never only their links), and the podman mounts still carry
  `relabel=shared`. The walk's existing docker sandbox labels nothing and its mount options are unchanged. With the stand-in off (no
  SELinux), podman labels nothing. On the code as it is the stand-in records no folder (the test fails).
- [x] The README's Arch line reads `sudo pacman -Syu --needed git python podman`, and `PACKAGE_LINES` in `tests/test_rehearse.py` holds it in
  place of `sudo pacman -S git python podman`; `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` passes
  with no other change to it.
- [x] `pytest tests/test_sandbox.py tests/test_rehearse.py tests/test_readme.py` passes.
- [ ] **you:** after landing, `just rehearse` on a test box (the builder's sandbox has no /dev/kvm): do Fedora and Arch pass with no step
  outside the README?

## Files
- rudnik/sandbox.py
- README.md
- tests/test_sandbox.py
- tests/test_rehearse.py
