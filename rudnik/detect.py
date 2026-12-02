"""The machine: what the box is, read from its files and tools, and the limits the kit derives from it."""

import os
import platform
import re
import shutil
import socket
import subprocess
from collections.abc import Mapping
from pathlib import Path

from rudnik import conf

Table = dict[str, object]

GPU_SECONDS = 5
RUNTIME_SECONDS = 10
KIB_PER_GB = 1024 * 1024
BYTES_PER_GB = 1024 * 1024 * 1024
LEAST_GB = 6  # the floors of limits (spec 378): the box, a gate, a build, 2 GB each
GATE_MINUTES = 60
BUILD_MINUTES = 30
KERNEL_WORD = 2  # "Linux version <kernel> ..."
OFF = "off (config.toml)"
CLI_LOGINS = ("file", "token")
VERSION_SECONDS = 5
# A build hash after the version is kept: Cursor names its downloads `2026.12.02-5c6ebdc` (spec 369).
VERSION = re.compile(r"\d+(?:\.\d+)+(?:-[0-9a-f]{7,40}\b)?")
UNKNOWN_VERSION = "?"
# A Mac's container VM, as its runtime reports it: cores, then memory in bytes (spec 277).
MAC_ASK = {"podman": "{{.Host.CPUs}} {{.Host.MemTotal}}", "docker": "{{.NCPU}} {{.MemTotal}}"}  # fmt: skip


