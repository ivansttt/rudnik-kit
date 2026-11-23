"""`just rehearse` (spec 71, its transport spec 86's): the README alone, on three fresh VMs, judged by the landing it leaves.

For each of Ubuntu 24.04, Fedora and Arch it boots the distribution's official cloud image, verified against its published
checksum, as a fresh qcow2 overlay in qemu with KVM. qemu runs in a rootless podman container of a small image the harness
builds; nothing is installed on the host. Over SSH, isolated from the invoking user's SSH state, it stages this checkout's
current tree as a Git remote that the README's literal clone URL reaches, bootstraps Claude Code alone, gives it the README
and the task, and judges the demo remote and Rudnik's ledger it left. It writes `rudnik-rehearsal.md` in the invoking
folder; exit 0 only when all three pass. It needs /dev/kvm, the network and model accounts of two families, so it never
runs in `just check`. `--pair` (spec 174) runs two Arch VMs at once on one served remote and judges the pair they leave."""

# Spec 150: the harness is four modules; each reads the others' private names, so neither use nor import of one is a finding.
# pyright: reportPrivateUsage=false
import argparse
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from rehearse_judge import (  # pyright: ignore[reportImplicitRelativeImport]
    _judge_landing,
    _judge_pair,
    _judge_session,
)
from rehearse_stage import (  # pyright: ignore[reportImplicitRelativeImport]
    ROOT,
    SETUP_SECONDS,
    SYSTEMS,
    Setup,
    Staged,
    System,
    _logins,
    _run,
    _runtime,
    _scrub,
    _shared,
    _stage,
    _Stop,
)
from rehearse_vm import (  # pyright: ignore[reportImplicitRelativeImport]
    RUNNER,
    SSH_RETRY_SECONDS,
    TASK,
    Vm,
    _boot,
    _prepare,
    _ready,
    _runner,
    _serve,
    _session,
    _space,
)

REPORT = "rudnik-rehearsal.md"
TRANSCRIPTS = "rudnik-rehearsal"
DEFAULT_DEADLINE_SECONDS = 7200
CLEANUP_SECONDS = 120
INTERRUPTED = "interrupted before every system was rehearsed"
# Where `rudnik demo` puts its remote and where Rudnik keeps its ledgers (rudnik/verbs/demo.py, rudnik/conf.py), under the home.
DEMO_REMOTE = "rudnik-demo/rudnik-demo.git"
STATE = ".local/state/rudnik"
UPGRADE = {  # spec 227: each system's own upgrade (a pair's arch-1 and arch-2 are Arch)
    "ubuntu": "sudo apt-get update -q && sudo DEBIAN_FRONTEND=noninteractive apt-get -yq upgrade",
    "fedora": "sudo dnf -yq upgrade",
    "arch": "sudo pacman -Syu --noconfirm",
}
BOOT_ID = "cat /proc/sys/kernel/random/boot_id"


def _quiet(vm: Vm, command: str, until: float) -> str:
    try:  # nothing while the guest reboots (the connection drops, is refused or hangs) or past the deadline
        return vm.ssh(command, min(60, until - time.monotonic()), check=False).strip()
    except Setup:
        return ""


def _current(vm: Vm, until: float, upgrade: str) -> None:
    """The guest up to date as cloud-init keeps a box, within the setup deadline; when that took its kernel's modules,
    rebooted and waited for under a new boot id (the old sshd may answer once more with the old one)."""
    kept = f"test -d /usr/lib/modules/$(uname -r) && echo kept || {BOOT_ID}"
    try:  # one call: the last line says the running kernel's modules are kept, else the boot id
        said = vm.ssh(f"{upgrade} || exit 1; {kept}", until - time.monotonic())
    except Setup as err:
        raise Setup(f"the guest's upgrade `{upgrade}` failed: {err}") from err
    if (old := said.strip().rpartition("\n")[2]) != "kept":
        _ = _quiet(vm, "sudo systemctl reboot", until)
        while _quiet(vm, BOOT_ID, until) in ("", old):
            if time.monotonic() > until:
                raise Setup("the guest did not come back from its reboot in time")
            time.sleep(SSH_RETRY_SECONDS)
        _ready(vm, until)  # the new boot's cloud-init


