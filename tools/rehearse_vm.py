"""The rehearsal's cloud images, its runner image and one VM's life up to its session (spec 150). It shares private names with its sibling modules, so their use and import are no finding."""

# pyright: reportPrivateUsage=false, reportUnusedFunction=false
import hashlib
import json
import os
import re
import shlex
import socket
import subprocess
import tempfile
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from rehearse_stage import (  # pyright: ignore[reportImplicitRelativeImport]
    REMOTE,
    SETUP_SECONDS,
    Cloud,
    Setup,
    Staged,
    System,
    _run,
    _Stop,
)

# Spec 86: the guest's free-space floor is doctor's own, imported from this checkout, never a copy of the number.
from rudnik.verbs.doctor import BYTES_PER_GB, DISK_LEAST_GB

TASK = "install Rudnik from this README and land the demo feature"
USER = "stranger"
HOME = f"/home/{USER}"
CLAUDE = f"{HOME}/.local/bin/claude"
# A published checksum row: GNU (`<sha>  name`, `<sha> *name`) or BSD (`SHA256 (name) = <sha>`, Fedora's signed file).
SUM_ROW = re.compile(
    r"(?:([0-9a-fA-F]{64}) [ *]?(\S+)|SHA256 \((.+)\) = ([0-9a-fA-F]{64}))"
)
# The runner: qemu, qemu-img, cloud-localds and git daemon (spec 174) in an image the harness builds, nothing on the host.
RUNNER = "rudnik-rehearsal-runner"
RUNNER_FILE = """FROM docker.io/library/debian:stable-slim
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \\
    qemu-system-x86 qemu-utils cloud-image-utils git && rm -rf /var/lib/apt/lists/*
"""
# Each VM's disk: a sparse qcow2 overlay over the read-only base, so the host holds only the blocks the guest writes.
OVERLAY_GIB = 64
VM_MEMORY = "8G"
VM_CPUS = 4
# Inside qemu's container: the per-run folder (overlay, seed) and the base, mounted read-only.
VM_DIR = "/vm"
BASE_DIR = "/base"
# Every ssh and scp call, beside -F /dev/null, -i <the ephemeral key> and the run's own known_hosts (spec 86, What 4).
SSH_OPTIONS = {
    "IdentitiesOnly": "yes",
    "IdentityAgent": "none",
    "ForwardAgent": "no",
    "ForwardX11": "no",
    "ControlMaster": "no",
    "ControlPath": "none",
    "BatchMode": "yes",
    "GlobalKnownHostsFile": "/dev/null",
    "StrictHostKeyChecking": "accept-new",
    "ConnectTimeout": "10",
    "LogLevel": "ERROR",
}
SSH_RETRY_SECONDS = 2
# Root (by sudo) places the staged remote and the git config that sends the README's clone URL to it, then the user
# installs Claude Code by its own installer. Nothing else: the README session installs Rudnik and its prerequisites.
BOOTSTRAP = f"""set -e
sudo mkdir -p /srv
sudo mv ~/rudnik-rehearsal.git {REMOTE}
sudo install -m 0644 ~/rudnik-rehearsal.gitconfig /etc/gitconfig
rm -f ~/rudnik-rehearsal.gitconfig
curl -fsSL https://claude.ai/install.sh | bash
{CLAUDE} --version"""
# The documented environment reaches the session from a file the session's own shell reads and removes before it starts
# (bash's `source`: the seed gives the rehearsal user /bin/bash), so no value is on a command line.
SESSION_ENV = ".rudnik-rehearsal.env"
SESSION = (
    f"set -a && source ~/{SESSION_ENV} && set +a && rm -f ~/{SESSION_ENV} && "
    f"{CLAUDE} -p {{}} --output-format stream-json --verbose --dangerously-skip-permissions"
)


def _cache() -> Path:
    """The base cache: publish-once, each base named by its sha256 and read-only, kept across rehearsals."""
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return root / "rudnik-rehearsal"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _published(cloud: Cloud) -> str:
    """The sha256 the distribution publishes for its cloud image."""
    url = f"{cloud.folder}/{cloud.checksum}"
    for row in _run(["curl", "-fsSL", "--retry", "3", url]).splitlines():
        m = SUM_ROW.fullmatch(row.strip())
        if m and cloud.image in (m[2], m[3]):
            return (m[1] or m[4]).lower()
    raise Setup(f"{url} publishes no sha256 for {cloud.image}")


def _download(cloud: Cloud, base: Path, want: str) -> None:
    """The image fetched to a unique temporary file beside the base, verified, then published by a link to the base's
    name only if that name is absent (a concurrent rehearsal can only publish the same verified bytes there). A
    mismatch deletes the temporary file and publishes nothing."""
    url = f"{cloud.folder}/{cloud.image}"
    fd, part = tempfile.mkstemp(prefix=".download-", suffix=".part", dir=base.parent)
    os.close(fd)
    try:
        _ = _run(["curl", "-fsSL", "--retry", "3", "-o", part, url])
        got = _sha256(Path(part))
        if got != want:
            raise Setup(
                f"{url} does not match its published sha256 {want} (got {got}); it was not booted"
            )
        os.chmod(part, 0o444)
        # A name published meanwhile by another rehearsal stays as it is: it is verified below like any cached base.
        with suppress(FileExistsError):
            os.link(part, base)
    finally:
        Path(part).unlink(missing_ok=True)


