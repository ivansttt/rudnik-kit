"""The sandbox is a container that sees one folder: a fake runtime records every call and keeps the containers it knows."""

import ast
import collections.abc
import contextlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import call, conf, vendors
from rudnik import mounts as rudnik_mounts
from rudnik import sweep as rudnik_sweep

# Imported at the top, so the gate's load records name rudnik/sandbox.py.
try:
    from rudnik import sandbox
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    sandbox = None

# The fake runtime. Every call appends to calls.jsonl its arguments, its environment and the names whose client is
# still a process (one killed but not yet waited for still is). The containers it knows live in state.json,
# {name: {"id", "labels", "pid", "after_rm"}}; control.json steers it:
#   exit   -- what `run` exits with (125 says the runtime itself failed, and nothing starts);
#   sleep  -- seconds `run` sleeps before it exits;
#   sticky -- `rm` ends nothing: the name stays listed for ever.
# A container outlives the client that ran it, as a real one may when its client is killed: only `rm` ends it,
# and the runtime still lists it to the first query after `rm`, so only a caller that asks again sees it gone.
# It answers `ps` (filters by label and name; -q, --format json, Go templates), `inspect` and `container exists`.
# Spec 211: the networks it knows live in networks.json, {name: {"id", "labels", "internal"}}; it answers `network
# create`, `rm`, `exists`, `inspect`, `ls` and `connect`. As a real runtime does, `run` fails (125) on a rudnik-
# network it does not know, and `network rm` refuses (2) a network a container it has not ended is on. The control
# network_fail names a `network` verb that fails (125) with a line on stderr.
# Spec 241: a container holds an address on each network it joins (by `run` or `network connect`), the same made-up
# one for the same container and network, and `inspect` shows it at NetworkSettings.Networks.<network>.IPAddress;
# the control no_address shows each blank.
FAKE = r"""#!{python}
import fcntl, hashlib, json, os, re, signal, sys, time
from pathlib import Path

HOME = Path({home!r})
STATE, CALLS, CONTROL, LOCK = (HOME / n for n in ("state.json", "calls.jsonl", "control.json", "lock"))
NETS = HOME / "networks.json"
argv = sys.argv[1:]


def locked(work):
    with open(LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(STATE.read_text()) if STATE.exists() else {{}}
        out = work(state)
        STATE.write_text(json.dumps(state))
        return out


def networked(work):
    with open(LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(STATE.read_text()) if STATE.exists() else {{}}
        nets = json.loads(NETS.read_text()) if NETS.exists() else {{}}
        out = work(nets, state)
        STATE.write_text(json.dumps(state))
        NETS.write_text(json.dumps(nets))
        return out


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


with open(LOCK, "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    known = json.loads(STATE.read_text()) if STATE.exists() else {{}}
    clients = [n for n, b in known.items() if b.get("pid") and alive(b["pid"])]
    with open(CALLS, "a") as calls:
        calls.write(json.dumps({{"argv": argv, "env": dict(os.environ), "clients": clients}}) + "\n")
control = json.loads(CONTROL.read_text()) if CONTROL.exists() else {{}}

words = [a for a in argv if not a.startswith("-")]
sub = words[0] if words else ""
rest = argv[argv.index(sub) + 1:] if sub else []
if sub == "container" and rest:
    sub, rest = rest[0], rest[1:]


def values(args, *flags):
    found, i = [], 0
    while i < len(args):
        a = args[i]
        for f in flags:
            if a == f and i + 1 < len(args):
                found.append(args[i + 1])
                i += 1
                break
            if a.startswith(f + "="):
                found.append(a[len(f) + 1:])
                break
        i += 1
    return found


def query(state, name):
    # One look at the name: a name `rm` ended is still listed this once, then never again.
    box = state.get(name)
    if box is None:
        return None
    if box.get("after_rm") is not None and not control.get("sticky"):
        box["after_rm"] -= 1
        if box["after_rm"] < 0:
            del state[name]
            return None
    return box


def find(state, key):
    for name, box in list(state.items()):
        if key in (name, box["id"]) or (len(key) >= 6 and box["id"].startswith(key)):
            return name
    return None


def address(name, network):
    return "10.89.{{}}.{{}}".format(*hashlib.sha256(f"{{name}} {{network}}".encode()).digest()[:2])


def view(name, box):
    nets = {{n: {{"IPAddress": "" if control.get("no_address") else a}} for n, a in box.get("addresses", {{}}).items()}}
    return {{"Id": box["id"], "ID": box["id"], "Names": [name], "Name": name, "Labels": box["labels"],
             "State": "running", "Status": "Up", "Image": "rudnik:test", "NetworkSettings": {{"Networks": nets}}}}


def render(fmt, name, box):
    fmt = fmt.replace("\\t", "\t").replace("\\n", "\n")
    if fmt.startswith("table"):
        fmt = fmt[len("table"):].lstrip()
    item = view(name, box)

    def one(m):
        e = m.group(1).strip()
        label = re.fullmatch(r'(?:\.Label|index\s+\.Labels)\s+"([^"]*)"', e)
        if label:
            return box["labels"].get(label.group(1), "")
        if e == "json .":
            return json.dumps(item)
        if e.startswith("json ."):
            return json.dumps(item.get(e[len("json ."):], ""))
        if e == ".Labels":
            return "map[" + " ".join(f"{{k}}:{{v}}" for k, v in box["labels"].items()) + "]"
        if e in (".Names", ".Name"):
            return name
        value = item.get(e.lstrip("."), "")
        return value if isinstance(value, str) else json.dumps(value)

    return re.sub(r"\{{\{{(.*?)\}}\}}", one, fmt)


def matches(name, box, filters):
    for f in filters:
        key, _, want = f.partition("=")
        if key == "label":
            k, eq, v = want.partition("=")
            if k not in box["labels"] or (eq and box["labels"][k] != v):
                return False
        elif key == "name":
            try:
                if not re.search(want, name):
                    return False
            except re.error:
                if want not in name:
                    return False
        elif key == "id":
            if not box["id"].startswith(want):
                return False
    return True


if sub == "run":
    if control.get("exit", 0) == 125:
        print("Error: the fake runtime cannot start a container", file=sys.stderr)
        sys.exit(125)
    names = values(rest, "--name")
    labels = dict(v.partition("=")[::2] for v in values(rest, "--label", "-l"))
    joined = [n for v in values(rest, "--network", "--net") for n in v.split(",") if n]
    missing = networked(lambda nets, state: [n for n in joined if n.startswith("rudnik-") and n not in nets])
    if missing:
        print(f"Error: unable to find network with name or ID {{missing[0]}}: network not found", file=sys.stderr)
        sys.exit(125)
    if names:
        def start(state):
            state[names[0]] = {{"id": os.urandom(32).hex(), "labels": labels, "pid": os.getpid(), "after_rm": None,
                                "networks": joined, "addresses": {{n: address(names[0], n) for n in joined}}}}
        locked(start)
    print("fake runtime: ran", " ".join(argv))
    sys.stdout.flush()
    time.sleep(float(control.get("sleep", 0)))
    sys.exit(control.get("exit", 0))

if sub == "network" and rest:
    verb, args = rest[0], rest[1:]
    if control.get("network_fail") == verb:
        print(f"Error: the fake runtime cannot {{verb}} on this network", file=sys.stderr)
        sys.exit(125)
    valued = values(args, "--label", "-l", "--format", "--filter", "-f", "--driver", "-d", "--opt", "-o", "--alias",
                    "--subnet", "--gateway", "--ip")
    given = [a for a in args if not a.startswith("-") and a not in valued]

    def network(nets, state):
        if verb == "create":
            if not given:
                return 125
            labels = dict(v.partition("=")[::2] for v in values(args, "--label", "-l"))
            nets[given[-1]] = {{"id": os.urandom(32).hex(), "labels": labels, "internal": "--internal" in args}}
            print(given[-1])
            return 0
        if verb in ("rm", "remove"):
            for name in given:
                if name not in nets:
                    print(f"Error: unable to find network {{name}}", file=sys.stderr)
                    return 1
                users = [c for c, b in state.items() if name in b.get("networks", []) and b.get("after_rm") is None]
                if users:
                    print(f"Error: network {{name}} is in use by {{users[0]}}", file=sys.stderr)
                    return 2
                del nets[name]
                print(name)
            return 0
        if verb == "exists":
            return 0 if given and all(n in nets for n in given) else 1
        if verb == "inspect":
            if not given or any(n not in nets for n in given):
                print("Error: no such network", file=sys.stderr)
                return 125
            print(json.dumps([{{"Name": n, "name": n, "Labels": nets[n]["labels"], "labels": nets[n]["labels"],
                               "Internal": nets[n]["internal"], "internal": nets[n]["internal"]}} for n in given]))
            return 0
        if verb in ("ls", "list"):
            shown = [(n, b) for n, b in nets.items() if matches(n, b, values(args, "--filter", "-f"))]
            fmt = values(args, "--format")
            if "-q" in args or "--quiet" in args:
                lines = [n for n, _ in shown]
            elif fmt and fmt[0] == "json":
                lines = [json.dumps([{{"Name": n, "name": n, "Labels": b["labels"], "labels": b["labels"]}}
                                     for n, b in shown])]
            elif fmt:
                lines = [render(fmt[0], n, b) for n, b in shown]
            else:
                lines = ["NAME"] + [n for n, _ in shown]
            if lines:
                print("\n".join(lines))
            return 0
        if verb == "connect":
            if len(given) < 2 or given[0] not in nets or given[1] not in state:
                print("Error: no such network or container", file=sys.stderr)
                return 125
            state[given[1]].setdefault("networks", []).append(given[0])
            state[given[1]].setdefault("addresses", {{}})[given[0]] = address(given[1], given[0])
            return 0
        return 0
    sys.exit(networked(network))

if sub == "rm":
    keys, skip = [], False
    for a in rest:
        if skip:
            skip = False
        elif a in ("-t", "--time"):
            skip = True
        elif not a.startswith("-"):
            keys.append(a)

    def remove(state):
        for key in keys:
            name = find(state, key)
            if name is None or control.get("sticky"):
                continue
            box = state[name]
            if box.get("pid"):
                try:
                    os.kill(box["pid"], signal.SIGKILL)
                except OSError:
                    pass
                box["pid"] = None
            if box.get("after_rm") is None:
                box["after_rm"] = 1
    locked(remove)
    sys.exit(0)

if sub == "exists":
    keys = [k for k in rest if not k.startswith("-")]
    seen = locked(lambda state: [query(state, find(state, k) or k) for k in keys])
    sys.exit(0 if seen and all(b is not None for b in seen) else 1)

if sub == "inspect":
    keys = [a for a in rest if not a.startswith("-") and a not in values(rest, "--format", "-f", "--type")]

    def look(state):
        return [(n, query(state, n)) for n in (find(state, k) or k for k in keys)]
    seen = locked(look)
    known = [(n, b) for n, b in seen if b is not None]
    if not known:
        print("Error: no such container", file=sys.stderr)
        sys.exit(125)
    fmt = values(rest, "--format", "-f")
    if fmt and fmt[0] != "json":
        print("\n".join(render(fmt[0], n, b) for n, b in known))
    else:
        print(json.dumps([view(n, b) for n, b in known]))
    sys.exit(0 if len(known) == len(seen) else 125)

if sub == "ps":
    filters = values(rest, "--filter", "-f")

    def listing(state):
        return [(n, b) for n in list(state) if (b := query(state, n)) is not None and matches(n, b, filters)]
    shown = locked(listing)
    fmt = values(rest, "--format")
    if "-q" in rest or "--quiet" in rest:
        lines = [b["id"][:12] for n, b in shown]
    elif fmt and fmt[0] == "json":
        lines = [json.dumps([view(n, b) for n, b in shown])]
    elif fmt:
        lines = [render(fmt[0], n, b) for n, b in shown]
    else:
        lines = ["CONTAINER ID  IMAGE  NAMES"] + [f"{{b['id'][:12]}}  rudnik:test  {{n}}" for n, b in shown]
    if lines:
        print("\n".join(lines))
    sys.exit(0)

sys.exit(0)
"""