def _collect(
    vm: Vm,
    system: System,
    staged: Staged,
    readme: str,
    deadline: int,
    here: Path,
    stop: _Stop,
) -> None:
    """The session, its transcript written, then the evidence it left copied out and judged, also when interrupted: a
    signal after the session is held until the evidence is in."""
    start = int(time.time())
    code, transcript, stopped = _session(vm, readme, deadline, stop, system.task)
    system.transcript = f"{TRANSCRIPTS}/{system.name}.jsonl"
    _ = (here / system.transcript).write_text(
        _scrub(transcript, staged.secrets), encoding="utf-8"
    )
    if stopped == "interrupted":
        system.interrupted = True
        system.reasons.append("the rehearsal was interrupted during the session")
    else:
        _judge_session(system, readme.splitlines(), code, transcript, deadline)
    with tempfile.TemporaryDirectory(prefix="rudnik-evidence-") as evidence:
        vm.scp([vm.remote(DEMO_REMOTE), vm.remote(STATE)], evidence, check=False)
        _judge_landing(system, Path(evidence), start)


def _remove(*boxes: str) -> None:
    _ = _run(
        ["podman", "rm", "-f", "-t", "0", "--ignore", *boxes],
        timeout=CLEANUP_SECONDS,
        check=False,
    )


def _rehearse(
    system: System,
    staged: Staged,
    readme: str,
    deadline: int,
    here: Path,
    stop: _Stop,
) -> System:
    """One system in its own VM. Its qemu containers are removed by name (so also one created just as a signal came),
    then its per-run folder (key, known_hosts, overlay, seed), on a pass, a failed setup, the deadline or a signal."""
    vm = Vm(
        f"rudnik-rehearsal-{system.name}-{uuid.uuid4().hex[:8]}",
        Path(tempfile.mkdtemp(prefix=f"rudnik-vm-{system.name}-")),
    )
    system.box = vm.box
    try:
        with stop.window():
            until = time.monotonic() + SETUP_SECONDS
            _boot(system, vm)
            _ready(vm, until)
            _space(vm)
            _current(vm, until, UPGRADE[system.name.split("-")[0]])
            _prepare(vm, staged)
        _collect(vm, system, staged, readme, deadline, here, stop)
    except Setup as err:
        system.reasons.append(f"setup: {err}")
    except KeyboardInterrupt:
        system.interrupted = True
        system.reasons.append("the rehearsal was interrupted before the session")
    finally:
        # The folder also when the removal times out or is interrupted; removing one never created is harmless. Both
        # containers go in one call: a podman process a system less.
        try:
            _remove(vm.box, f"{vm.box}-prep")
        finally:
            shutil.rmtree(vm.run, ignore_errors=True)
    system.interrupted = system.interrupted or stop.requested
    return system


def _pair(
    staged: Staged, readme: str, deadline: int, here: Path, stop: _Stop, work: Path
) -> tuple[list[System], str]:
    """Spec 174: two Arch VMs build the served remote at once, a thread each (a signal ends both guests); the pair row."""
    remote, specs = _shared(work)
    daemon = f"rudnik-rehearsal-remote-{uuid.uuid4().hex[:8]}"
    try:
        task = f"install rudnik, then add {_serve(remote, daemon)} and build it"
        systems = [System(f"arch-{n}", SYSTEMS["arch"], task=task) for n in (1, 2)]
        both = [(s, staged, readme, deadline, here, stop) for s in systems]
        threads = [threading.Thread(target=_rehearse, args=a) for a in both]
        _ = [t.start() for t in threads]
        while any(t.is_alive() for t in threads):
            try:
                _ = [t.join() for t in threads]
            except KeyboardInterrupt:
                _ = [_remove(s.box) for s in systems]
    finally:
        _remove(daemon)
    return systems, _judge_pair(remote, specs, systems)


def _quoted(final: str | None) -> str:
    """The whole final message, its later lines indented under the row, or `none` without one."""
    if not final or not final.strip():
        return "none"
    rows = final.strip().splitlines()
    return "\n".join([rows[0], *(f"  {row}" for row in rows[1:])])


