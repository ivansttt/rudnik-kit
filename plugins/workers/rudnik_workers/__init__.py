"""Workers (spec 104): an idle box checks a part of another box's gate and answers it."""

import json
import re
import time
from pathlib import Path

from rudnik import children, cli, conf, feature, gate, project, stops

from . import seat as seat  # the `seat` verb (spec 106)

ROOT = "refs/rudnik/"
PART, TAKEN, DONE = (f"{ROOT}{kind}/" for kind in ("part", "taken", "done"))
NAME = re.compile(r"\w[\w.-]*")
MAIN_LOG = ("log", "-g", "--format=%H", "refs/remotes/origin/main")  # every move of it
PAUSES_SECONDS = (1, 2, 4, 0)  # after the push and each of its three retries
NO_PROCESS = (children.ZOMBIE, "", "")


def _remote(name: str) -> dict[str, str]:
    """refs/rudnik/* on the remote to oid, mirrored by a glob a gone ref can't fail."""
    listed = project.out(
        project.main(name), "ls-remote", "origin", f"{ROOT}*", env=project.env(name)
    ).splitlines()
    with conf.locked(project.main(name)):
        _ = project.out(
            project.main(name),
            "fetch",
            "-q",
            "--prune",
            "origin",
            f"+{ROOT}*:{ROOT}*",
            env=project.env(name),
        )
    return {ref: oid for oid, _, ref in (line.partition("\t") for line in listed)}


def _said(name: str, ref: str) -> dict[str, object]:
    try:
        said: object = json.loads(
            project.out(project.main(name), "log", "-1", "--format=%B", ref)
        )  # pyright: ignore[reportAny]
    except (json.JSONDecodeError, cli.Refused):
        return {}
    return said if conf.is_table(said) else {}


def _post(name: str, ref: str, said: dict[str, object]) -> bool:
    tree = project.out(
        project.main(name), "hash-object", "-w", "-t", "tree", "/dev/null"
    )
    commit = project.out(
        project.main(name),
        "commit-tree",
        tree,
        "-m",
        json.dumps({"box": stops.BOX} | said),
        env=project.IDENTITY,
    )
    lease = f"--force-with-lease={ref}:"  # only where the remote has no such ref
    pushed = project.git(name, "push", "-q", "origin", f"{commit}:{ref}", lease)
    return pushed.returncode == 0


def _idle() -> bool:
    """No feature here has a child and no part child runs; an ended one's record goes."""
    names = project.projects()
    if any("child" in f.status for name in names for f in feature.features(name)):
        return False
    listing = children.ps_listing()
    for record in conf.state_dir().glob("*/workers/child"):
        pid, _, lstart = record.read_text(encoding="utf-8").partition(" ")
        state, started, _ = listing.get(int(pid) if pid.isdigit() else 0, NO_PROCESS)
        if not state.startswith(children.ZOMBIE) and started == lstart:
            return False
        record.unlink(missing_ok=True)
    return True


def tick(name: str) -> None:
    """On an idle box, take the oldest free part on the remote and start its child."""
    with conf.locked(conf.state_dir() / "workers"):  # idle, take, record: one box-wide
        _take(name)


def _take(name: str) -> None:
    refs = _remote(name) if _idle() else {}
    free = [r.removeprefix(PART) for r in refs if r.startswith(PART)]
    ats = {x: _said(name, PART + x).get("at") for x in free if TAKEN + x not in refs}
    for x in sorted(ats, key=lambda y: (ats[y] if isinstance(ats[y], int) else 0, y)):
        if NAME.fullmatch(x) and _post(name, TAKEN + x, {"at": int(time.time())}):
            break
    else:
        return
    folder = conf.state_dir() / name / "workers"
    (folder / x).mkdir(parents=True, exist_ok=True)
    argv = ["rudnik", "workers", "part", name, x]
    child = children.start(argv, folder / x, folder / x / "child.log")
    started = children.ps_listing().get(child.pid, NO_PROCESS)[1]
    conf.write_atomic(folder / "child", f"{child.pid} {started}")


def _answer(name: str, oid: str, said: dict[str, object], folder: Path) -> str:
    units, base = said.get("units"), said.get("base")
    if not isinstance(units, list) or not isinstance(base, str):
        return "cannot the part names no base and no list of units"
    only = [str(unit) for unit in units]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    moved = f"cannot main moved: {base} is not origin/main"
    project.fetch(name)
    _ = project.out(project.main(name), "config", "core.logAllRefUpdates", "true")
    seen = project.out(project.main(name), *MAIN_LOG)
    if project.out(project.main(name), "rev-parse", "origin/main") != base:
        return moved
    try:
        line = gate.check(name, project.main(name), oid, base, folder, only=only)
    except cli.Refused as err:
        line = f"cannot {cli.one_line(str(err))}"
    # The set-up and check read origin/main: a move, even one back, grows its reflog.
    return line if project.out(project.main(name), *MAIN_LOG) == seen else moved


def part(name: str, x: str) -> int:
    """The child: check part x and push its answer, unless the asker moved on."""
    if name not in project.projects() or not NAME.fullmatch(x):
        raise cli.Refused(f"no project {name!r} with a part {x!r}")
    _ = _remote(name)
    oid = project.git(name, "rev-parse", "-q", "--verify", PART + x).stdout.strip()
    if not oid:
        return 0
    start = time.monotonic()
    line = _answer(name, oid, _said(name, oid), conf.state_dir() / name / "workers" / x)
    if (
        project.out(
            project.main(name), "ls-remote", "origin", PART + x, env=project.env(name)
        ).partition("\t")[0]
        != oid
    ):
        return 0
    done: dict[str, object] = {"part": oid, "line": line}
    done["seconds"] = round(time.monotonic() - start, 1)
    for pause in PAUSES_SECONDS:
        if _post(name, DONE + x, done):
            return 0
        time.sleep(pause)
    return 1  # the asker checks the part itself


def main(argv: list[str]) -> int:
    """`rudnik workers` lists the parts on each project's remote, one line each."""
    if argv[:1] == ["part"] and len(argv) == 3:
        return part(argv[1], argv[2])
    if argv:
        raise cli.Refused("usage: rudnik workers [part <project> <x>]")
    for name in project.projects():
        refs = _remote(name)
        for x in sorted(r.removeprefix(PART) for r in refs if r.startswith(PART)):
            said, box = _said(name, PART + x), _said(name, TAKEN + x).get("box")
            line = str(_said(name, DONE + x).get("line", "")).split()  # mirrored refs
            state = f"done: {line[0]}" if line else f"taken by {box}" if box else "free"
            count = len(u) if isinstance(u := said.get("units"), list) else 0  # pyright: ignore[reportUnknownArgumentType]
            print(f"{x} {said.get('asker', '?')} {count} {state}")
    return 0