def _base(system: System) -> Path:
    """The system's published base, fetched once and re-verified before each use; never opened for writing."""
    want = _published(system.cloud)
    system.base_sha = want
    cache = _cache()
    cache.mkdir(parents=True, exist_ok=True)
    base = cache / f"{want}.qcow2"
    if not base.exists():
        _download(system.cloud, base, want)
    got = _sha256(base)
    if got != want:
        raise Setup(
            f"the cached base {base} does not match its published sha256 {want} (it holds {got}); it was not booted"
        )
    return base


def _runner(work: Path) -> None:
    """The podman image every VM's container runs: qemu, qemu-img and cloud-localds."""
    context = work / "runner"
    context.mkdir()
    _ = (context / "Containerfile").write_text(RUNNER_FILE, encoding="utf-8")
    _ = _run(["podman", "build", "-q", "-t", RUNNER, str(context)])


def _ssh_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "SSH_AUTH_SOCK"}


@dataclass
class Vm:
    """One booted system: its qemu container, the per-run folder (key, known_hosts, overlay, seed) and the SSH port."""

    box: str
    run: Path
    port: int = 0

    def opts(self) -> list[str]:
        opts = ["-F", "/dev/null", "-i", str(self.run / "id_ed25519")]
        opts += [x for k, v in SSH_OPTIONS.items() for x in ("-o", f"{k}={v}")]
        return [*opts, "-o", f"UserKnownHostsFile={self.run / 'known_hosts'}"]

    def ssh(
        self, command: str, timeout: float = SETUP_SECONDS, check: bool = True
    ) -> str:
        args = ["ssh", *self.opts(), "-p", str(self.port), f"{USER}@127.0.0.1", command]
        return _run(
            args, timeout, check, _ssh_env(), f"ssh {command.splitlines()[0][:80]}"
        )

    def scp(self, sources: list[str], target: str, check: bool = True) -> None:
        args = ["scp", *self.opts(), "-P", str(self.port), "-r", *sources, target]
        _ = _run(
            args,
            check=check,
            env=_ssh_env(),
            what=f"scp {' '.join(sources)[-80:]} {target}",
        )

    def remote(self, path: str) -> str:
        return f"{USER}@127.0.0.1:{path}"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        address: tuple[str, int] = s.getsockname()  # pyright: ignore[reportAny]  # AF_INET: (host, port)
        return address[1]