class Runtime:
    """The fake runtime's files: what it was asked, what it knows and how it answers."""

    def __init__(self, tmp: Path) -> None:
        self.home = tmp / "runtime"
        self.home.mkdir()
        for tool in ("podman", "docker"):
            fake = tmp / "bin" / tool
            fake.write_text(
                FAKE.format(python=sys.executable, home=str(self.home)),
                encoding="utf-8",
            )
            fake.chmod(0o755)

    def control(self, **steer: object) -> None:
        (self.home / "control.json").write_text(json.dumps(steer), encoding="utf-8")

    def records(self) -> list[dict[str, object]]:
        """Each call: its "argv", its "env" and the "clients" still running then."""
        path = self.home / "calls.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def calls(self) -> list[list[str]]:
        return [record["argv"] for record in self.records()]  # pyright: ignore[reportReturnType]

    def known(self) -> dict[str, dict[str, object]]:
        path = self.home / "state.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def networks(self) -> dict[str, dict[str, object]]:
        """The networks the runtime holds: {name: {"id", "labels", "internal"}}."""
        path = self.home / "networks.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def holds(self, *names: str) -> None:
        """The runtime lists names, each a container no client of this test started."""
        boxes = {
            name: {"id": f"{n:064x}", "labels": {}, "pid": None, "after_rm": None}
            for n, name in enumerate(names, start=0xC0FFEE)
        }
        (self.home / "state.json").write_text(json.dumps(boxes), encoding="utf-8")


def _sub(call: list[str]) -> str:
    words = [a for a in call if not a.startswith("-")]
    if words[:1] == ["container"]:
        words = words[1:]
    return words[0] if words else ""


def _options(cmd: list[str], *flags: str) -> list[str]:
    """Every value cmd gives one of flags, as `--flag value` or `--flag=value`."""
    found: list[str] = []
    for i, arg in enumerate(cmd):
        for flag in flags:
            if arg == flag and i + 1 < len(cmd):
                found.append(cmd[i + 1])
            elif arg.startswith(flag + "="):
                found.append(arg[len(flag) + 1 :])
    return found


def _no_network(cmd: list[str]) -> bool:
    return "none" in _options(cmd, "--network", "--net")


def _volumes(cmd: list[str]) -> list[tuple[Path, str, set[str]]]:
    """Each bind cmd mounts, as (host folder, container folder, options)."""
    mounts: list[tuple[Path, str, set[str]]] = []
    for spec in _options(cmd, "-v", "--volume"):
        source, target, *opts = spec.split(":") if ":" in spec else ["", spec]
        mounts.append((Path(source).resolve(), target, set(",".join(opts).split(","))))
    for spec in _options(cmd, "--mount"):
        fields = dict(part.partition("=")[::2] for part in spec.split(","))
        if fields.get("type") == "tmpfs":
            continue
        source = fields.get("source") or fields.get("src") or ""
        target = (
            fields.get("target") or fields.get("destination") or fields.get("dst") or ""
        )
        named = ("type", "source", "src", "target", "destination", "dst")
        # A flag is kept by its key, an option with a value (relabel=shared) as key=value.
        opts = {
            k if v in ("", "true", "1") else f"{k}={v}"
            for k, v in fields.items()
            if k not in named
        }
        mounts.append((Path(source).resolve(), target, opts))
    return mounts


