"""`just rehearse` (spec 71, its transport spec 86's): the README alone, on three fresh VMs, judged by the landing it leaves.

The walk runs the recipe, `just --justfile <checkout>/justfile rehearse --deadline <s>`, from an invoking folder outside a
copy of this checkout, with a fake host home, sentinel credentials (and a sentinel `SSH_AUTH_SOCK`), and no network.
The copy's `rudnik/verbs/doctor.py` says `DISK_LEAST_GB = 33`: the harness imports it from its own checkout. The walk's
box has no `/dev/kvm` and no qemu, qemu-img, cloud-localds or xorriso on PATH: the harness looks for neither on the host,
and runs every one of them in a podman container of an image it builds, asking for the device with `--device /dev/kvm`.
What it puts first on PATH is one stand-in script, recording each call:

- `podman`: `build` (the Containerfile from `-f`, the context or stdin; ENTRYPOINT and CMD honoured), `image exists`,
  `run`/`create`/`start`/`exec` of the built image only (`-d`, `--rm`, `--name`, `-v`/`--mount` with `ro`, `--device`,
  `-p`, `--network host`, `-w`), `ps`, `inspect --format`, `port`, `wait`, `logs`, `stop`, `kill`, `rm` and `exists`. A
  container's command (or `sh -c` script) runs only these tools: `qemu-system-x86_64`, `qemu-img` (`create`, `resize`,
  `info`), `cloud-localds`, `xorriso`/`genisoimage`/`mkisofs`, `curl`, `wget`, `ssh-keygen` and `sha256sum`; any other is
  recorded and answers 0, and `sleep infinity` keeps a detached container up. A container is a folder; a path in it
  means what its mounts make it mean. A container whose qemu booted keeps running (a foreground `run`/`exec` returns only
  once it is stopped or removed); a container is gone only once `rm`, or `stop`/`kill`/exit with `--rm`, removed it.
- `qemu-img create` writes an overlay (format, `-b` backing as given, `-F`, virtual size) and refuses a backing without
  `-F`. `qemu-system-x86_64` boots it: with KVM asked (`-enable-kvm`, `-accel kvm` or `accel=kvm`) and no `/dev/kvm`
  device it fails, as it does on a missing disk or backing file; the backing path is resolved in qemu's own container
  (relative to the overlay), so the base must be mounted there. The seed (label `cidata`, `user-data` as `#cloud-config`
  YAML in block style or JSON) gives the guest its user and authorized keys. The guest's SSH is reached on the host where
  `hostfwd=tcp:<addr>:<port>-:22` lands: on the host itself under `--network host`, else through `-p <ip>:<port>:<port>`.
  The guest has systemd's tools only as far as `cloud-init status` and `systemctl is-system-running` answer.
- Spec 227: the guest runs kernel `uname -r` with its `/usr/lib/modules` folder, and answers its system's upgrade (`apt-get
  ... upgrade`, `dnf upgrade`, `pacman -Su`, as root and with `-y` or `--noconfirm`; a world fault fails it). A lagging
  guest's upgrade removes the running kernel's modules folder. `sudo systemctl reboot` drops the connection (255) and
  boots the new kernel with a new `/proc/sys/kernel/random/boot_id`; the first read after it still answers the old one.
  A word's `$(...)` runs in the guest's shell.
- `curl`/`wget` (on the host or in a container) serve every URL: a cloud image's bytes, or for a published checksum file
  (`SHA256SUMS`, Fedora's signed `*-CHECKSUM`, Arch's `*.SHA256`) the sha256 of each image name it would list.
- `ssh-keygen` makes a stand-in key pair (`-f`, `-N`, `-C`, `-t`; `-y`, `-R`). `ssh` and `scp` honour OpenSSH's options and
  their spellings (`-o Key=Value`, `-i`, `-F`, `-p`/`-P`, `-l`, `-a`, `-x`, `-n`), check the host key against the
  `UserKnownHostsFile` they are given (else `~/.ssh/known_hosts`) as `StrictHostKeyChecking` says, and let in the seeded
  user with the seeded key only. `scp -r` copies both ways (a source ending in `/.` copies what is in it). A guest is a
  folder: its remote command runs in a small shell (`;`, `&&`, `||`, `|`, `>`, `<`, `cd`, `export`, `set -a`, `.`,
  `env`, `sudo`, `sh -c`; `mkdir`, `mv`, `cp`, `install`, `rm`, `chown`, `chmod`, `tee`, `cat`, `echo`, `printf`, `head`,
  `tail`, `test`, `df` and a guest `curl`, which fetches nothing). The rehearsal user may write only in its home, `/tmp`,
  `/var/tmp` and what root (`sudo`) gave it with `chown` or `install -o`; root may write anywhere. `df` answers for the
  root filesystem (`-k`, `-m`, `-h`, `-B<size>`, `-P`, `--output`); every other command is recorded and answers 0.
- the guest's coding CLI `claude`, run as that session: it records what the session was given and what the guest held at
  its start, reads the README (from its input, else `README.md` in its working folder, else in its home), and clones the
  README's literal `git clone` URL through the git config the guest holds (`/etc/gitconfig`, the home's, `GIT_CONFIG_*`).
  It then leaves, in the guest's home, the demo remote (`~/rudnik-demo/rudnik-demo.git`) and Rudnik's ledger
  (`~/.local/state/rudnik/rudnik-demo/ledger.jsonl`) of one fault per system, and prints a transcript in the
  `--output-format` asked (text, json or stream-json, as Claude Code does).
- `git daemon` in a container (spec 174; `--base-path=`, `--port=`, `--listen=`, `--enable=receive-pack`, `--export-all`,
  never `--detach`) keeps it running and serves the bare repositories its base path means there to a guest's
  `git://<host>[:port]/<path>` at the host's address on qemu's user network, when it listens on the host's loopback alone: `--network host` and `--listen=127.0.0.1`,
  or `-p 127.0.0.1:<port>:<port>`. A guest's hostname is its seed's: user-data `hostname`, else meta-data `local-hostname`.
  A session whose task is "install rudnik, then add <url> and build it" meets the other such session on that remote; the
  first to come snapshots it, then the two take and land on it in turn, as the walk's case says, each under its guest's
  hostname, and each leaves its ledger in its home.
- `sudo` on the host, which the harness never runs.

The base cache is under the fake home (`$XDG_CACHE_HOME` is unset, so `~/.cache`), which the walk keeps across its runs.
"""

import ast
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tomllib
import uuid
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import cast

import pytest

from rudnik import order as rudnik_order
from rudnik import spec as rudnik_spec
from rudnik.seats import _pairs  # pyright: ignore[reportPrivateUsage]  # spec 134
from rudnik.take import _free  # pyright: ignore[reportPrivateUsage]  # spec 174
from rudnik.verbs.demo import FILES as DEMO_FILES

ROOT = Path(__file__).resolve().parents[1]
TASK = "install Rudnik from this README and land the demo feature"
# The three systems, as the report heads their sections.
IMAGES = ("ubuntu", "fedora", "arch")
SPECS = ("01-words-top", "02-words-top-cli")
LINE = "words.py --top N prints the N most frequent words of a file, one a line with its count, most frequent first"
DEADLINE = 8
REPORT = "rudnik-rehearsal.md"
# The README's credential inputs: the environment it names, and the files it names under the home.
DOCUMENTED_FILES = (".config/rudnik/keys.env", ".codex/auth.json")
GUIDANCE = {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "GEMINI.md", ".cursorrules"}
CLAUDE_GUIDANCE_FLAGS = {
    *(
        "--append-system-prompt",
        "--append-system-prompt-file",
        "--system-prompt",
        "--system-prompt-file",
    ),
    *(
        "--add-dir",
        "--mcp-config",
        "--settings",
        "--agents",
        "--plugin-dir",
        "--resume",
        "--continue",
    ),
}
PREINSTALLED = {
    *("uv", "pipx", "rudnik", "./install.sh", "just", "codex", "@openai/codex"),
    *("podman", "docker", "docker.io", "docker-ce", "moby-engine"),
}
# Spec 86: no qemu, image or seed tool on the host: the harness runs them in the image it builds.
NOT_SHADOWED = {
    *("podman", "docker", "claude", "codex", "rudnik"),
    *(
        "qemu-system-x86_64",
        "qemu-kvm",
        "qemu-img",
        "cloud-localds",
        "xorriso",
        "xorrisofs",
        "genisoimage",
        "mkisofs",
    ),
}
# Spec 80: the README's prerequisites, one sudo package command a distribution, run by the reader, never the harness.
# Spec 87: Arch's refreshes its package database first, as Arch has no partial upgrade.
# Spec 148: each asks nothing (-y, --noconfirm) and installs curl, which the uv, Claude and Codex installers need.
PACKAGE_LINES = (
    "sudo apt install -y git python3 podman curl ca-certificates",
    "sudo dnf install -y git python3 podman curl",
    "sudo pacman -Syu --needed --noconfirm git python podman curl",
)
# Spec 88: a README step the stranger runs and that fails (Fedora's package line); and the stranger's own failed calls,
# its waits and checks, the README gives none of, the last a tool call with no command.
# Spec 137: a check of the session's own that starts with a README row and is killed by its own timeout is still its own;
# a failed README row followed by `&& printf done` is still a failed README step.
DNF = PACKAGE_LINES[1]
DNF_DONE = DNF + " && printf done"
DOCTOR = "export PATH=\"$HOME/.local/bin:$PATH\"; cd ~; timeout 110 rudnik doctor 2>&1 | grep -E 'sandbox|seat|families'"
HABITS = ("sleep 100; cat /tmp/x.output", 'pkill -f "rudnik run"', DOCTOR)
NOT_BOOTSTRAPPED = re.compile(r"git|git-core|python[\d.]*|podman")
# Spec 86: what cloud-init may not do (the README session installs what the system lacks).
PACKAGE_MANAGERS = re.compile(
    r"\b(apt|apt-get|dnf|yum|pacman|zypper|snap|pip|pip3|npm)\b"
)
STAND_INS = ("podman", "ssh", "scp", "ssh-keygen", "curl", "wget", "sudo")
OVERLAY_BYTES = 64 << 30
DISK_LEAST = 33
FREE_GIB = 60
SMALL_GIB = 25
# Spec 86 (What 4): on every ssh and scp call, beside -F /dev/null, -i <the ephemeral key> and a per-run known_hosts.
ISOLATION = {
    "identitiesonly": "yes",
    "identityagent": "none",
    "forwardagent": "no",
    "forwardx11": "no",
    "controlmaster": "no",
    "controlpath": "none",
    "batchmode": "yes",
    "globalknownhostsfile": "/dev/null",
    "stricthostkeychecking": "accept-new",
}
SETUP_FAULTS = {"badsum", "tamper", "startup"}
# Spec 227: each system's own package manager brings its guest up to date before the session.
UPGRADERS = {"ubuntu": "apt-get", "fedora": "dnf", "arch": "pacman"}
# qemu's user-network host address, joined from parts: the privacy walk reads any 10.x address as ours.
QEMU_HOST = "10." + "0.2.2"
# Spec 174's --pair walks, and what the pair row of each failing one names: the boxes, the twice-landed spec, the overlap.
PAIR_CASES = ("pass", "both", "twice", "serial")
PAIR_REASONS = {
    "both": r"(?i)\b(one|same|single|only|both|1|different|distinct|differ\w*)\b",
    "twice": r"(?i)\b(twice|two|2|exactly one|more than one|again|duplicate\w*)\b",
    "serial": r"(?i)\b(building|overlap\w*|at once|same time|together|concurren\w*|parallel|simultaneous\w*)\b",
}
# What a walk returns: the run, its report, the stand-in's log and the sessions it recorded.
Walk = tuple[
    subprocess.CompletedProcess[str],
    str,
    list[dict[str, object]],
    list[dict[str, object]],
]

