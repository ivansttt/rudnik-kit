"""Prove this box can build and land, each check doing the real thing once: `rudnik doctor [--no-calls]`."""

import json
import os
import pwd
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from rudnik import (
    call,
    cli,
    conf,
    creds,
    image,
    local,
    project,
    quota,
    reach,
    role,
    route,
    sandbox,
    seats,
)

NO_CALLS = "--no-calls"
PYTHON_LEAST = (3, 11)
GIT_LEAST = (2, 38)  # the gate's merge needs git 2.38's merge-tree --write-tree
GIT_ASK = ["git", "--version"]
GIT_VERSION = re.compile(r"(\d+)\.(\d+)")
PROOF_SECONDS = 120.0
PREPARE_SECONDS = 1200.0  # a podman without idmapped mounts copies the image on its first keep-id start
PREPARING = "image: preparing it for your user, once (minutes on some podman versions)"
OVERRAN = f"did not finish in {PREPARE_SECONDS:g} s"
RETRIED = f" on a second run (its first start took over {PROOF_SECONDS:g} s)"
CALL_SECONDS = 300.0
DISK_LEAST_GB = 20
BYTES_PER_GB = 1024**3
PROMPT = "Answer with the single word ok."
PROBE_PREFIX = "rudnik-doctor-"
PROBE_HEX_BYTES = 6
# The role whose model a seat's proof calls, and whose home creds.box makes and deletes.
PROOF_ROLE = "plan"
VERDICT = "doctor.json"  # <state>/doctor.json: the last run's first miss code or null, and when (spec 263)

Check = tuple[str, bool, str]
Pause = tuple[float, str]
Proof = tuple[bool, str]
# What a check's own steps raise when the box cannot do it: a miss of that check, never the end of doctor.
FAILS = (cli.Refused, sandbox.Cannot, ValueError, OSError, subprocess.SubprocessError)
SKIPPED: Check = ("seats", True, f"not called: {NO_CALLS} skips the seats' proofs")
SUBUID, SUBGID = Path("/etc/subuid"), Path("/etc/subgid")
CGROUP = Path("/sys/fs/cgroup")
# A pacman -Syu that upgrades the kernel removes the running one's modules: bridge and veth cannot load (spec 226).
MODULES = Path("/usr/lib/modules")
SUBIDS_LEAST, SUBIDS_FROM = 65536, 100000
SUBIDS_ROW = re.compile(r"([^:]+):(\d+):(\d+)", re.ASCII)
NOT_ROOTLESS = "not a rootless podman box"
MAC_VM = "podman runs in its machine's Linux VM on macOS: the VM holds the ids and cgroups (spec 277)"
LINGER = "lingering is off, so the loop stops at logout: sudo loginctl enable-linger "
# There while systemd runs the box (sd_booted's test); a WSL box without it is told its switch, WSL1 its move first (spec 284).
SYSTEMD = Path("/run/systemd/system")
SWITCH = "in /etc/wsl.conf (sudo) set systemd=true under its one [boot] section (add [boot] if it has none, change a systemd=false), run `wsl --shutdown` in Windows, then open WSL again"  # fmt: skip
WSL_SYSTEMD = "this WSL runs no systemd: " + SWITCH
WSL1 = "WSL1 cannot run systemd: in Windows run `wsl --set-version <distro> 2` (`wsl -l -v` names the distro), then " + SWITCH  # fmt: skip
DELEGATE = (
    "sudo mkdir -p /etc/systemd/system/user@.service.d && printf '[Service]\\nDelegate=cpu cpuset io memory pids\\n'"
    " | sudo tee /etc/systemd/system/user@.service.d/delegate.conf >/dev/null && sudo systemctl daemon-reload, then log out and back in"
)


def main(args: list[str]) -> int:
    if any(arg != NO_CALLS for arg in args):
        raise cli.Refused(f"usage: rudnik doctor [{NO_CALLS}]")
    misses: list[tuple[str, str]] = []
    for code, ok, text in _checks(calls=NO_CALLS not in args):
        print(f"{'ok' if ok else 'MISS'} {code}: {text}", flush=True)
        misses += [] if ok else [(code, text)]
    # The verdict a board card carries (spec 263): the first miss's code, never its words, and when.
    verdict = {"miss": misses[0][0] if misses else None, "at": int(time.time())}
    try:
        conf.write_atomic(conf.state_dir() / VERDICT, json.dumps(verdict) + "\n")
    except OSError as error:  # a full or read-only state folder: the verdict stands
        print(f"rudnik doctor: the verdict was not kept: {error}", file=sys.stderr)
    print("FAIL {}: {}".format(*misses[0]) if misses else "PASS")
    return 1 if misses else 0


def checks(calls: bool = True) -> list[Check]:
    """Every check as (code, ok, text), in order; `report` (spec 042) reads the codes."""
    return list(_checks(calls))