def _bytes(size: str) -> float:
    units = {"b": 1, "k": 1024, "m": 1024**2, "g": 1024**3}
    unit = size[-1].lower()
    return float(size[:-1]) * units[unit] if unit in units else float(size)


def _name(cmd: list[str]) -> str:
    names = _options(cmd, "--name")
    assert len(names) == 1, cmd
    return names[0]


def _removes(call: list[str], name: str) -> bool:
    return _sub(call) == "rm" and name in call and ("--force" in call or "-f" in call)


def _ended(calls: list[list[str]], name: str) -> list[int]:
    """The indexes of the calls that removed name by force."""
    return [i for i, call in enumerate(calls) if _removes(call, name)]


def _network_call(call: list[str], *verbs: str) -> bool:
    words = [a for a in call if not a.startswith("-")]
    return words[:1] == ["network"] and len(words) > 1 and words[1] in verbs


def _joined(cmd: list[str]) -> list[str]:
    """Every network cmd joins by --network, a list split at its commas."""
    return [n for v in _options(cmd, "--network", "--net") for n in v.split(",") if n]


def _started(calls: list[list[str]], name: str) -> list[list[str]]:
    """The `run` calls that started a container called name."""
    return [c for c in calls if _sub(c) == "run" and _options(c, "--name") == [name]]


def _owned(cmd: list[str]) -> bool:
    return any(
        v.startswith(f"{rudnik_sweep.OWNER_LABEL}=")
        for v in _options(cmd, "--label", "-l")
    )


def _proxies(calls: list[list[str]]) -> list[list[str]]:
    """The `run` calls that started a call's proxy, a container named `<name>-egress`."""
    return [
        c
        for c in calls
        if _sub(c) == "run"
        and any(n.endswith("-egress") for n in _options(c, "--name"))
    ]


def _egress(cmd: list[str]) -> tuple[str, str]:
    """The one network cmd joins, `rudnik-egress-<name>`, and the proxy its variables name, `<name>-egress`."""
    joined = _joined(cmd)
    assert len(joined) == 1 and joined[0].startswith("rudnik-egress-"), cmd
    proxy = f"{joined[0].removeprefix('rudnik-egress-')}-egress"
    for variable in ("HTTPS_PROXY", "HTTP_PROXY"):
        assert _env_option(cmd, variable) == [f"http://{proxy}:{PROXY_PORT}"], cmd
    return joined[0], proxy


def _unproxied(cmd: list[str]) -> bool:
    return not any(
        _env_option(cmd, variable)
        for variable in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")
    )


def _env_option(cmd: list[str], name: str) -> list[str]:
    """What cmd passes for the container's variable name: its value, or "" when it passes the name alone."""
    return [
        value.partition("=")[2]
        for value in _options(cmd, "--env", "-e")
        if value.partition("=")[0] == name
    ]


# Spec 87: a stand-in chcon on PATH. Each call appends its arguments to the file $FAKE_CHCON_LOG names.
FAKE_CHCON = r"""#!{python}
import json, os, sys
with open(os.environ["FAKE_CHCON_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\n")
"""
CONTAINER_TYPE = "container_file_t"
# Spec 211: the hosts a call's proxy passes with no `[network] allow` given, and the port it listens on.
REGISTRIES = (
    "pypi.org",
    "files.pythonhosted.org",
    "registry.npmjs.org",
    "proxy.golang.org",
    "repo.maven.apache.org",
    "api.nuget.org",
)
PROXY_PORT = "3128"


class SELinux:
    """A stand-in SELinux box. The probe: SELinux is on when the selinuxfs at `rudnik_mounts.SELINUX_FS` holds an
    `enforce`, read each time a sandbox is made. The labeller: `chcon` found on PATH, or `os.setxattr` of
    security.selinux. Each records the paths it was given with the container type, and labels nothing for real.
    """

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp
        self.monkeypatch = monkeypatch
        self.log = tmp / "chcon.jsonl"
        self.typed: list[Path] = []
        fake = tmp / "bin" / "chcon"
        fake.write_text(FAKE_CHCON.format(python=sys.executable), encoding="utf-8")
        fake.chmod(0o755)
        monkeypatch.setenv("FAKE_CHCON_LOG", str(self.log))

        def setxattr(
            path: object, attribute: object, value: object, *_: object, **__: object
        ) -> None:
            raw = value if isinstance(value, bytes) else str(value).encode()
            if (
                os.fsdecode(cast(str, attribute)) == "security.selinux"
                and CONTAINER_TYPE.encode() in raw
            ):
                self.typed.append(Path(os.fsdecode(cast(str, path))))

        monkeypatch.setattr(os, "setxattr", setxattr, raising=False)
        self.on(False)

    def on(self, enforcing: bool) -> None:
        selinux_fs = self.tmp / ("selinux" if enforcing else "no-selinux")
        if enforcing:
            selinux_fs.mkdir(exist_ok=True)
            (selinux_fs / "enforce").write_text("1\n", encoding="utf-8")
        self.monkeypatch.setattr(rudnik_mounts, "SELINUX_FS", selinux_fs, raising=False)

    def labelled(self) -> set[Path]:
        """Every path given the container type so far, by chcon or by setxattr."""
        found = set(self.typed)
        if self.log.exists():
            for line in self.log.read_text(encoding="utf-8").splitlines():
                args = cast(list[str], json.loads(line))
                if any(CONTAINER_TYPE in arg for arg in args):
                    found |= {Path(arg) for arg in args if arg.startswith("/")}
        return found

    def forget(self) -> None:
        self.typed.clear()
        self.log.unlink(missing_ok=True)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The kit's home for this process, with a gate of 2 cores and 4 GB and a build of 1 core and 3 GB."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    return tmp_path