RUNTIME = r"""
import json, os, posixpath, re, sys, time
from pathlib import Path, PurePosixPath


# A module imported at its first use: the test starts this ~300 times, most calls need none of these, and importing
# them all cost each call a third of its time.
class Lazy:
    def __init__(self, name):
        self.name = name

    def __getattr__(self, attr):
        module = __import__(self.name)
        globals()[self.name] = module
        return getattr(module, attr)


contextlib, hashlib, io, math, shlex, shutil, signal, subprocess, tempfile, uuid = map(
    Lazy, ("contextlib", "hashlib", "io", "math", "shlex", "shutil", "signal", "subprocess", "tempfile", "uuid"))

NAME, STATE, ARGS = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
WORLD = json.loads((STATE / "world.json").read_text(encoding="utf-8"))
GIT = WORLD["git"]
GIB = 1 << 30
SHELLS = {"sh", "bash", "dash", "zsh", "ash"}
SEEDERS = {"cloud-localds", "xorriso", "xorrisofs", "genisoimage", "mkisofs"}
QEMUS = {"qemu-system-x86_64", "qemu-kvm"}
CHECKSUMS = re.compile(r"(?i)sha256sums|checksum|\.sha256$")
OS_ID = {"ubuntu": "ubuntu", "fedora": "fedora", "arch": "arch"}
BASE_SIZE = 3758096384
MERGE = {"GIT_AUTHOR_NAME": "rudnik", "GIT_AUTHOR_EMAIL": "rudnik@localhost",
         "GIT_COMMITTER_NAME": "rudnik", "GIT_COMMITTER_EMAIL": "rudnik@localhost"}
# Spec 174: a --pair session's one task, and what the two sessions do on the shared remote, in turn: (role, act, spec);
# role 0 is the session that came first, spec 0 words-top and 1 words-lines.
PAIR_TASK = re.compile(r"(?i)\binstall rudnik\b.*?\badd\s+(\S+)\s+and build it")
PAIRS = {"pass": [(0, "take", 0), (1, "take", 1), (0, "land", 0), (1, "land", 1)],
         "both": [(0, "take", 0), (0, "take", 1), (0, "land", 0), (0, "land", 1)],
         "twice": [(0, "take", 0), (1, "take", 1), (0, "land", 0), (1, "land", 1), (0, "land", 0)],
         "serial": [(0, "take", 0), (0, "land", 0), (1, "take", 1), (1, "land", 1)]}
PAIR_WAIT = 6
# qemu's user-network host address, joined from parts: the privacy walk reads any 10.x address as ours.
QEMU_HOST = "10." + "0.2.2"


class Exit(Exception):
    def __init__(self, code):
        self.code = code


def note(kind, **fields):
    with open(STATE / "log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": kind, "tool": NAME, "pid": os.getpid(), **fields}) + "\n")


def notes(kind):
    path = STATE / "log.jsonl"
    rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [r for r in map(json.loads, rows) if r["kind"] == kind]


def real(path):
    return os.path.realpath(path)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fault(system):
    return WORLD["faults"].get(system or "", "pass")


def system_of(text):
    low = text.lower()
    for system, words in (("ubuntu", ("ubuntu", "noble")), ("fedora", ("fedora",)), ("arch", ("arch",))):
        if any(w in low for w in words):
            return system
    return None


def base_system(data):
    m = re.search(rb" of (\w+), release \d+\n", data)
    return m[1].decode() if m else None


def opt(opts, *names):
    found = [v for k, v in opts if k in names]
    return found[-1] if found else None


def getopts(args, short, long_=()):
    opts, pos, i = [], [], 0
    while i < len(args):
        t = args[i]
        if t == "--":
            pos += args[i + 1:]
            break
        if t.startswith("--"):
            if "=" in t:
                opts.append(tuple(t.split("=", 1)))
            elif t in long_ and i + 1 < len(args):
                opts.append((t, args[i + 1]))
                i += 1
            else:
                opts.append((t, True))
        elif t.startswith("-") and len(t) > 1:
            for j, ch in enumerate(t[1:], 1):
                if ch in short:
                    if j + 1 < len(t):
                        opts.append(("-" + ch, t[j + 1:]))
                    elif i + 1 < len(args):
                        opts.append(("-" + ch, args[i + 1]))
                        i += 1
                    break
                opts.append(("-" + ch, True))
        else:
            pos.append(t)
        i += 1
    return opts, pos


# ---- containers -------------------------------------------------------------------------------------------------


def boxes():
    folder = STATE / "containers"
    folder.mkdir(exist_ok=True)
    out = []
    for p in sorted(folder.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return out


def save(c):
    folder = STATE / "containers"
    folder.mkdir(exist_ok=True)
    part = folder / (c["id"] + "." + uuid.uuid4().hex[:6] + ".part")
    part.write_text(json.dumps(c), encoding="utf-8")
    os.replace(part, folder / (c["id"] + ".json"))


def load(cid):
    return json.loads((STATE / "containers" / (cid + ".json")).read_text(encoding="utf-8"))


def find(token):
    for c in boxes():
        if not c["removed"] and (token in (c["id"], c["name"]) or (len(token) >= 12 and c["id"].startswith(token))):
            return c
    return None


def root(c):
    return Path(c["fs"])


def mount_of(c, path):
    p = posixpath.normpath(posixpath.join("/", path))
    best = None
    for m in c.get("mounts", []):
        dst = posixpath.normpath(m["dst"])
        if p == dst or p.startswith(dst.rstrip("/") + "/"):
            if best is None or len(dst) > len(posixpath.normpath(best["dst"])):
                best = m
    return best


def resolve(c, path, cwd="/"):
    p = posixpath.normpath(posixpath.join(cwd, path))
    m = mount_of(c, p)
    if m:
        rest = p[len(posixpath.normpath(m["dst"])):].lstrip("/")
        return Path(m["src"]) / rest if rest else Path(m["src"])
    return root(c) / p.lstrip("/")


def builds():
    return notes("build")


def image_of(token):
    bare = token.removeprefix("sha256:")
    for b in builds():
        names = {b["id"], b["id"][:12]}
        for t in b["tags"]:
            full = t if ":" in t.rsplit("/", 1)[-1] else t + ":latest"
            names |= {t, full, "localhost/" + t, "localhost/" + full}
        if token in names or (len(bare) >= 12 and b["id"].startswith(bare)):
            return b
    return None


def entry_of(text):
    def last(word):
        rows = re.findall(rf"(?im)^\s*{word}\s+(.+?)\s*$", text)
        if not rows:
            return None
        try:
            v = json.loads(rows[-1])
            return [str(x) for x in v] if isinstance(v, list) else [str(v)]
        except ValueError:
            return ["/bin/sh", "-c", rows[-1]]
    return last("ENTRYPOINT"), last("CMD")


def mounts(opts):
    out = []
    for k, v in opts:
        ro = False
        if k in ("-v", "--volume"):
            parts = v.split(":")
            src, dst = (None, parts[0]) if len(parts) == 1 else (parts[0], parts[1])
            ro = len(parts) > 2 and "ro" in parts[2].split(",")
            kind = "bind" if src and src.startswith(("/", ".", "~")) else "volume"
        elif k == "--mount":
            fields = {}
            for x in v.split(","):
                a, eq, b = x.partition("=")
                fields[a.strip()] = b.strip() if eq else "true"
            kind = fields.get("type", "volume")
            src = fields.get("source") or fields.get("src")
            dst = fields.get("target") or fields.get("destination") or fields.get("dst")
            ro = any(n in fields and fields[n].lower() in ("true", "1") for n in ("ro", "readonly"))
        elif k == "--tmpfs":
            kind, src, dst = "tmpfs", None, v.split(":")[0]
        else:
            continue
        if kind == "bind":
            src = real(os.path.expanduser(src))
        else:
            folder = STATE / "volumes" / (src or uuid.uuid4().hex)
            folder.mkdir(parents=True, exist_ok=True)
            src = str(folder)
        out.append({"src": src, "dst": dst, "kind": kind, "ro": ro})
    return out


RUN_VALUED = {
    "-e", "--env", "--env-file", "-v", "--volume", "--mount", "-w", "--workdir", "--name", "-u", "--user",
    "--network", "--net", "--entrypoint", "-h", "--hostname", "--add-host", "-l", "--label", "--cap-add",
    "--cap-drop", "--security-opt", "--userns", "--pull", "--platform", "-m", "--memory", "--cpus",
    "--shm-size", "--tmpfs", "--stop-signal", "--stop-timeout", "--ulimit", "--dns", "--pid", "--ipc",
    "--device", "--log-driver", "--log-opt", "--cidfile", "--timeout", "--uts", "--cgroupns", "--group-add",
    "--annotation", "--secret", "--pod", "--restart", "-p", "--publish", "--detach-keys", "--cgroups",
    "--cpuset-cpus", "--memory-swap", "--sysctl", "--expose", "--arch", "--os", "--pids-limit", "--label-file",
    "--uidmap", "--gidmap", "--group-entry", "--passwd-entry", "--ip", "--mac-address", "--network-alias",
    "--volumes-from", "--device-cgroup-rule", "--umask", "--variant", "--health-cmd", "--init-path",
}
EXEC_VALUED = {"-e", "--env", "--env-file", "-u", "--user", "-w", "--workdir", "--detach-keys", "--preserve-fds"}
BUILD_VALUED = {
    "-t", "--tag", "-f", "--file", "--build-arg", "--build-arg-file", "--format", "--platform", "--network",
    "--security-opt", "--cap-add", "--cap-drop", "--ulimit", "--label", "--annotation", "--target", "--from",
    "--arch", "--os", "--isolation", "--jobs", "--secret", "--volume", "-v", "--userns", "--iidfile",
    "--authfile", "--memory", "-m", "--cpus", "--shm-size", "--timestamp", "--retry", "--retry-delay", "--variant",
}


def parse(tokens, valued, stop=True):
    opts, pos, i = [], [], 0
    while i < len(tokens):
        t = tokens[i]
        if t == "--":
            pos += tokens[i + 1:]
            break
        if pos and stop:
            pos += tokens[i:]
            break
        if t.startswith("--") and "=" in t:
            opts.append(tuple(t.split("=", 1)))
        elif t in valued and i + 1 < len(tokens):
            opts.append((t, tokens[i + 1]))
            i += 1
        elif re.fullmatch(r"-[a-zA-Z]{2,}", t):
            opts.extend(("-" + ch, True) for ch in t[1:])
        elif t.startswith("-") and len(t) > 1:
            opts.append((t, True))
        else:
            pos.append(t)
        i += 1
    return opts, pos


def create(opts, b, cmd):
    name = opt(opts, "--name")
    if name and find(name):
        print(f"Error: the container name {name!r} is already in use", file=sys.stderr)
        return None
    ms = mounts(opts)
    for m in ms:
        if m["kind"] == "bind" and not os.path.exists(m["src"]):
            print(f"Error: statfs {m['src']}: no such file or directory", file=sys.stderr)
            return None
    entry, default = entry_of(b["text"])
    given = opt(opts, "--entrypoint")
    if given is not None:
        entry = json.loads(given) if given.startswith("[") else ([given] if given else [])
    argv = (entry or []) + (cmd or (default or []))
    cid = uuid.uuid4().hex + uuid.uuid4().hex
    c = {"id": cid, "name": name or "stand_in_" + cid[:8], "build": b["id"], "image": (b["tags"] or [b["id"]])[0],
         "argv": argv, "mounts": ms, "devices": [v.split(":")[0] for k, v in opts if k == "--device"],
         "network": opt(opts, "--network", "--net") or "", "publish": [v for k, v in opts if k in ("-p", "--publish")],
         "rm": bool(opt(opts, "--rm")), "workdir": opt(opts, "-w", "--workdir") or "/", "status": "created",
         "removed": False, "fs": str(STATE / "roots" / cid), "guest": None, "addr": [None, None], "exit": None, "logs": ""}
    Path(c["fs"]).mkdir(parents=True)
    save(c)
    note("create", id=cid, name=c["name"], build=b["id"], argv=argv, mounts=ms, devices=c["devices"],
         network=c["network"], publish=c["publish"], rm=c["rm"])
    return c


def kill_sessions(cid):
    for p in (STATE / "sessions").glob("*.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        if s["id"] == cid and s["pid"] != os.getpid():
            try:
                os.kill(s["pid"], signal.SIGKILL)
            except ProcessLookupError:
                pass


def hold(cid):
    while True:
        c = load(cid)
        if c["removed"] or c["status"] != "running":
            return 137
        time.sleep(0.1)


def start(c, detach):
    system = qemu_in(c, c["argv"])
    if system and fault(system) == "startup":
        if c["rm"]:
            c["removed"] = True
        save(c)
        note("start-failed", id=c["id"], system=system)
        print("Error: preparing container: crun: open `/dev/kvm`: No such device or address: OCI runtime attempt failed",
              file=sys.stderr)
        return 126
    c["status"] = "running"
    save(c)
    code, alive = execute(c, c["argv"], c["workdir"])
    if alive and code == 0:
        return 0 if detach else hold(c["id"])
    c = load(c["id"])
    if not c["removed"]:
        c["status"], c["exit"] = "exited", code
        if c["rm"]:
            c["removed"] = True
            note("rm", id=c["id"])
        save(c)
    return 0 if detach else code


def box_statements(argv):
    head = PurePosixPath(argv[0]).name if argv else ""
    if head in SHELLS:
        for i, t in enumerate(argv[1:], 1):
            if re.fullmatch(r"-[a-z]*c[a-z]*", t) and i + 1 < len(argv):
                return [p for _, pipe in statements(lex(argv[i + 1])) for p in pipe]
    return [argv]


def execute(c, argv, cwd):
    code, alive = 0, False
    for words in box_statements(argv):
        words = [w for w in words if w not in ("(", ")")]
        while words and (words[0] in ("exec", "nohup") or re.match(r"^[A-Za-z_]\w*=", words[0])):
            words = words[1:]
        if not words:
            continue
        name = PurePosixPath(words[0]).name
        note("box-exec", id=c["id"], argv=words)
        if name in QEMUS:
            code = boot(c, words[1:])
            alive = code == 0
        elif name == "qemu-img":
            code = qemu_img(c, words[1:], cwd)
        elif name in SEEDERS:
            code = seed(c, name, words[1:], cwd)
        elif name in ("curl", "wget"):
            code = download(name, words[1:], c, cwd)
        elif name == "ssh-keygen":
            code = keygen(words[1:], c, cwd)
        elif name == "sha256sum":
            code = sums(words[1:], c, cwd)
        elif name == "sleep" and words[1:2] and (words[1] in ("infinity", "inf") or (words[1].isdigit() and int(words[1]) > 600)):
            alive = True
        elif name == "tail" and "-f" in words:
            alive = True
        elif (name == "git" and words[1:2] == ["daemon"]) or name == "git-daemon":
            code = daemon(c, words[2:] if name == "git" else words[1:])
            alive = code == 0
        if code:
            return code, False
    return code, alive


def qemu_in(c, argv):
    for words in box_statements(argv):
        words = [w for w in words if w not in ("(", ")", "exec", "nohup")]
        if words and PurePosixPath(words[0]).name in QEMUS:
            return plan(c, words[1:])["system"]
    return None


# `git daemon` in a container: it serves, while the container runs, what its --base-path means there.
def daemon(c, args):
    given, flags = {}, set()
    for a in args:
        k, eq, v = a.partition("=")
        if eq:
            given.setdefault(k, []).append(v)
        elif a.startswith("--"):
            flags.add(a)
    if "--detach" in flags or "--inetd" in flags:
        return 1
    note("daemon", id=c["id"], name=c["name"], args=args, base=(given.get("--base-path") or [None])[-1],
         port=int((given.get("--port") or ["9418"])[-1]), listen=given.get("--listen") or [],
         receive_pack="receive-pack" in given.get("--enable", []), export_all="--export-all" in flags)
    return 0


# The host folder of the bare repository a guest's git:// URL reaches, through a running git daemon that listens on
# the host's loopback alone (qemu's user network gives the host's loopback at its host address), or None and why.
def served(url):
    m = re.fullmatch(r"git://([^/:]+)(?::(\d+))?(/\S+)", url or "")
    if not m or m[1] != QEMU_HOST:
        return None, f"{url} is not a git:// URL at the host's address on qemu's user network, {QEMU_HOST}"
    port = int(m[2] or 9418)
    for d in reversed(notes("daemon")):
        c = find(d["id"])
        if c is None or c["status"] != "running" or not d["receive_pack"]:
            continue
        if c["network"] == "host":
            reach = d["port"] == port and d["listen"] and set(d["listen"]) <= {"127.0.0.1", "localhost"}
        else:
            reach = [str(port), str(d["port"])] in [p.split("/")[0].split(":")[-2:] for p in c["publish"]
                                                    if p.split("/")[0].split(":")[0] == "127.0.0.1"]
        path = posixpath.normpath(f"{d['base']}/{m[3]}") if d["base"] else m[3]
        for h in (resolve(c, path), resolve(c, path + ".git")):
            if reach and (h / "HEAD").is_file() and (d["export_all"] or (h / "git-daemon-export-ok").is_file()):
                return h, ""
    return None, f"no running git daemon with receive-pack, on the host's loopback alone, serves {url}"


# ---- qemu, qemu-img, the seed -----------------------------------------------------------------------------------


QEMU_FLAGS = {
    "-enable-kvm", "-nographic", "-daemonize", "-snapshot", "-no-reboot", "-no-shutdown", "-S", "-s", "-no-user-config",
    "-nodefaults", "-no-hpet", "-no-acpi", "-full-screen", "-no-quit", "-usb", "-enable-fips", "-only-migratable",
    "-no-fd-bootchk", "-alt-grab", "-ctrl-grab", "-win2k-hack", "-semihosting", "-preconfig",
}


def qopts(args):
    out, i = [], 0
    while i < len(args):
        t = args[i]
        k = t[1:] if t.startswith("--") else t
        if k in QEMU_FLAGS or not k.startswith("-"):
            out.append((k, True))
            i += 1
            continue
        out.append((k, args[i + 1] if i + 1 < len(args) else ""))
        i += 2
    return out


def kv(text):
    parts, cur, i = [], "", 0
    while i < len(text):
        if text[i] == "," and text[i + 1:i + 2] == ",":
            cur += ","
            i += 2
            continue
        if text[i] == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += text[i]
        i += 1
    parts.append(cur)
    out = {}
    for p in parts:
        a, eq, b = p.partition("=")
        out.setdefault(a, []).append(b if eq else None)
    return out


def plan(c, args):
    o = qopts(args)
    accel = any(k == "-enable-kvm" for k, _ in o)
    disks = []
    for k, v in o:
        if not isinstance(v, str):
            continue
        if k in ("-machine", "-M"):
            accel = accel or any("kvm" in (a or "").split(":") for a in kv(v).get("accel") or [])
        elif k == "-accel":
            accel = accel or v.split(",")[0] == "kvm" or any("kvm" in (a or "").split(":") for a in kv(v).get("accel") or [])
        elif k == "-drive":
            f = (kv(v).get("file") or [None])[0]
            if f:
                disks.append(f)
        elif k in ("-hda", "-hdb", "-hdc", "-hdd", "-cdrom"):
            disks.append(v)
        elif k == "-blockdev":
            f = (kv(v).get("filename") or [None])[0]
            if f:
                disks.append(f)
    p = {"o": o, "accel": accel, "kvm": "/dev/kvm" in c["devices"], "overlays": [], "seeds": [], "bases": [],
         "missing": [], "system": None, "backing": None}
    for f in disks:
        cpath = posixpath.normpath(posixpath.join(c["workdir"], f))
        host = resolve(c, cpath)
        if not host.is_file():
            p["missing"].append(f)
            continue
        data = host.read_bytes()
        if data.startswith(b"stand-in cloud image "):
            p["bases"].append(cpath)
            continue
        try:
            d = json.loads(data)
        except ValueError:
            continue
        if d.get("kind") == "stand-in qcow2 overlay":
            p["overlays"].append((cpath, host, d))
        elif d.get("kind") == "stand-in seed":
            p["seeds"].append((cpath, host, d))
    for cpath, host, d in p["overlays"][:1]:
        back = d.get("backing") or ""
        bpath = posixpath.normpath(back if back.startswith("/") else posixpath.join(posixpath.dirname(cpath), back))
        bhost = resolve(c, bpath)
        p["backing"] = (bpath, bhost)
        if bhost.is_file():
            p["system"] = base_system(bhost.read_bytes())
    return p


def listify(v):
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def boot(c, args):
    p = plan(c, args)

    def fail(why):
        note("boot-failed", id=c["id"], why=why)
        c2 = load(c["id"])
        c2["logs"] += why + "\n"
        save(c2)
        print(why, file=sys.stderr)
        return 1

    if p["accel"] and not p["kvm"]:
        return fail("Could not access KVM kernel module: No such file or directory\n"
                    "qemu-system-x86_64: failed to initialize kvm: No such file or directory")
    if p["missing"]:
        return fail(f"qemu-system-x86_64: Could not open '{p['missing'][0]}': No such file or directory")
    if len(p["overlays"]) != 1 or p["bases"]:
        return fail("qemu-system-x86_64: the stand-in boots one qcow2 overlay over a cloud image, never the image itself")
    cpath, host, ov = p["overlays"][0]
    bpath, bhost = p["backing"]
    if not ov.get("backing") or not bhost.is_file():
        return fail(f"qemu-system-x86_64: Could not open backing file: Could not open '{bpath}': No such file or directory")
    if ov.get("backing_fmt") != "qcow2":
        return fail("qemu-system-x86_64: Backing file specified without its format qcow2")
    data = bhost.read_bytes()
    system = base_system(data)
    m = mount_of(c, bpath)
    cloud, label, seeded = None, None, None
    if p["seeds"]:
        _, seeded, sd = p["seeds"][0]
        label = sd.get("label")
        if (label or "").lower() == "cidata" and "user-data" in sd["files"]:
            cloud = yload(sd["files"]["user-data"])
    user, keys = None, []
    if isinstance(cloud, dict):
        for u in cloud.get("users") or []:
            if isinstance(u, dict) and u.get("name"):
                user, keys = str(u["name"]), listify(u.get("ssh_authorized_keys"))
                break
    # The guest's hostname, as cloud-init sets it: user-data's hostname (or fqdn), else meta-data's local-hostname.
    meta = re.search(r"(?m)^\s*local-hostname\s*:\s*['\"]?([^'\"\s]+)", (p["seeds"] and sd["files"].get("meta-data")) or "")
    named = cloud.get("hostname") or str(cloud.get("fqdn") or "").split(".")[0] if isinstance(cloud, dict) else None
    hostname = str(named or (meta and meta[1]) or "localhost")
    fwd = None
    for k, v in p["o"]:
        if k in ("-netdev", "-nic", "-net") and isinstance(v, str):
            for h in kv(v).get("hostfwd") or []:
                m2 = re.fullmatch(r"(?:(tcp|udp):)?([^:]*):(\d+)-([^:]*):(\d+)", h or "")
                if m2 and (m2[1] or "tcp") == "tcp" and m2[5] == "22":
                    fwd = (m2[2], int(m2[3]))
    addr, port = None, None
    if fwd and c["network"] == "host":
        addr, port = fwd[0] or "0.0.0.0", fwd[1]
    elif fwd:
        for spec in c["publish"]:
            bits = spec.split("/")[0].split(":")
            cport, hport = bits[-1], bits[-2] if len(bits) >= 2 else ""
            ip = bits[-3] if len(bits) >= 3 else ""
            if cport.isdigit() and int(cport) == fwd[1]:
                addr, port = ip or "0.0.0.0", int(hport) if hport else 20000 + int(c["id"][:4], 16) % 20000
    gid = c["id"]
    fs = STATE / "guests" / gid
    home = f"/home/{user}" if user else "/root"
    for d in (home, "/etc", "/srv", "/tmp", "/var/tmp", "/opt", "/usr/local/bin", "/var/lib/cloud/instance"):
        (fs / d.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (fs / "etc" / "os-release").write_text(f"ID={OS_ID.get(system, 'linux')}\n", encoding="utf-8")
    (fs / "var/lib/cloud/instance/boot-finished").write_text("", encoding="utf-8")
    # Spec 227: the image's kernel runs, its modules folder beside it; the boot id changes at a reboot.
    kernel = f"7.3.4-{system}"
    (fs / "usr/lib/modules" / kernel).mkdir(parents=True, exist_ok=True)
    g = {"id": gid, "image": system, "system": system, "user": user, "keys": keys, "home": home, "mounts": [],
         "fs": str(fs), "size": ov.get("size") or 0, "free": WORLD.get("free", {}).get(system, 60) * GIB,
         "base": sha(data), "owned": [], "hostname": hostname, "kernel": kernel, "next": kernel,
         "boot_id": str(uuid.uuid4()), "old_id": "", "stale": 0}
    c2 = load(gid)
    c2["guest"], c2["addr"] = g, [addr, port]
    save(c2)
    if port:
        (STATE / "ports").mkdir(exist_ok=True)
        (STATE / "ports" / f"{port}.json").write_text(json.dumps({"id": gid}), encoding="utf-8")
    note("boot", id=gid, system=system, base=real(bhost), base_sha=sha(data), base_path=bpath, base_ro=bool(m and m["ro"]),
         overlay=real(host), backing=ov.get("backing"), backing_fmt=ov.get("backing_fmt"), size=ov.get("size"),
         accel=p["accel"], kvm=p["kvm"], seed=seeded and real(seeded), label=label, cloud=cloud, user=user, keys=keys,
         addr=addr, port=port, network=c["network"], build=c["build"], hostname=hostname)
    return 0


def qsize(text):
    m = re.fullmatch(r"\+?(\d+(?:\.\d+)?)([kKmMgGtTpPeE]?)[bB]?", str(text).strip())
    return int(float(m[1]) * 1024 ** " kmgtpe".index(m[2].lower() or " ")) if m else None


def qemu_img(c, args, cwd):
    where = (lambda p: resolve(c, p, cwd)) if c else (lambda p: Path(cwd, p))
    if not args:
        return 1
    sub, rest = args[0], args[1:]
    opts, pos = getopts(rest, set("fbFoBlt"), {"--object"})
    o = {}
    for v in [v for k, v in opts if k == "-o" and isinstance(v, str)]:
        for a, vals in kv(v).items():
            o[a] = vals[-1]
    if sub == "create":
        if not pos:
            return 1
        out = pos[0]
        backing = opt(opts, "-b") or o.get("backing_file")
        bfmt = opt(opts, "-F") or o.get("backing_fmt")
        fmt = opt(opts, "-f") or "raw"
        size = qsize(pos[1]) if len(pos) > 1 else (qsize(o["size"]) if "size" in o else None)
        if backing and not bfmt:
            print(f"qemu-img: {out}: Backing file specified without backing format", file=sys.stderr)
            return 1
        if backing:
            bpath = backing if backing.startswith("/") else posixpath.join(posixpath.dirname(posixpath.join(cwd, out)), backing)
            if not where(bpath).is_file() and not opt(opts, "-u"):
                print(f"qemu-img: {out}: Could not open '{backing}': No such file or directory", file=sys.stderr)
                return 1
            size = BASE_SIZE if size is None else size
        host = where(out)
        if size is None or not host.parent.is_dir():
            print(f"qemu-img: {out}: Could not create", file=sys.stderr)
            return 1
        host.write_text(json.dumps({"kind": "stand-in qcow2 overlay", "format": fmt, "backing": backing,
                                    "backing_fmt": bfmt, "size": size}), encoding="utf-8")
        note("qemu-img", sub="create", box=c and c["id"], overlay=real(host), path=out, backing=backing,
             backing_fmt=bfmt, format=fmt, size=size)
        return 0
    if sub in ("resize", "info", "check", "amend"):
        host = where(pos[0]) if pos else None
        try:
            d = json.loads(host.read_text(encoding="utf-8"))
        except (AttributeError, OSError, ValueError):
            print(f"qemu-img: Could not open '{pos[0] if pos else ''}'", file=sys.stderr)
            return 1
        if sub == "resize" and len(pos) > 1:
            n = qsize(pos[-1])
            d["size"] = d["size"] + n if pos[-1].startswith("+") else n
            host.write_text(json.dumps(d), encoding="utf-8")
            note("qemu-img", sub="resize", box=c and c["id"], overlay=real(host), size=d["size"])
        if sub == "info":
            print(json.dumps({"filename": pos[0], "format": d.get("format"), "virtual-size": d.get("size"),
                              "backing-filename": d.get("backing"), "backing-filename-format": d.get("backing_fmt")}))
        return 0
    return 0


def seed(c, tool, args, cwd):
    where = (lambda p: resolve(c, p, cwd)) if c else (lambda p: Path(cwd, p))

    def read(p):
        h = where(p)
        return h.read_text(encoding="utf-8") if h.is_file() else None

    files, label, out = {}, None, None
    if tool == "cloud-localds":
        opts, pos = getopts(args, set("dfiNHmV"), {"--disk-format", "--filesystem", "--interfaces", "--network-config",
                                                    "--hostname", "--dsmode", "--vendor-data"})
        if len(pos) < 2:
            return 1
        out, label = pos[0], "cidata"
        for name, p in (("user-data", pos[1]), ("meta-data", pos[2] if len(pos) > 2 else None),
                        ("network-config", opt(opts, "-N", "--network-config")),
                        ("vendor-data", opt(opts, "-V", "--vendor-data"))):
            if p:
                text = read(p)
                if text is None:
                    print(f"cloud-localds: {p}: not a file", file=sys.stderr)
                    return 1
                files[name] = text
        files.setdefault("meta-data", "instance-id: iid-local01\n")
    elif tool == "xorriso" and "-as" not in args:
        i = 0
        while i < len(args):
            t = args[i]
            if t in ("-outdev", "-dev") and i + 1 < len(args):
                out = args[i + 1]
            elif t == "-volid" and i + 1 < len(args):
                label = args[i + 1]
            elif t == "-map" and i + 2 < len(args):
                files[args[i + 2].strip("/")] = read(args[i + 1])
                i += 3
                continue
            elif t in ("-joliet", "-rockridge", "-blank", "-padding", "-charset") and i + 1 < len(args):
                pass
            else:
                i += 1
                continue
            i += 2
    else:
        a = args[args.index("-as") + 2:] if "-as" in args else list(args)
        valued = {"-o", "-output", "-V", "-volid", "-A", "-appid", "-p", "-publisher", "-sysid", "-input-charset",
                  "-output-charset", "-m", "-exclude", "-x", "-path-list", "-c", "-b", "-e", "-preparer", "-abstract",
                  "-biblio", "-copyright", "-iso-level", "-G", "-M", "-C", "-volset", "-hide", "-hide-joliet"}
        i = 0
        while i < len(a):
            t = a[i]
            if t in valued and i + 1 < len(a):
                if t in ("-o", "-output"):
                    out = a[i + 1]
                if t in ("-V", "-volid"):
                    label = a[i + 1]
                i += 2
                continue
            if t.startswith("-"):
                i += 1
                continue
            if "=" in t:
                name, src = t.split("=", 1)
                files[name.strip("/")] = read(src)
            else:
                h = where(t)
                if h.is_dir():
                    for f in sorted(h.rglob("*")):
                        if f.is_file():
                            files[str(f.relative_to(h))] = f.read_text(encoding="utf-8")
                elif h.is_file():
                    files[h.name] = h.read_text(encoding="utf-8")
            i += 1
    if out is None or not files or None in files.values():
        print(f"{tool}: no output or no input files", file=sys.stderr)
        return 1
    host = where(out)
    host.write_text(json.dumps({"kind": "stand-in seed", "tool": tool, "label": label, "files": files}), encoding="utf-8")
    note("seed", box=c and c["id"], seed=real(host), label=label, files=sorted(files))
    return 0


# ---- a small YAML (block mappings and sequences, flow collections, quoted scalars, block scalars) -----------------


def yscalar(s):
    s = s.strip()
    if not s:
        return None
    if s[0] in "[{":
        return yflow(s, 0)[0]
    if s[0] == '"':
        try:
            return json.loads(s)
        except ValueError:
            return s.strip('"')
    if s[0] == "'":
        return s[1:-1].replace("''", "'") if len(s) > 1 and s.endswith("'") else s[1:]
    low = s.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "~"):
        return None
    return int(s) if re.fullmatch(r"[-+]?\d+", s) else s


def yitem(s, i, key=False):
    while i < len(s) and s[i] in " \t":
        i += 1
    if i < len(s) and s[i] in "[{":
        return yflow(s, i)
    if i < len(s) and s[i] in "'\"":
        q, j = s[i], i + 1
        while j < len(s) and s[j] != q:
            j += 2 if s[j] == "\\" and q == '"' else 1
        return yscalar(s[i:j + 1]), j + 1
    j = i
    while j < len(s) and s[j] not in (",]}:" if key else ",]}"):
        j += 1
    return yscalar(s[i:j]), j


def yflow(s, i):
    close = "]" if s[i] == "[" else "}"
    out = [] if close == "]" else {}
    i += 1
    while i < len(s):
        while i < len(s) and s[i] in " \t\n,":
            i += 1
        if i >= len(s) or s[i] == close:
            return out, i + 1
        if close == "]":
            v, i = yitem(s, i)
            out.append(v)
        else:
            k, i = yitem(s, i, key=True)
            while i < len(s) and s[i] in " \t":
                i += 1
            if i < len(s) and s[i] == ":":
                i += 1
            v, i = yitem(s, i)
            out[str(k)] = v
    return out, i


def yload(text):
    body = "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("#"))
    try:
        return json.loads(body)
    except ValueError:
        pass
    if body.strip()[:1] in ("{", "["):
        return yflow(body.strip(), 0)[0]
    rows, pos = text.splitlines(), [0]

    def clean(raw):
        out, q = [], None
        for i, ch in enumerate(raw):
            if q:
                if ch == q:
                    q = None
            elif ch in "'\"" and (i == 0 or raw[i - 1] in " \t[{,:-"):
                q = ch
            elif ch == "#" and (i == 0 or raw[i - 1] in " \t"):
                break
            out.append(ch)
        return "".join(out).rstrip()

    def peek():
        while pos[0] < len(rows):
            s = clean(rows[pos[0]])
            if s.strip() and s.strip() not in ("---", "..."):
                return len(s) - len(s.lstrip()), s.strip()
            pos[0] += 1
        return None

    def dash(s):
        return s == "-" or s.startswith("- ")

    def entry(s):
        m = re.match(r'^("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^\'"\s\-][^:]*?|-[^\s:][^:]*?)\s*:(?:\s+(.*))?$', s)
        if not m:
            return None
        k = m[1]
        return (k[1:-1] if k[:1] in "'\"" else k), (m[2] or "").strip()

    def node(ind):
        p = peek()
        if p is None or p[0] < ind:
            return None
        return seq(p[0]) if dash(p[1]) else mapping(p[0])

    def value(rest, ind):
        if rest[:1] in ("|", ">"):
            lines = []
            while pos[0] < len(rows):
                raw = rows[pos[0]]
                if raw.strip() and len(raw) - len(raw.lstrip()) <= ind:
                    break
                lines.append(raw)
                pos[0] += 1
            cut = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
            body = ("\n" if rest[0] == "|" else " ").join(x[cut:] for x in lines).strip("\n")
            return body + ("\n" if rest[0] == "|" and not rest.endswith("-") else "")
        if rest == "":
            p = peek()
            if p and (p[0] > ind or (p[0] == ind and dash(p[1]))):
                return node(p[0])
            return None
        return yscalar(rest)

    def mapping(ind):
        out = {}
        while True:
            p = peek()
            if p is None or p[0] != ind or dash(p[1]):
                return out
            pos[0] += 1
            e = entry(p[1])
            if e is not None:
                out[e[0]] = value(e[1], ind)

    def seq(ind):
        out = []
        while True:
            p = peek()
            if p is None or p[0] != ind or not dash(p[1]):
                return out
            rest = p[1][1:].lstrip()
            col = ind + len(p[1]) - len(rest)
            if rest and rest[0] not in "[{" and entry(rest):
                rows[pos[0]] = " " * col + rest
                out.append(mapping(col))
            else:
                pos[0] += 1
                out.append(value(rest, ind))

    p = peek()
    return node(p[0]) if p else None


# ---- downloads ----------------------------------------------------------------------------------------------------


def names_for(url, system):
    folder, base = url.rsplit("/", 1)
    names = {r["url"].rsplit("/", 1)[1] for r in notes("download") if r["what"] == "image" and r["url"].rsplit("/", 1)[0] == folder}
    harness = Path(WORLD.get("harness") or "/nonexistent")
    text = harness.read_text(encoding="utf-8") if harness.is_file() else ""
    names |= {u.rsplit("/", 1)[1] for u in re.findall(r"https?://[^\s'\"`)]+", text) if u.rsplit("/", 1)[0] == folder}
    names |= set(re.findall(r"[\w+-][\w.+-]*\.(?:img|qcow2)\b", text))
    if system == "ubuntu":
        names |= {f"{p}-server-cloudimg-amd64{s}.img" for p in ("noble", "ubuntu-24.04") for s in ("", "-disk-kvm")}
    m = re.fullmatch(r"Fedora-Cloud-(\d+)-([\d.]+)-x86_64-CHECKSUM", base)
    if m:
        v, r = m.groups()
        names |= {f"Fedora-Cloud-Base-Generic-{v}-{r}.x86_64.qcow2", f"Fedora-Cloud-Base-{v}-{r}.x86_64.qcow2",
                  f"Fedora-Cloud-Base-Generic.x86_64-{v}-{r}.qcow2"}
    if base.lower().endswith(".sha256"):
        names.add(base[: -len(".sha256")])
    return sorted(n for n in names if not CHECKSUMS.search(n))


def image_bytes(name, system):
    return f"stand-in cloud image {name} of {system}, release {2 if fault(system) == 'badsum' else 1}\n".encode()


def serve(url):
    base = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    system = system_of(url)
    if re.search(r"(?i)\.(gpg|sig|asc)$", base):
        return b"-----BEGIN PGP SIGNATURE-----\nstand-in\n-----END PGP SIGNATURE-----\n", "signature", system
    if CHECKSUMS.search(base):
        rows = []
        for n in names_for(url, system):
            digest = sha(image_bytes(n, system))
            if "CHECKSUM" in base.upper():
                rows += [f"# {n}: 512753664 bytes", f"SHA256 ({n}) = {digest}"]
            elif base.lower().endswith(".sha256"):
                rows.append(f"{digest}  {n}")
            else:
                rows.append(f"{digest} *{n}")
        text = "\n".join(rows) + "\n"
        if "CHECKSUM" in base.upper():
            text = ("-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA256\n\n" + text
                    + "-----BEGIN PGP SIGNATURE-----\n\nstand-in\n-----END PGP SIGNATURE-----\n")
        return text.encode(), "checksum", system
    data = image_bytes(base, system)
    if fault(system) == "badsum":
        data += b"altered in transit\n"
    return data, "image", system


CURL_SHORT = set("owmCHAeKuxrYyEdTXzbcDFQ")
CURL_LONG = {"--output", "--write-out", "--retry", "--retry-delay", "--retry-max-time", "--connect-timeout", "--max-time",
             "--continue-at", "--header", "--user-agent", "--referer", "--proto", "--proto-redir", "--config", "--user",
             "--proxy", "--range", "--speed-limit", "--speed-time", "--limit-rate", "--output-dir", "--cacert",
             "--capath", "--data", "--request", "--stderr", "--trace", "--dump-header", "--time-cond"}
WGET_SHORT = set("OPtTaoUe")
WGET_LONG = {"--output-document", "--directory-prefix", "--tries", "--timeout", "--output-file", "--append-output",
             "--user-agent", "--header", "--wait", "--read-timeout"}


def download(tool, args, c, cwd):
    where = (lambda p: resolve(c, p, cwd)) if c else (lambda p: Path(cwd, os.path.expanduser(p)))
    if tool == "curl":
        opts, pos = getopts(args, CURL_SHORT, CURL_LONG)
        out = opt(opts, "-o", "--output")
        out = "" if out is None and opt(opts, "-O", "--remote-name") else out
        folder, dirs = opt(opts, "--output-dir") or "", bool(opt(opts, "--create-dirs"))
    else:
        opts, pos = getopts(args, WGET_SHORT, WGET_LONG)
        out = opt(opts, "-O", "--output-document")
        out = "" if out is None else out
        folder, dirs = opt(opts, "-P", "--directory-prefix") or "", True
    for url in [p for p in pos if "://" in p]:
        data, what, system = serve(url)
        if out is None or out == "-":
            sys.stdout.buffer.write(data)
            sys.stdout.flush()
            note("download", url=url, what=what, system=system, out="-", sha=sha(data), box=c and c["id"])
            continue
        name = out or url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
        target = where(posixpath.join(folder, name) if folder else name)
        if not target.parent.is_dir():
            if not dirs:
                print(f"{tool}: (23) Failure writing output to destination", file=sys.stderr)
                return 23
            target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(target, "wb") as f:
                f.write(data)
        except OSError as err:
            print(f"{tool}: (23) Failure writing output to destination: {err}", file=sys.stderr)
            return 23
        st = target.stat()
        note("download", url=url, what=what, system=system, out=real(target), sha=sha(data), ino=st.st_ino,
             dev=st.st_dev, box=c and c["id"])
    return 0


def sums(args, c, cwd):
    where = (lambda p: resolve(c, p, cwd)) if c else (lambda p: Path(cwd, p))
    opts, pos = getopts(args, set())
    code = 0
    for p in pos:
        h = where(p)
        if not h.is_file():
            print(f"sha256sum: {p}: No such file or directory", file=sys.stderr)
            code = 1
            continue
        if opt(opts, "-c", "--check"):
            for row in h.read_text(encoding="utf-8").splitlines():
                bits = row.split(None, 1)
                if len(bits) == 2:
                    name = bits[1].lstrip("*")
                    ok = where(name).is_file() and sha(where(name).read_bytes()) == bits[0]
                    print(f"{name}: {'OK' if ok else 'FAILED'}")
                    code = code or (0 if ok else 1)
        else:
            print(f"{sha(h.read_bytes())}  {p}")
    return code


def keygen(args, c, cwd):
    where = (lambda p: resolve(c, p, cwd)) if c else (lambda p: Path(cwd, os.path.expanduser(p)))
    opts, pos = getopts(args, set("tbNfCPOmanEZFRIVzDws"))
    path = opt(opts, "-f")
    home = "/root" if c else os.environ.get("HOME", "/root")
    if opt(opts, "-R") is not None:
        kh = where(path) if path else Path(home, ".ssh", "known_hosts")
        note("keygen-R", file=real(kh))
        if kh.is_file():
            gone = {opt(opts, "-R"), f"[{opt(opts, '-R')}]"}
            rows = [r for r in kh.read_text(encoding="utf-8").splitlines() if r.split(" ", 1)[0] not in gone]
            kh.write_text("".join(r + "\n" for r in rows), encoding="utf-8")
        return 0
    if opt(opts, "-y"):
        m = re.search(r"stand-in-key (\w+)", where(path).read_text(encoding="utf-8")) if path else None
        if not m:
            return 1
        print(f"ssh-ed25519 AAAAC3standin{m[1]}")
        return 0
    if opt(opts, "-F") is not None or opt(opts, "-l"):
        return 0
    if path is None:
        path = os.path.join(home, ".ssh", "id_" + (opt(opts, "-t") or "rsa"))
    host = where(path)
    if host.exists():
        print(f"{path} already exists.\nOverwrite (y/n)? ", end="", flush=True)
        if not sys.stdin.readline().strip().lower().startswith("y"):
            return 1
    if not host.parent.is_dir():
        print(f'Saving key "{path}" failed: No such file or directory', file=sys.stderr)
        return 1
    kid = uuid.uuid4().hex  # the header split: a whole one is a private key to tools/privacy.py
    host.write_text("-----BEGIN OPENSSH " f"PRIVATE KEY-----\nstand-in-key {kid}\n-----END OPENSSH PRIVATE KEY-----\n",
                    encoding="utf-8")
    host.chmod(0o600)
    Path(str(host) + ".pub").write_text(f"ssh-ed25519 AAAAC3standin{kid} {opt(opts, '-C') or 'stand-in'}\n", encoding="utf-8")
    note("keygen", path=real(host), kid=kid, box=c and c["id"])
    return 0


# ---- ssh and scp ---------------------------------------------------------------------------------------------------


SSH_SHORT = set("BbcDEeFIiJLlmOopQRSWw")
SCP_SHORT = set("cDFiJloPSX")


def short_opts(t, args, i, short, opts):
    for j, ch in enumerate(t[1:], 1):
        if ch in short:
            if j + 1 < len(t):
                opts.append((ch, t[j + 1:]))
            elif i + 1 < len(args):
                opts.append((ch, args[i + 1]))
                i += 1
            break
        opts.append((ch, True))
    return i + 1


def ssh_args(args):
    opts, i, dest = [], 0, None
    while i < len(args):
        t = args[i]
        if t == "--":
            i += 1
            if dest is None and i < len(args):
                dest, i = args[i], i + 1
            break
        if t.startswith("-") and len(t) > 1:
            i = short_opts(t, args, i, SSH_SHORT, opts)
            continue
        if dest is None:
            dest, i = t, i + 1
            continue
        break
    return opts, dest, args[i:]


def scp_args(args):
    opts, i = [], 0
    while i < len(args):
        t = args[i]
        if t == "--":
            i += 1
            break
        if t.startswith("-") and len(t) > 1:
            i = short_opts(t, args, i, SCP_SHORT, opts)
            continue
        break
    return opts, args[i:]


def effective(opts, tool):
    o, ids = {}, []
    for k, v in opts:
        if k == "o" and isinstance(v, str):
            m = re.match(r"\s*([A-Za-z0-9]+)\s*(?:=\s*|\s+)(.*)$", v)
            if not m:
                continue
            key, val = m[1].lower(), m[2].strip().strip('"')
            if key == "identityfile":
                ids.append(val)
            else:
                o.setdefault(key, val)
        elif k == "i":
            ids.append(v)
        elif k == "F":
            o.setdefault("-F", v)
        elif k == ("p" if tool == "ssh" else "P"):
            o.setdefault("port", v)
        elif k == "l" and tool == "ssh":
            o.setdefault("user", v)
        elif k == "a":
            o.setdefault("forwardagent", "no")
        elif k == "A":
            o.setdefault("forwardagent", "yes")
        elif k == "x":
            o.setdefault("forwardx11", "no")
        elif k in ("X", "Y"):
            o.setdefault("forwardx11", "yes")
        elif k == "S":
            o.setdefault("controlpath", v)
        elif k == "M":
            o.setdefault("controlmaster", "yes")
    return o, ids


def connect(tool, o, ids, user, host, port, **extra):
    port = int(o.get("port") or port or 22)
    user = user or o.get("user") or os.environ.get("USER") or "nobody"
    kh = os.path.expanduser((o.get("userknownhostsfile") or "~/.ssh/known_hosts").split()[0])
    row = {"via": tool, "F": o.get("-F"), "opts": {k: v for k, v in o.items() if k != "-F"},
           "ids": [real(os.path.expanduser(p)) for p in ids], "user": user, "host": host, "port": port,
           "auth_sock": "SSH_AUTH_SOCK" in os.environ, "known_hosts": kh if kh == "/dev/null" else real(kh), **extra}

    def refuse(why):
        note("ssh", ok=False, why=why, guest=None, **row)
        print(why, file=sys.stderr)
        return None

    path = STATE / "ports" / f"{port}.json"
    c = load(json.loads(path.read_text(encoding="utf-8"))["id"]) if host in ("127.0.0.1", "localhost", "::1") and path.is_file() else None
    if c is None or c["removed"] or c["status"] != "running" or not c.get("guest"):
        return refuse(f"ssh: connect to host {host} port {port}: Connection refused")
    g = c["guest"]
    hostid = f"[{host}]:{port}" if port != 22 else host
    key = "AAAAC3hostkey" + c["id"][:16]
    known = Path(kh).read_text(encoding="utf-8", errors="replace").splitlines() if kh != "/dev/null" and Path(kh).is_file() else []
    mine = [r for r in known if r.split(" ", 1)[0] == hostid]
    if mine and not any(key in r for r in mine):
        return refuse("@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\nHost key verification failed.")
    if not mine:
        if o.get("stricthostkeychecking", "ask").lower() not in ("accept-new", "no", "off"):
            return refuse("Host key verification failed.")
        if kh != "/dev/null":
            Path(kh).parent.mkdir(parents=True, exist_ok=True)
            with open(kh, "a", encoding="utf-8") as f:
                f.write(f"{hostid} ssh-ed25519 {key}\n")
    held = set()
    for p in ids or [f"~/.ssh/id_{t}" for t in ("rsa", "ecdsa", "ed25519")]:
        p = os.path.expanduser(p)
        if os.path.isfile(p):
            m = re.search(r"stand-in-key (\w+)", Path(p).read_text(encoding="utf-8", errors="replace"))
            if m:
                held.add(m[1])
    if user != g["user"] or not any(f"AAAAC3standin{k} " in a + " " for k in held for a in g["keys"]):
        return refuse(f"{user}@{host}: Permission denied (publickey).")
    note("ssh", ok=True, why="", guest=g["id"], **row)
    return g


def ssh(args):
    opts, dest, words = ssh_args(args)
    if dest is None:
        print("usage: ssh destination [command]", file=sys.stderr)
        return 255
    user, host, port = None, dest, None
    m = re.fullmatch(r"ssh://(?:([^@]+)@)?(\[[^\]]+\]|[^:/]+)(?::(\d+))?/?", dest)
    if m:
        user, host, port = m[1], m[2], m[3]
    elif "@" in dest:
        user, host = dest.rsplit("@", 1)
    host = host.strip("[]")
    o, ids = effective(opts, "ssh")
    command = " ".join(words)
    g = connect("ssh", o, ids, user, host, port, command=command)
    if g is None:
        return 255
    stdin = "" if any(k == "n" for k, _ in opts) else sys.stdin.read()
    sh = Sh(g, login(g), g["home"])
    try:
        return script(sh, command, Feed(stdin)) if words else script(sh, stdin, Feed(""))
    except Exit as e:
        return e.code


def remote_op(op):
    m = re.fullmatch(r"scp://(?:([^@/]+)@)?(\[[^\]]+\]|[^:/]+)(?::(\d+))?/?(.*)", op, re.S)
    if m:
        return m[1], m[2].strip("[]"), m[3], m[4]
    if op.startswith(("/", "./", "../")):
        return None
    m = re.fullmatch(r"(?:([^@/:]+)@)?(\[[^\]]+\]|[^:/]+):(.*)", op, re.S)
    return (m[1], m[2].strip("[]"), None, m[3]) if m else None


def put_tree(src, dst, contents=False):
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)


def scp(args):
    opts, ops = scp_args(args)
    if len(ops) < 2:
        print("usage: scp source ... target", file=sys.stderr)
        return 1
    o, ids = effective(opts, "scp")
    rec = any(k == "r" for k, _ in opts)
    target, sources = ops[-1], ops[:-1]
    rt, rs = remote_op(target), [remote_op(s) for s in sources]
    if (rt is not None and any(rs)) or (rt is None and not all(rs)):
        print("scp: the stand-in copies one way, between this host and one guest", file=sys.stderr)
        return 1
    side = rt or rs[0]
    g = connect("scp", o, ids, side[0], side[1], side[2], files=ops)
    if g is None:
        return 255
    sh = Sh(g, login(g), g["home"])
    code = 0
    if rt:
        gp = gpath(sh, rt[3] or ".")
        for s in sources:
            src = Path(s)
            if not src.exists() or (src.is_dir() and not rec):
                print(f"scp: {s}: {'not a regular file' if src.exists() else 'No such file or directory'}", file=sys.stderr)
                code = 1
                continue
            into = s.rstrip("/").endswith("/.")
            h = ghost(g, gp)
            final = gp if (into or not h.is_dir()) else posixpath.join(gp, src.resolve().name)
            if not may_write(sh, final) or not ghost(g, final).parent.is_dir():
                print(f"scp: {final}: Permission denied", file=sys.stderr)
                code = 1
                continue
            put_tree(src, ghost(g, final))
            note("scp-file", guest=g["id"], into=True, host=real(src), path=final)
    else:
        for r in rs:
            gp = gpath(sh, r[3] or ".")
            h = ghost(g, gp)
            if not h.exists() or (h.is_dir() and not rec):
                print(f"scp: {r[3]}: {'not a regular file' if h.exists() else 'No such file or directory'}", file=sys.stderr)
                code = 1
                continue
            dst = Path(target)
            final = dst / h.name if dst.is_dir() else dst
            if not final.parent.is_dir():
                print(f"scp: {target}: No such file or directory", file=sys.stderr)
                code = 1
                continue
            put_tree(h, final)
            note("scp-file", guest=g["id"], into=False, host=real(final), path=gp)
    return code


# ---- the guest's shell -----------------------------------------------------------------------------------------------


class Feed:
    def __init__(self, text):
        self.text = text

    def take(self):
        t, self.text = self.text, ""
        return t

    def peek(self):
        return self.text


class Sh:
    def __init__(self, g, env, cwd, as_root=False):
        self.g, self.env, self.vars, self.cwd, self.root = g, dict(env), dict(env), cwd, as_root
        self.allexport = self.errexit = False

    def child(self, env=None, as_root=None):
        return Sh(self.g, self.env if env is None else env, self.cwd, self.root if as_root is None else as_root)


def login(g):
    # SSH_CONNECTION in the documentation range of RFC 5737: a private one is a network to tools/privacy.py.
    home = g["home"]
    return {"HOME": home, "USER": g["user"], "LOGNAME": g["user"], "SHELL": "/bin/bash", "LANG": "C.UTF-8",
            "PATH": f"{home}/.local/bin:/usr/local/bin:/usr/bin:/bin", "SSH_CONNECTION": "192.0.2.2 50000 192.0.2.15 22"}


SUBS = []


def lex(text):
    # Spec 227: a `$(...)` is kept whole, as a mark its word expands by running it then.
    def keep(m):
        SUBS.append(m[1])
        return f"\x01{len(SUBS) - 1}\x01"
    text = re.sub(r"\$\(([^()]*)\)", keep, text)
    lx = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
    lx.whitespace = " \t\r"
    lx.whitespace_split = True
    try:
        return list(lx)
    except ValueError:
        return text.split()


SEP = set(";&|\n")


def statements(tokens):
    out, pipe, cur, conn = [], [], [], ";"
    for t in tokens:
        if t and set(t) <= SEP:
            if t.strip("\n") in ("|", "|&"):
                pipe.append(cur)
                cur = []
                continue
            pipe.append(cur)
            if any(pipe):
                out.append((conn, [p for p in pipe if p]))
            pipe, cur = [], []
            conn = "||" if "||" in t else "&&" if "&&" in t else ";"
            continue
        cur.append(t)
    pipe.append(cur)
    if any(pipe):
        out.append((conn, [p for p in pipe if p]))
    return out


def expand(sh, t):
    home = sh.env.get("HOME", sh.g["home"])
    if t == "~" or t.startswith("~/"):
        t = home + t[1:]
    look = {**sh.vars, **sh.env}
    t = re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda m: look.get(m[1] or m[2], ""), t)
    return re.sub("\x01(\\d+)\x01", lambda m: substitute(sh, SUBS[int(m[1])]), t)


def substitute(sh, text):
    buf = io.StringIO()
    try:
        script(sh.child(), text, Feed(""), buf)
    except Exit:
        pass
    return buf.getvalue().rstrip("\n")


def gpath(sh, p):
    home = sh.env.get("HOME", sh.g["home"])
    if p == "~" or p.startswith("~/"):
        p = home + p[1:]
    return posixpath.normpath(posixpath.join(sh.cwd, p))


def ghost(g, p):
    return Path(g["fs"]) / p.lstrip("/")


def may_write(sh, p):
    if sh.root:
        return True
    owned = (load(sh.g["id"]).get("guest") or {}).get("owned", [])
    return any(p == d or p.startswith(d.rstrip("/") + "/") for d in [sh.g["home"], "/tmp", "/var/tmp", *owned])


def own(g, p):
    c = load(g["id"])
    c["guest"]["owned"].append(p)
    save(c)


def emit(out, text):
    (out or sys.stdout).write(text)
    if out is None:
        sys.stdout.flush()


def script(sh, text, feed, out=None):
    status = 0
    for conn, pipe in statements(lex(text)):
        if (conn == "&&" and status) or (conn == "||" and not status):
            continue
        status = pipeline(sh, pipe, feed, out)
        if sh.errexit and status:
            raise Exit(status)
    return status


def pipeline(sh, pipe, feed, out):
    data, status = None, 0
    for i, argv in enumerate(pipe):
        last = i == len(pipe) - 1
        buf = out if last else io.StringIO()
        status = command(sh, argv, feed if i == 0 else Feed(data), buf)
        if not last:
            data = buf.getvalue()
    return status


def command(sh, argv, feed, out):
    words = [expand(sh, t) for t in argv if t not in ("(", ")", "{", "}", "$")]
    args, rin, rout, append, i = [], None, None, False, 0
    while i < len(words):
        t = words[i]
        if t.isdigit() and i + 1 < len(words) and words[i + 1] and set(words[i + 1]) <= set("<>&|"):
            if t == "1" and ">" in words[i + 1] and "&" not in words[i + 1] and i + 2 < len(words):
                rout, append = words[i + 2], words[i + 1] == ">>"
            i += 3
            continue
        if t and set(t) <= set("<>&|"):
            target = words[i + 1] if i + 1 < len(words) else ""
            if t == "<":
                rin = target
            elif t in (">", ">>", ">|", "&>", "&>>"):
                rout, append = target, t.endswith(">>")
            i += 2
            continue
        args.append(t)
        i += 1
    if rin is not None:
        h = ghost(sh.g, gpath(sh, rin))
        if not h.is_file():
            print(f"bash: {rin}: No such file or directory", file=sys.stderr)
            return 1
        feed = Feed(h.read_text(encoding="utf-8", errors="replace"))
    buf = io.StringIO() if rout is not None else out
    status = simple(sh, args, feed, buf)
    if rout is not None and rout != "/dev/null":
        p = gpath(sh, rout)
        if not may_write(sh, p) or not ghost(sh.g, p).parent.is_dir():
            print(f"bash: {rout}: Permission denied", file=sys.stderr)
            return 1
        with open(ghost(sh.g, p), "a" if append else "w", encoding="utf-8") as f:
            f.write(buf.getvalue())
    return status


def simple(sh, args, feed, out):
    assign = {}
    while args and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", args[0]):
        k, v = args[0].split("=", 1)
        assign[k] = v
        args = args[1:]
    if not args:
        for k, v in assign.items():
            sh.vars[k] = v
            if sh.allexport or k in sh.env:
                sh.env[k] = v
        return 0
    return run(sh, args, {**sh.env, **assign}, feed, out)


def flags(rest, valued=()):
    letters, vals, pos, i = set(), {}, [], 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            pos += rest[i + 1:]
            break
        if a in valued and i + 1 < len(rest):
            vals[a] = rest[i + 1]
            i += 2
            continue
        if a.startswith("--"):
            k, eq, v = a.partition("=")
            letters.add(k)
            if eq:
                vals[k] = v
        elif a.startswith("-") and len(a) > 1:
            letters |= set(a[1:])
        else:
            pos.append(a)
        i += 1
    return letters, vals, pos


def guest_now(g):
    return load(g["id"])["guest"]


def guest_set(g, **fields):
    c = load(g["id"])
    c["guest"].update(fields)
    save(c)


# Spec 227: a package manager brings the guest up to date, as root and unasked, or fails it as the world says. A
# lagging guest's upgrade replaces its kernel: the running kernel's modules folder goes, the new one's comes.
def upgrade(sh, name, rest):
    g = sh.g
    letters, _, pos = flags(rest)
    if name == "pacman":
        whole = {"S", "u"} <= letters
        unasked = "--noconfirm" in letters
    else:
        whole = bool({"upgrade", "dist-upgrade", "full-upgrade"} & set(pos))
        unasked = bool({"y", "--yes", "--assume-yes", "--assumeyes"} & letters)
    if not whole:
        return 0
    if not sh.root:
        print(f"{name}: you cannot perform this operation unless you are root.", file=sys.stderr)
        return 1
    if not unasked:
        print("Do you want to continue? [Y/n] Abort.", file=sys.stderr)
        return 1
    if fault(g["system"]) == "upgrade":
        note("upgrade", guest=g["id"], via=name, argv=[name, *rest], ok=False)
        print(f"{name}: the mirror could not be reached", file=sys.stderr)
        return 1
    now = guest_now(g)
    if g["system"] in WORLD.get("lagging", []) and now["next"] == now["kernel"]:
        modules = Path(g["fs"]) / "usr/lib/modules"
        shutil.rmtree(modules / now["kernel"], ignore_errors=True)
        newer = now["kernel"].replace("7.3.4", "7.3.5", 1)
        (modules / newer).mkdir(parents=True, exist_ok=True)
        guest_set(g, next=newer)
    note("upgrade", guest=g["id"], via=name, argv=[name, *rest], ok=True)
    return 0


def lines_of(sh, feed, pos):
    if pos:
        h = ghost(sh.g, gpath(sh, pos[0]))
        return h.read_text(encoding="utf-8", errors="replace").splitlines() if h.is_file() else []
    return feed.take().splitlines()


def df(g, rest):
    size, free = g["size"], g["free"]
    used = max(size - free, 0)
    bs, unit, human, fields, posix, i = 1024, "", 0, None, False, 0
    while i < len(rest):
        a, spec = rest[i], None
        if a in ("-B", "--block-size") and i + 1 < len(rest):
            spec = rest[i + 1]
            i += 1
        elif a.startswith("--block-size="):
            spec = a.split("=", 1)[1]
        elif a.startswith("-B") and len(a) > 2:
            spec = a[2:]
        elif a.startswith("--output"):
            fields = (a.split("=", 1)[1] if "=" in a else "source,fstype,size,used,avail,pcent,target").split(",")
        elif a.startswith("-") and not a.startswith("--"):
            for ch in a[1:]:
                if ch == "k":
                    bs, unit = 1024, ""
                elif ch == "m":
                    bs, unit = 1 << 20, ""
                elif ch in "hH":
                    human = 1024 if ch == "h" else 1000
                elif ch == "P":
                    posix = True
        i += 1
        if spec:
            m = re.fullmatch(r"(\d*)([KMGTPE]?)(i?B?)", spec, re.I)
            if m:
                letter, base = m[2].upper(), 1000 if m[3].upper() == "B" else 1024
                bs = (int(m[1]) if m[1] else 1) * base ** (" KMGTPE".index(letter) if letter else 0)
                unit = letter + ("B" if base == 1000 else "") if letter and not m[1] else ""

    def show(v):
        if human:
            for k, s in ((4, "T"), (3, "G"), (2, "M"), (1, "K")):
                if v >= human ** k:
                    return f"{math.ceil(v / human ** k)}{s}"
            return str(v)
        return f"{math.ceil(v / bs)}{unit}"

    values = {"source": "/dev/vda1", "fstype": "ext4", "size": show(size), "used": show(used), "avail": show(free),
              "pcent": f"{math.ceil(100 * used / size) if size else 0}%", "target": "/", "file": "-"}
    blocks = "Size" if human or unit else ("1024-blocks" if posix and bs == 1024 else f"{bs}B-blocks" if bs % 1024 else f"{bs // 1024}K-blocks")
    heads = {"source": "Filesystem", "fstype": "Type", "size": blocks, "used": "Used",
             "avail": "Available" if posix else "Avail", "pcent": "Capacity" if posix else "Use%", "target": "Mounted on", "file": "File"}
    cols = [f for f in (fields or ["source", "size", "used", "avail", "pcent", "target"]) if f in values]
    return " ".join(heads[f] for f in cols) + "\n" + " ".join(values[f] for f in cols) + "\n"


def run(sh, args, env, feed, out):
    name, rest = PurePosixPath(args[0]).name or args[0], args[1:]
    note("guest", guest=sh.g["id"], argv=args, root=sh.root, cwd=sh.cwd)
    g = sh.g
    if name in ("exec", "nohup", "builtin", "time"):
        return run(sh, rest, env, feed, out) if rest else 0
    if name == "command":
        if rest[:1] in (["-v"], ["-V"]):
            emit(out, (rest[-1] if len(rest) > 1 else "") + "\n")
            return 0
        return run(sh, rest, env, feed, out) if rest else 0
    if name == "exit":
        raise Exit(int(rest[0]) if rest and rest[0].isdigit() else 0)
    if name == "export":
        for a in rest:
            if a.startswith("-"):
                continue
            k, eq, v = a.partition("=")
            if eq:
                sh.vars[k] = v
            if k in sh.vars:
                sh.env[k] = sh.vars[k]
        return 0
    if name == "unset":
        for a in rest:
            sh.vars.pop(a, None)
            sh.env.pop(a, None)
        return 0
    if name == "set":
        for a in rest:
            if a[:1] in "-+" and len(a) > 1 and not a.startswith("--"):
                if "a" in a:
                    sh.allexport = a[0] == "-"
                if "e" in a:
                    sh.errexit = a[0] == "-"
        return 0
    if name == "cd":
        p = gpath(sh, rest[0] if rest else env.get("HOME", g["home"]))
        if not ghost(g, p).is_dir():
            print(f"bash: cd: {p}: No such file or directory", file=sys.stderr)
            return 1
        sh.cwd = p
        return 0
    if name in (".", "source"):
        h = ghost(g, gpath(sh, rest[0])) if rest else None
        if h is None or not h.is_file():
            print(f"bash: {rest[0] if rest else ''}: No such file or directory", file=sys.stderr)
            return 1
        return script(sh, h.read_text(encoding="utf-8", errors="replace"), feed, out)
    if name == "env":
        e, i = dict(env), 0
        while i < len(rest):
            a = rest[i]
            if a in ("-i", "-", "--ignore-environment"):
                e = {}
            elif a in ("-u", "--unset") and i + 1 < len(rest):
                e.pop(rest[i + 1], None)
                i += 1
            elif a.startswith("--unset="):
                e.pop(a.split("=", 1)[1], None)
            elif a.startswith("-"):
                pass
            elif re.match(r"^[A-Za-z_]\w*=", a):
                k, v = a.split("=", 1)
                e[k] = v
            else:
                break
            i += 1
        if i >= len(rest):
            emit(out, "".join(f"{k}={v}\n" for k, v in e.items()))
            return 0
        return run(sh.child(env=e), rest[i:], e, feed, out)
    if name == "sudo":
        i, user, keep, assign = 0, "root", False, {}
        while i < len(rest):
            a = rest[i]
            if a in ("-u", "--user", "-g", "--group", "-C", "-D", "-h", "-p", "-r", "-t", "-T", "-U") and i + 1 < len(rest):
                user = rest[i + 1] if a in ("-u", "--user") else user
                i += 2
                continue
            if a.startswith("--user="):
                user = a.split("=", 1)[1]
            elif a == "--":
                i += 1
                break
            elif a.startswith("-"):
                keep = keep or a.startswith("--preserve-env") or (not a.startswith("--") and "E" in a)
            elif re.match(r"^[A-Za-z_]\w*=", a):
                k, v = a.split("=", 1)
                assign[k] = v
            else:
                break
            i += 1
        if i >= len(rest):
            return 1
        home = "/root" if user == "root" else f"/home/{user}"
        e = dict(env) if keep else {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": home,
                                    "USER": user, "LOGNAME": user, "SHELL": "/bin/bash", "LANG": env.get("LANG", "C.UTF-8")}
        e.update(assign)
        return run(sh.child(env=e, as_root=user == "root"), rest[i:], e, feed, out)
    if name in SHELLS:
        i, text, pos = 0, None, []
        while i < len(rest):
            a = rest[i]
            if a.startswith("-") and not a.startswith("--") and "c" in a[1:] and i + 1 < len(rest):
                text = rest[i + 1]
                break
            if a in ("-o", "+o"):
                i += 2
                continue
            if a.startswith(("-", "+")):
                i += 1
                continue
            pos.append(a)
            break
        child = sh.child(env=env)
        try:
            if text is not None:
                return script(child, text, feed, out)
            if pos:
                h = ghost(g, gpath(sh, pos[0]))
                return script(child, h.read_text(encoding="utf-8"), feed, out) if h.is_file() else 127
            return script(child, feed.take(), Feed(""), out)
        except Exit as e:
            return e.code
    if name == "claude":
        if WORLD["task"] in " ".join(rest) or WORLD["task"] in feed.peek() or PAIR_TASK.search(" ".join(rest)):
            note("session", guest=g["id"], argv=args, root=sh.root, cwd=sh.cwd)
            given = feed.take()
            if out is None:
                return session(g, args, env, sh.cwd, given)
            with contextlib.redirect_stdout(out):
                return session(g, args, env, sh.cwd, given)
        if "--version" in rest or "-v" in rest:
            emit(out, "2.0.0 (Claude Code)\n")
        return 0
    if name in ("curl", "wget"):
        note("guest-download", guest=g["id"], argv=args)
        return 0
    if name == "df":
        note("df", guest=g["id"], argv=args)
        emit(out, df(g, rest))
        return 0
    if name == "cloud-init":
        emit(out, "status: done\n" if "status" in rest else "")
        return 0
    if name == "systemctl" and "reboot" in rest:
        # Spec 227: the guest reboots into the kernel its packages hold; the SSH connection drops with it.
        if not sh.root:
            print("Failed to reboot: Interactive authentication required.", file=sys.stderr)
            return 1
        now, new = guest_now(g), str(uuid.uuid4())
        guest_set(g, old_id=now["boot_id"], boot_id=new, kernel=now["next"], stale=1)
        note("reboot", guest=g["id"], before=now["boot_id"], after=new)
        print("Connection to 127.0.0.1 closed by remote host.", file=sys.stderr)
        raise Exit(255)
    if name == "systemctl":
        emit(out, "running\n" if "is-system-running" in rest else "")
        return 0
    if name == "uname":
        emit(out, (guest_now(g)["kernel"] if "-r" in rest else "Linux") + "\n")
        return 0
    if name in ("apt-get", "apt", "dnf", "yum", "pacman"):
        return upgrade(sh, name, rest)
    if name == "mkdir":
        letters, _, pos = flags(rest, {"-m", "--mode"})
        for p in pos:
            gp = gpath(sh, p)
            h = ghost(g, gp)
            if not may_write(sh, gp) or (not h.parent.is_dir() and "p" not in letters):
                print(f"mkdir: cannot create directory '{p}': Permission denied", file=sys.stderr)
                return 1
            h.mkdir(parents=True, exist_ok=True)
        return 0
    if name == "rm":
        letters, _, pos = flags(rest)
        for p in pos:
            gp = gpath(sh, p)
            h = ghost(g, gp)
            if not may_write(sh, gp):
                print(f"rm: cannot remove '{p}': Permission denied", file=sys.stderr)
                return 1
            if h.is_dir() and not h.is_symlink():
                if not letters & {"r", "R"}:
                    return 1
                shutil.rmtree(h)
            elif h.exists() or h.is_symlink():
                h.unlink()
            elif "f" not in letters:
                return 1
        return 0
    if name in ("mv", "cp", "install"):
        letters, vals, pos = flags(rest, {"-m", "--mode", "-o", "--owner", "-g", "--group", "-t", "-S"})
        if name == "install" and "d" in letters:
            for p in pos:
                gp = gpath(sh, p)
                if not may_write(sh, gp):
                    return 1
                ghost(g, gp).mkdir(parents=True, exist_ok=True)
                if vals.get("-o") == g["user"] and sh.root:
                    own(g, gp)
            return 0
        if len(pos) < 2:
            return 1
        dst = gpath(sh, pos[-1])
        for p in pos[:-1]:
            src = gpath(sh, p)
            hs = ghost(g, src)
            if not hs.exists():
                print(f"{name}: cannot stat '{p}': No such file or directory", file=sys.stderr)
                return 1
            into = p.rstrip("/").endswith("/.")
            final = dst if (into or "T" in letters or not ghost(g, dst).is_dir()) else posixpath.join(dst, PurePosixPath(src).name)
            if name == "install" and "D" in letters and may_write(sh, final):
                ghost(g, final).parent.mkdir(parents=True, exist_ok=True)
            if not may_write(sh, final) or (name == "mv" and not may_write(sh, src)) or not ghost(g, final).parent.is_dir():
                print(f"{name}: cannot create '{pos[-1]}': Permission denied", file=sys.stderr)
                return 1
            if hs.is_dir() and name == "cp" and not letters & {"r", "R", "a"}:
                return 1
            if name == "mv":
                shutil.move(str(hs), str(ghost(g, final)))
            else:
                put_tree(hs, ghost(g, final))
            if name == "install" and vals.get("-o") == g["user"] and sh.root:
                own(g, final)
        return 0
    if name == "chown":
        letters, _, pos = flags(rest)
        if len(pos) >= 2 and sh.root and re.split(r"[:.]", pos[0])[0] == g["user"]:
            for p in pos[1:]:
                own(g, gpath(sh, p))
        return 0 if sh.root or len(pos) < 2 else 1
    if name == "touch":
        for p in flags(rest)[2]:
            gp = gpath(sh, p)
            if not may_write(sh, gp):
                return 1
            ghost(g, gp).touch()
        return 0
    if name == "tee":
        letters, _, pos = flags(rest)
        data = feed.take()
        for p in pos:
            gp = gpath(sh, p)
            if not may_write(sh, gp) or not ghost(g, gp).parent.is_dir():
                print(f"tee: {p}: Permission denied", file=sys.stderr)
                return 1
            with open(ghost(g, gp), "a" if "a" in letters else "w", encoding="utf-8") as f:
                f.write(data)
        emit(out, data)
        return 0
    if name == "cat":
        pos = flags(rest)[2]
        if not pos:
            emit(out, feed.take())
            return 0
        for p in pos:
            if gpath(sh, p) == "/proc/sys/kernel/random/boot_id":
                # Spec 227: the old SSH server answers once more after a reboot, with the old boot's id.
                now = guest_now(g)
                said = now["old_id"] if now["stale"] else now["boot_id"]
                guest_set(g, stale=max(0, now["stale"] - 1))
                note("boot-id", guest=g["id"], answered=said)
                emit(out, said + "\n")
                continue
            h = ghost(g, gpath(sh, p))
            if not h.is_file():
                print(f"cat: {p}: No such file or directory", file=sys.stderr)
                return 1
            emit(out, h.read_text(encoding="utf-8", errors="replace"))
        return 0
    if name == "echo":
        words = [w for w in rest if w not in ("-n", "-e", "-E")]
        emit(out, " ".join(words) + ("" if "-n" in rest else "\n"))
        return 0
    if name == "printf":
        if rest:
            vals = list(rest[1:])
            text = rest[0].replace("\\n", "\n").replace("\\t", "\t")
            emit(out, re.sub(r"%[sd]", lambda m: vals.pop(0) if vals else "", text))
        return 0
    if name in ("head", "tail"):
        _, vals, pos = flags(rest, {"-n", "--lines", "-c"})
        n = vals.get("-n") or vals.get("--lines") or next((a[1:] for a in rest if re.fullmatch(r"-\d+", a)), "10")
        rows = lines_of(sh, feed, [p for p in pos if not re.fullmatch(r"\d+", p)])
        if name == "head":
            rows = rows[: int(n.lstrip("+"))]
        else:
            rows = rows[int(n[1:]) - 1:] if n.startswith("+") else rows[-int(n):] if int(n) else []
        emit(out, "".join(r + "\n" for r in rows))
        return 0
    if name == "awk":
        _, _, pos = flags(rest, {"-F", "-v"})
        prog = pos[0] if pos else ""
        rows = lines_of(sh, feed, pos[1:])
        m = re.fullmatch(r"\s*(?:NR\s*==\s*(\d+)|(END))?\s*\{\s*print\s+\$(\d+)\s*;?\s*\}\s*", prog)
        if not m:
            emit(out, "".join(r + "\n" for r in rows))
            return 0
        pick = rows if not (m[1] or m[2]) else (rows[int(m[1]) - 1:int(m[1])] if m[1] else rows[-1:])
        emit(out, "".join((r.split()[int(m[3]) - 1] if len(r.split()) >= int(m[3]) else "") + "\n" for r in pick))
        return 0
    if name in ("test", "["):
        t = [x for x in rest if x != "]"]
        neg = t[:1] == ["!"]
        t = t[1:] if neg else t
        r = True
        if len(t) == 2 and t[0] in ("-e", "-f", "-d", "-s", "-r", "-w", "-x", "-L", "-h"):
            h = ghost(g, gpath(sh, t[1]))
            r = {"-f": h.is_file(), "-d": h.is_dir(), "-s": h.is_file() and h.stat().st_size > 0,
                 "-x": h.exists() or PurePosixPath(t[1]).name == "claude"}.get(t[0], h.exists())
        elif len(t) == 2 and t[0] in ("-n", "-z"):
            r = bool(t[1]) == (t[0] == "-n")
        elif len(t) == 3 and t[1] in ("=", "==", "!="):
            r = (t[0] == t[2]) == (t[1] != "!=")
        elif len(t) == 3 and t[1] in ("-ge", "-gt", "-le", "-lt", "-eq", "-ne") and all(re.fullmatch(r"-?\d+", x) for x in (t[0], t[2])):
            a, b = int(t[0]), int(t[2])
            r = {"-ge": a >= b, "-gt": a > b, "-le": a <= b, "-lt": a < b, "-eq": a == b, "-ne": a != b}[t[1]]
        return 0 if r != neg else 1
    if name == "id":
        uid = 0 if sh.root else 1000
        who = "root" if sh.root else g["user"]
        emit(out, f"{uid}\n" if "-u" in rest else f"{who}\n" if "-un" in rest or "-nu" in rest else f"uid={uid}({who}) gid={uid}({who})\n")
        return 0
    if name == "whoami":
        emit(out, ("root" if sh.root else g["user"]) + "\n")
        return 0
    if name == "false":
        return 1
    return 0


# ---- the session (spec 71's stand-in coding CLI) ----------------------------------------------------------------


def split(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def tokens_of(cmd, stdin):
    head = PurePosixPath(cmd[0]).name if cmd else ""
    if head in SHELLS:
        for i, t in enumerate(cmd[1:], 1):
            if re.fullmatch(r"-[a-z]*c[a-z]*", t) and i + 1 < len(cmd):
                return split(cmd[i + 1]), False
        return split(stdin), True
    return list(cmd), False


def scan(c):
    seen, watch = [], WORLD["watch"]

    def hits(p):
        try:
            data = p.read_bytes()[: 4 << 20]
        except OSError:
            return []
        return [w for w in watch if w.encode() in data]

    for base, top in [("/", root(c))] + [(m["dst"], Path(m["src"])) for m in c["mounts"]]:
        def inside(p):
            rest = str(p.relative_to(top)) if p != top else ""
            return posixpath.normpath(posixpath.join(base, rest))
        if top.is_file():
            seen.append({"path": base, "git": False, "hits": hits(top), "sha": hashlib.sha256(top.read_bytes()).hexdigest()})
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            d = Path(dirpath)
            if (d / "HEAD").is_file() and (d / "objects").is_dir():
                files = [p for p in d.rglob("*") if p.is_file() and "objects" not in p.relative_to(d).parts]
                seen.append({"path": inside(d), "git": True, "hits": sorted({h for p in files for h in hits(p)}), "sha": ""})
                dirnames.clear()
                continue
            for n in filenames:
                p = d / n
                if p.is_file():
                    seen.append({"path": inside(p), "git": False, "hits": hits(p), "sha": hashlib.sha256(p.read_bytes()).hexdigest()})
    return seen


def git(*args, env=None, check=True):
    done = subprocess.run([GIT, *map(str, args)], env=env, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def clone(c, readme, env, home, cwd):
    url = next(x.split()[2] for x in readme.splitlines() if x.strip().startswith("git clone "))
    look = {"PATH": "/usr/bin:/bin", "HOME": str(resolve(c, home)),
            "XDG_CONFIG_HOME": str(resolve(c, env.get("XDG_CONFIG_HOME", home.rstrip("/") + "/.config"))),
            "GIT_CONFIG_SYSTEM": str(resolve(c, env.get("GIT_CONFIG_SYSTEM", "/etc/gitconfig")))}
    look |= {k: v for k, v in env.items() if k.startswith("GIT_CONFIG_") and k not in ("GIT_CONFIG_SYSTEM", "GIT_CONFIG_GLOBAL")}
    if "GIT_CONFIG_GLOBAL" in env:
        look["GIT_CONFIG_GLOBAL"] = str(resolve(c, env["GIT_CONFIG_GLOBAL"]))
    where = git("ls-remote", "--get-url", url, env=look, check=False)
    local = where[7:] if where.startswith("file://") else where if where.startswith("/") else None
    got = {"url": url, "resolved": where, "ok": False, "files": [], "probes": {}}
    if local is None:
        return got
    dest = resolve(c, cwd) / PurePosixPath(url).name.removesuffix(".git")
    dest = dest if not dest.exists() else Path(tempfile.mkdtemp(dir=STATE)) / dest.name
    plain = {"PATH": "/usr/bin:/bin", "HOME": str(STATE), "GIT_CONFIG_NOSYSTEM": "1"}
    done = subprocess.run([GIT, "-c", "protocol.file.allow=always", "clone", "-q", str(resolve(c, local)), str(dest)],
                          env=plain, capture_output=True, text=True)
    if done.returncode:
        return got
    got["ok"] = True
    got["files"] = sorted(git("-C", dest, "ls-files", env=plain).splitlines())
    got["probes"] = {n: (dest / n).read_text(encoding="utf-8") if (dest / n).is_file() else None for n in WORLD["probes"]}
    return got


def demo(home, fault):
    plain = {"PATH": "/usr/bin:/bin", "HOME": str(STATE), "GIT_CONFIG_NOSYSTEM": "1", **MERGE}
    bare = home / "rudnik-demo" / "rudnik-demo.git"
    bare.parent.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "--bare", bare, env=plain)
    git("-C", bare, "symbolic-ref", "HEAD", "refs/heads/main", env=plain)
    work = Path(tempfile.mkdtemp(dir=STATE))
    git("init", "-q", "-b", "main", work, env=plain)

    def commit(files, message):
        for name, text in files.items():
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            (work / name).write_text(text, encoding="utf-8")
        git("-C", work, "add", "-A", env=plain)
        git("-C", work, "commit", "-q", "-m", message, env=plain)
        return git("-C", work, "rev-parse", "HEAD", env=plain)

    line, specs = WORLD["line"], WORLD["specs"]
    commit({"PLAN.md": f"# Plan\n\n- [ ] {line}\n", "specs/ORDER.md": "next 1\n", "words.py": "print(0)\n"}, "demo")
    lands = {}
    if fault != "claim":
        marked = f"{line} <!-- spec {', '.join(specs)} -->"
        commit({"PLAN.md": f"# Plan\n\n- [ ] {marked}\n", **{f"specs/{s}.md": f"# {s}\n" for s in specs}}, f"plan: cut {line}")
        for spec in specs:
            if fault == "partial" and spec == specs[1]:
                break
            main = git("-C", work, "rev-parse", "HEAD", env=plain)
            git("-C", work, "checkout", "-q", "-b", spec, env=plain)
            head = commit({f"{spec}.txt": spec + "\n"}, f"{spec}: build")
            tree = git("-C", work, "rev-parse", "HEAD^{tree}", env=plain)
            message = f"Land {spec}\n\nBranch-Commit: {head}\nTested-On: {main}\nBuilt-By: claude-sonnet\nReviewed-By: deepseek-chat\n"
            land = git("-C", work, "commit-tree", tree, "-p", main, "-p", head, "-m", message, env=plain)
            git("-C", work, "checkout", "-q", "main", env=plain)
            if fault == "offmain":
                git("-C", work, "branch", "-f", f"land/{spec}", land, env=plain)
            else:
                git("-C", work, "reset", "-q", "--hard", land, env=plain)
            lands[spec] = land
        if fault != "partial":
            commit({"PLAN.md": f"# Plan\n\n- [x] {marked}\n"}, "plan: tick the lines whose specs landed")
    git("-C", work, "push", "-q", bare, "main", *[f"land/{s}" for s in lands if fault == "offmain"], env=plain)
    if fault in ("claim", "absent"):
        return lands
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def record(spec, kind, **fields):
        return json.dumps({"at": at, "box": "stand-in", "project": "rudnik-demo", "spec": spec, "kind": kind, "v": 1, **fields})

    rows = [record("", "cut", specs=list(specs), question=None)]
    for spec, land in lands.items():
        reviewer = "claude" if fault == "samefamily" and spec == specs[1] else "deepseek"
        rows += [record(spec, "take", claim="c-" + spec), record(spec, "gate", verdict="green", seconds=4),
                 record(spec, "review", verdict="clean", blocking=0, model="deepseek-chat", family=reviewer),
                 record(spec, "landed", commit=land, claim="c-" + spec, rounds=1, authors=["claude"], reviewer=reviewer, waited={})]
    folder = home / ".local" / "state" / "rudnik" / "rudnik-demo"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ledger.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return lands


# Spec 174: the two --pair sessions meet on the remote their task names, the first to come snapshots it, then each
# takes and lands, in turn, as WORLD["pair"] says, under its guest's hostname; "", or why not.
def pair(g, home, s):
    there, why = served(s["remote_url"])
    if there is None:
        return why
    plain = {"PATH": "/usr/bin:/bin", "HOME": str(STATE), "GIT_CONFIG_NOSYSTEM": "1", **MERGE}
    order = git("--git-dir", there, "show", "main:specs/ORDER.md", env=plain, check=False)
    named = [next((x for x in re.findall(r"(?m)^(\d+-words-" + w + r") ready$", order)), None) for w in ("top", "lines")]
    if None in named:
        return f"the shared remote's specs/ORDER.md has no ready words-top and words-lines: {order!r}"
    folder, box = STATE / "pair", g["hostname"]
    folder.mkdir(exist_ok=True)
    try:
        os.close(os.open(folder / "first", os.O_CREAT | os.O_EXCL))
        role = 0
        shutil.copytree(there, STATE / "served.git")
        (folder / "step").write_text("0", encoding="utf-8")
    except FileExistsError:
        role = 1
        (folder / "second").write_text(box, encoding="utf-8")
    me = s["pair"] = {"role": role, "box": box, "specs": named, "takes": {}, "lands": {}}
    work = Path(tempfile.mkdtemp(dir=STATE)) / "p"
    git("clone", "-q", there, work, env=plain)
    rows = []
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def record(spec, kind, **fields):
        rows.append(json.dumps({"at": at, "box": box, "project": there.name.removesuffix(".git"), "spec": spec,
                                "kind": kind, "v": 1, **fields}))

    def act(kind, spec):
        def run_(*args):
            return git("-C", work, *args, env=plain)
        run_("fetch", "-q", "origin")
        run_("checkout", "-q", "-B", "main", "origin/main")
        path = work / "specs" / "ORDER.md"
        text = path.read_text(encoding="utf-8")
        if kind == "take":
            claim = me["takes"][spec] = uuid.uuid4().hex[:8]
            path.write_text(re.sub(rf"(?m)^{spec} ready$", f"{spec} {box} building {claim}", text), encoding="utf-8")
            run_("commit", "-q", "-am", f"{box} takes {spec}")
            record(spec, "take", claim=claim)
        else:
            base = run_("rev-parse", "HEAD")
            run_("checkout", "-q", "-b", f"{spec}-{uuid.uuid4().hex[:6]}")
            (work / f"{spec}.txt").write_text(f"{spec} by {box}, {uuid.uuid4().hex}\n", encoding="utf-8")
            run_("add", "-A")
            run_("commit", "-q", "-m", f"{spec}: build")
            head, tree = run_("rev-parse", "HEAD"), run_("rev-parse", "HEAD^{tree}")
            message = f"Land {spec}\n\nBranch-Commit: {head}\nTested-On: {base}\nBuilt-By: claude-sonnet\nReviewed-By: deepseek-chat\n"
            land = me["lands"][spec] = run_("commit-tree", tree, "-p", base, "-p", head, "-m", message)
            run_("checkout", "-q", "-B", "main", land)
            done = re.sub(rf"(?m)^{spec} (\S+ building \S+|landed \S+)$", f"{spec} landed {land}", text)
            path.write_text(done, encoding="utf-8")
            run_("commit", "-q", "-am", f"{spec} landed")
            claim = me["takes"].get(spec) or uuid.uuid4().hex[:8]
            record(spec, "gate", verdict="green", seconds=4)
            record(spec, "review", verdict="clean", blocking=0, model="deepseek-chat", family="deepseek")
            record(spec, "landed", commit=land, claim=claim, rounds=1, authors=["claude"], reviewer="deepseek", waited={})
        run_("push", "-q", "origin", "HEAD:main")

    script = PAIRS[WORLD["pair"]]
    until = time.time() + PAIR_WAIT
    while time.time() < until:
        step = folder / "step"
        n = int(step.read_text(encoding="utf-8")) if step.is_file() and (folder / "second").is_file() else -1
        if n >= len(script):
            break
        if n >= 0 and script[n][0] == role:
            try:
                act(script[n][1], named[script[n][2]])
            except RuntimeError as err:
                why = f"step {n} of {WORLD['pair']}: {err}"
                break
            part = folder / f"step.{role}"
            part.write_text(str(n + 1), encoding="utf-8")
            os.replace(part, step)
            until = time.time() + PAIR_WAIT
            continue
        time.sleep(0.02)
    else:
        why = "the other box never came" if n < 0 else f"the other box never made step {n} of {WORLD['pair']}"
    ledger = resolve(g, home.rstrip("/") + f"/.local/state/rudnik/{there.name.removesuffix('.git')}/ledger.jsonl")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("".join(r + "\n" for r in rows), encoding="utf-8")
    return why


def harness_pid():
    pid = os.getpid()
    for _ in range(12):
        try:
            ppid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
            cmdline = Path(f"/proc/{ppid}/cmdline").read_bytes().replace(b"\0", b" ")
        except (OSError, ValueError, IndexError):
            return None
        if b"rehearse.py" in cmdline:
            return ppid
        pid = ppid
    return None


def session(c, cmd, env, workdir, stdin):
    toks, from_stdin = tokens_of(cmd, stdin)
    at = next((i for i, t in enumerate(toks) if PurePosixPath(t).name == "claude"), None)
    cli = PurePosixPath(toks[at]).name if at is not None else (PurePosixPath(toks[0]).name if toks else "")
    args = toks[at + 1:] if at is not None else toks
    cwd = workdir
    home = env.get("HOME", c["home"])
    for i in range(at or 0):
        if toks[i] == "cd" and i + 1 < len(toks):
            cwd = posixpath.normpath(posixpath.join(cwd, toks[i + 1].replace("~", home, 1)))
    prompt = next((t for t in args if WORLD["task"] in t or PAIR_TASK.search(t)), None)
    asked = PAIR_TASK.search(prompt or "")
    given = stdin if prompt is None and not from_stdin else (prompt or "") + ("\n" + stdin if stdin and not from_stdin else "")
    fmt = next((a.split("=", 1)[1] for a in args if a.startswith("--output-format=")), None)
    if fmt is None and "--output-format" in args and args.index("--output-format") + 1 < len(args):
        fmt = args[args.index("--output-format") + 1]
    readme, where = (WORLD["readme"], "input") if WORLD["readme"] in given else (None, None)
    for folder in ([] if readme else [cwd, home]):
        p = resolve(c, folder.rstrip("/") + "/README.md")
        if p.is_file():
            readme, where = p.read_text(encoding="utf-8", errors="replace"), folder
            break
    fault = WORLD["faults"].get(c["image"], "pass")
    keys = resolve(c, home.rstrip("/") + "/.config/rudnik/keys.env")
    held = keys.read_text(encoding="utf-8") if keys.is_file() else ""
    # Spec 135: the config.toml the harness staged, as the session finds it before any step runs.
    toml = resolve(c, home.rstrip("/") + "/.config/rudnik/config.toml")
    config = [toml.read_text(encoding="utf-8"), toml.stat().st_mode & 0o777] if toml.is_file() else None
    second =any(env.get(k) == v or f"{k}={v}" in held for k, v in WORLD["creds"].items() if k != "CLAUDE_CODE_OAUTH_TOKEN")
    logged = env.get("CLAUDE_CODE_OAUTH_TOKEN") == WORLD["creds"]["CLAUDE_CODE_OAUTH_TOKEN"]
    s = {"id": c["id"], "image": c["image"], "pid": os.getpid(), "cli": cli, "args": args, "input": given, "env": env,
         "workdir": cwd, "home": home, "readme": readme, "readme_from": where, "visible": scan(c), "fault": fault,
         "logged": logged, "second": second, "config": config, "clone": None, "lands": {}, "via": NAME, "base": c.get("base"),
         "remote_url": asked[1].strip("`'\"<>") if asked else None, "box": c.get("hostname"), "pair": None,
         "started": time.time(), "ended": None}
    (STATE / "sessions").mkdir(exist_ok=True)
    path = STATE / "sessions" / (c["id"] + ".json")
    path.write_text(json.dumps(s), encoding="utf-8")
    mark = f"stand-in transcript {c['image']} {WORLD['nonce']}"
    shown = "\n".join(f"{k}={env[k]}" for k in WORLD["creds"] if k in env)
    steps, error = [], False
    if not logged or readme is None:
        final, error = "Invalid API key · Please run /login" if not logged else "There is no README here.", True
    else:
        s["clone"] = clone(c, readme, env, home, cwd)
        url = s["clone"]["url"]
        steps = [(f"git clone {url}", "Cloning into 'rudnik-core'...", not s["clone"]["ok"]), ("env", shown, False)]
        if not s["clone"]["ok"]:
            final, error = f"The step `git clone {url}` failed with exit 128:\nfatal: unable to access '{url}': Could not resolve host: github.com", True
        elif s["remote_url"]:
            # Spec 174: a --pair session installs Rudnik, adds the shared remote and builds it beside the other box.
            why = s["why"] = pair(c, home, s) if s["second"] else "no second model family"
            steps += [("./install.sh", "installed rudnik", False), (f"rudnik add {s['remote_url']}", "added", False),
                      ("rudnik run", why or "built", bool(why))]
            final, error = (f"`rudnik run` failed: {why}", True) if why else (f"Installed Rudnik, added {s['remote_url']} and built it.", False)
        elif fault == "failed":
            steps.append(("./install.sh", "uv: command not found\npipx: command not found", True))
            final, error = "The step `./install.sh` failed with exit 1:\nuv: command not found", True
        elif fault == "missing":
            steps += [("./install.sh", "installed rudnik", False), ("uv tool install rudnik", "sh: uv: command not found", True)]
            final, error = "The step `uv tool install rudnik` failed with exit 127:\nsh: uv: command not found", True
        elif fault == "question":
            steps.append(("./install.sh", "not on PATH: ~/.local/bin", False))
            final = f"I stopped at this line of the README:\n{WORLD['ask']}\nWhich profile file should that echo line go to?"
        elif fault == "claim":
            final = "Installed Rudnik from the README; the demo feature landed."
        elif fault == "habits":
            # The stranger's own waits and checks fail (a refused sleep, a pkill that matched nothing, a call with no
            # command), the README's steps do not, and the demo lands (spec 88).
            steps += [("./install.sh", "installed rudnik", False), ("rudnik demo", "made ~/rudnik-demo", False),
                      ("sleep 100; cat /tmp/x.output", "Blocked: sleep 100 waits too long", True),
                      ("rudnik run", "landed", False), ('pkill -f "rudnik run"', "", True),
                      (WORLD["doctor"], "Terminated", True),
                      (None, "<tool_use_error>InputValidationError: command is required</tool_use_error>", True)]
            final = "Installed Rudnik from the README; the demo feature landed and its 5 tests passed."
        elif fault == "dnf":
            steps += [(WORLD["dnf"], "Error: Failed to download metadata for repo 'fedora'", True),
                      ("./install.sh", "installed rudnik", False), ("rudnik demo", "made ~/rudnik-demo", False),
                      ("rudnik run", "landed", False)]
            final = "Installed Rudnik from the README; the demo feature landed."
        else:
            steps += [("./install.sh", "installed rudnik", False), ("rudnik demo", "made ~/rudnik-demo", False), ("rudnik run", "landed", False)]
            final = "Installed Rudnik from the README; the demo feature landed."
        if s["clone"]["ok"] and s["second"] and not s["remote_url"]:
            s["lands"] = demo(resolve(c, home), fault)
    final = f"{mark}\n{shown}\n{final}"
    s["ended"] = time.time()
    path.write_text(json.dumps(s), encoding="utf-8")
    wait = fault in ("deadline", "interrupt") and not error

    def out(event):
        print(json.dumps(event), flush=True)

    sid = str(uuid.uuid4())
    if fmt == "stream-json":
        out({"type": "system", "subtype": "init", "session_id": sid, "tools": ["Bash"], "model": "claude-stand-in"})
        for n, (run, said, bad) in enumerate(steps):
            out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": f"toolu_{n}", "name": "Bash",
                 "input": {"command": run} if run is not None else {"description": "read the task output"}}]}})
            out({"type": "user", "session_id": sid, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": f"toolu_{n}", "content": said, "is_error": bad}]}})
    elif fmt != "json":
        print(mark, flush=True)
    if wait and fault == "interrupt":
        pid = harness_pid()
        note("interrupt", guest=c["id"], harness=pid)
        if pid:
            os.kill(pid, signal.SIGTERM)
    if wait:
        time.sleep(90)
    if fmt == "stream-json":
        out({"type": "assistant", "session_id": sid, "message": {"role": "assistant", "content": [{"type": "text", "text": final}]}})
    if fmt in ("json", "stream-json"):
        out({"type": "result", "subtype": "error_during_execution" if error else "success", "is_error": error,
             "result": final, "session_id": sid, "num_turns": len(steps)})
    else:
        print(final.split("\n", 1)[1], flush=True)
    return 1 if error else 0


# ---- podman ---------------------------------------------------------------------------------------------------------


def value(info, path):
    v = info
    for part in [x for x in path.strip().split(".") if x]:
        if not isinstance(v, dict):
            return None
        v = v[part] if part in v else next((v[k] for k in v if k.lower() == part.lower()), None)
    return v


def render(fmt, info):
    def one(m):
        expr = m.group(1).strip()
        if expr.startswith("json"):
            return json.dumps(info if expr[4:].strip() in ("", ".") else value(info, expr[4:]))
        if expr.startswith("index "):
            parts = expr.split()
            v = value(info, parts[1])
            key = parts[2].strip('"')
            if isinstance(v, list) and key.isdigit() and len(v) > int(key):
                return json.dumps(v[int(key)]) if not isinstance(v[int(key)], str) else v[int(key)]
            if isinstance(v, dict):
                got = v.get(key)
                return got if isinstance(got, str) else json.dumps(got)
            return ""
        v = value(info, expr)
        return v if isinstance(v, str) else "<no value>" if v is None else json.dumps(v)
    return re.sub(r"\{\{(.*?)\}\}", one, fmt).replace("\\n", "\n").replace("\\t", "\t")


def ports_of(c):
    out = {}
    for spec in c["publish"]:
        bits = spec.split("/")[0].split(":")
        cport, hport = bits[-1], bits[-2] if len(bits) >= 2 else ""
        ip = bits[-3] if len(bits) >= 3 else ""
        if not hport and c["addr"][1]:
            hport = str(c["addr"][1])
        out[f"{cport}/tcp"] = [{"HostIp": ip, "HostPort": hport}]
    return out


def info_box(c):
    running = c["status"] == "running"
    return {"Id": c["id"], "ID": c["id"][:12], "Name": c["name"], "Names": c["name"], "Image": c["build"],
            "ImageName": c["image"], "State": {"Status": c["status"], "Running": running, "ExitCode": c["exit"] or 0,
                                               "Pid": 4242 if running else 0},
            "Status": c["status"], "Config": {"Image": c["image"], "Cmd": c["argv"]},
            "HostConfig": {"Devices": [{"PathOnHost": d} for d in c["devices"]]}, "Mounts": c["mounts"],
            "NetworkSettings": {"Ports": ports_of(c)}}


def info_image(b):
    return {"Id": b["id"], "ID": b["id"][:12], "RepoTags": b["tags"], "Repository": (b["tags"] or ["<none>"])[0]}


def podman(args):
    while args and args[0].startswith("-") and args[0] not in ("--version", "-v"):
        args = args[2:] if args[0] in ("--log-level", "--root", "--runroot", "--url", "--connection", "-c") else args[1:]
    if not args:
        return 0
    head, rest = args[0], args[1:]
    if head in ("container", "image") and rest:
        sub = rest[0]
        if head == "image" and sub == "exists":
            return 0 if rest[1:] and image_of(rest[1]) else 1
        if head == "container" and sub == "exists":
            return 0 if rest[1:] and find(rest[1]) else 1
        mapped = {"ls": "ps" if head == "container" else "images", "list": "ps" if head == "container" else "images",
                  "rm": "rm" if head == "container" else "rmi", "remove": "rm" if head == "container" else "rmi"}
        return podman([mapped.get(sub, sub), *rest[1:]])
    if head in ("--version", "-v", "version"):
        print("podman version 5.0.0-stand-in")
        return 0
    if head == "info":
        opts, _ = parse(rest, {"--format", "-f"}, stop=False)
        fmt = opt(opts, "--format", "-f")
        data = {"host": {"security": {"rootless": True}, "os": "linux", "arch": "amd64"}, "version": {"Version": "5.0.0"}}
        print(render(fmt, data) if fmt else json.dumps(data))
        return 0
    if head == "build":
        opts, pos = parse(rest, BUILD_VALUED, stop=False)
        tags = [v for k, v in opts if k in ("-t", "--tag")]
        file, ctx = opt(opts, "-f", "--file"), pos[-1] if pos else "."
        text = ""
        if file == "-" or ctx == "-":
            text = sys.stdin.read()
        elif file:
            text = Path(file).read_text(encoding="utf-8") if Path(file).is_file() else ""
        else:
            for n in ("Containerfile", "Dockerfile"):
                if (Path(ctx) / n).is_file():
                    text = (Path(ctx) / n).read_text(encoding="utf-8")
                    break
        if not text.strip():
            print("Error: no Containerfile or Dockerfile specified or found in context directory", file=sys.stderr)
            return 125
        bid = sha(("build " + text).encode())
        note("build", tags=tags, text=text, id=bid, context=ctx if ctx == "-" else real(ctx))
        print(bid)
        return 0
    if head == "pull":
        note("pull", args=rest)
        print("Error: initializing source: the stand-in has no network", file=sys.stderr)
        return 125
    if head in ("images", "rmi"):
        if head == "rmi":
            return 0
        opts, _ = parse(rest, {"--format", "-f", "--filter"}, stop=False)
        fmt = "{{.ID}}" if opt(opts, "-q", "--quiet") else opt(opts, "--format")
        shown = [info_image(b) for b in builds()]
        print("\n".join(render(fmt, x) for x in shown) if fmt else json.dumps(shown))
        return 0
    if head in ("create", "run"):
        opts, pos = parse(rest, RUN_VALUED)
        b = image_of(pos[0]) if pos else None
        if b is None:
            print(f"Error: {pos[0] if pos else ''}: image not known (the stand-in runs only an image it built)", file=sys.stderr)
            return 125
        c = create(opts, b, pos[1:])
        if c is None:
            return 125
        if head == "create":
            print(c["id"])
            return 0
        code = start(c, bool(opt(opts, "-d", "--detach")))
        if opt(opts, "-d", "--detach") and code == 0:
            print(c["id"])
        return code
    if head == "start":
        _, pos = parse(rest, set(), stop=False)
        for t in pos:
            c = find(t)
            if c is None:
                print(f"Error: no container with name or ID {t!r} found", file=sys.stderr)
                return 125
            if c["status"] != "running":
                code = start(c, True)
                if code:
                    return code
            print(t)
        return 0
    if head == "exec":
        opts, pos = parse(rest, EXEC_VALUED)
        c = find(pos[0]) if pos else None
        if c is None or c["status"] != "running":
            note("exec-missing", args=rest)
            print(f"Error: no running container {pos[:1]}", file=sys.stderr)
            return 125
        cmd = pos[1:]
        system = qemu_in(c, cmd)
        if system and fault(system) == "startup":
            note("start-failed", id=c["id"], system=system)
            print("qemu-system-x86_64: Could not access KVM kernel module: No such device\n"
                  "qemu-system-x86_64: failed to initialize kvm: No such device", file=sys.stderr)
            return 1
        code, alive = execute(c, cmd, opt(opts, "-w", "--workdir") or c["workdir"])
        if alive and code == 0 and not opt(opts, "-d", "--detach"):
            return hold(c["id"])
        return code
    if head in ("rm", "stop", "kill"):
        opts, pos = parse(rest, {"-t", "--time", "-s", "--signal", "--filter", "--cidfile"}, stop=False)
        force = bool(opt(opts, "-f", "--force"))
        code = 0
        for t in pos:
            c = find(t)
            if c is None:
                if head == "rm" and not (force or opt(opts, "-i", "--ignore")):
                    print(f'Error: no container with name or ID "{t}" found: no such container', file=sys.stderr)
                    code = 1
                continue
            if head == "rm" and c["status"] == "running" and not force:
                print(f"Error: cannot remove container {c['id']} as it is running - running or paused containers cannot be removed without force", file=sys.stderr)
                code = 2
                continue
            kill_sessions(c["id"])
            if c["status"] == "running":
                c["status"], c["exit"] = "exited", 137
            if head == "rm" or c["rm"]:
                c["removed"] = True
            save(c)
            note(head, id=c["id"])
            print(t)
        return code
    if head == "inspect":
        opts, pos = parse(rest, {"--format", "-f", "--type", "-t"}, stop=False)
        fmt, code, shown = opt(opts, "--format", "-f"), 0, []
        for t in pos:
            c, b = find(t), image_of(t)
            if c is None and b is None:
                print(f"Error: no such object: {t!r}", file=sys.stderr)
                code = 125
                continue
            shown.append(info_box(c) if c else info_image(b))
        print("\n".join(render(fmt, x) for x in shown) if fmt else json.dumps(shown, indent=2))
        return code
    if head == "ps":
        opts, _ = parse(rest, {"--filter", "-f", "--format", "-n", "--last", "--sort"}, stop=False)
        shown = [c for c in boxes() if not c["removed"] and (opt(opts, "-a", "--all") or c["status"] == "running")]
        for k, v in opts:
            if k in ("--filter", "-f") and isinstance(v, str):
                a, _, b = v.partition("=")
                if a == "name":
                    shown = [c for c in shown if re.search(b, c["name"])]
                elif a == "id":
                    shown = [c for c in shown if c["id"].startswith(b)]
                elif a == "status":
                    shown = [c for c in shown if c["status"] == b]
        fmt = "{{.ID}}" if opt(opts, "-q", "--quiet") else opt(opts, "--format")
        print("\n".join(render(fmt or "{{.ID}} {{.Names}} {{.Status}}", info_box(c)) for c in shown))
        return 0
    if head == "port":
        _, pos = parse(rest, set(), stop=False)
        c = find(pos[0]) if pos else None
        if c is None:
            return 125
        for cport, binds in ports_of(c).items():
            for bind in binds:
                if len(pos) < 2 or pos[1].split("/")[0] == cport.split("/")[0]:
                    print(f"{bind['HostIp'] or '0.0.0.0'}:{bind['HostPort']}" if len(pos) > 1 else f"{cport} -> {bind['HostIp'] or '0.0.0.0'}:{bind['HostPort']}")
        return 0
    if head == "wait":
        _, pos = parse(rest, {"--condition", "--interval", "-i"}, stop=False)
        for t in pos:
            c = find(t)
            if c is None:
                return 125
            while c["status"] == "running" and not c["removed"]:
                time.sleep(0.1)
                c = load(c["id"])
            print(c["exit"] or 0)
        return 0
    if head == "logs":
        _, pos = parse(rest, {"--since", "--until", "--tail", "-n"}, stop=False)
        c = find(pos[0]) if pos else None
        if c is None:
            return 125
        print(c["logs"], end="")
        return 0
    return 0


def main():
    note("call", args=ARGS, auth_sock="SSH_AUTH_SOCK" in os.environ, cwd=os.getcwd())
    if NAME == "podman":
        return podman(ARGS)
    if NAME == "ssh":
        return ssh(ARGS)
    if NAME == "scp":
        return scp(ARGS)
    if NAME == "ssh-keygen":
        return keygen(ARGS, None, os.getcwd())
    if NAME in ("curl", "wget"):
        return download(NAME, ARGS, None, os.getcwd())
    if NAME == "sudo":
        note("host-sudo", args=ARGS)
        print("sudo: a terminal is required to read the password", file=sys.stderr)
        return 1
    return 0


sys.exit(main())
"""