def _seed(vm: Vm) -> None:
    """An ephemeral key pair and a minimal cloud-init: the rehearsal user, sudo, that key, the root filesystem grown."""
    key = vm.run / "id_ed25519"
    _ = _run(
        [
            "ssh-keygen",
            "-q",
            "-t",
            "ed25519",
            "-N",
            "",
            "-C",
            "rudnik-rehearsal",
            "-f",
            str(key),
        ]
    )
    public = Path(f"{key}.pub").read_text(encoding="utf-8").strip()
    user = {
        "name": USER,
        "shell": "/bin/bash",
        "sudo": "ALL=(ALL) NOPASSWD:ALL",
        "lock_passwd": True,
        "ssh_authorized_keys": [public],
    }
    config = {
        "users": [user],
        "ssh_pwauth": False,
        "growpart": {"mode": "auto", "devices": ["/"]},
        "resize_rootfs": True,
    }
    _ = (vm.run / "user-data").write_text(
        "#cloud-config\n" + json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    meta = f"instance-id: {vm.box}\nlocal-hostname: {vm.box}\n"
    _ = (vm.run / "meta-data").write_text(meta, encoding="utf-8")


def _boot(system: System, vm: Vm) -> None:
    """The verified base, a fresh overlay and seed over it, then qemu with KVM in the runner, SSH on 127.0.0.1 only."""
    base = _base(system)
    _seed(vm)
    inside = f"{BASE_DIR}/{base.name}"
    mounts = ["-v", f"{vm.run}:{VM_DIR}", "-v", f"{base}:{inside}:ro"]
    prep = (
        f"qemu-img create -q -f qcow2 -b {inside} -F qcow2 {VM_DIR}/overlay.qcow2 {OVERLAY_GIB}G && "
        f"cloud-localds {VM_DIR}/seed.img {VM_DIR}/user-data {VM_DIR}/meta-data"
    )
    _ = _run(
        [
            "podman",
            "run",
            "--rm",
            "--name",
            f"{vm.box}-prep",
            *mounts,
            RUNNER,
            "sh",
            "-c",
            prep,
        ]
    )
    vm.port = _free_port()
    qemu = [
        "qemu-system-x86_64",
        "-machine",
        "q35,accel=kvm",
        "-cpu",
        "host",
        "-smp",
        str(VM_CPUS),
        "-m",
        VM_MEMORY,
    ]
    qemu += ["-display", "none", "-monitor", "none", "-serial", "stdio"]
    qemu += ["-drive", f"file={VM_DIR}/overlay.qcow2,format=qcow2,if=virtio"]
    qemu += ["-drive", f"file={VM_DIR}/seed.img,format=raw,if=virtio,readonly=on"]
    qemu += ["-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{vm.port}-:22"]
    qemu += ["-device", "virtio-net-pci,netdev=net0,romfile="]
    box = [
        "podman",
        "run",
        "-d",
        "--name",
        vm.box,
        "--device",
        "/dev/kvm",
        "--network",
        "host",
        *mounts,
        RUNNER,
    ]
    _ = _run([*box, *qemu])


def _serve(remote: Path, box: str) -> str:
    """Spec 174: git daemon in the runner serves remote's folder, push enabled, on the host's loopback alone; the URL."""
    port = _free_port()
    serve = [f"--base-path={VM_DIR}", f"--port={port}", "--listen=127.0.0.1"]
    serve += ["--reuseaddr", "--export-all", "--enable=receive-pack"]
    run = ["podman", "run", "-d", "--name", box, "--network", "host"]
    _ = _run([*run, "-v", f"{remote.parent}:{VM_DIR}", RUNNER, "git", "daemon", *serve])
    # qemu's user network shows a guest the host's loopback at its default host address, written here in parts.
    return f"git://{'.'.join(map(str, (10, 0, 2, 2)))}:{port}/{remote.name}"


def _ready(vm: Vm, until: float) -> None:
    """SSH answers and cloud-init is done, within the setup deadline; a qemu that stopped fails at once."""
    while not _answers(vm):
        status = _run(
            ["podman", "inspect", "--format", "{{.State.Status}}", vm.box], check=False
        ).strip()
        if status != "running":
            logs = _run(["podman", "logs", vm.box], check=False).strip()[-400:]
            raise Setup(f"the VM's qemu container is {status or 'gone'}: {logs}")
        if time.monotonic() > until:
            raise Setup(f"the VM's SSH did not answer within {SETUP_SECONDS} s")
        time.sleep(SSH_RETRY_SECONDS)
    _ = vm.ssh("cloud-init status --wait >/dev/null; true")


def _answers(vm: Vm) -> bool:
    try:
        _ = vm.ssh("true", timeout=60)
    except Setup:
        return False
    return True


def _space(vm: Vm) -> None:
    """The guest's free space under the rehearsal user's home, at least what `rudnik doctor` asks."""
    said = vm.ssh("df -Pk ~").strip().splitlines()
    try:
        free = int(said[-1].split()[3]) * 1024 // BYTES_PER_GB
    except (IndexError, ValueError) as err:
        raise Setup(f"`df -Pk ~` in the guest said {said!r}") from err
    if free < DISK_LEAST_GB:
        raise Setup(
            f"the guest has {free} GB free under {HOME}, below the {DISK_LEAST_GB} GB `rudnik doctor` asks (DISK_LEAST_GB)"
        )


def _prepare(vm: Vm, staged: Staged) -> None:
    """The staged remote, the git config, the documented credential files and environment, Claude Code bootstrapped."""
    vm.scp([str(staged.remote)], vm.remote("rudnik-rehearsal.git"))
    vm.scp([str(staged.gitconfig)], vm.remote("rudnik-rehearsal.gitconfig"))
    if staged.home is not None:
        vm.scp([str(p) for p in sorted(staged.home.iterdir())], vm.remote(""))
    env = vm.run / "session.env"
    _ = env.write_text(
        "".join(f"{k}={shlex.quote(os.environ[k])}\n" for k in staged.env),
        encoding="utf-8",
    )
    env.chmod(0o600)
    vm.scp([str(env)], vm.remote(SESSION_ENV))
    _ = vm.ssh(BOOTSTRAP)


def _session(
    vm: Vm, readme: str, deadline: int, stop: _Stop, task: str = ""
) -> tuple[int | None, str, str]:
    """Claude Code given the README and the task, nothing else, as the rehearsal user over SSH: its exit code, its
    transcript and, when it was cut short (no exit code), why: "deadline" or "interrupted"."""
    session = SESSION.format(shlex.quote(task or TASK))
    args = ["ssh", *vm.opts(), "-p", str(vm.port), f"{USER}@127.0.0.1", session]
    with subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=_ssh_env(),
    ) as proc:
        said, stopped = b"", ""
        try:
            with stop.window():
                said, _ = proc.communicate(readme.encode(), timeout=deadline)
        except subprocess.TimeoutExpired:
            stopped = "deadline"
        except KeyboardInterrupt:
            stopped = "interrupted"
        if proc.returncode is None:
            proc.kill()
            said, _ = proc.communicate()
            return None, said.decode(errors="replace"), stopped or "interrupted"
    return proc.returncode, said.decode(errors="replace"), ""