def _checks(calls: bool) -> Iterator[Check]:
    yield _python()
    yield _git()
    yield _proof("hosts", _hosts)
    yield _proof("kernel", _kernel)
    yield (found := _found())
    if not found[1]:
        return  # every later proof reads found.toml
    yield _proof("linger", lingering)
    yield _proof("subids", _podman, _subids)
    yield _proof("cgroup", _podman, _cgroup)
    yield (built := _proof("image", _image))
    if built[1]:
        yield _proof("sandbox", _sandbox)
    yield _proof("disk", _disk)
    yield from _seats() if calls else [SKIPPED]
    yield _proof("families", _families)
    yield _proof("push", _push)
    yield from _plugins()


def _plugins() -> Iterator[Check]:
    """Each tick or judge plug-in's `unset()` line, what to add to set what it needs, as ok (spec 219, 272): a setting not made is a
    fact, as a seat not set up is, never a miss that stops `./install.sh --join`. A plug-in that cannot say is a MISS.
    A tick plug-in's optional `check()` returns None or (ok, line), yielded as `plugin-<name>-check` (spec 373)."""
    ticks = cli.plugins(cli.PLUGIN_TICKS)
    named = {entry.name for entry in ticks}
    judges = [e for e in cli.plugins(cli.PLUGIN_JUDGES) if e.name not in named]
    for entry in [*ticks, *judges]:
        try:
            module = entry.load()
            unset = getattr(module, "unset", None)
            line = unset() if unset is not None else None
            check = getattr(module, "check", None) if entry.name in named else None
            checked: object = check() if check is not None else None
        except cli.PLUGIN_FAULTS as err:
            yield (f"plugin-{entry.name}", False, cli.fault(err))
            continue
        if line is not None:
            yield (f"plugin-{entry.name}", True, line)
        if isinstance(checked, tuple) and len(checked) == 2:  # pyright: ignore[reportUnknownArgumentType]
            ok, said = checked  # pyright: ignore[reportUnknownVariableType]
            yield (f"plugin-{entry.name}-check", ok is True, str(said))  # pyright: ignore[reportUnknownArgumentType]


def _proof(code: str, prove: Callable[..., Proof], *args: object) -> Check:
    try:
        return (code, *prove(*args))
    except FAILS as err:
        return (code, False, cli.one_line(str(err)))


def _python() -> Check:
    have = ".".join(str(part) for part in sys.version_info[:3])
    fix = "" if sys.version_info[:2] >= PYTHON_LEAST else ": install 3.11 or newer"
    return ("python", not fix, f"Python {have}{fix}")


def _git() -> Check:
    try:
        said = subprocess.check_output(GIT_ASK, text=True, timeout=PROOF_SECONDS)
    except (OSError, subprocess.SubprocessError) as err:
        said = str(err)
    match = GIT_VERSION.search(said)
    if match is None or (int(match[1]), int(match[2])) < GIT_LEAST:
        return ("git", False, f"{said.strip() or 'no git'}: install git 2.38 or newer")
    return ("git", True, said.strip())


def _hosts() -> Proof:
    table = seats.table()
    bare = ", ".join(name for name in sorted(table) if not reach.hosts(table, name))
    return (False, f"vendor {bare} names no hosts: add `hosts = [...]` to its table") if bare else (True, f"every vendor names its hosts ({len(table)} vendors)")  # fmt: skip


def _kernel() -> Proof:
    release = os.uname().release
    names = sorted(kept.name for kept in MODULES.glob("*/"))  # "*/": folders only
    if names and release not in names:
        return (False, f"kernel {release} is running but {MODULES} holds only {', '.join(names)}: an upgrade replaced it; reboot, then rudnik doctor")  # fmt: skip
    return (True, f"kernel {release} has its modules")


def _found() -> Check:
    path = conf.found_path()
    there = path.is_file()
    return ("found", there, str(path) if there else f"no {path}: run `rudnik init`")


def user() -> str:
    """$USER, else $LOGNAME (empty counts as unset), else this uid's passwd name, else the uid itself."""
    named = os.environ.get("USER") or os.environ.get("LOGNAME")
    try:
        return named or pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return str(os.getuid())


def lingering() -> Proof:
    """Whether the user's loop outlives logout, never raising: `service install` refuses on this miss's line."""
    machine = conf.found().get("machine")
    if conf.is_table(machine) and machine.get("wsl") is True and not SYSTEMD.is_dir():
        # WSL1's kernel ends -Microsoft, WSL2's -microsoft-standard-WSL2: only WSL2 can run systemd
        kernel = str(machine.get("kernel", "")).lower()
        return False, WSL1 if kernel.endswith("-microsoft") else WSL_SYSTEMD
    if shutil.which("loginctl") is None:
        return True, "no loginctl on PATH: no logind, nothing ends at logout"
    asked = ["loginctl", "show-user", user(), "--property=Linger", "--value"]
    try:  # a loginctl that hangs, fails or cannot start reads as off: the miss still names its fix
        said = subprocess.run(
            asked, check=False, capture_output=True, timeout=PROOF_SECONDS
        ).stdout
    except (OSError, subprocess.SubprocessError):
        said = b""
    if said.strip() == b"yes":
        return True, f"{user()} lingers"
    return False, LINGER + user()