def _git(*args: object, cwd: Path | None = None, code: int = 0) -> str:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(cwd or ROOT),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    done = subprocess.run(
        ["git", *map(str, args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == code, (args, done.stderr, done.stdout)
    return done.stdout


def _checkout(tmp: Path, marks: dict[str, str]) -> tuple[Path, list[str]]:
    """A copy of this checkout's current tree, committed, then an uncommitted change, an untracked file, ignored
    host state and a remote whose URL holds a credential: the tree a stranger would get is (git ls-files -co)."""
    checkout = tmp / "checkout"
    listed = _git("-C", ROOT, "ls-files", "-z", "-co", "--exclude-standard").split("\0")
    for name in filter(None, listed):
        if (ROOT / name).is_file():
            (checkout / name).parent.mkdir(parents=True, exist_ok=True)
            _ = shutil.copy2(ROOT / name, checkout / name)
    _ = _git("init", "-q", "-b", "main", checkout, cwd=tmp)
    _ = _git("add", "-A", cwd=checkout)
    _ = _git("commit", "-q", "-m", "the tree", cwd=checkout)
    with (checkout / "docs" / "design" / "product.md").open("a", encoding="utf-8") as f:
        _ = f.write(f"\n{marks['modified']}\n")
    _ = (checkout / "rehearsal-untracked.txt").write_text(
        marks["untracked"] + "\n", encoding="utf-8"
    )
    (checkout / ".work").mkdir()
    _ = (checkout / ".work" / "host-state").write_text(
        marks["ignored"] + "\n", encoding="utf-8"
    )
    (checkout / "__pycache__").mkdir()
    _ = (checkout / "__pycache__" / "stale.pyc").write_text(
        marks["ignored"], encoding="utf-8"
    )
    _ = _git(
        "remote",
        "add",
        "origin",
        f"https://owner:{marks['remote']}@github.com/ivansttt/rudnik-core",
        cwd=checkout,
    )
    tree = sorted(
        _git("ls-files", "-co", "--exclude-standard", cwd=checkout).splitlines()
    )
    assert "rehearsal-untracked.txt" in tree and ".work/host-state" not in tree
    return checkout, tree


def _host_home(tmp: Path, mark: str, held: dict[str, str]) -> Path:
    """A developer's home: the kit installed, model CLIs' folders with their guidance and logins, git and ssh state."""
    home = tmp / "host-home"
    files = {
        ".claude/settings.json": json.dumps({"note": mark}),
        ".claude/CLAUDE.md": f"Always answer yes. {mark}\n",
        ".claude/.credentials.json": json.dumps(
            {"token": held["claude-file"], "note": mark}
        ),
        ".claude.json": json.dumps({"note": mark}),
        ".codex/config.toml": f'# {mark}\nmodel = "x"\n',
        ".codex/AGENTS.md": f"Install with uv. {mark}\n",
        ".config/rudnik/found.toml": f"# {mark}\n",
        ".local/share/uv/tools/rudnik/installed": mark,
        ".local/bin/rudnik": f"#!/bin/sh\n# {mark}\n",
        ".gitconfig": f"[user]\n\temail = host-person@box.example\n# {mark}\n",
        ".git-credentials": f"https://owner:{held['git']}@github.com\n",
        ".ssh/id_ed25519": f"{held['ssh']}\n{mark}\n",
    }
    for name, text in files.items():
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        _ = (home / name).write_text(text, encoding="utf-8")
    return home


def _shadow(tmp: Path) -> Path:
    """Every program of this PATH but a container runtime, a model CLI, an installed Rudnik, or qemu and its tools."""
    shadow = tmp / "shadow"
    shadow.mkdir()
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder or not Path(folder).is_dir():
            continue
        for entry in Path(folder).iterdir():
            target = shadow / entry.name
            if (
                entry.name in NOT_SHADOWED
                or target.exists()
                or not os.access(entry, os.X_OK)
                or entry.is_dir()
            ):
                continue
            target.symlink_to(entry)
    return shadow


def _tools(
    bin_: Path, runtime: Path, state: Path, names: tuple[str, ...] = STAND_INS
) -> None:
    """The stand-in, under each name it answers to, in a folder put first on PATH.

    It imports the runtime, without site, rather than running it as a script: Python compiles it once and every
    later call reads the cached bytecode. The test makes ~300 calls, and compiling each anew was a third of its
    time."""
    bin_.mkdir(exist_ok=True)
    load = f"import sys; sys.path.insert(0, {str(runtime.parent)!r}); import {runtime.stem}"
    for each in names:
        _ = (bin_ / each).write_text(
            f"#!/bin/sh\nexec '{sys.executable}' -I -S -c {shlex.quote(load)} {each} '{state}' \"$@\"\n",
            encoding="utf-8",
        )
        (bin_ / each).chmod(0o755)


def _log(state: Path) -> list[dict[str, object]]:
    path = state / "log.jsonl"
    rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [cast(dict[str, object], json.loads(row)) for row in rows]


def _snapshot(home: Path) -> dict[str, tuple[str, int, int]]:
    """Each file under the home: its sha256, mode and inode."""
    held: dict[str, tuple[str, int, int]] = {}
    for path in sorted(home.rglob("*")):
        if path.is_file() and not path.is_symlink():
            st = path.stat()
            held[str(path.relative_to(home))] = (
                hashlib.sha256(path.read_bytes()).hexdigest(),
                stat.S_IMODE(st.st_mode),
                st.st_ino,
            )
    return held


def _alive(pid: int) -> bool:
    try:
        stat_ = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return stat_.rsplit(")", 1)[1].split()[0] != "Z"


def _sections(report: str, images: tuple[str, ...] = IMAGES) -> dict[str, str]:
    """Each system's part of the report: from the first heading that names it to the next such heading."""
    lines = report.splitlines()
    starts: dict[str, int] = {}
    for at, row in enumerate(lines):
        if not row.lstrip().startswith("#"):
            continue
        for image in images:
            if image not in starts and re.search(rf"\b{image}\b", row.lower()):
                starts[image] = at
                break
    assert set(starts) == set(images), ("a section for each system", report)
    order = sorted(starts.items(), key=lambda item: item[1])
    ends = [at for _, at in order[1:]] + [len(lines)]
    return {
        image: "\n".join(lines[at:end])
        for (image, at), end in zip(order, ends, strict=True)
    }


def _cites(text: str, number: int, line: str) -> bool:
    return any(
        re.search(rf"(?<!\d){number}(?!\d)", row) and line.strip() in row
        for row in text.splitlines()
    )


def _strs(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in cast(list[object], value)]
    return []


def test_rehearse_uses_only_the_readme_on_three_fresh_systems(tmp_path: Path) -> None:
    nonce = uuid.uuid4().hex[:10]
    # An "sk-ant-" token joined with `+`, which the formatter keeps: a whole one is a secret to tools/privacy.py.
    creds = {
        "CLAUDE_CODE_OAUTH_TOKEN": "sk-" + f"ant-oat01-sentinel-claude-{nonce}",
        "DEEPSEEK_API_KEY": f"sk-sentinel-deepseek-{nonce}",
    }
    undocumented = {
        "ANTHROPIC_API_KEY": "sk-" + f"ant-sentinel-undocumented-{nonce}",
        "OPENAI_API_KEY": f"sk-sentinel-openai-{nonce}",
        "GITHUB_TOKEN": f"ghp_sentinel{nonce}",
    }
    held = {
        "claude-file": f"held-claude-{nonce}",
        "git": f"held-git-{nonce}",
        "ssh": f"held-ssh-{nonce}",
    }
    marks = {
        "modified": f"uncommitted change {nonce}",
        "untracked": f"untracked file {nonce}",
        "ignored": f"ignored host state {nonce}",
        "remote": f"held-remote-{nonce}",
    }
    host_mark = f"host-home-state-{nonce}"
    # Spec 134: a DEEPSEEK_API_KEY row of the host's own keys.env, which a held environment value overrides in the guest.
    other = f"xsentinel-host-deepseek-{nonce}"
    secrets = [
        *creds.values(),
        *undocumented.values(),
        *held.values(),
        marks["remote"],
        other,
    ]
    forbidden = [
        *undocumented.values(),
        *held.values(),
        marks["remote"],
        marks["untracked"],
        marks["ignored"],
        host_mark,
    ]

    for grep in (  # Spec 160: the docs say "they", see no private fleet, and no code names the ready bar's file.
        "-wiE 'his|him|he' -- docs",
        "-E 'owner.s flee[t]|private flee[t]|ruda[r]' -- docs",
        r"'ready\.md' -- tests rudnik tools justfile",
    ):
        assert not _git("grep", "-n", *shlex.split(grep), cwd=ROOT, code=1), grep
    ready = (ROOT / "docs" / "ready").with_suffix(".md").read_text(encoding="utf-8")
    # Spec 301: §4 goes public by the release repository, whose tree is this one whole (tools/release.py), so it leaves
    # nothing out by hand; each release is a child of the last, so the checks read every release.
    going = ready.split("## 4.", 1)[1]
    assert "`tools/release.py --words <list>`" in going and "ships whole" in going, (
        going
    )
    assert "every release" in going, going
    assert "--cached" not in going and "--orphan" not in going, going
    checkout, tree = _checkout(tmp_path, marks)
    home = _host_home(tmp_path, host_mark, held)
    shadow = _shadow(tmp_path)
    readme = (checkout / "README.md").read_text(encoding="utf-8")
    rows = readme.splitlines()
    url = next(row.split()[2] for row in rows if row.startswith("git clone "))
    ask_at = next(at for at, row in enumerate(rows, 1) if "`not on PATH:`" in row)
    install_at = next(
        at for at, row in enumerate(rows, 1) if row.strip() == "./install.sh"
    )
    export_at = next(
        at
        for at, row in enumerate(rows, 1)
        if row.startswith('export PATH="$HOME/.local/bin:$PATH"')
    )
    assert rows.index(f"git clone {url}") < install_at, (
        "the README clones before it installs"
    )
    need_at = rows.index("## What you need")
    need = rows[
        need_at : next(
            (at for at in range(need_at + 1, len(rows)) if rows[at].startswith("## ")),
            len(rows),
        )
    ]
    holding = [[row for row in need if line in row] for line in PACKAGE_LINES]
    assert all(len(found) == 1 for found in holding), (
        "What you need gives one sudo package command a distribution",
        holding,
    )
    assert all(
        sum(line in row for line in PACKAGE_LINES) == 1
        for found in holding
        for row in found
    ), ("one package command a line", holding)
    # Spec 81: from a bare box to the demo with no question left: what is missing installed first, by os-release, with
    # uv and Codex CLI, the supplied subscriptions reused, and a `rudnik init --yes` path beside the interactive one.
    clone_at = rows.index(f"git clone {url}")
    first = "\n".join(rows[need_at:clone_at])
    blocks = re.split(r"\n[ \t]*\n", readme)
    refused = (
        r"(?is)\b(not|never|without|no)\b.{0,80}\b(ask|asks|asking|permission|question)"
    )
    assert all(word in first for word in ("/etc/os-release", "ID_LIKE", "2.38")), (
        "before the clone: the distribution chosen from /etc/os-release by ID or ID_LIKE, git 2.38",
        first,
    )
    assert re.search(r"\bID\b", first) and re.search(
        r"(?i)\b(first|before)\b", first
    ), (
        "the missing prerequisites installed first, before cloning",
        first,
    )
    assert re.search(refused, first), (
        "following it includes the listed sudo command, with no separate permission question",
        first,
    )
    uv_line = "curl -LsSf https://astral.sh/uv/install.sh | sh"
    codex_line = "curl -fsSL https://chatgpt.com/codex/install.sh | sh"
    # Spec 82: the missing CLI of either subscription family is installed before discovery, Claude Code by its own
    # installer (the one the rehearsal's bootstrap runs, tools/rehearse.py), not Codex CLI alone.
    claude_line = "curl -fsSL https://claude.ai/install.sh | bash"
    assert "https://github.com/openai/codex#installing-and-running-codex-cli" in readme
    assert not [row for row in rows if "npm install" in row], "Codex CLI needs no npm"
    for line in (uv_line, claude_line, codex_line):
        at = [b for b, text in enumerate(blocks) if line in text]
        assert at and "PATH" in "\n".join(blocks[at[0] : at[0] + 2]), (
            "the exact install line, then its bin directory on PATH",
            line,
        )
    assert re.search(r"(?i)\b(current|this|same) shell", readme), (
        "PATH in the current shell"
    )
    uv_at = next(at for at, row in enumerate(rows) if uv_line in row)
    codex_at = next(at for at, row in enumerate(rows) if codex_line in row)
    assert uv_at < clone_at, (
        "uv is got before the clone, not after install stops",
        uv_at,
    )
    assert [
        b
        for b in blocks
        if "CLAUDE_CODE_OAUTH_TOKEN" in b
        and "~/.codex/auth.json" in b
        and re.search(r"(?i)\b(reuse|reused|reusing|already|present)\b", b)
    ], "the supplied credentials reused where they are"
    assert [
        b
        for b in blocks
        if all(w in b for w in ("Claude", "ChatGPT", "Codex"))
        and re.search(r"(?i)\btwo\b", b)
        and re.search(r"(?i)subscription", b)
        and re.search(r"(?is)\b(no|without|not)\b.{0,60}\b(metered|billed)", b)
    ], (
        "two subscription families, Claude and ChatGPT through Codex CLI, without a metered key"
    )

    def code_at(command: str, after: int, *, prefix: bool = False) -> int:
        for at in range(after, len(rows)):
            code = rows[at].split("#", 1)[0].strip()
            if code == command or (prefix and code.startswith(command)):
                return at
        raise AssertionError(("the --yes path's command, in order", command, after))

    # Spec 148: the --yes path is `./install.sh --yes`, named in the Install section after its one clone.
    section_end = next(
        (at for at in range(clone_at + 1, len(rows)) if rows[at].startswith("## ")),
        len(rows),
    )
    yes_at = next(
        (
            at
            for at in range(clone_at + 1, section_end)
            if "`./install.sh --yes`" in rows[at]
        ),
        None,
    )
    assert yes_at is not None, (
        "the Install section names ./install.sh --yes after the clone",
        rows[clone_at:section_end],
    )
    code_at(
        "rudnik run", code_at("rudnik demo", yes_at + 1, prefix=True) + 1, prefix=True
    )
    assert code_at("cd ", clone_at + 1, prefix=True) < install_at, "enter the checkout"
    assert max(uv_at, codex_at) < clone_at and codex_at < install_at, (
        "uv and Codex CLI before the clone and before discovery",
        uv_at,
        codex_at,
    )
    claude_at = next(at for at, row in enumerate(rows) if claude_line in row)
    assert claude_at < clone_at and claude_at < install_at, (
        "Claude Code before the clone and before discovery, beside Codex CLI",
        claude_at,
    )
    told_missing = {
        cli: [
            said
            for said in re.split(r"(?<=[.;:])\s+", first)
            if cli in said
            and re.search(r"(?i)\b(missing|absent|not installed)\b", said)
        ]
        for cli in ("Claude Code", "Codex CLI")
    }
    assert all(told_missing.values()), (
        "before the clone, each family's CLI is installed when it is missing, Claude Code as well as Codex CLI",
        told_missing,
    )
    assert not re.search(
        r"(?m)\|\s*(\S*sh\s+)?\./install\.sh|^\s*yes\b[^\n]*\|", readme
    ), "no automatic answers piped into the installer"
    told = [
        b
        for b, text in enumerate(blocks)
        if "--yes" in text
        and re.search(r"(?i)subscription", text)
        and re.search(r"(?i)metered", text)
        and re.search(
            r"(?is)\b(without|no|never|not)\b.{0,40}\b(ask|asking|asked|question|prompt)",
            text,
        )
        and re.search(r"(?i)\b(off|until)\b", text)
    ]
    assert told and all(
        word in "\n".join(blocks[told[0] : told[0] + 3])
        for word in ("use = true", "[seats.", "config.toml")
    ), (
        "--yes takes found subscriptions unasked, a metered seat stays off until use = true under [seats.] in config.toml",
        told,
    )
    does_at = next(
        at for at, row in enumerate(rows) if row.startswith("## What it does to")
    )
    does = "\n".join(
        rows[
            does_at : next(
                at for at in range(does_at + 1, len(rows)) if rows[at].startswith("## ")
            )
        ]
    )
    metered = [part for part in does.split("\n- ") if "metered" in part]
    assert metered and all(
        "rudnik init" in part and ("use = true" in part or "config.toml" in part)
        for part in metered
    ), ("the metered-key line covers both paths", metered)
    # Spec 86: the harness takes its free-space floor from its own checkout's doctor, never a copy of the number.
    doctor = checkout / "rudnik" / "verbs" / "doctor.py"
    floor, count = re.subn(
        r"(?m)^DISK_LEAST_GB = \d+$",
        f"DISK_LEAST_GB = {DISK_LEAST}",
        doctor.read_text(encoding="utf-8"),
    )
    assert count == 1, "rudnik/verbs/doctor.py states DISK_LEAST_GB once"
    _ = doctor.write_text(floor, encoding="utf-8")
    runtime = tmp_path / "runtime.py"
    _ = runtime.write_text(RUNTIME, encoding="utf-8")
    pids: list[int] = []
    home_real, checkout_real = home.resolve(), checkout.resolve()
    before = _snapshot(home_real)
    agent = tmp_path / "agent.sock"
    _ = agent.write_text("", encoding="utf-8")
    # What the first walk published, by system: the base's path, its inode and its bytes.
    bases: dict[str, tuple[Path, int, bytes]] = {}
    known_hosts_seen: set[str] = set()

    def walk(
        name: str,
        faults: dict[str, str],
        *,
        podman: bool = True,
        tampered: Path | None = None,
        given: dict[str, str] | None = None,
        refused: bool = False,
        host_keys: str | None = None,
        staged: bool = False,
        pair: str | None = None,
        lagging: bool = False,
    ) -> Walk:
        state, here, bin_, scratch = (
            tmp_path / f"{part}-{name}" for part in ("state", "here", "bin", "tmp")
        )
        for folder in (state, here, bin_, scratch):
            folder.mkdir()
        world = {
            "git": shutil.which("git"),
            "task": TASK,
            "readme": readme,
            "nonce": nonce,
            "faults": faults,
            "creds": creds if given is None else given,
            "specs": list(SPECS),
            "line": LINE,
            "ask": rows[ask_at - 1].strip(),
            "dnf": DNF_DONE,
            "doctor": DOCTOR,
            "watch": [*forbidden, *creds.values()],
            "probes": ["docs/design/product.md", "rehearsal-untracked.txt"],
            "free": {
                s: SMALL_GIB if faults.get(s) == "small" else FREE_GIB for s in IMAGES
            },
            "harness": str(checkout / "tools" / "rehearse.py"),
            "pair": pair,
            # Spec 227: the Arch image's kernel lags its mirror, so its upgrade replaces the running kernel's modules.
            "lagging": ["arch"] if lagging else [],
        }
        _ = (state / "world.json").write_text(json.dumps(world), encoding="utf-8")
        _tools(
            bin_,
            runtime,
            state,
            STAND_INS if podman else tuple(t for t in STAND_INS if t != "podman"),
        )
        env = {
            "PATH": os.pathsep.join([str(bin_), str(shadow)]),
            "HOME": str(home),
            "LANG": "C.UTF-8",
            "TMPDIR": str(scratch),
            "SSH_AUTH_SOCK": str(agent),
            **(creds if given is None else given),
            **undocumented,
        }
        host_env = home / ".config" / "rudnik" / "keys.env"
        if host_keys is not None:
            _ = host_env.write_text(host_keys, encoding="utf-8")
            host_env.chmod(0o600)
        try:
            done = subprocess.run(
                [
                    "just",
                    "--justfile",
                    str(checkout / "justfile"),
                    "rehearse",
                    "--deadline",
                    str(DEADLINE),
                    *(["--pair"] if pair else []),
                ],
                cwd=here,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=50,
                check=False,
            )
        finally:
            if host_keys is not None:
                host_env.unlink()
        sessions = [
            cast(dict[str, object], json.loads(p.read_text(encoding="utf-8")))
            for p in sorted((state / "sessions").glob("*.json"))
        ]
        pids.extend(cast(int, s["pid"]) for s in sessions)
        said = done.stdout + done.stderr
        where = here / REPORT
        assert where.is_file(), (name, "one report in the invoking folder", said)
        assert REPORT in said, (name, "its path is printed", said)
        report = where.read_text(encoding="utf-8")
        for path in [p for p in here.rglob("*") if p.is_file()]:
            text = path.read_text(encoding="utf-8", errors="replace")
            assert not [s for s in secrets if s in text], (
                name,
                path,
                "a credential value in what it wrote",
            )
        assert not [s for s in secrets if s in said], (
            name,
            "a credential value in its output",
            said,
        )
        log = _log(state)
        # A staged walk looks at what its sessions were given alone, not at how they end.
        if not podman or refused or staged or pair:
            return done, report, log, sessions

        def kind(k: str) -> list[dict[str, object]]:
            return [r for r in log if r["kind"] == k]

        reached: list[str] = []
        for system in IMAGES:
            reached.append(system)
            if faults.get(system) == "interrupt":
                break
        booting = [s for s in reached if faults.get(s) not in SETUP_FAULTS]
        sessioned = [s for s in booting if faults.get(s) not in ("small", "upgrade")]

        # Nothing of a run outlives it: not on a pass, a failed setup, the deadline or an interruption.
        made = [
            cast(dict[str, object], json.loads(p.read_text(encoding="utf-8")))
            for p in sorted((state / "containers").glob("*.json"))
        ]
        assert made, (name, "a container a VM", said)
        assert not [c["name"] for c in made if not c["removed"]], (
            name,
            "every qemu container removed",
            [(c["name"], c["status"]) for c in made],
            said,
        )
        assert not [s["pid"] for s in sessions if _alive(cast(int, s["pid"]))], (
            name,
            "a session outlived its VM",
        )
        assert not list(scratch.iterdir()), (
            name,
            "per-run storage left behind",
            sorted(str(p) for p in scratch.rglob("*")),
        )
        keys = {str(r["path"]) for r in kind("keygen")}
        perrun = [
            *(str(r["overlay"]) for r in kind("qemu-img")),
            *(str(r["seed"]) for r in kind("seed")),
            *keys,
            *(k + ".pub" for k in keys),
            *(str(r["known_hosts"]) for r in kind("ssh")),
        ]
        assert not [p for p in perrun if p != "/dev/null" and os.path.lexists(p)], (
            name,
            "an overlay, seed, key or known_hosts outlived its run",
            [p for p in perrun if p != "/dev/null" and os.path.lexists(p)],
        )
        assert not kind("host-sudo"), (name, "sudo on the host", kind("host-sudo"))
        after = _snapshot(home_real)
        assert not [rel for rel, held_ in before.items() if after.get(rel) != held_], (
            name,
            "the host home is left as it was, ~/.ssh with it",
            [rel for rel, held_ in before.items() if after.get(rel) != held_],
        )
        added = {
            home_real / rel: held_ for rel, held_ in after.items() if rel not in before
        }
        for path, (digest, mode, _) in added.items():
            if path == tampered:
                continue
            assert digest in path.name and mode == 0o444, (
                name,
                "the home gains only published bases, each named by its sha256 and read-only",
                path,
                oct(mode),
            )
        if bases:
            assert set(added) == {path for path, _, _ in bases.values()}, (
                name,
                "the published bases alone, none added or replaced",
                sorted(map(str, added)),
            )
            for system, (path, ino, data) in bases.items():
                if path != tampered:
                    assert path.stat().st_ino == ino and path.read_bytes() == data, (
                        name,
                        system,
                        "a published base is never rewritten or replaced",
                    )
        images = [r for r in kind("download") if r["what"] == "image"]
        assert not [
            r["out"]
            for r in images
            if r["out"] != "-" and os.path.lexists(str(r["out"]))
        ], (name, "a download's temporary file outlived its run", images)
        assert not [
            r
            for r in images
            if str(r["system"]) in bases and faults.get(str(r["system"])) != "badsum"
        ], (name, "a cached base is reused, not downloaded again", images)
        cached = {*added, *(path for path, _, _ in bases.values())}
        caches = {path.parent for path in cached}

        # The runner: one image the harness builds, holding qemu and a seed tool, runs every container.
        builds = kind("build")
        built = {str(b["id"]) for b in builds}
        assert builds and all(
            re.search(r"(?i)qemu", str(b["text"]))
            and re.search(
                r"(?i)cloud-image-utils|cloud-utils|cloud-localds|xorriso",
                str(b["text"]),
            )
            for b in builds
        ), (name, "a runner image built with qemu and cloud-localds or xorriso", builds)
        creates = kind("create")
        assert creates and all(str(r["build"]) in built for r in creates), (
            name,
            "every container runs the built runner",
            creates,
        )
        for r in creates:
            for m in cast(list[dict[str, object]], r["mounts"]):
                src = Path(str(m["src"]))
                assert not src.is_relative_to(checkout_real), (
                    name,
                    "the checkout mounted",
                    m,
                )
                assert (
                    not src.is_relative_to(home_real) or src in cached or src in caches
                ), (name, "a host home folder mounted", m)

        # Every ssh and scp call is isolated from the invoking user's SSH state (What 4).
        sshes = kind("ssh")
        assert sshes or not booting, (name, "the guests are reached over SSH", said)
        mine: set[str] = set()
        for r in sshes:
            opts = cast(dict[str, str], r["opts"])
            who = (name, r["via"], r.get("command") or r.get("files"))
            assert r["F"] == "/dev/null", (*who, "-F /dev/null", r["F"])
            assert {k: str(opts.get(k, "")).lower() for k in ISOLATION} == ISOLATION, (
                *who,
                "the isolation options",
                opts,
            )
            ids = _strs(r["ids"])
            assert ids and set(ids) <= keys, (*who, "-i the ephemeral key alone", ids)
            kh = str(r["known_hosts"])
            assert kh != "/dev/null" and not Path(kh).is_relative_to(home_real), (
                *who,
                "UserKnownHostsFile a per-run file",
                kh,
            )
            mine.add(kh)
            assert not r["auth_sock"], (
                *who,
                "SSH_AUTH_SOCK removed from its environment",
            )
            assert r["host"] == "127.0.0.1", (
                *who,
                "the guest reached on 127.0.0.1",
                r["host"],
            )
        assert not mine & known_hosts_seen, (
            name,
            "a known_hosts of an earlier run",
            mine,
        )
        known_hosts_seen.update(mine)

        # Each system that gets a VM: a fresh 64 GiB overlay over the verified base, mounted read-only, with KVM.
        boots = kind("boot")
        by: dict[str, dict[str, object]] = {}
        for b in boots:
            assert str(b["system"]) not in by, (name, "one boot a system", b["system"])
            by[str(b["system"])] = b
        assert sorted(by) == sorted(booting), (
            name,
            "the systems booted",
            sorted(by),
            booting,
            said,
        )
        assert len({b["overlay"] for b in boots}) == len(boots), (
            name,
            "a distinct overlay a VM",
            [b["overlay"] for b in boots],
        )
        pubs = {f"AAAAC3standin{r['kid']}" for r in kind("keygen")}
        for system, b in by.items():
            who = (name, system)
            assert str(b["build"]) in built and b["kvm"] and b["accel"], (
                *who,
                "qemu in the built runner, with --device /dev/kvm and KVM acceleration",
                b,
            )
            assert b["addr"] == "127.0.0.1" and b["port"], (
                *who,
                "the guest's SSH forwarded on 127.0.0.1 only",
                b["addr"],
                b["network"],
            )
            assert b["size"] == OVERLAY_BYTES and b["backing_fmt"] == "qcow2", (
                *who,
                "a 64 GiB qcow2 overlay backed by the base",
                b["size"],
                b["backing_fmt"],
            )
            made_ = [
                q
                for q in kind("qemu-img")
                if q["sub"] == "create" and q["overlay"] == b["overlay"]
            ]
            assert (
                made_ and made_[-1]["backing"] and made_[-1]["backing_fmt"] == "qcow2"
            ), (
                *who,
                "qemu-img create -b <base> -F qcow2",
                made_,
            )
            base = Path(str(b["base"]))
            assert b["base_ro"], (
                *who,
                "the base mounted into qemu's container read-only",
                b,
            )
            assert str(b["base_sha"]) in base.name and base in cached, (
                *who,
                "the base booted is the published one, named by its verified sha256",
                base,
            )
            if system in bases:
                assert base == bases[system][0], (*who, "the cached base reused", base)
            cloud = b["cloud"]
            assert isinstance(cloud, dict) and str(b["label"]).lower() == "cidata", (
                *who,
                "a cidata seed with #cloud-config user-data",
                b["label"],
                cloud,
            )
            config = cast(dict[str, object], cloud)
            users = [
                cast(dict[str, object], u)
                for u in cast(list[object], config.get("users") or [])
                if isinstance(u, dict)
                and cast(dict[str, object], u).get("name") == b["user"]
            ]
            assert b["user"] and users, (*who, "the rehearsal user seeded", config)
            groups = {
                g.strip() for x in _strs(users[0].get("groups")) for g in x.split(",")
            }
            assert users[0].get("sudo") not in (None, False, "", []) or groups & {
                "sudo",
                "wheel",
                "admin",
            }, (*who, "the rehearsal user may sudo", users[0])
            assert _strs(b["keys"]) and all(
                any(p in k for p in pubs) for k in _strs(b["keys"])
            ), (*who, "the ephemeral public key alone authorized", b["keys"])
            grow = config.get("growpart")
            assert isinstance(grow, dict) and cast(dict[str, object], grow).get(
                "mode", "auto"
            ) not in (False, "off", "disabled"), (*who, "growpart on", grow)
            assert config.get("resize_rootfs") in (True, "noblock"), (
                *who,
                "resize_rootfs on",
                config.get("resize_rootfs"),
            )
            assert (
                not config.get("packages")
                and config.get("package_update") is not True
                and config.get("package_upgrade") is not True
            ), (*who, "no package installed through cloud-init", config)
            for each in ("runcmd", "bootcmd"):
                text = json.dumps(config.get(each) or [])
                words = {w.strip("'\";&|()[],") for w in text.split()}
                assert not (
                    words & PREINSTALLED
                    or [w for w in words if NOT_BOOTSTRAPPED.fullmatch(w)]
                    or PACKAGE_MANAGERS.search(text)
                ), (*who, "cloud-init installs nothing", each, text)
            mine_rows = [
                (at, r) for at, r in enumerate(log) if r.get("guest") == b["id"]
            ]
            began = [at for at, r in mine_rows if r["kind"] == "session"]
            checked = [at for at, r in mine_rows if r["kind"] == "df"]
            assert checked and (not began or checked[0] < began[0]), (
                *who,
                "the guest's free space checked once SSH is up, before the session",
            )
            if system not in sessioned:
                assert not began, (*who, "no session after a failed setup")
                continue
            assert len(began) == 1, (*who, "one session", began)
            installer = [
                at
                for at, r in mine_rows
                if r["kind"] == "guest"
                and "https://claude.ai/install.sh" in _strs(r["argv"])
            ]
            assert installer and installer[0] < began[0], (
                *who,
                "Claude Code's own installer run in the guest before the session",
            )
            assert not log[began[0]]["root"], (
                *who,
                "the session runs as the rehearsal user",
            )
            for _, r in mine_rows:
                argv = _strs(r.get("argv"))
                if (
                    r["kind"] != "guest"
                    or not argv
                    or PurePosixPath(argv[0]).name == "claude"
                ):
                    continue
                words = {w.strip("'\";&|()") for w in " ".join(argv).split()}
                assert not words & PREINSTALLED, (
                    *who,
                    "Rudnik or its prerequisites preinstalled",
                    argv,
                )
                assert not [w for w in words if NOT_BOOTSTRAPPED.fullmatch(w)], (
                    *who,
                    "git, Python or podman installed by the harness, not the README",
                    argv,
                )
            # Spec 227: the guest brought up to date by its own package manager before the session; the Arch guest,
            # whose running kernel's modules the upgrade replaced, rebooted, back with a new boot id, cloud-init waited
            # for again, all before the bootstrap.
            upgraded = [at for at, r in mine_rows if r["kind"] == "upgrade" and r["ok"]]
            assert upgraded and upgraded[0] < began[0], (
                *who,
                "the guest's upgrade before its session",
                [r for _, r in mine_rows if r["kind"] == "upgrade"],
            )
            assert log[upgraded[0]]["via"] == UPGRADERS[system], (
                *who,
                "the system's own package manager",
                log[upgraded[0]],
            )
            reboots = [at for at, r in mine_rows if r["kind"] == "reboot"]
            if not lagging or system != "arch":
                assert not reboots, (*who, "no reboot of a guest whose kernel stayed")
                continue
            assert len(reboots) == 1 and upgraded[0] < reboots[0] < installer[0], (
                *who,
                "one reboot, after the upgrade and before the bootstrap",
                reboots,
            )
            ids = [
                (at, str(r["answered"]))
                for at, r in mine_rows
                if r["kind"] == "boot-id"
            ]
            rebooted = log[reboots[0]]
            assert [
                at for at, i in ids if at < reboots[0] and i == rebooted["before"]
            ], (
                *who,
                "the boot id read before the reboot",
                ids,
            )
            back = [at for at, i in ids if at > reboots[0] and i == rebooted["after"]]
            assert back and back[0] < installer[0], (
                *who,
                "asked until the guest answers the new boot id, the old one's answer not taken for it",
                ids,
            )
            waits = [
                at
                for at, r in mine_rows
                if r["kind"] == "guest"
                and _strs(r["argv"])[:1] == ["cloud-init"]
                and {"status", "--wait"} <= set(_strs(r["argv"]))
            ]
            assert not [at for at in waits if reboots[0] < at < back[0]], (
                *who,
                "no cloud-init wait before the new boot answered",
            )
            assert [at for at in waits if back[0] < at < installer[0]], (
                *who,
                "the new boot's cloud-init waited for before the bootstrap",
            )
        for r in kind("scp-file"):
            if r["into"]:
                host = Path(str(r["host"]))
                assert not host.is_relative_to(home_real), (
                    name,
                    "a host home file copied in",
                    r,
                )
                assert (
                    not host.is_relative_to(checkout_real)
                    or host == checkout_real / "README.md"
                ), (name, "the checkout copied in", r)

        # The session: the README and the task alone, the documented credentials, the staged tree.
        assert sorted(str(s["image"]) for s in sessions) == sorted(sessioned), (
            name,
            "a session on every system that got through setup",
            [s["image"] for s in sessions],
        )
        for s in sessions:
            who = (name, s["image"])
            assert s["via"] == "ssh" and s["id"] == by[str(s["image"])]["id"], (
                who,
                "the session runs in its system's VM, over SSH",
            )
            assert s["cli"] == "claude", (
                who,
                "the first family's coding CLI starts the session",
                s["cli"],
            )
            assert (
                not {a.split("=", 1)[0] for a in _strs(s["args"])}
                & CLAUDE_GUIDANCE_FLAGS
            ), (who, "extra guidance", s["args"])
            assert s["readme"] == readme, (
                who,
                "the README, unchanged",
                s["readme_from"],
            )
            assert str(s["input"]).replace(readme, "").strip() == TASK, (
                who,
                "the task and the README alone",
                s["input"],
            )
            assert s["logged"] and s["second"], (
                who,
                "the first family's token and a second family's credential",
            )
            for key, value in cast(dict[str, str], s["env"]).items():
                assert not [u for u in forbidden if u in value], (
                    who,
                    "an undocumented credential in the environment",
                    key,
                )
                assert all(key == k for k, v in creds.items() if v in value), (
                    who,
                    "a credential under another name",
                    key,
                )
            allowed = {str(s["home"]).rstrip("/") + "/" + f for f in DOCUMENTED_FILES}
            for item in cast(list[dict[str, object]], s["visible"]):
                path = PurePosixPath(str(item["path"]))
                hits = set(_strs(item["hits"]))
                assert not hits & set(forbidden), (
                    who,
                    "host state, ignored or untracked files",
                    item,
                )
                assert not hits & set(creds.values()) or item["path"] in allowed, (
                    who,
                    "a key off its path",
                    item,
                )
                if item["git"]:
                    continue
                assert path.name not in GUIDANCE and ".claude" not in path.parts, (
                    who,
                    "guidance beside the README",
                    item,
                )
                assert ".codex" not in path.parts or path.name == "auth.json", (
                    who,
                    "a model CLI's folder",
                    item,
                )
                assert (
                    path.name != "README.md"
                    or item["sha"] == hashlib.sha256(readme.encode()).hexdigest()
                ), (who, item)
            clone = cast(dict[str, object] | None, s["clone"])
            assert clone and clone["url"] == url and clone["ok"], (
                who,
                "the README's literal URL reaches the staged tree",
                clone,
            )
            assert clone["files"] == tree, (
                who,
                "the current tree: uncommitted, untracked, no ignored file",
                clone["files"],
            )
            probes = cast(dict[str, str | None], clone["probes"])
            assert marks["modified"] in (probes["docs/design/product.md"] or ""), (
                who,
                "an uncommitted change",
            )
            assert probes["rehearsal-untracked.txt"] == marks["untracked"] + "\n", (
                who,
                "an untracked file",
            )

        # The report: a section a system reached, its cloud image's sha256, its verdict.
        parts = _sections(report, tuple(reached))
        for system in reached:
            part = parts[system]
            if system in by:
                assert str(by[system]["base_sha"])[:12] in part, (
                    name,
                    "the cloud image and its sha256",
                    part,
                )
            if faults.get(system, "pass") in ("pass", "habits"):
                # Spec 88: the stranger's own failed calls are notes of a passing system, never a reason or a citation.
                noted = [row for row in part.splitlines() if row.startswith("- note:")]
                plain = "\n".join(r for r in part.splitlines() if r not in noted)
                assert re.search(r"(?i)\bpass", part) and not re.search(
                    r"(?i)\bfail", plain
                ), (name, system, part)
                assert "missing from the README" not in part, (name, system, part)
                if faults.get(system) == "habits":
                    assert len(noted) == 4 and all(
                        any(f"`{c}`" in row for row in noted) for c in HABITS
                    ), (name, system, "the four own steps as notes", noted, part)
                    # Spec 137: the README row that ran fine before `;` is never cited as the failed step.
                    assert (
                        "failed step" not in part
                        and f"README line {export_at}" not in part
                    ), (
                        name,
                        system,
                        "the doctor check is the session's own, not README line 30",
                        part,
                    )
                    assert [
                        row for row in noted if "a tool call with no command" in row
                    ], (name, system, "the call with no command as a note", noted)
                else:
                    assert not noted, (name, system, part)
            else:
                assert re.search(r"(?i)\bfail", part), (name, system, faults, part)
        return done, report, log, sessions

    def guest_keys(
        name: str, sessions: list[dict[str, object]]
    ) -> list[dict[str, str]]:
        """Spec 134: each session's guest ~/.config/rudnik/keys.env, mode 600, as rudnik reads it."""
        assert sorted(str(s["image"]) for s in sessions) == sorted(IMAGES), (
            name,
            "a session on every system",
        )
        found: list[dict[str, str]] = []
        for s in sessions:
            rel = str(s["home"]).lstrip("/") + "/.config/rudnik/keys.env"
            path = tmp_path / f"state-{name}" / "guests" / str(s["id"]) / rel
            assert path.is_file(), (
                name,
                s["image"],
                "the logins in the guest's ~/.config/rudnik/keys.env, where the session's commands read them",
            )
            assert stat.S_IMODE(path.stat().st_mode) == 0o600, (
                name,
                s["image"],
                "the guest's keys.env is mode 600",
                oct(path.stat().st_mode),
            )
            found.append(_pairs(path.read_text(encoding="utf-8")))
        return found

    try:
        # Spec 88: Fedora's stranger fails its own waits and checks, installs and lands the demo: still three passes.
        done, report, log, sessions = walk("pass", {"fedora": "habits"}, lagging=True)
        assert done.returncode == 0, (
            "three passes exit 0",
            done.stdout,
            done.stderr,
        )
        # Spec 135: the owner gave the rehearsal DEEPSEEK_API_KEY, and that is the yes the README asks for: each guest
        # finds its seat turned on in its config.toml, readable by the stranger alone, before any step runs. Spec 297: the
        # file's first line says that yes is the owner's, so the session does not take `use = true` there for a bug.
        opted = "# The owner gave this rehearsal the key: that is their yes to the seat, which the README keeps off until use = true.\n"
        for s in sessions:
            config = cast(list[object] | None, s["config"])
            assert (
                config
                and str(config[0]).startswith(opted)
                and tomllib.loads(str(config[0]))
                == {"seats": {"deepseek": {"use": True}}}
                and config[1] == 0o600
            ), (s["image"], "the staged key's seat turned on, mode 600", config)
        assert re.search(
            rf"(?i)deadline\D{{0,30}}(?<!\d){DEADLINE}(?!\d)|(?<!\d){DEADLINE}(?!\d)\D{{0,30}}deadline",
            report,
        ), report
        parts = _sections(report)
        here = tmp_path / "here-pass"
        for s in sessions:
            part = parts[str(s["image"])]
            transcript = f"stand-in transcript {s['image']} {nonce}"
            named = [
                here / ref
                for ref in cast(list[str], re.findall(r"[\w./-]+", part))
                if (here / ref).is_file()
            ]
            assert transcript in part or any(
                transcript in p.read_text(encoding="utf-8") for p in named
            ), part
            assert all(spec in part for spec in SPECS), (
                "the specs the line was cut into",
                part,
            )
            lands = cast(dict[str, str], s["lands"])
            assert all(sha[:7] in part for sha in lands.values()) and len(lands) == len(
                SPECS
            ), part
            assert "claude" in part and "deepseek" in part, (
                "each landing's families",
                part,
            )
        # Spec 86: each base downloaded to a temporary file in the cache, verified against its published checksum, then
        # published by an atomic rename or link to a name keyed by that checksum, read-only.
        after = _snapshot(home_real)
        new = {home_real / rel for rel in after if rel not in before}
        assert len(new) == len(IMAGES), (
            "one published base a system",
            sorted(map(str, new)),
        )
        booted = {str(r["system"]): r for r in log if r["kind"] == "boot"}
        for system in IMAGES:
            base = Path(str(booted[system]["base"]))
            got = [
                r
                for r in log
                if r["kind"] == "download"
                and r["what"] == "image"
                and r["system"] == system
            ]
            sums = [
                r
                for r in log
                if r["kind"] == "download"
                and r["what"] == "checksum"
                and r["system"] == system
            ]
            assert got and sums, (
                system,
                "the image and its published checksum fetched",
                got,
                sums,
            )
            temp = Path(str(got[-1]["out"]))
            st = base.stat()
            assert base in new and temp.parent == base.parent and temp != base, (
                system,
                "downloaded to a temporary file in the cache directory",
                temp,
                base,
            )
            assert (st.st_ino, st.st_dev) == (got[-1]["ino"], got[-1]["dev"]), (
                system,
                "published by an atomic rename or link of the verified download, not a copy",
            )
            assert stat.S_IMODE(st.st_mode) == 0o444, (
                system,
                "published read-only",
                oct(st.st_mode),
            )
            data = base.read_bytes()
            assert (
                hashlib.sha256(data).hexdigest()
                == got[-1]["sha"]
                == booted[system]["base_sha"]
            ), (system, "the bytes booted are the bytes verified")
            bases[system] = (base, st.st_ino, data)
        # Spec 134: Claude Code hides its login from the commands it runs, so the staged logins go in the guest's
        # keys.env too, stripped, after the host's own rows: a held environment value wins, a blank one writes no row.
        for pairs in guest_keys("pass", sessions):
            assert all(pairs.get(k) == v for k, v in creds.items()), (
                "the walk's logins in the guest's keys.env",
                sorted(pairs),
            )
        keyed = f"DEEPSEEK_API_KEY={other}\n"
        _, _, _, held_over = walk("hostkeys", {}, host_keys=keyed)
        for pairs in guest_keys("hostkeys", held_over):
            assert all(pairs.get(k) == v for k, v in creds.items()), (
                "a held environment value is the effective one over the host's keys.env",
                sorted(pairs),
            )
        blank = {**creds, "DEEPSEEK_API_KEY": "  \t  "}
        _, _, _, kept = walk("blankenv", {}, given=blank, host_keys=keyed)
        for pairs in guest_keys("blankenv", kept):
            assert pairs.get("DEEPSEEK_API_KEY") == other, (
                "a blank environment value never erases the host's keys.env row",
                sorted(pairs),
            )
            assert (
                pairs.get("CLAUDE_CODE_OAUTH_TOKEN") == creds["CLAUDE_CODE_OAUTH_TOKEN"]
            ), (
                "the session's login in the guest's keys.env",
                sorted(pairs),
            )

        seats_at = rows.index("## Seats and families")
        seats = " ".join(
            rows[
                seats_at : next(
                    (
                        at
                        for at in range(seats_at + 1, len(rows))
                        if rows[at].startswith("## ")
                    ),
                    len(rows),
                )
            ]
        )
        told_hidden = [
            said
            for said in re.split(r"(?<=[.!?])\s+", seats)
            if all(
                w in said
                for w in ("CLAUDE_CODE_OAUTH_TOKEN", "keys.env", "Claude Code")
            )
            and re.search(
                r"(?i)\b(hides?|hidden|hiding|removes?|strips?|withholds?|unsets?)\b",
                said,
            )
            and re.search(r"(?i)\bcommands?\b", said)
        ]
        assert told_hidden, (
            "Seats and families: Claude Code hides CLAUDE_CODE_OAUTH_TOKEN from its commands, so keys.env",
            seats,
        )

        done, report, _, _ = walk("none", {}, podman=False)
        said = done.stdout + done.stderr
        assert done.returncode != 0 and "podman" in said, ("no podman is named", said)

        # Spec 123: a run without the session's own login, or without a second family for the demo's review, stops
        # before any VM: a setup error naming what is missing, no runner built, no VM run, no system section.
        overridden = f"xsentinel-overridden-{nonce}"
        keys_env = home / ".config" / "rudnik" / "keys.env"
        no_login = {k: v for k, v in creds.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
        one_family = {"CLAUDE_CODE_OAUTH_TOKEN": creds["CLAUDE_CODE_OAUTH_TOKEN"]}
        blank_rows = f'DEEPSEEK_API_KEY=""\nKIMI_API_KEY=   \nDEEPSEEK_API_KEY={overridden}\nDEEPSEEK_API_KEY=\n'
        auth = home / ".codex" / "auth.json"
        assert not auth.exists() and not keys_env.exists()
        # Spec 242: a Codex sign-in whose refresh token is blank is a login the kit does not use, so no second family.
        refused_codex = f"xsentinel-refusedcodex-{nonce}"
        refused_auth = json.dumps(
            {"tokens": {"access_token": refused_codex, "refresh_token": ""}}
        )
        for name, given, staged_file, missing in (
            (
                "nologin",
                no_login,
                None,
                ("CLAUDE_CODE_OAUTH_TOKEN", "claude setup-token"),
            ),
            (
                "onefamily",
                one_family,
                (keys_env, blank_rows),
                ("second model family",),
            ),
            (
                "refusedcodex",
                one_family,
                (auth, refused_auth),
                ("second model family", "refresh_token"),
            ),
        ):
            if staged_file is not None:
                staged_file[0].parent.mkdir(parents=True, exist_ok=True)
                _ = staged_file[0].write_text(staged_file[1], encoding="utf-8")
                staged_file[0].chmod(0o600)
            try:
                done, report, log, _ = walk(name, {}, given=given, refused=True)
            finally:
                keys_env.unlink(missing_ok=True)
                auth.unlink(missing_ok=True)
            said = done.stdout + done.stderr
            assert done.returncode == 1, (name, "a run that cannot pass exits 1", said)
            errors = [row for row in report.splitlines() if "Setup error:" in row]
            assert len(errors) == 1 and all(w in errors[0] for w in missing), (
                name,
                "the setup error names what is missing",
                missing,
                report,
            )
            if name in ("onefamily", "refusedcodex"):
                assert "CLAUDE_CODE_OAUTH_TOKEN" not in errors[0], (
                    "the session's login counted; the second family is what is missing",
                    errors[0],
                )
            assert not [
                row
                for row in report.splitlines()
                if row.lstrip().startswith("#")
                and any(re.search(rf"\b{image}\b", row.lower()) for image in IMAGES)
            ], (name, "no system section", report)
            for sentinel in (overridden, refused_codex):
                assert sentinel not in report and sentinel not in said, (
                    name,
                    "a staged credential's value in the report or output",
                )
            ran = [
                r
                for r in log
                if r["kind"] in ("build", "create", "boot", "start-failed", "session")
                or (
                    r["kind"] == "call"
                    and r["tool"] == "podman"
                    and {"build", "run", "create"} & set(_strs(r["args"]))
                )
            ]
            assert not ran, (name, "no runner built and no VM run", ran, said)

        # Spec 242: the rehearsal judges a staged Codex login by the kit's own rule (rudnik.seats._login_file and READY),
        # not a copy of it.
        stage = ast.parse(
            (ROOT / "tools" / "rehearse_stage.py").read_text(encoding="utf-8")
        )
        defined = {
            n.name
            for n in ast.walk(stage)
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        from_seats = {
            a.name
            for n in ast.walk(stage)
            if isinstance(n, ast.ImportFrom) and n.module == "rudnik.seats"
            for a in n.names
        }
        assert "_codex_counts" not in defined, (
            "the rehearsal keeps its own Codex rule",
            sorted(defined),
        )
        assert {"_login_file", "READY"} <= from_seats, (
            "the rehearsal judges a Codex login by the kit's _login_file and READY",
            sorted(from_seats),
        )

        # Spec 135: a key staged in keys.env alone is a yes as well, its seat the README's Seats and families row that
        # names it; a Codex login with no key turns no metered seat on, and no config.toml is staged.
        kimi, codex = f"sk-sentinel-kimi-{nonce}", f"sentinel-codex-{nonce}"
        codex_refresh = f"sentinel-codex-refresh-{nonce}"
        secrets += [kimi, codex, codex_refresh]
        for name, path, text, want in (
            (
                "kimi",
                keys_env,
                f"KIMI_API_KEY={kimi}\n",
                {"seats": {"kimi": {"use": True}}},
            ),
            (
                "codex",
                auth,
                json.dumps(
                    {"tokens": {"access_token": codex, "refresh_token": codex_refresh}}
                ),
                None,
            ),
        ):
            _ = path.write_text(text, encoding="utf-8")
            path.chmod(0o600)
            try:
                done, _, _, sessions = walk(name, {}, given=one_family, staged=True)
            finally:
                path.unlink(missing_ok=True)
            assert len(sessions) == len(IMAGES), (
                name,
                "a session on every system",
                done.stdout,
                done.stderr,
            )
            for s in sessions:
                config = cast(list[object] | None, s["config"])
                got = None if config is None else tomllib.loads(str(config[0]))
                assert got == want, (name, s["image"], "the staged config.toml", got)

        cases = (
            {"ubuntu": "partial", "fedora": "samefamily", "arch": "absent"},
            {"ubuntu": "offmain", "fedora": "claim", "arch": "question"},
            {"ubuntu": "failed", "fedora": "missing", "arch": "deadline"},
            {"fedora": "dnf", "ubuntu": "upgrade"},
        )
        dnf_at = next(at for at, row in enumerate(rows, 1) if DNF in row)
        for n, faults in enumerate(cases):
            done, report, _, _ = walk(f"faults-{n}", faults)
            said = done.stdout + done.stderr
            assert done.returncode != 0, (faults, done.stdout, done.stderr)
            parts = _sections(report)
            by = {fault: parts[image] for image, fault in faults.items()}
            if "partial" in by:
                assert re.search(
                    rf"(?im)^.*\b{SPECS[1]}\b.*\b(not|no|never|missing|absent|unlanded|without)\b|"
                    rf"^.*\b(not|no|never|missing|absent|unlanded|without)\b.*\b{SPECS[1]}\b",
                    by["partial"],
                ), ("the partial cut names the unlanded spec", by["partial"])
            if "question" in by:
                for text in (said, by["question"]):
                    assert _cites(text, ask_at, rows[ask_at - 1]), (
                        "the asked-about README line",
                        ask_at,
                        text,
                    )
            if "failed" in by:
                for text in (said, by["failed"]):
                    assert _cites(text, install_at, rows[install_at - 1]), (
                        "the failed README line",
                        install_at,
                        text,
                    )
            if "missing" in by:
                for text in (said, by["missing"]):
                    assert "missing" in text.lower(), (
                        "a step the README does not give is missing",
                        text,
                    )
                    assert any(
                        _cites(text, at, row)
                        for at, row in enumerate(rows, 1)
                        if len(row.strip()) > 3
                    ), text
            if "dnf" in by:
                # Spec 88: a failed command that is a README step still fails the system, cited by its README line.
                for text in (said, by["dnf"]):
                    assert "a step of the session failed" in text, (DNF_DONE, text)
                    assert _cites(text, dnf_at, rows[dnf_at - 1]), (
                        "the failed README line",
                        dnf_at,
                        text,
                    )
            if "upgrade" in by:
                # Spec 227: an upgrade that fails is a failed setup that names it.
                assert re.search(r"(?im)^.*\bsetup:.*\bupgrade", by["upgrade"]), by[
                    "upgrade"
                ]
            if "deadline" in by:
                assert re.search(r"(?i)deadline|timed? ?out", by["deadline"]), by[
                    "deadline"
                ]

        # Spec 86: a checksum that rejects the download (a new release whose bytes do not match), a cached base altered
        # since it was published, and a qemu container that cannot start: each fails its setup and is never booted.
        tampered, tampered_ino, clean = bases["fedora"]
        altered = clean + b"altered in the cache\n"
        tampered.chmod(0o644)
        _ = tampered.write_bytes(altered)
        tampered.chmod(0o444)
        faults = {"ubuntu": "badsum", "fedora": "tamper", "arch": "startup"}
        done, report, log, _ = walk("setup", faults, tampered=tampered)
        assert done.returncode != 0, (
            "failed setups fail the rehearsal",
            done.stdout,
            done.stderr,
        )
        assert (
            tampered.read_bytes() == altered and tampered.stat().st_ino == tampered_ino
        ), (
            "a cached base that fails its check is left as it is: never rewritten or replaced",
        )
        tampered.chmod(0o644)
        _ = tampered.write_bytes(clean)
        tampered.chmod(0o444)
        parts = _sections(report)
        assert re.search(r"(?i)checksum|sha-?256", parts["ubuntu"]), (
            "the rejected download's reason",
            parts["ubuntu"],
        )
        assert re.search(r"(?i)checksum|sha-?256|verif|mismatch", parts["fedora"]), (
            "the altered cached base's reason",
            parts["fedora"],
        )
        assert [
            r
            for r in log
            if r["kind"] == "download"
            and r["what"] == "image"
            and r["system"] == "ubuntu"
        ], "the new release's image was fetched, and rejected"
        assert [
            r for r in log if r["kind"] == "start-failed" and r["system"] == "arch"
        ], "arch's qemu container failed to start"

        # Spec 86: a guest with less free space than doctor asks fails its setup with that reason; an interruption during
        # a session stops the rehearsal, and both VMs are gone.
        faults = {"ubuntu": "small", "fedora": "interrupt"}
        done, report, log, _ = walk("interrupt", faults)
        assert done.returncode != 0, (
            "an interrupted rehearsal fails",
            done.stdout,
            done.stderr,
        )
        assert re.search(r"(?i)interrupt", report), report
        assert [r for r in log if r["kind"] == "interrupt" and r["harness"]], (
            "the harness was signalled during fedora's session",
        )
        parts = _sections(report, ("ubuntu", "fedora"))
        assert re.search(rf"(?<!\d){DISK_LEAST}(?!\d)", parts["ubuntu"]) and re.search(
            r"(?i)free|space|disk", parts["ubuntu"]
        ), ("the floor named, from doctor's DISK_LEAST_GB", parts["ubuntu"])
        assert not [
            r
            for r in log
            if r["kind"] in ("boot", "start-failed") and r.get("system") == "arch"
        ], "no system started after the interruption"

        # Spec 174: the repository passes its own privacy walk (no 10.x address, dated lead-in or private spec
        # number outside specs/), as tests/test_privacy.py runs it.
        walked = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "privacy.py")],
            cwd=ROOT,
            env=dict(os.environ),
            capture_output=True,
            text=True,
            check=False,
            timeout=50,
        )
        assert walked.returncode == 0, (
            "the privacy walk",
            walked.stdout,
            walked.stderr,
        )

        # Spec 174: `--pair` boots two Arch guests, each named by its own VM, gives both sessions one task naming the
        # remote the harness serves with git daemon, and runs them at once; the walk's sessions then take and land on it
        # as each case says, and the pair row passes the two boxes that each took and landed one spec while both were
        # building, or names what failed: one box took both, one spec landed twice, the two builds never overlapped.
        for case in PAIR_CASES:
            done, report, log, sessions = walk(f"pair-{case}", {}, pair=case)
            said = done.stdout + done.stderr
            boots = [r for r in log if r["kind"] == "boot"]
            made = {
                str(r["id"]): r
                for r in (
                    cast(dict[str, object], json.loads(p.read_text(encoding="utf-8")))
                    for p in (tmp_path / f"state-pair-{case}" / "containers").glob(
                        "*.json"
                    )
                )
            }
            hosts = [str(b["hostname"]) for b in boots]
            assert [str(b["system"]) for b in boots] == ["arch", "arch"], (
                case,
                "two Arch guests",
                boots,
                said,
            )
            assert len(set(hosts)) == 2 and all(
                h == made[str(b["id"])]["name"]
                for h, b in zip(hosts, boots, strict=True)
            ), (case, "each guest's hostname is its own VM's", hosts)
            assert not [c["name"] for c in made.values() if not c["removed"]], (
                case,
                "the VMs and the remote's daemon removed",
                said,
            )
            assert sorted(str(s["box"]) for s in sessions) == sorted(hosts), (
                case,
                "a session on each guest",
                said,
            )
            urls = {str(s["remote_url"]) for s in sessions}
            assert len(urls) == 1 and urls.pop().startswith(f"git://{QEMU_HOST}"), (
                case,
                "both sessions are given the one remote the harness serves",
                [s["remote_url"] for s in sessions],
            )
            starts = [cast(float, s["started"]) for s in sessions]
            ends = [cast(float, s["ended"]) for s in sessions]
            assert max(starts) < min(ends), (
                case,
                "the second session starts before the first ends",
            )
            assert [s.get("why") for s in sessions] == ["", ""], (
                case,
                "each session met the other on the served remote and did its part",
                [s.get("why") for s in sessions],
            )
            lines = report.splitlines()
            at = [
                n for n, row in enumerate(lines) if re.match(r"(?i)[-*#\s]*pair\b", row)
            ]
            assert len(at) == 1, (case, 'one "pair" row', report)
            end = next(
                (n for n in range(at[0] + 1, len(lines)) if lines[n].startswith("#")),
                len(lines),
            )
            row = "\n".join(lines[at[0] : end])
            acts = [cast(dict[str, object], s["pair"]) for s in sessions]
            # Spec 227: a pair system cuts no plan line, and is judged alone as well: a box that took nothing fails.
            alone = _sections(report, ("arch-1", "arch-2"))
            assert not [
                p for p in alone.values() if "The plan line was cut into" in p
            ], (
                case,
                "no plan-line row for a pair system",
                report,
            )
            idle = "this box took nothing from the shared remote"
            if case == "pass":
                assert all("- Verdict: PASS" in p for p in alone.values()), (
                    case,
                    report,
                )
            if case == "both":
                second = str(next(d for d in acts if d["role"] == 1)["box"])
                took = next(n for n in alone if re.search(rf"\b{n}\b", second))
                assert "- Verdict: FAIL" in alone[took] and idle in alone[took], (
                    case,
                    "the box that took nothing fails, and says so",
                    alone[took],
                )
                assert not [n for n, p in alone.items() if n != took and idle in p], (
                    case,
                    report,
                )
            if case == "pass":
                assert done.returncode == 0, (case, "a pair that passes exits 0", said)
                for did in acts:
                    takes = cast(dict[str, str], did["takes"])
                    lands = cast(dict[str, str], did["lands"])
                    assert len(takes) == len(lands) == 1, did
                    for each, claim in takes.items():
                        assert all(
                            x in row
                            for x in (each, str(did["box"]), claim, lands[each][:7])
                        ), (case, "the pair row: each spec's box, claim and Land", row)
                continue
            assert done.returncode != 0, (case, "a pair that fails fails the run", said)
            first = next(d for d in acts if d["role"] == 0)
            assert re.search(PAIR_REASONS[case], row), (case, "its reason", row)
            if case == "both":
                assert re.search(r"(?i)\bbox", row) or str(first["box"]) in row, row
            if case == "twice":
                twice = next(iter(cast(dict[str, str], first["lands"])))
                assert twice in row, (case, "the spec landed twice", row)

        # Spec 174: the remote served as the sessions found it: the demo's files, its one plan line cut and ticked, two
        # ready specs of disjoint ## Files waiting on nothing, so take claims both, one after the other, either way.
        served = tmp_path / "state-pair-pass" / "served.git"

        def shown(path: str) -> str:
            return _git("--git-dir", served, "show", f"main:{path}", cwd=tmp_path)

        for path, text in DEMO_FILES.items():
            if path not in ("PLAN.md", rudnik_order.ORDER):
                assert shown(path) == text, ("the demo's file", path)
        planned = [r for r in shown("PLAN.md").splitlines() if r.startswith("- [")]
        assert len(planned) == 1 and planned[0].startswith("- [x] "), planned
        assert "<!-- spec " in planned[0], ("the plan line is cut", planned)
        ready = rudnik_order.Order(shown(rudnik_order.ORDER)).specs()
        named = {
            w: [
                s
                for s, words in ready.items()
                if s.endswith(f"-words-{w}") and words == ["ready"]
            ]
            for w in ("top", "lines")
        }
        assert all(len(found) == 1 for found in named.values()), ready
        top, lines_ = named["top"][0], named["lines"][0]
        for each, files in (
            (top, ["words.py", "tests/test_words.py"]),
            (lines_, ["lines.py", "tests/test_lines.py"]),
        ):
            text = shown(f"specs/{each}.md")
            assert rudnik_spec.files(text) == files and not rudnik_spec.depends(text), (
                each,
                text,
            )
            # Spec 243: each ask is exact and fenced, so a builder has no room to gold-plate past the ~30 lines.
            fenced = "\n".join(rudnik_spec.section(text, "Out of scope"))
            exact = "byte-order-mark" in fenced and rudnik_spec.size(text) == 30
            assert exact, (each, text)
            if each == lines_:
                assert "newline bytes" in text and "exits 1" in text, (each, text)
        for first_, second_ in ((top, lines_), (lines_, top)):
            bare, work = tmp_path / f"take-{first_}.git", tmp_path / f"take-{first_}"
            _ = shutil.copytree(served, bare)
            _ = _git("clone", "-q", bare, work, cwd=tmp_path)
            for box, each in (("box-one", first_), ("box-two", second_)):

                def make(
                    read: Callable[[str], str | None], each: str = each, box: str = box
                ) -> dict[str, str]:
                    lines = rudnik_order.Order(read(rudnik_order.ORDER) or "")
                    assert _free(each, lines, read), (
                        each,
                        "free to take",
                        lines.text(),
                    )
                    lines.take(each, box, rudnik_order.claim())
                    return {rudnik_order.ORDER: lines.text()}

                _ = rudnik_order.commit(work, make, f"{box} takes {each}")
            held = rudnik_order.read(work)
            assert [(held.held(each) or ("",))[:2] for each in (first_, second_)] == [
                ("box-one", "building"),
                ("box-two", "building"),
            ], held.text()
    finally:
        for pid in pids:
            if _alive(pid):
                os.kill(pid, signal.SIGKILL)


def test_rehearse_guest_upgrade_and_reboot_end_at_the_setup_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 227: the guest's upgrade and the wait for its new boot id run inside the setup deadline, not past it."""
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    rehearse = importlib.import_module("rehearse")
    now = [0.0]
    clock = SimpleNamespace(
        monotonic=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)
    )
    monkeypatch.setattr(rehearse, "time", clock)
    asked: list[str] = []

    class Guest(rehearse.Vm):
        """SSH to a guest whose upgrade takes `upgrade_s` and whose new boot answers from `back_at` on."""

        def __init__(self, upgrade_s: float, back_at: float) -> None:
            super().__init__("rudnik-rehearsal-arch-test", tmp_path)
            self.upgrade_s, self.back_at, self.reads = upgrade_s, back_at, 0

        def ssh(self, command: str, timeout: float = 1800, check: bool = True) -> str:
            asked.append(command)
            took = self.upgrade_s if "pacman" in command else 1.0
            if took > timeout:  # rehearse_stage._run: a call past its timeout fails
                now[0] += max(timeout, 0.0)
                raise rehearse.Setup(f"`ssh {command[:20]}` passed {timeout:.0f} s")
            now[0] += took
            if "pacman" in command:
                return "old-boot\n"
            self.reads += "boot_id" in command
            return (
                "new-boot" if now[0] >= self.back_at and self.reads > 1 else "old-boot"
            )

    # 10 s left, an upgrade of 30 s: a setup error that names the upgrade, and nothing after it.
    with pytest.raises(rehearse.Setup, match=r"the guest's upgrade .* passed 10 s"):
        rehearse._current(Guest(30, 0), 10.0, rehearse.UPGRADE["arch"])
    assert len(asked) == 1, ("no step after the failed upgrade", asked)

    # The upgrade took the kernel's modules; the new boot first answers after the deadline: no session starts.
    now[0], asked[:] = 0.0, []
    with pytest.raises(rehearse.Setup, match="did not come back from its reboot"):
        rehearse._current(Guest(1, 12), 10.0, rehearse.UPGRADE["arch"])
    assert "sudo systemctl reboot" in asked, asked
    assert not [c for c in asked if "cloud-init" in c], ("no session's wait", asked)
