# The rehearsal runs each system in a VM

## Size: ~240 lines, replacing the rehearsal transport and extending two existing walks

## What
Found 15 Nov 2026 on a test box (Arch, rootless podman, no sudo): `just rehearse` runs Ubuntu 24.04, Fedora and Arch in
containers with specs 83/84's flags. At 08:40 Ubuntu installed Rudnik and landed the demo; Fedora and Arch failed
`rudnik doctor` with `crun: cannot set limits without cgroups ... Permission denied`. A container has no systemd to
delegate cgroups to its rootless podman; emulating delegation by hand failed. Real users run a booted system with systemd.
`docs/ready.md:12` allows "each a new VM or ...". The owner approved VMs at 08:49 on 15 Nov ("Yes go").
The host has 32 cores, 60 GB RAM and `/dev/kvm` mode `crw-rw-rw-`; no host install is possible without sudo.

1. The harness builds a small podman image containing `qemu-system-x86_64`, `qemu-img` and `cloud-localds` or `xorriso`,
   then runs qemu in a rootless podman container with `--device /dev/kvm` and KVM acceleration. No host package install
   or sudo. For Ubuntu 24.04, Fedora and Arch, use each distribution's official cloud image and its published checksum.
2. The base cache is publish-once and read-only. A download goes to a unique temporary file in the cache directory, is
   verified against the published checksum, then is published by an atomic link/rename to a name keyed by that checksum
   (e.g. `<sha256>.qcow2`) only if that name is absent, and made read-only (mode 0444). A failed checksum deletes the
   temporary file, fails setup and is never booted. A published base is never opened for writing, truncated or replaced:
   the harness re-verifies it before each use (a mismatch fails setup and is not booted), mounts it into the qemu
   container read-only, and two concurrent rehearsals can only ever publish the same verified bytes under one name.
3. Each system boots a fresh qcow2 overlay over that base, created with `qemu-img create -b <base> -F qcow2` at a
   virtual size of 64 GiB (a constant in tools/rehearse.py; sparse, so host use stays the written blocks), with systemd
   as PID 1. Seed cloud-init with the rehearsal user, permission to sudo and an ephemeral SSH public key, with `growpart`
   and `resize_rootfs` on so the root filesystem grows to the overlay, installing no extra package through cloud-init.
   After SSH is ready, setup checks the guest's free space under the rehearsal user's home is at least
   `rudnik.verbs.doctor.DISK_LEAST_GB` (imported, not copied) and fails setup with that reason otherwise.
4. SSH is isolated from the invoking user's host state. The guest's SSH port is forwarded on 127.0.0.1 only. Every ssh
   and scp call passes `-F /dev/null` (no user or system config), `-i <ephemeral key>` with `IdentitiesOnly=yes`,
   `IdentityAgent=none`, `ForwardAgent=no`, `ForwardX11=no`, `ControlMaster=no`, `ControlPath=none`, `BatchMode=yes`,
   `GlobalKnownHostsFile=/dev/null` and `UserKnownHostsFile=<per-run file>` with `StrictHostKeyChecking=accept-new`, and
   runs with `SSH_AUTH_SOCK` removed from its environment. Nothing is written to `~/.ssh` or any file outside per-run
   storage and the base cache. Keep the private key, known_hosts and seed in per-run storage.
5. Bound boot/SSH readiness by the existing setup deadline and report setup failures through the existing report path.
   Preserve the existing Claude-only transport bootstrap; the README session still installs Rudnik and its prerequisites.
6. Replace container exec/copy with SSH command/file transport, including evidence copied back before teardown.
   Copy exactly the staged remote, gitconfig and credentials from the README's named files and environment that the
   harness stages today. Drive the same Claude session as the rehearsal user, with the unchanged README and task alone.
   Reuse staging, transcript scrubbing, verdict and report code; retain deadlines, interruption handling and evidence rules.
7. Remove the VM's qemu container, overlay, seed, known_hosts and ephemeral key on pass, setup failure, deadline and
   interruption, including a failure partway through startup and a partial download's temporary file. Keep only the
   published base cache and existing scrubbed output artifacts.
   Delete specs 83/84's nested-podman flags, per-run `/home` and `/var/tmp` volumes, subordinate-id workaround and shadow
   reinstall, and their obsolete bootstrap/test scaffolding. Replace the old container-system path; do not keep a second
   backend unless an existing walk demonstrates a reason. This changes the rehearsal transport, not Rudnik's sandbox.

## Acceptance
- [ ] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`, with stand-ins
  for qemu, qemu-img, SSH, image downloads and seed creation. Walk all three systems through the harness: assert the built
  runner, `/dev/kvm`, checksum verification before boot, publication by atomic rename/link to a checksum-keyed read-only
  name, re-verification and read-only mount of a reused cached base, distinct 64 GiB overlays backed by it, minimal
  cloud-init with growpart/resize_rootfs, the guest free-space check, SSH forwarded on 127.0.0.1 and every ssh/scp call
  carrying the isolation options of What 4 with `SSH_AUTH_SOCK` absent and a per-run known_hosts. Exercise checksum
  rejection (no published base, temporary file gone, never booted), a tampered cached base (not booted) and startup
  failure; assert cleanup also on the walk's deadline and interruption paths.
  Retain staged-tree, README-only input, prerequisite-installation, credential isolation/redaction, landing and report checks;
  replace obsolete container-specific assertions. The extension fails before implementation; no real VM, runtime or network.
- [ ] Test first: extend `tests/test_rehearse_plea_judged.py::test_rehearse_judges_a_plea_by_what_the_session_does` to use the
  same VM/SSH stand-ins, retaining its plea and README-citation cases through the new transport. These two existing walks
  are the only locked tests; add no test file or other test. Both affected suites pass without a real VM or network.
- [ ] After landing, run by the project session (not the builder: its sandbox has no /dev/kvm): on a test box, `just rehearse` exits 0 with **3 of 3 pass**: Ubuntu 24.04, Fedora and Arch each install from the README
  and land the demo with a green gate and independent review. Its report and scrubbed transcripts are the real proof;
  confirm the VM containers and per-run disks/keys are gone afterwards and `~/.ssh` is unchanged. This run is separate from `just check`.

## Files
- tools/rehearse.py
- tests/test_rehearse.py
- tests/test_rehearse_plea_judged.py