def _podman(prove: Callable[[], Proof]) -> Proof:
    """prove() on a rootless podman box; anywhere else ok."""
    machine = conf.load().get("machine")
    runtime = machine.get("runtime") if conf.is_table(machine) else None
    rootless = conf.load().get("sandbox") != "none" and runtime == "podman"
    if rootless and conf.is_table(machine) and machine.get("os") == "macOS":
        return True, MAC_VM
    return prove() if rootless else (True, NOT_ROOTLESS)


def _subids() -> Proof:
    """A full range for the user in both files, else one usermod whose range starts past every other user's."""
    mine, ends, short = (user(), str(os.getuid())), [SUBIDS_FROM], list[str]()
    for path in (SUBUID, SUBGID):
        # decoded as $USER and the passwd name were: a UTF-8 name matches, any byte reads
        text = os.fsdecode(path.read_bytes()) if os.access(path, os.R_OK) else ""
        rows = [SUBIDS_ROW.fullmatch(row.strip()) for row in text.splitlines()]
        ranges = [(row[1], int(row[2]), int(row[3])) for row in rows if row]
        ends += [start + count for name, start, count in ranges if name not in mine]
        held = any(name in mine and count >= SUBIDS_LEAST for name, _, count in ranges)
        short += [] if held else [str(path)]
    if not short:
        return True, f"{user()} holds {SUBIDS_LEAST} subordinate uids and gids"
    span = f"{max(ends)}-{max(ends) + SUBIDS_LEAST - 1}"
    fix = f"sudo usermod --add-subuids {span} --add-subgids {span} {user()} && podman system migrate"
    return False, f"no {SUBIDS_LEAST} ids for {user()} in {' and '.join(short)}: {fix}"


def _cgroup() -> Proof:
    uid = os.getuid()
    path = CGROUP / f"user.slice/user-{uid}.slice/user@{uid}.service/cgroup.controllers"
    if os.access(path, os.R_OK) and "memory" in os.fsdecode(path.read_bytes()).split():
        return True, f"{path} names memory"
    return False, f"memory is not delegated to {path.parent.name}: {DELEGATE}"


def _image() -> Proof:
    name = image.tag(image.containerfile(seats.found()))
    if conf.found().get("image") != name:
        print(f"image: building {name}; a first build takes minutes", file=sys.stderr)
    _ = image.ensure()
    identity = "" if conf.load().get("sandbox") == "none" else image.identity(name)
    with conf.locked(conf.found_path()):  # one doctor prepares, one beside it waits
        if identity and conf.found().get("prepared") != identity:
            print(PREPARING, file=sys.stderr)
            with tempfile.TemporaryDirectory(dir=conf.state_dir()) as tree:
                line = sandbox.command(["true"], Path(tree), "gate")
                log = Path(tree) / "prepare.log"
                env = sandbox.client_env({})
                # sandbox.run's spawner without run, whose sweep and end are the proof's alone:
                code = sandbox.spawn(line, None, env, PREPARE_SECONDS, log)
                said = _last_line(log.read_text(encoding="utf-8", errors="replace"))
            ran = OVERRAN if code == sandbox.TIMED_OUT else f"exited {code}: {said}"
            if code != 0:
                raise sandbox.Cannot(f"preparing it for your user {ran}")
            conf.write_found({**conf.found(), "prepared": identity})
    return True, name


def _sandbox() -> Proof:
    with tempfile.TemporaryDirectory(dir=conf.state_dir()) as folder:
        tree, log = Path(folder) / "tree", Path(folder) / "sandbox.log"
        tree.mkdir()
        args = (["true"], tree, "gate")
        code = sandbox.run(*args, timeout=PROOF_SECONDS, log=log)
        again = RETRIED if code == sandbox.TIMED_OUT else ""
        try:  # A fresh podman's first container after the image build is slow and silent: one more run.
            code = sandbox.run(*args, timeout=PROOF_SECONDS, log=log) if again else code
        except FAILS as err:
            raise sandbox.Cannot(f"{err}{again}") from err
        said = _last_line(log.read_text(encoding="utf-8", errors="replace"))
    took = f"did not finish in {PROOF_SECONDS:g} s"
    ran = took if code == sandbox.TIMED_OUT else f"exited {code}"
    ran += f"{again}: a cold podman" if again and code == 0 else again
    return code == 0, f"`true` in a gate sandbox {ran}" + (f": {said}" if code else "")