def _section(s: System) -> list[str]:
    rows = [
        f"## {s.name}: {s.cloud.label}",
        "",
        f"- Image: {s.cloud.folder}/{s.cloud.image}, sha256 {s.base_sha or 'not resolved'}",
        f"- Transcript: {s.transcript or 'none'}",
        f"- Verdict: {'FAIL' if s.reasons else 'PASS'}",
        f"- Final message: {_quoted(s.final)}",
    ]
    cut = ", ".join(s.specs) or "no spec found"
    rows += [] if s.task else [f"- The plan line was cut into: {cut}"]
    rows += [f"- note: {n}" for n in s.notes]
    rows += [
        f"- {x}"
        for x in [*s.landings, *(f"why it fails: {r}" for r in s.reasons), *s.cites]
    ]
    return [*rows, ""]


def _report(
    rt: str, staged: Staged | None, systems: list[System], deadline: int, error: str
) -> str:
    passed, paired = sum(not s.reasons for s in systems), any(s.task for s in systems)
    rows = [
        "# Rudnik rehearsal",
        "",
        f"- Checkout: {ROOT}",
        f"- Runtime: {f'qemu with KVM in {rt} ({RUNNER}), a VM a system' if rt else 'none'}",
        f"- Task: `{TASK}`",
    ]
    rows += [
        f"- Staged tree: commit {staged.commit[:12]}"
        if staged
        else "- Staged tree: none"
    ]
    rows += [
        f"- Deadline: {deadline} s a session",
        f"- Systems passed: {passed} of {len(systems) if paired else len(SYSTEMS)}",
    ]
    rows += [f"- Setup error: {error}"] if error else []
    return "\n".join([*rows, "", *(row for s in systems for row in _section(s))])


def _said(systems: list[System], error: str, report: Path, pair: str) -> str:
    said = [f"{s.name}: {'FAIL' if s.reasons else 'PASS'}" for s in systems]
    said += [f"pair: {pair}"] if pair else []
    said += [f"{s.name}: {x}" for s in systems for x in [*s.reasons, *s.cites]]
    said += [f"setup error: {error}"] if error else []
    return "\n".join([*said, f"report: {report}"])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="just rehearse", description=__doc__)
    _ = parser.add_argument(
        "--deadline",
        type=int,
        default=DEFAULT_DEADLINE_SECONDS,
        help="seconds a session may take",
    )
    _ = parser.add_argument("--pair", action="store_true", help="two boxes, one remote")
    deadline = max(1, (args := parser.parse_args(argv)).deadline)
    stop = _Stop()
    for each in (signal.SIGTERM, signal.SIGINT):
        _ = signal.signal(each, stop)
    here, rt, error, pair = Path.cwd(), "", "", ""
    staged: Staged | None = None
    systems: list[System] = []
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # Per-run storage (each VM's overlay grows by what its guest writes) under TMPDIR, else on disk, not a RAM /tmp.
    tempfile.tempdir = os.environ.get("TMPDIR") or "/var/tmp"
    with tempfile.TemporaryDirectory(prefix="rudnik-rehearsal-") as work:
        try:
            with stop.window():
                rt = _runtime()
                staged = _stage(Path(work), readme)
                _logins(staged, readme)
                _runner(Path(work))
            (here / TRANSCRIPTS).mkdir(exist_ok=True)
            if args.pair:
                systems, pair = _pair(staged, readme, deadline, here, stop, Path(work))
            for name in () if args.pair else SYSTEMS:
                system = System(name, SYSTEMS[name])
                systems.append(_rehearse(system, staged, readme, deadline, here, stop))
                if system.interrupted:
                    break
        except Setup as err:
            error = str(err)
        except KeyboardInterrupt:
            error = INTERRUPTED
        if stop.requested:
            error = INTERRUPTED
    secrets = staged.secrets if staged else []
    report = _report(rt, staged, systems, deadline, error)
    report += pair and f"## pair\n\n- {pair}\n"
    _ = (here / REPORT).write_text(_scrub(report, secrets), encoding="utf-8")
    print(_scrub(_said(systems, error, here / REPORT, pair), secrets))
    passed = systems and not error and not pair.startswith("FAIL")
    return 0 if passed and all(not s.reasons for s in systems) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