def _text(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _whole(text: str) -> int | None:
    """A whole number written in ASCII digits; None for anything else (`max`, `²`, garbage)."""
    text = text.strip()
    return int(text) if text.isascii() and text.isdigit() else None


def _os_release(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        name, sep, value = line.partition("=")
        if sep:
            fields[name.strip()] = value.strip().strip("\"'")
    return fields


def cores(root: Path) -> int:
    """The cores this process may run on, capped by the cgroup's cpu.max under root; `just check` halves it (spec 351)."""
    cores = (
        len(os.sched_getaffinity(0))
        if hasattr(os, "sched_getaffinity")
        else os.cpu_count() or 1
    )
    quota, _, period = _text(root, "sys/fs/cgroup/cpu.max").partition(" ")
    share, every = _whole(quota), _whole(period)
    if share is not None and every:
        cores = min(cores, share // every)
    return max(1, cores)


def _ram_gb(root: Path) -> int:
    kib = 0
    for line in _text(root, "proc/meminfo").splitlines():
        name, _, rest = line.partition(":")
        if name == "MemTotal":
            kib = _whole(rest.strip().removesuffix("kB")) or 0
    limit = _whole(_text(root, "sys/fs/cgroup/memory.max"))
    if limit is not None:
        return min(kib // KIB_PER_GB, limit // BYTES_PER_GB)
    return kib // KIB_PER_GB


def _disk_free_gb() -> int:
    where = conf.state_path()
    while not where.exists() and where != where.parent:
        where = where.parent
    try:
        return shutil.disk_usage(where).free // BYTES_PER_GB
    except OSError:
        return 0


def _answer(seconds: int, *argv: str) -> str | None:
    """The tool's output when it exits 0 within seconds and prints something; else None, never an exception."""
    try:
        # argv is always one of this module's literal tool commands, never input.
        done = subprocess.run(argv, capture_output=True, timeout=seconds, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # Bytes, decoded leniently: a tool that printed something answered, whatever its encoding.
    printed = done.stdout.decode("utf-8", errors="replace")
    return printed if done.returncode == 0 and printed.strip() else None


def _gpu(root: Path) -> str:
    answer = _answer(
        GPU_SECONDS,
        "nvidia-smi",
        "--query-gpu=name,memory.total",
        "--format=csv,noheader",
    )
    lines = (answer or "").strip().splitlines()
    if lines:
        return lines[0].strip()
    dri = root / "dev" / "dri"
    return "render" if dri.is_dir() and any(dri.glob("renderD*")) else "none"


def _runtime() -> str:
    for tool in ("podman", "docker"):
        if _answer(RUNTIME_SECONDS, tool, "info") is not None:
            return tool
    return "none"


def _mac() -> Table:
    """A Mac (spec 277): its containers run in the runtime's Linux VM, so its cores and memory are the VM's (podman
    machine's or Docker Desktop's); with no runtime, the Mac's own."""
    runtime = _runtime()
    asked = _answer(RUNTIME_SECONDS, runtime, "info", "--format", MAC_ASK[runtime]) if runtime in MAC_ASK else None  # fmt: skip
    cores, memory = [*map(_whole, (asked or "").split()), None, None][:2]
    memory = memory or _whole(_answer(RUNTIME_SECONDS, "sysctl", "-n", "hw.memsize") or "") or 0  # fmt: skip
    version = (_answer(RUNTIME_SECONDS, "sw_vers", "-productVersion") or "unknown").strip()  # fmt: skip
    return {"os": "macOS", "version": version, "kernel": platform.release(), "wsl": False, "arch": platform.machine(),
            "box": socket.gethostname().split(".")[0], "cores": cores or os.cpu_count() or 1,
            "ram_gb": memory // BYTES_PER_GB, "disk_free_gb": _disk_free_gb(), "gpu": "none", "runtime": runtime}  # fmt: skip


def machine(root: str = "/") -> Table:
    """What the box is, read from the files under root and the tools on PATH; a Mac's from its own tools (spec 277)."""
    if platform.system() == "Darwin":
        return _mac()
    base = Path(root)
    release = _os_release(_text(base, "etc/os-release"))
    version = _text(base, "proc/version")
    words = version.split()
    return {
        "os": release.get("NAME", "unknown"),
        "version": release.get("VERSION_ID", "unknown"),
        "kernel": words[KERNEL_WORD] if len(words) > KERNEL_WORD else "unknown",
        "wsl": "microsoft" in version.lower(),
        "arch": platform.machine(),
        "box": socket.gethostname().split(".")[0],
        "cores": cores(base),
        "ram_gb": _ram_gb(base),
        "disk_free_gb": _disk_free_gb(),
        "gpu": _gpu(base),
        "runtime": _runtime(),
    }


def off(name: str, kind: object) -> bool:
    """Whether config.toml's own `use = false` switches off a seat its CLI logs in (spec 143); a key seat keeps spec 030's door."""
    tables = conf.mine().get("seats")
    seat = tables.get(name) if conf.is_table(tables) else None
    return kind in CLI_LOGINS and conf.is_table(seat) and seat.get("use") is False


def version(binary: str, env: Mapping[str, str]) -> str:
    """The first version in `<binary> --version`, stdout before stderr; `?` when it cannot be had."""
    try:
        done = subprocess.run(
            [binary, "--version"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=VERSION_SECONDS,
            env=dict(env),
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN_VERSION
    found = VERSION.search(done.stdout) or VERSION.search(done.stderr)
    return found.group(0) if found else UNKNOWN_VERSION


def _clamp(number: int, low: int, high: int) -> int:
    return max(low, min(number, high))


def limits(found: Table, build_seats: int = 1, kept_gb: int = 0) -> Table:
    """The slots and the gate's and a build's memory, cores and minutes for a machine of found's cores and ram_gb, less kept_gb (spec 378)."""
    cores, ram = found["cores"], found["ram_gb"]
    if not isinstance(cores, int) or not isinstance(ram, int):
        raise TypeError(f"limits needs whole cores, ram_gb: {cores!r}, {ram!r}")
    ram -= kept_gb
    slots = max(1, min(cores // 4, (ram - 4) // 8, 2 * build_seats))
    gate_mem = _clamp(ram // 4, 2, 16)
    return {
        "slots": slots,
        "gate": {
            "mem_gb": gate_mem,
            "cpus": max(1, cores // 2),
            "minutes": GATE_MINUTES,
        },
        "build": {
            "mem_gb": _clamp((ram - 2 - gate_mem) // slots, 2, 8),
            "cpus": min(4, cores),
            "minutes": BUILD_MINUTES,
        },
    }