def _disk() -> Proof:
    state = conf.state_dir()
    free = shutil.disk_usage(state).free // BYTES_PER_GB
    fix = "" if free >= DISK_LEAST_GB else f": free {DISK_LEAST_GB} GB"
    return not fix, f"{free} GB free under {state}{fix}"


def _seats() -> Iterator[Check]:
    try:
        here, paused = role.seats_here(), quota.paused(time.time())
    except FAILS as err:
        yield ("seats", False, cli.one_line(str(err)))
        return
    for name, row in sorted(here.items()):
        yield _proof(f"seat-{name}", _seat, name, row, paused.get(name))


def _seat(name: str, row: conf.Table, held: Pause | None) -> Proof:
    """One call through the door, unless the seat may not be called; not set up (switched off too) outranks a saved pause (spec 143, 177)."""
    if row.get("state") == "needs":  # routing skips it: a fact, not a miss (spec 177)
        return True, f"not set up, routing skips it: {row.get('need')}"
    # Held models that overcommit the box outrank a saved pause, which ends while they stay (spec 378).
    if short := local.short(row):
        return False, short
    if held is not None:
        return True, f"paused until {route.utc_at(held[0])} ({held[1]})"
    if row.get("state") != "ready":
        return False, f"{row.get('state')}: {row.get('need')}"
    if row.get("metered") is True and row.get("use") is not True:
        return True, "not called, it waits for your yes"
    model = route.model(PROOF_ROLE, name, row)
    if not model:
        return False, f"no {PROOF_ROLE} model in the vendor table"
    got = _call(name, row, model)
    if got.state == "ok":
        return True, f"{model} answered"
    if got.state == "quota" and got.rc is None:  # the door held it: no call is left
        return True, f"not called, {got.said}"
    # Spent: paused as the loop's call pauses it, a fact and not a miss (spec 343).
    if got.state == "quota":
        now = time.time()
        quota.pause(name, got.state, got.said, now, got.until)
        held = quota.paused(now).get(name)  # None: the reset its words name has come
        if held is None:
            return True, "spent, its reset has come"
        return True, f"spent, paused until {route.utc_at(held[0])}"
    fix = seats.relogin(name) if got.state == "login" else _last_line(got.said)
    return False, f"{got.state}: {row.get('need') or fix}"


def _call(name: str, row: conf.Table, model: str) -> call.Result:
    with tempfile.TemporaryDirectory(dir=conf.state_dir()) as folder:
        tree = Path(folder) / "tree"
        tree.mkdir()
        # The call's home is made beside the tree, and goes with the folder.
        box = creds.box(tree, "read", Path(folder), PROOF_ROLE)
        return call.attempt(
            name, row, model, PROMPT, cwd=tree, timeout=CALL_SECONDS, box=box
        )


def _families() -> Proof:
    """A builder and, against its family, a reviewer: else why_none's line."""
    here, ranks = role.seats_here(), route.load_ranks()
    paused = quota.paused(time.time())
    builder = route.choices("build", here, ranks, paused=paused)
    authors = [builder[0].family] if builder else []
    review = route.choices("review", here, ranks, authors=authors, paused=paused)
    if builder and review:
        return True, f"{builder[0].seat} builds, {review[0].seat} reviews"
    why = route.why_none("build", here, ranks, paused=paused)
    why = why or route.why_none("review", here, ranks, authors=authors, paused=paused)
    return False, why[1] if why else "no seat builds"


def _push() -> Proof:
    """Every project's remote proved, a refusal of one stopping none of the others."""
    names = project.projects()
    proved = [_proof(name, _probe, name) for name in names]
    refused = [f"{name}: {why}; {_fixes(name)}" for name, ok, why in proved if not ok]
    if refused:
        return False, " | ".join(refused)
    return True, f"{', '.join(names)} take a new branch" if names else "no project"


def _probe(name: str) -> Proof:
    branch = f"{PROBE_PREFIX}{secrets.token_hex(PROBE_HEX_BYTES)}"
    head = f"refs/heads/{branch}"
    made = project.git(name, "push", "-q", "origin", f"refs/remotes/origin/main:{head}")
    if made.returncode != 0:
        return False, f"no new branch: {_last_line(made.stderr)}"
    gone = project.git(name, "push", "-q", "origin", f":{head}")
    if gone.returncode != 0:
        return False, f"{branch} is left on the remote: {_last_line(gone.stderr)}"
    return True, ""


def _fixes(name: str) -> str:
    """Spec 018's two ways to give git a credential for the remote."""
    token = conf.config_dir() / "tokens" / name
    return f"give git an ssh key that needs no passphrase, or put a token in {token} with mode 600"


def _last_line(text: str) -> str:
    return (text.strip().splitlines() or ["(said nothing)"])[-1].strip()