def test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits(
    box: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = Runtime(box)
    state = conf.state_dir()
    tree, home, deps = (
        state / "trees" / "one",
        state / "homes" / "claude",
        state / "deps" / "one",
    )
    for folder in (tree, home, deps):
        folder.mkdir(parents=True)
    tree, home, deps = tree.resolve(), home.resolve(), deps.resolve()
    log = state / "logs" / "sandbox.log"
    log.parent.mkdir()
    monkeypatch.setenv("HOST_ONLY_SECRET", "host-only-value-7c1e")
    selinux = SELinux(box, monkeypatch)
    # Spec 107: the devices are read under rudnik_mounts.DEVICE_ROOT; until the GPU cases below, a root with no device files.
    bare = box / "roots" / "bare"
    bare.mkdir(parents=True)
    monkeypatch.setattr(rudnik_mounts, "DEVICE_ROOT", bare, raising=False)

    # The gate: no network, the gate's memory and cores, the tree at /work.
    gate = sandbox.command(
        ["just", "check"], tree, "gate", env={"LANG": "C.UTF-8"}, deps=deps
    )
    assert Path(gate[0]).name == "podman"
    assert _no_network(gate)
    assert [_bytes(m) for m in _options(gate, "--memory", "-m")] == [4 * 1024**3]
    assert [float(c) for c in _options(gate, "--cpus")] == [2.0]
    assert (tree, "/work") in [(source, target) for source, target, _ in _volumes(gate)]

    # A build: the network, the home given as the container's, and no folder but the tree, that home and the deps.
    build = sandbox.command(
        ["claude", "-p"], tree, "build", env={"LANG": "C.UTF-8"}, home=home, deps=deps
    )
    assert not _no_network(build)
    mounts = {source: target for source, target, _ in _volumes(build)}
    assert sorted(mounts) == sorted([tree, home, deps]), build
    assert mounts[tree] == "/work"
    assert mounts[deps] == "/deps"
    assert any(f"HOME={mounts[home]}" in arg for arg in build), build

    # Spec 87: with no SELinux, podman labels nothing. On an SELinux box the folders themselves, not the kit's links
    # to them, carry the container type once the build sandbox is made, and podman still relabels each mount.
    assert selinux.labelled() == set(), selinux.labelled()
    selinux.on(True)
    build = sandbox.command(
        ["claude", "-p"], tree, "build", env={"LANG": "C.UTF-8"}, home=home, deps=deps
    )
    assert {tree, home, deps} <= selinux.labelled(), selinux.labelled()
    relabelled = {source: opts for source, _, opts in _volumes(build)}
    assert sorted(relabelled) == sorted([tree, home, deps]), build
    assert all("relabel=shared" in opts for opts in relabelled.values()), build

    # A reader changes neither the tree nor what the gate runs; a setup has the network; neither setup nor gate
    # takes a home.
    read = sandbox.command(
        ["codex", "exec"], tree, "read", env={"LANG": "C.UTF-8"}, deps=deps
    )
    read_only = {
        target: bool(opts & {"ro", "readonly"}) for _, target, opts in _volumes(read)
    }
    assert read_only == {"/work": True, "/deps": True}, read
    setup = sandbox.command(
        ["pip", "install", "-e", "."], tree, "setup", env={"LANG": "C.UTF-8"}, deps=deps
    )
    assert not _no_network(setup)
    for kind in ("setup", "gate"):
        with pytest.raises(ValueError):
            sandbox.command(["true"], tree, kind, home=home)

    # What a setup installs is where a gate finds it, and nothing of the host's environment rides along.
    for cmd in (setup, gate):
        line = " ".join(cmd)
        for variable in (
            "VIRTUAL_ENV=/deps/venv",
            "npm_config_cache=/deps/npm-cache",
            "npm_config_prefix=/deps/npm",
        ):
            assert variable in line, cmd
        paths = _env_option(cmd, "PATH")
        assert len(paths) == 1 and paths[0].startswith(
            "/deps/venv/bin:/deps/npm/bin:"
        ), cmd
        assert "HOST_ONLY_SECRET" not in line and "host-only-value-7c1e" not in line, (
            cmd
        )

    # A secret of env is named on the command line and handed over in the client's environment, never written there.
    seat = sandbox.command(["claude"], tree, "build", env={"SEAT_TOKEN": "s3cret"})
    assert _env_option(seat, "SEAT_TOKEN") == [""], seat
    assert "s3cret" not in " ".join(seat), seat
    runtime.control()
    assert (
        sandbox.run(
            ["claude"], tree, "build", env={"SEAT_TOKEN": "s3cret"}, timeout=30, log=log
        )
        == 0
    )
    started = [r for r in runtime.records() if _sub(r["argv"]) == "run"]  # pyright: ignore[reportArgumentType]
    assert len(started) == 1, runtime.records()
    argv, client_env = started[0]["argv"], started[0]["env"]
    assert isinstance(argv, list) and isinstance(client_env, dict)
    assert "SEAT_TOKEN" in " ".join(argv) and "s3cret" not in " ".join(argv), argv
    assert "HOST_ONLY_SECRET" not in " ".join(argv), argv
    assert client_env.get("SEAT_TOKEN") == "s3cret", client_env

    # Docker runs the user's own id by --user.
    conf.write_atomic(conf.mine_path(), conf.dump({"machine": {"runtime": "docker"}}))
    selinux.forget()
    on_docker = sandbox.command(["true"], tree, "build", home=home)
    assert Path(on_docker[0]).name == "docker"
    assert _options(on_docker, "--user"), on_docker
    # Docker labels nothing, even on an SELinux box, and its mounts carry no option.
    assert selinux.labelled() == set(), selinux.labelled()
    assert [opts for _, _, opts in _volumes(on_docker)] == [set(), set()], on_docker
    conf.mine_path().unlink()

    # The user's home is never mounted, as a tree, a home or the deps, nor by a link in the state folder to it;
    # nothing runs for any of them.
    user_home = Path(os.environ["HOME"])
    link = state / "links" / "home"
    link.parent.mkdir()
    link.symlink_to(user_home)
    before = len(runtime.calls())
    for given in (user_home, link):
        with pytest.raises(ValueError):
            sandbox.run(["true"], given, "build", timeout=30, log=log)
        with pytest.raises(ValueError):
            sandbox.run(["true"], tree, "build", home=given, timeout=30, log=log)
        with pytest.raises(ValueError):
            sandbox.run(["true"], tree, "gate", deps=given, timeout=30, log=log)
    assert runtime.calls()[before:] == []

    # The runtime's own failure is not the command's.
    runtime.control(exit=125)
    with pytest.raises(sandbox.Cannot):
        sandbox.run(["true"], tree, "gate", timeout=30, log=log)

    # At its timeout a run returns 124, and its container was ended by name once its client was gone.
    runtime.control(sleep=30)
    assert sandbox.run(["sleep", "30"], tree, "build", timeout=1, log=log) == 124
    records = runtime.records()
    name = [_name(r["argv"]) for r in records if _sub(r["argv"]) == "run"][-1]  # pyright: ignore[reportArgumentType]
    removals = [r for r in records if _removes(r["argv"], name)]  # pyright: ignore[reportArgumentType]
    assert removals, records
    assert all(name not in r["clients"] for r in removals), removals  # pyright: ignore[reportOperatorIssue]
    assert name not in runtime.known()

    # A wrapper's container carries its name, and leaving the block ends it, however it was left: its exit asks
    # again until the runtime no longer lists the name, and an exception that left it is still raised.
    runtime.control()

    def call(fails: bool) -> str:
        with sandbox.wrapper(tree, "build", home=home, deps=deps) as wrap:
            cmd = wrap(["claude", "-p"], {"LANG": "C.UTF-8"})
            subprocess.run(
                cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL
            )
            assert _name(cmd) in runtime.known()
            if fails:
                raise RuntimeError(_name(cmd))
        return _name(cmd)

    clean = call(fails=False)
    with pytest.raises(RuntimeError) as raised:
        call(fails=True)
    for name in (clean, str(raised.value)):
        assert _ended(runtime.calls(), name), runtime.calls()
        assert name not in runtime.known()

    # Spec 211: given hosts, a wrapper block with network holds its own internal network and its own proxy. Its
    # containers join that network alone, their proxy variables naming that proxy. The proxy starts detached on the
    # runtime's default network, so it alone has a route out, then joins the block's network; it runs egress.py,
    # mounted read-only, on the image by python3 -I with port 3128 and its hosts: the given and the registries, in that
    # order, never the tree's git origin host (spec 212). Every name read after a block is bound before the block opens.
    sb = sandbox
    assert sb is not None
    egress_py = (ROOT / "rudnik" / "egress.py").resolve()
    origin = ["git", "-C", str(tree), "remote"]
    _ = subprocess.run(
        ["git", "init", "-q", str(tree)], check=True, capture_output=True
    )
    _ = subprocess.run(
        [*origin, "add", "origin", "https://git.example.org/me/proj.git"],
        check=True,
        capture_output=True,
    )

    def proxy_hosts(started: list[str]) -> list[str]:
        """The hosts a proxy's run hands the mounted egress.py, run by python3 -I on port 3128."""
        mounted = [
            target
            for source, target, opts in _volumes(started)
            if source == egress_py and opts & {"ro", "readonly"}
        ]
        assert len(mounted) == 1, started
        at = started.index("python3")
        assert started[at - 1] == "rudnik:test", started
        assert started[at + 1 : at + 4] == ["-I", mounted[0], PROXY_PORT], started
        return started[at + 4 :]

    # With no hosts the wrapper asks the runtime for nothing new and builds the line main builds.
    plain: list[str] = []
    before = len(runtime.calls())
    with sb.wrapper(tree, "build", home=home, deps=deps) as wrap:
        plain += wrap(["claude", "-p"], {"LANG": "C.UTF-8"})
    asked = runtime.calls()[before:]
    today = sb.command(
        ["claude", "-p"], tree, "build", env={"LANG": "C.UTF-8"}, home=home, deps=deps
    )
    assert [w for w in plain if w != _name(plain)] == [
        w for w in today if w != _name(today)
    ], (plain, today)
    assert _joined(plain) == [] and _unproxied(plain), plain
    assert not any(_network_call(c, "create", "connect") for c in asked), asked
    assert _proxies(asked) == [], asked

    built: list[str] = []
    before = len(runtime.calls())
    with sb.wrapper(
        tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
    ) as wrap:
        built += wrap(["claude", "-p"], {"LANG": "C.UTF-8"})
        network, proxy = _egress(built)
        asked = runtime.calls()[before:]
        made = [c for c in asked if _network_call(c, "create") and network in c]
        assert len(made) == 1 and "--internal" in made[0] and _owned(made[0]), asked
        # Spec 241: podman's network runs no DNS server of its own, so the proxy resolves by the box's resolvers.
        assert "--disable-dns" in made[0], made[0]
        assert runtime.networks()[network]["internal"] is True, runtime.networks()
        started = _started(asked, proxy)
        assert len(started) == 1 and _owned(started[0]), asked
        assert {"--detach", "-d"} & set(started[0]) and "--rm" in started[0], started
        assert _joined(started[0]) == ["podman"], started[0]
        connected = [
            i
            for i, c in enumerate(asked)
            if _network_call(c, "connect") and network in c and proxy in c
        ]
        assert connected and connected[0] > asked.index(started[0]), asked
        assert proxy_hosts(started[0]) == [
            "api.anthropic.com",
            *REGISTRIES,
        ], started[0]
        joins = cast("dict[str, list[str]]", runtime.known()[proxy]).get("networks")
        assert joins is not None and network in joins, runtime.known()
        # Spec 241: after its connect the proxy's address on the network is read by inspect, and the line names the
        # proxy at that address, its variables still naming it by its container name.
        inspected = [
            i
            for i, c in enumerate(asked)
            if _sub(c) == "inspect" and proxy in c and "json" in _options(c, "--format")
        ]
        assert inspected and inspected[-1] > connected[0], asked
        addresses = cast("dict[str, dict[str, str]]", runtime.known()[proxy])[
            "addresses"
        ]
        assert _options(built, "--add-host") == [f"{proxy}:{addresses[network]}"], built
        _ = subprocess.run(
            built, check=True, capture_output=True, stdin=subprocess.DEVNULL
        )
    # Leaving the block ends its container, then the proxy, then removes the network.
    network, proxy = _egress(built)
    calls = runtime.calls()
    ended, stopped = _ended(calls, _name(built)), _ended(calls, proxy)
    assert ended and stopped and ended[0] < stopped[0], calls
    removed = [
        i
        for i, c in enumerate(calls)
        if _network_call(c, "rm", "remove") and network in c
    ]
    assert removed and removed[-1] > stopped[0], calls
    assert proxy not in runtime.known() and _name(built) not in runtime.known()
    assert network not in runtime.networks(), runtime.networks()

    # Two blocks open at once: two networks and two proxies, each with its own call's hosts; an exception that
    # leaves both is raised again, and neither proxy nor network outlives its block.
    pair: list[list[str]] = []
    with (
        pytest.raises(RuntimeError, match="both blocks left"),
        sb.wrapper(
            tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
        ) as one,
        sb.wrapper(tree, "read", deps=deps, hosts=["api.openai.com"]) as two,
    ):
        pair += [
            one(["claude", "-p"], {"LANG": "C.UTF-8"}),
            two(["codex", "exec"], {"LANG": "C.UTF-8"}),
        ]
        egresses = [_egress(line) for line in pair]
        assert len({n for n, _ in egresses}) == len({p for _, p in egresses}) == 2
        assert {n for n, _ in egresses} <= set(runtime.networks()), egresses
        assert {p for _, p in egresses} <= set(runtime.known()), egresses
        starts = [_started(runtime.calls(), p) for _, p in egresses]
        assert [len(s) for s in starts] == [1, 1], starts
        assert proxy_hosts(starts[0][0]) == ["api.anthropic.com", *REGISTRIES]
        assert proxy_hosts(starts[1][0]) == ["api.openai.com", *REGISTRIES]
        hosted = [_options(line, "--add-host") for line in pair]
        assert [[h.partition(":")[0] for h in a] for a in hosted] == [
            [p] for _, p in egresses
        ], hosted
        raise RuntimeError("both blocks left")
    assert len(pair) == 2, pair
    for network, proxy in (_egress(line) for line in pair):
        assert proxy not in runtime.known() and network not in runtime.networks()

    # [network] allow replaces the registries; an scp-like origin gives no host either.
    _ = subprocess.run(
        [*origin, "set-url", "origin", "git@code.example.net:me/proj.git"],
        check=True,
        capture_output=True,
    )
    conf.write_atomic(conf.mine_path(), conf.dump({"network": {"allow": ["pypi.org"]}}))
    narrow: list[str] = []
    before = len(runtime.calls())
    with sb.wrapper(
        tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
    ) as wrap:
        narrow += wrap(["claude", "-p"], {"LANG": "C.UTF-8"})
    _, proxy = _egress(narrow)
    started = _started(runtime.calls()[before:], proxy)
    assert len(started) == 1, runtime.calls()[before:]
    assert proxy_hosts(started[0]) == [
        "api.anthropic.com",
        "pypi.org",
    ], started[0]

    # [network] allow = ["*"]: today's whole network, with no network of the kit's own, no proxy and no variable.
    conf.write_atomic(conf.mine_path(), conf.dump({"network": {"allow": ["*"]}}))
    wide: list[str] = []
    before = len(runtime.calls())
    with sb.wrapper(
        tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
    ) as wrap:
        wide += wrap(["claude", "-p"], {"LANG": "C.UTF-8"})
    asked = runtime.calls()[before:]
    assert _joined(wide) == [] and _unproxied(wide), wide
    assert not any(_network_call(c, "create", "connect") for c in asked), asked
    assert _proxies(asked) == [], asked

    # An allow that is not a list of non-empty strings is refused, naming config.toml, before the runtime is asked.
    for allow in ("pypi.org", ["pypi.org", 443], ["pypi.org", ""]):
        conf.write_atomic(conf.mine_path(), conf.dump({"network": {"allow": allow}}))
        ran: list[list[str]] = []
        before = len(runtime.calls())
        with (
            pytest.raises(rudnik_sweep.Cannot, match=r"config\.toml"),
            sb.wrapper(
                tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
            ) as wrap,
        ):
            ran.append(wrap(["claude", "-p"], {"LANG": "C.UTF-8"}))
        assert ran == [], allow
        assert runtime.calls()[before:] == [], (allow, runtime.calls()[before:])
    conf.mine_path().unlink()

    # A failed `network connect`: entering the block raises Cannot with the runtime's stderr, the body never runs,
    # and the proxy that started is ended and the network removed.
    runtime.control(network_fail="connect")
    entered: list[list[str]] = []
    before = len(runtime.calls())
    with (
        pytest.raises(rudnik_sweep.Cannot) as refused,
        sb.wrapper(
            tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
        ) as wrap,
    ):
        entered.append(wrap(["claude", "-p"], {"LANG": "C.UTF-8"}))
    runtime.control()
    assert entered == []
    assert "cannot connect on this network" in str(refused.value), refused.value
    asked = runtime.calls()[before:]
    made = [w for c in asked if _network_call(c, "create") for w in c]
    networks = [w for w in made if w.startswith("rudnik-egress-")]
    assert len(networks) == 1, asked
    proxy = f"{networks[0].removeprefix('rudnik-egress-')}-egress"
    assert [_name(c) for c in asked if _sub(c) == "run"] == [proxy], asked
    assert _ended(asked, proxy), asked
    assert any(_network_call(c, "rm", "remove") and networks[0] in c for c in asked), (
        asked
    )
    assert proxy not in runtime.known() and networks[0] not in runtime.networks()

    # Spec 241: the proxy's inspect shows no address on the network: entering the block raises Cannot, the body never
    # runs, and the proxy is ended and the network removed, as for a failed connect.
    runtime.control(no_address=True)
    entered = []
    before = len(runtime.calls())
    with (
        pytest.raises(rudnik_sweep.Cannot, match="could not read the address of"),
        sb.wrapper(
            tree, "build", home=home, deps=deps, hosts=["api.anthropic.com"]
        ) as wrap,
    ):
        entered.append(wrap(["claude", "-p"], {"LANG": "C.UTF-8"}))
    runtime.control()
    assert entered == []
    asked = runtime.calls()[before:]
    made = [w for c in asked if _network_call(c, "create") for w in c]
    networks = [w for w in made if w.startswith("rudnik-egress-")]
    assert len(networks) == 1, asked
    proxy = f"{networks[0].removeprefix('rudnik-egress-')}-egress"
    assert [_name(c) for c in asked if _sub(c) == "run"] == [proxy], asked
    assert _ended(asked, proxy), asked
    assert any(_network_call(c, "rm", "remove") and networks[0] in c for c in asked), (
        asked
    )
    assert proxy not in runtime.known() and networks[0] not in runtime.networks()

    # The gate's check keeps no network at all, hosts or not: --network none, and no network or proxy is asked for.
    gated: list[str] = []
    before = len(runtime.calls())
    with sb.wrapper(tree, "gate", deps=deps, hosts=["api.anthropic.com"]) as wrap:
        gated += wrap(["just", "check"], {"LANG": "C.UTF-8"})
    asked = runtime.calls()[before:]
    assert _joined(gated) == ["none"] and _unproxied(gated), gated
    assert not any(_network_call(c, "create", "connect") for c in asked), asked
    assert _proxies(asked) == [], asked

    # Where the code went: rudnik/reach.py holds the egress work and never imports the sandbox; sandbox.py stays
    # within its 400 lines, with no ceilings file to lift it.
    reach = ROOT / "rudnik" / "reach.py"
    assert reach.is_file(), reach
    imported: set[str] = set()
    for node in ast.walk(ast.parse(reach.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = f"{'.' * node.level}{node.module or ''}"
            imported |= {base} | {f"{base}.{alias.name}" for alias in node.names}
    assert not {
        name
        for name in imported
        if name.lstrip(".").removeprefix("rudnik.").split(".")[0] == "sandbox"
    }, imported
    size = (ROOT / "rudnik" / "sandbox.py").read_bytes().count(b"\n")
    assert size <= 400, size
    assert not (ROOT / "tests" / "module_ceilings.toml").exists()
    # Spec 241: egress yields the joins, so reach.py keeps no function of that name and nothing calls one.
    defined = {
        node.name
        for node in ast.walk(ast.parse(reach.read_text(encoding="utf-8")))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "joins" not in defined, defined
    called = re.compile("reach" + r".joins")
    calling = [
        path
        for folder in ("rudnik", "plugins", "tests")
        for path in (ROOT / folder).rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and called.search(path.read_bytes().decode("utf-8", "replace"))
    ]
    assert calling == [], calling

    # A container the runtime lists for ever cannot be ended, and the wrapper says so.
    runtime.control(sticky=True)
    with (
        pytest.raises(sandbox.Cannot),
        sandbox.wrapper(tree, "gate", deps=deps) as wrap,
    ):
        cmd = wrap(["just", "check"], {"LANG": "C.UTF-8"})
        subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    runtime.control()

    # A name is compared whole: the runtime's name filter finds rudnik-gate-abc for rudnik-gate-ab, and end does
    # not wait on it.
    runtime.holds("rudnik-gate-abc")
    began = time.monotonic()
    sandbox.end("rudnik-gate-ab")
    assert time.monotonic() - began < 5

    # Spec 107: the gate and a build get the box's GPU, found under the device root; setup and read never do.
    sb = sandbox
    assert sb is not None

    def found_machine(**machine: object) -> None:
        found = conf.found()
        before = found.get("machine")
        assert conf.is_table(before), found
        conf.write_found({**found, "machine": {**before, **machine}})

    def devices_by_kind() -> dict[str, list[str]]:
        return {
            kind: _options(sb.command(["true"], tree, kind), "--device")
            for kind in sb.KINDS
        }

    def wsl_mounts(cmd: list[str]) -> list[set[str]]:
        return [
            opts
            for source, target, opts in _volumes(cmd)
            if target == "/usr/lib/wsl" and source.parts[-3:] == ("usr", "lib", "wsl")
        ]

    render = box / "roots" / "render"
    (render / "dev" / "dri").mkdir(parents=True)
    (render / "dev" / "dri" / "renderD128").touch()
    monkeypatch.setattr(rudnik_mounts, "DEVICE_ROOT", render, raising=False)
    found_machine(gpu="render", wsl=False)
    devices = devices_by_kind()
    assert devices["gate"] == ["/dev/dri"], devices
    assert devices["build"] == ["/dev/dri"], devices
    assert devices["setup"] == [] and devices["read"] == [], devices
    conf.write_atomic(conf.mine_path(), conf.dump({"devices": {"gpu": False}}))
    assert devices_by_kind() == {kind: [] for kind in sb.KINDS}
    conf.mine_path().unlink()

    # WSL: the device files are the proof, so a found gpu of "none" still gets /dev/dxg and the WSL libraries.
    wsl = box / "roots" / "wsl"
    (wsl / "dev").mkdir(parents=True)
    (wsl / "dev" / "dxg").touch()
    monkeypatch.setattr(rudnik_mounts, "DEVICE_ROOT", wsl, raising=False)
    found_machine(gpu="none", wsl=True)
    devices = devices_by_kind()
    assert devices["gate"] == ["/dev/dxg"] and devices["build"] == ["/dev/dxg"], devices
    assert devices["setup"] == [] and devices["read"] == [], devices
    for kind in ("gate", "build"):
        cmd = sb.command(["true"], tree, kind)
        mounted = wsl_mounts(cmd)
        assert len(mounted) == 1 and mounted[0] & {"ro", "readonly"}, cmd
    assert wsl_mounts(sb.command(["true"], tree, "setup")) == []

    # No device files and no GPU found: nothing is added.
    monkeypatch.setattr(rudnik_mounts, "DEVICE_ROOT", bare, raising=False)
    found_machine(gpu="none", wsl=False)
    gate = sb.command(["true"], tree, "gate")
    assert _options(gate, "--device", "--gpus") == [] and wsl_mounts(gate) == [], gate

    # NVIDIA: a CDI spec naming nvidia.com/gpu is enough, though a file beside it is gone and one is not text.
    nvidia = box / "roots" / "nvidia"
    cdi = nvidia / "etc" / "cdi"
    cdi.mkdir(parents=True)
    (cdi / "0-gone.json").symlink_to(cdi / "removed.json")
    _ = (cdi / "1-binary.json").write_bytes(b"\xff\xfe\x00nvidia.com/gpu\xff")
    monkeypatch.setattr(rudnik_mounts, "DEVICE_ROOT", nvidia, raising=False)
    found_machine(gpu="NVIDIA GeForce RTX 4090, 24564 MiB", wsl=False)
    gate = sb.command(["true"], tree, "gate")
    assert _options(gate, "--device", "--gpus") == [], gate
    _ = (cdi / "2-nvidia.yaml").write_text(
        'cdiVersion: "0.6.0"\nkind: nvidia.com/gpu\ndevices:\n  - name: all\n',
        encoding="utf-8",
    )
    devices = devices_by_kind()
    assert devices["gate"] == ["nvidia.com/gpu=all"], devices
    assert devices["build"] == ["nvidia.com/gpu=all"], devices
    assert devices["setup"] == [] and devices["read"] == [], devices
    conf.write_atomic(conf.mine_path(), conf.dump({"machine": {"runtime": "docker"}}))
    for kind in sb.KINDS:
        cmd = sb.command(["true"], tree, kind)
        expected = ["all"] if kind in ("gate", "build") else []
        assert _options(cmd, "--gpus") == expected, cmd
        assert _options(cmd, "--device") == [], cmd
    conf.mine_path().unlink()


def test_a_call_with_no_host_still_holds_its_proxy_and_its_env_cannot_name_another(
    box: Path,
) -> None:
    """Hosts given empty, no allow and no origin: the proxy still has a host to run with, passing nothing; a caller's
    env naming another proxy, in either case, never reaches the container past the kit's own."""
    assert sandbox is not None
    runtime = Runtime(box)
    tree = conf.state_dir().resolve() / "trees" / "bare"
    tree.mkdir(parents=True)
    conf.write_atomic(conf.mine_path(), conf.dump({"network": {"allow": []}}))
    variables = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")
    env: dict[str, str] = dict.fromkeys(variables, "http://elsewhere.example:123")
    line: list[str] = []
    before = len(runtime.calls())
    with sandbox.wrapper(tree, "build", hosts=[]) as wrap:
        line += wrap(["true"], env)
        _, proxy = _egress(line)
        started = _started(runtime.calls()[before:], proxy)
        assert len(started) == 1, runtime.calls()[before:]
        at = started[0].index("python3")
        # egress.py refuses to start without a host; the one it is given never resolves.
        assert started[0][at + 3 :] == [PROXY_PORT, "invalid"], started[0]
        assert proxy in runtime.known(), runtime.known()
    url = f"http://{proxy}:{PROXY_PORT}"
    assert all(_env_option(line, v) == [url] for v in variables), line
    conf.mine_path().unlink()


# Spec 241: a runtime whose container inspect fails (125), its stderr holding what reads as the proxy's address.
FAILED_INSPECT = """#!/bin/sh
if [ "$1" = inspect ]; then
    for proxy; do :; done
    printf '[{{"NetworkSettings": {{"Networks": {{"rudnik-egress-%s": {{"IPAddress": "192.0.2.2"}}}}}}}}]\\n' "${{proxy%-egress}}" >&2
    exit 125
fi
exec {real} "$@"
"""


def test_a_failed_inspect_of_the_proxy_reads_no_address_whatever_it_says(
    box: Path,
) -> None:
    """The proxy's inspect fails: entering the block raises Cannot, the body never runs, and the proxy is ended and
    its network removed, though the failure's stderr reads as an address."""
    assert sandbox is not None
    runtime = Runtime(box)
    podman = box / "bin" / "podman"
    real = podman.rename(box / "bin" / "podman-real")
    _ = podman.write_text(
        FAILED_INSPECT.format(real=shlex.quote(str(real))), encoding="utf-8"
    )
    podman.chmod(0o755)
    tree = conf.state_dir().resolve() / "trees" / "inspected"
    tree.mkdir(parents=True)
    entered: list[list[str]] = []
    with (
        pytest.raises(rudnik_sweep.Cannot, match="could not read the address of"),
        sandbox.wrapper(tree, "build", hosts=["api.anthropic.com"]) as wrap,
    ):
        entered.append(wrap(["true"], {}))
    assert entered == []
    proxies = _proxies(runtime.calls())
    assert len(proxies) == 1, runtime.calls()
    (proxy,) = _options(proxies[0], "--name")
    network = f"rudnik-egress-{proxy.removesuffix('-egress')}"
    assert network in [
        w for c in runtime.calls() if _network_call(c, "create") for w in c
    ]
    assert proxy not in runtime.known() and network not in runtime.networks()


def test_no_sandbox_runs_in_the_tree_and_says_so(
    box: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    runtime = Runtime(box)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    state = conf.state_dir()
    tree, deps = state / "trees" / "bare", state / "deps" / "bare"
    for folder in (tree, deps):
        folder.mkdir(parents=True)
    tree, deps = tree.resolve(), deps.resolve()
    log = state / "bare.log"
    path = {"PATH": "/usr/local/bin:/usr/bin:/bin"}
    capfd.readouterr()

    rc = sandbox.run(
        ["sh", "-c", "pwd > here; echo $RUDNIK_DEPS > deps"],
        tree,
        "gate",
        deps=deps,
        env=path,
        timeout=30,
        log=log,
    )

    assert rc == 0
    assert (tree / "here").read_text(encoding="utf-8").strip() == str(tree)
    assert (tree / "deps").read_text(encoding="utf-8").strip() == str(deps)
    said = [line for line in capfd.readouterr().err.splitlines() if line.strip()]
    assert len(said) == 1 and "sandbox" in said[0].lower(), said

    # With no runtime, 126 is the command's own exit, not a runtime that failed.
    assert (
        sandbox.run(
            ["sh", "-c", "exit 126"],
            tree,
            "gate",
            deps=deps,
            env=path,
            timeout=30,
            log=log,
        )
        == 126
    )
    assert runtime.calls() == []


def test_a_wrapped_command_carries_its_home_and_only_the_names_of_its_env(
    box: Path,
) -> None:
    assert sandbox is not None
    wrapper = sandbox.wrapper
    runtime = Runtime(box)
    state = conf.state_dir().resolve()
    tree, home = state / "trees" / "env", state / "homes" / "build-claude"
    for folder in (tree, home):
        folder.mkdir(parents=True)
    seen = tree / "seen.env"
    _ = kit.model(box, "claude", f"env > {shlex.quote(str(seen))}; printf fine")
    row = dict(vendors.load()["claude"])
    row["env"] = {"A": "1", "T": "{key}"}
    model = cast("dict[str, str]", row["models"])["build"]

    # A box fills the row's `{key}` and adds a variable in the dict it is handed; the command stays as it was.
    given: list[dict[str, str]] = []
    ran: list[list[str]] = []

    @contextlib.contextmanager
    def filled(_seat: str) -> Iterator[call.Wrap]:
        def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
            given.append(dict(env))
            env["T"] = "sekrit-T"
            env["Y"] = "2"
            ran.append(list(cmd))
            return cmd

        yield wrap

    first = call.attempt(
        "claude", row, model, "Say fine.", cwd=tree, timeout=30, box=filled
    )
    assert (first.state, first.text) == ("ok", "fine")
    assert given == [{"A": "1", "T": "{key}"}], (
        "wrap was not handed the row's env as written"
    )
    lines = seen.read_text(encoding="utf-8").splitlines()
    for pair in ("A=1", "T=sekrit-T", "Y=2"):
        assert pair in lines, f"{pair} did not reach the process: {lines}"
    argv = (box / "calls" / "claude" / "1.argv").read_text(encoding="utf-8")
    assert "sekrit-T" not in argv, "the credential stood in the command the process ran"
    assert not any("sekrit-T" in word for word in ran[0])

    # Through a container: the line names the variable alone, the client the attempt starts holds its value.
    @contextlib.contextmanager
    def contained(_seat: str) -> Iterator[call.Wrap]:
        with wrapper(tree, "build", home) as inner:

            def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
                env["T"] = "sekrit-T"
                return inner(cmd, env)

            yield wrap

    boxed = call.attempt(
        "claude", row, model, "Say fine.", cwd=tree, timeout=30, box=contained
    )
    assert boxed.state == "ok", boxed
    started = [r for r in runtime.records() if _sub(r["argv"]) == "run"]  # pyright: ignore[reportArgumentType]
    assert len(started) == 1, runtime.records()
    line = cast("list[str]", started[0]["argv"])
    client = cast("dict[str, str]", started[0]["env"])
    assert _env_option(line, "T") == [""], line
    assert _env_option(line, "HOME") == ["/home/rudnik"], line
    assert not any("sekrit-T" in word for word in line), line
    assert client.get("T") == "sekrit-T", (
        "the runtime's client was not handed the value"
    )

    # With no sandbox the process's home is the call's home, given in the command; the value comes by environment.
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    out = tree / "seen.none"
    script = 'printf "%s\\n%s\\n" "$HOME" "$T" > seen.none'
    with sandbox.wrapper(tree, "build", home) as wrap:
        words = wrap(["sh", "-c", script], {"T": "sekrit-T"})
        process_env = {
            "PATH": os.environ["PATH"],
            "HOME": os.environ["HOME"],
            "T": "sekrit-T",
        }
        _ = subprocess.run(words, env=process_env, check=True, timeout=30)
    assert out.read_text(encoding="utf-8").splitlines() == [str(home), "sekrit-T"]
    assert any(str(home) in word for word in words), words
    assert not any("sekrit-T" in word for word in words), words


# The fixed places the mount links fall back to after the temporary folder and $XDG_RUNTIME_DIR.
FIXED_TEMPS = ("/tmp", "/var/tmp")


def _fixed(value: object) -> bool:
    return isinstance(value, (str, Path)) and os.fspath(value) in FIXED_TEMPS


def _items(value: object) -> list[object]:
    """value's items when it is a tuple or a list, else value alone."""
    return (
        list(cast("collections.abc.Sequence[object]", value))
        if isinstance(value, (tuple, list))
        else [value]
    )


def _fixed_temps(
    monkeypatch: pytest.MonkeyPatch,
) -> collections.abc.Callable[[Path], None]:
    """A way to point the mounts' fixed fallbacks, each a module-level path or a sequence holding them, at a folder."""
    held: dict[str, object] = {}
    named: set[str] = set()
    for name, value in dict[str, object](vars(rudnik_mounts)).items():
        fixed = [os.fspath(cast("str", item)) for item in _items(value) if _fixed(item)]
        if fixed and not name.startswith("__"):
            held[name] = value
            named.update(fixed)
    assert set(FIXED_TEMPS) <= named, (
        f"the fallbacks {FIXED_TEMPS} are module-level paths a test can patch: {held}"
    )

    def moved(value: object, at: Path) -> object:
        return type(cast("str", value))(at) if _fixed(value) else value

    def point(at: Path) -> None:
        for name, value in held.items():
            if isinstance(value, (tuple, list)):
                kind = cast("type[list[object]]", type(value))
                monkeypatch.setattr(
                    rudnik_mounts, name, kind(moved(v, at) for v in _items(value))
                )
            else:
                monkeypatch.setattr(rudnik_mounts, name, moved(value, at))

    return point


def _temps(monkeypatch: pytest.MonkeyPatch, tmpdir: Path, runtime_dir: Path) -> None:
    """TMPDIR and XDG_RUNTIME_DIR as given, each made a writable folder, and tempfile asked afresh."""
    for folder in (tmpdir, runtime_dir):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    monkeypatch.setenv("TMPDIR", str(tmpdir))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.setattr(tempfile, "tempdir", None)


def _everything(folder: Path) -> list[Path]:
    return sorted(folder.rglob("*"))


def test_the_mount_links_lie_in_a_temporary_folder_outside_the_state(
    box: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = Runtime(box)
    state = conf.state_dir().resolve()
    tree, deps = state / "trees" / "project", state / "deps" / "project"
    for folder in (tree, deps):
        folder.mkdir(parents=True)
    log = box / "outside.log"
    links = f"rudnik-mounts-{os.getuid()}"

    # The host's temporary folder inside the state: the links go to the next place outside it, and nothing of
    # theirs is made in the state.
    _temps(monkeypatch, state / "tmp", box / "run")
    gate = sandbox.command(["true"], tree, "gate", deps=deps)
    assert Path(gate[0]).name == "podman", gate
    sources = [
        Path(value)
        for spec in _options(gate, "--mount")
        for key, _, value in (part.partition("=") for part in spec.split(","))
        if key == "source"
    ]
    assert len(sources) == 2, gate
    for source in sources:
        assert source.is_symlink(), source
        assert not source.parent.resolve().is_relative_to(state), source
    assert sorted(source.resolve() for source in sources) == sorted([tree, deps])
    assert list(state.rglob("rudnik-mounts-*")) == []

    # Every candidate inside the state: the kit cannot sandbox, says so, runs nothing and makes nothing there.
    point = _fixed_temps(monkeypatch)
    point(state / "fixed")
    (state / "fixed").mkdir()
    _temps(monkeypatch, state / "tmp2", state / "run")
    before = _everything(state)
    with pytest.raises(sandbox.Cannot):
        sandbox.command(["true"], tree, "gate")
    with pytest.raises(sandbox.Cannot):
        sandbox.run(["true"], tree, "gate", timeout=30, log=log)
    assert runtime.calls() == []
    assert _everything(state) == before

    # A links folder in the first place outside the state that others may open is refused, not passed over.
    point(box / "fixed")
    (box / "fixed").mkdir()
    _temps(monkeypatch, box / "host", box / "run2")
    shared = box / "host" / links
    shared.mkdir()
    shared.chmod(0o755)
    with pytest.raises(sandbox.Cannot):
        sandbox.command(["true"], tree, "gate")
    assert not (box / "run2" / links).exists()
    assert not (box / "fixed" / links).exists()
    assert list(state.rglob("rudnik-mounts-*")) == []
