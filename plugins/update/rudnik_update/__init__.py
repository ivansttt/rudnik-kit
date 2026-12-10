"""Prove the kit's newest origin release beside the running kit and record the verdict.

The loop's tick also switches the box to a proved release when it is idle, and puts the running release back when the
new one fails (spec 115). With other boxes on the board, one box goes first (spec 273): the rest switch once its
cards have shown the release an hour clean. `rudnik update --back` puts back by hand the release this box last switched
from, for a switched kit that started and then misbehaved (spec 314). Each of these installs restarts a running
rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316). A release is
proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341). A switched kit whose loop
faults soon after the switch is put back by the loop itself (spec 342).
`rudnik update --again <tag>` takes a rejected tag out of rejected, so the next pass proves it again (spec 349).
The loop never proves a release itself: its pass starts `rudnik update` as a child in its own session and goes on
(spec 367).
"""

import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
from contextlib import suppress
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from urllib.parse import unquote, urlparse

from rudnik import children, cli, conf, feature, project, sandbox
from rudnik.verbs.service import UNITS
from rudnik.verbs.version import declared_version

DOCTOR_SECONDS = 300
INSTALL_SECONDS = 600
SWITCH_SECONDS = 300
PASS_SECONDS = 3600
PASS_LOG = "pass.log"  # <state>/update/pass.log: the output of the proofs the loop started as children (spec 367)
# How long another box runs a release clean, as this box saw it on the board, before this box takes it (spec 273).
TRIAL_SECONDS = 3600
BOARD_SECONDS = 60
# The bound on a release's own tests (spec 341).
TESTS_SECONDS = 3600
CHECKS = 2  # a red check runs once more before the release is rejected, as the older kit's prove re-ran reds
# <tag>/proved's text once the release's own tests passed; an empty marker is a doctor-only proof from before spec 341,
# and that tag is proved again.
PROOF = "tests\n"
# A doctor's misses that say nothing of the release (spec 345): a seat spent or unread, or no second family left, changes by
# the hour, so a release whose doctor misses only these is proved again at the next pass, never rejected.
SEAT_MISSES = ("seats", "families")
# A switched kit's loop that systemd restarts FAULTS times within WATCH_SECONDS of the switch is put back (spec 342).
WATCH_SECONDS = 3600
FAULTS = 2
WATCH = "watch.json"  # <state>/update/watch.json: the release switched to, when, and the loop's restarts then (spec 342)
ONE = "one"  # <state>/update/one: `rudnik update --one` made this box the next release's trial box
BACK = "back.sh"  # <state>/update/back.sh: the put-back rudnik-back.service runs when a switched kit cannot start (spec 275)
CARRIED_ENV = (
    "PATH",
    "UV_TOOL_BIN_DIR",
    "UV_TOOL_DIR",
    "XDG_BIN_HOME",
    "XDG_DATA_HOME",
)
SEEN = "seen.json"  # <state>/update/seen.json: per other box, its kit and since when this box has seen it run it clean
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


class CannotRun(Exception):
    """The pass could not run: it prints why and exits 2, and logs nothing."""


class NotYet(Exception):
    """The proof gave no verdict: the next pass proves the tag again."""


def main(args: list[str]) -> int:
    if args[:1] == ["--again"] and len(args) == 2:
        return _again(args[1])
    if args not in ([], ["--one"], ["--back"]):
        raise cli.Refused(
            f"usage: rudnik update [--one | --back | --again <tag>], got {' '.join(args)!r}"
        )
    if args == ["--back"]:
        return _guarded(in_loop=False, back=True)
    if args:
        _folder().mkdir(parents=True, exist_ok=True)
        (_folder() / ONE).touch()
        print(
            "update: this box goes first: the loop switches it to the next proved release when idle"
        )
    return _guarded(in_loop=False)


def tick(_project: str) -> None:
    """The loop's pass, one an hour at most however many projects tick it; only the loop process (`rudnik run`) switches."""
    # This loop ticks, so the kit it runs did start: no put-back is owed for it (spec 275).
    (_folder() / BACK).unlink(missing_ok=True)
    if sys.argv[1:2] == ["run"]:
        _watch()
    stamp = _folder() / "stamp"
    if stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < PASS_SECONDS:
        return
    _ = _guarded(in_loop=True, switch=sys.argv[1:2] == ["run"])


def idle() -> None:
    """The loop's pass on a box with no project yet (spec 384): `tick` reads no project."""
    tick("")


def _guarded(in_loop: bool, switch: bool = False, back: bool = False) -> int:
    """One pass under the update lock, stamped; with the lock held, by hand it is refused and in the loop it does nothing."""
    try:
        checkout = _checkout()
        folder = _folder()
        folder.mkdir(exist_ok=True)
        with open(folder / "lock", "a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as err:
                if in_loop:
                    return 0
                raise CannotRun("another pass is running") from err
            (folder / "stamp").touch()
            owed = None
            if back:
                _put_back(checkout, folder)
            else:
                owed = _pass(checkout, folder, switch, in_loop)
        # Started once the lock is let go, so the child takes it (spec 367).
        if owed is not None:
            _ = children.start(["rudnik", "update"], folder, folder / PASS_LOG)
            print(f"update: {owed} is proved by a child, its output in {PASS_LOG}")
    except CannotRun as why:
        print(f"update: {why}")
        return cli.EXIT_REFUSED
    return 0


def _again(tag: str) -> int:
    """Spec 349: tag's proved marker deleted first, then its lines taken out of <state>/update/rejected (the others kept
    as they were): a stop between the two leaves it rejected, never eligible on its old proof. Under the lock, unstamped."""
    if not RELEASE.fullmatch(tag):
        raise cli.Refused(f"--again takes a release tag such as v0.2.13, got {tag!r}")
    path = _folder() / "rejected"
    if not path.is_file():
        print(f"update: {tag} is not rejected")
        return 0
    with open(_folder() / "lock", "a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("update: another pass is running")
            return cli.EXIT_REFUSED
        # Lines end at "\n" alone: str.splitlines also breaks at \v, \f, \r, \x1c-\x1e, \x85 and \u2028/9.
        text = path.read_bytes().decode("utf-8")
        lines = [line + "\n" for line in text.split("\n")]
        lines[-1] = lines[-1][:-1]
        lines = [line for line in lines if line]
        kept = [line for line in lines if line.strip() != tag]
        if len(kept) == len(lines):
            print(f"update: {tag} is not rejected")
            return 0
        (_folder() / tag / "proved").unlink(missing_ok=True)
        conf.write_atomic(path, "".join(kept), path.stat().st_mode & 0o777)
    print(f"update: {tag} taken out of rejected; the next pass proves it again")
    return 0


def _folder() -> Path:
    """<state>/update by its absolute path: git and uv run it from other folders."""
    return conf.state_dir().resolve() / "update"


def _checkout() -> Path:
    """The checkout the running kit was installed from (the file:// url of rudnik's direct_url.json), with uv on PATH."""
    try:
        path = _source(metadata.distribution("rudnik"))
    except metadata.PackageNotFoundError:
        path = None
    if path is None or not path.is_dir():
        raise CannotRun("no checkout: the running kit was not installed from one")
    if shutil.which("uv") is None:
        raise CannotRun("no uv on PATH")
    return path


def _source(dist: metadata.Distribution) -> Path | None:
    text = dist.read_text("direct_url.json")
    found: dict[str, object] = json.loads(text) if text else {}
    url = urlparse(str(found.get("url", "")))
    return Path(unquote(url.path)).resolve() if url.scheme == "file" else None


def _pass(checkout: Path, folder: Path, switch: bool, in_loop: bool) -> str | None:
    """The pass; in the loop, the tag a child is to prove, which the loop's own process never does (spec 367)."""
    running = declared_version()
    tags = _tags(checkout)
    tag = _newest(tags, folder, running)
    if tag is None:
        result, line = "none", f"v{running} is the newest"
    elif not _proved(folder / tag):
        if in_loop:
            return tag
        result, line = _prove(checkout, folder / tag, tag)
        # The loop's next tick switches it, not an hour on (spec 367).
        if result == "proved":
            then = time.time() - PASS_SECONDS
            os.utime(folder / "stamp", (then, then))
    elif switch and f"v{running}" not in tags:
        result, line = "waiting", f"{tag} proved; no v{running} on origin to put back"
    elif switch and not _busy():
        waits = _trial(folder, tag)
        if waits is None:
            _switch(checkout, folder, running, tag)
            return None
        result, line = "waiting", f"{tag} proved; {waits}"
    else:
        result, line = "waiting", f"{tag} proved; the loop switches it"
    _say(folder, running, tag, result, line)
    return None


def _put_back(checkout: Path, folder: Path) -> None:
    """Spec 314: when the last switch or put-back in log.jsonl is the switch to the running release, the release it came from
    installed again from the tree the switch left (standing at its tag with no local changes) with the carried plug-ins, and
    the running release rejected; logged `put-back` from and to as back.sh logs it, so a second --back finds none."""
    running = f"v{declared_version()}"
    path = folder / "log.jsonl"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    moves = [e for e in _entries(text) if e.get("result") in ("switched", "put-back")]
    last = moves[-1] if moves else {}
    old = f"v{last.get('from')}"
    tree = folder / old / "tree"
    switched = (last.get("result"), last.get("to")) == ("switched", running)
    if not switched or not tree.is_dir():
        raise CannotRun(
            f"nothing to put back: no tree of a release this box switched to {running} from"
        )
    try:
        _worktree(tree, folder / old, old, f"the tree of {old}")
    except NotYet as why:
        raise CannotRun(f"put back refused: {why}") from why
    failed = _install(tree, _carried(checkout))
    if failed is not None:
        raise CannotRun(f"put back failed: {failed}")
    _reject(folder, running)
    _board()
    line = f"{old} put back and {running} rejected; restart the loop to run it: systemctl --user restart rudnik.service"
    _say(folder, str(last["from"]), running, "put-back", line)


def _entries(text: str) -> list[dict[str, object]]:
    """log.jsonl's entries; a line that is not a JSON object (an append cut short) is skipped."""
    found: list[dict[str, object]] = []
    for line in text.splitlines():
        try:
            entry: object = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            found.append({str(key): value for key, value in entry.items()})
    return found


def _say(folder: Path, running: str, tag: str | None, result: str, line: str) -> None:
    """The pass's line printed and its result appended to log.jsonl, on a line of its own after an append cut short."""
    print(f"update: {line}")
    entry = {"at": datetime.now(UTC).isoformat(), "from": running, "to": tag}
    with open(folder / "log.jsonl", "ab+") as log:
        _ = log.seek(max(log.seek(0, os.SEEK_END) - 1, 0))
        fresh = log.read(1) in (b"", b"\n")
        text = ("" if fresh else "\n") + json.dumps({**entry, "result": result}) + "\n"
        _ = log.write(text.encode("utf-8"))


def _tags(checkout: Path) -> set[str]:
    """Every release tag on origin."""
    try:
        listed = _git(checkout, "ls-remote", "--tags", "origin").stdout
    except NotYet as why:
        raise CannotRun(f"origin unreachable: {why}") from why
    refs = (
        line.partition("\t")[2].removeprefix("refs/tags/")
        for line in listed.splitlines()
    )
    return {ref for ref in refs if RELEASE.fullmatch(ref)}


def _newest(tags: set[str], folder: Path, running: str) -> str | None:
    """The highest origin tag above the running version that was never rejected."""
    floor = RELEASE.match(f"v{running}")
    if floor is None:
        raise CannotRun(f"cannot read the running version {running!r}")
    path = folder / "rejected"
    rejected = path.read_text(encoding="utf-8").split() if path.exists() else []
    above = {
        tuple(map(int, found.groups())): tag
        for tag in tags
        if (found := RELEASE.fullmatch(tag))
        and tag not in rejected
        and tuple(map(int, found.groups())) > tuple(map(int, floor.groups()))
    }
    return above[max(above)] if above else None


def _prove(checkout: Path, home: Path, tag: str) -> tuple[str, str]:
    """Check tag out beside the running kit, install it with the carried plug-ins into a venv, run its doctor and then its
    own tests (spec 341)."""
    tree, venv = home / "tree", home / "venv"
    install = ["uv", "pip", "install", "--python", str(venv), str(tree)]
    try:
        install += [str(tree / path) for path in _carried(checkout)]
        _worktree(checkout, home, tag)
        _ = _run(["uv", "venv", str(venv)], INSTALL_SECONDS, step=True)
        _ = _run(install, INSTALL_SECONDS, step=True)
        done = _seats_out(
            _run([str(venv / "bin" / "rudnik"), "doctor"], DOCTOR_SECONDS)
        )
        red = _last(done) if done.returncode != 0 else _tests(home)
    except NotYet as why:
        return "not-yet", f"{tag} not yet: {why}"
    if red is not None:
        _reject(home.parent, tag)
        return "rejected", f"{tag} rejected: {red}"
    _ = (home / "proved").write_text(PROOF, encoding="utf-8")
    notes = "".join(f"\n  {note}" for note in _notes(tree, tag))
    return "proved", f"{tag} proved; the loop switches it{notes}"


def _proved(home: Path) -> bool:
    """Spec 341: home/proved says its release's own tests passed; a doctor-only marker from before does not."""
    path = home / "proved"
    return (
        path.is_file() and path.read_text(encoding="utf-8", errors="replace") == PROOF
    )


def _tests(home: Path) -> str | None:
    """Spec 341: the release's own tests, as the gate runs a project's: the tree cloned whole to home/check, the `setup`
    its .rudnik.toml names (if any) run there in a setup sandbox (network on) into home/deps, then its `check` in a gate
    sandbox (network off), output in home/tests.log, a red check run once more as a busy box's timing can fail it; None
    when a run exits 0, else why the release is red. A tree whose .rudnik.toml does not parse or names no check is red; a
    failed setup, a check past TESTS_SECONDS or silent, and a sandbox that cannot run are no verdict."""
    tree, check, log = home / "tree", home / "check", home / "tests.log"
    path = tree / project.SETTINGS
    try:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        table = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return f"its {project.SETTINGS} names no check"
    line, setup = table.get("check"), table.get("setup") or ""
    if not isinstance(line, str) or not line or not isinstance(setup, str):
        return f"its {project.SETTINGS} names no check"
    _ = _git(tree, "clone", "-q", "--no-local", str(tree), str(check))
    deps = home / "deps" if setup else None
    try:
        if deps is not None:
            deps.mkdir()
            ran = sandbox.run(
                ["sh", "-c", setup],
                check,
                "setup",
                timeout=INSTALL_SECONDS,
                log=log,
                deps=deps,
            )
            if ran != 0:
                raise NotYet(f"its setup failed: {_logged(log)}")
        code = 1
        for _ in range(CHECKS):
            code = sandbox.run(
                ["sh", "-c", line],
                check,
                "gate",
                timeout=TESTS_SECONDS,
                log=log,
                deps=deps,
            )
            if code == 0 or code in (sandbox.TIMED_OUT, sandbox.HUNG):
                break
    except (cli.Refused, sandbox.Cannot) as why:
        raise NotYet(f"its tests cannot run: {cli.one_line(str(why))}") from why
    if code in (sandbox.TIMED_OUT, sandbox.HUNG):
        raise NotYet(f"its tests ran past {TESTS_SECONDS} s or went silent")
    return None if code == 0 else f"its tests failed: {_logged(log)}"


def _logged(log: Path) -> str:
    lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    return lines[-1].strip() if lines else "(no output)"


def _notes(tree: Path, tag: str) -> list[str]:
    """The tag's CHANGELOG.md section: the lines under `## <version>` (which may go on, as ` — <date>`) up to the next
    `## ` heading, blank lines dropped; none with no CHANGELOG.md or no section for that version."""
    path = tree / "CHANGELOG.md"
    lines = (
        path.read_text(encoding="utf-8", errors="replace").splitlines()
        if path.is_file()
        else []
    )
    heading = re.compile(rf"## {re.escape(tag.removeprefix('v'))}(\s|$)")
    notes: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            if inside:
                break
            inside = heading.match(line) is not None
        elif inside and line.strip():
            notes.append(line)
    return notes


def _worktree(
    checkout: Path, home: Path, tag: str, what: str = "the running kit's checkout"
) -> None:
    """Origin's tag checked out afresh as a worktree at home/tree; the tree the running kit was installed from (a release the
    loop switched to), or the tree --back puts back, named what, is only read, never changed or deleted, and must stand at
    the tag with no local changes."""
    if checkout.is_relative_to(home):
        _ = _git(checkout, "fetch", "--no-tags", "origin", f"refs/tags/{tag}")
        at = _git(checkout, "rev-parse", "HEAD^{commit}", "FETCH_HEAD^{commit}")
        if checkout != home / "tree" or len(set(at.stdout.split())) != 1:
            raise NotYet(f"{what} {checkout} is not {tag}")
        # The flags override any status.showUntrackedFiles or status.ignoreSubmodules in the user's git config.
        status = ["--porcelain", "--untracked-files=normal", "--ignore-submodules=none"]
        if _git(checkout, "status", *status).stdout.strip():
            raise NotYet(f"{what} {checkout} has local changes")
        return
    shutil.rmtree(home, ignore_errors=True)
    _ = _git(checkout, "worktree", "prune")
    _ = _git(checkout, "fetch", "--no-tags", "origin", f"refs/tags/{tag}")
    _ = _git(checkout, "worktree", "add", "--detach", str(home / "tree"), "FETCH_HEAD")


def _reject(folder: Path, tag: str) -> None:
    with open(folder / "rejected", "a", encoding="utf-8") as rejected:
        _ = rejected.write(tag + "\n")


def _busy() -> bool:
    """Whether any feature of any project on this box has a child in its status."""
    return any(
        "child" in each.status
        for name in project.projects()
        for each in feature.features(name)
    )


def _trial(folder: Path, tag: str) -> str | None:
    """Spec 273: None when this box may switch to tag now, else why it waits. It may when `rudnik update --one` made it the
    trial box, when the board shows no other live box, when another live box has been seen running tag clean on every card
    for TRIAL_SECONDS, or when this home's live card sorts first and no other live box runs tag. An unread board waits."""
    read = None if (folder / ONE).exists() else _cards()
    if read is None:
        return None
    cards, mine, unread = read
    if unread:
        return f"waits for the board of {unread[0]}, which cannot be read"
    now, version = time.time(), tag.removeprefix("v")
    boxes: dict[str, list[conf.Table]] = {}
    for c in cards:
        if c.get("silent") is False:
            boxes.setdefault(f"{c.get('box')}-{c.get('id')}", []).append(c)
    here = boxes.pop(mine, None)
    seen = _seen(folder / SEEN, boxes, now)
    trying = sorted(name for name in seen if seen[name][0] == version)
    for name in trying:
        since = seen[name][1]
        if isinstance(since, float) and now - since >= TRIAL_SECONDS:
            return None
    if trying:
        return f"waits for {trying[0]} to run it {TRIAL_SECONDS // 60} minutes clean"
    first = min([*boxes, *([mine] if here else [])], default=mine)
    return None if first == mine else f"waits for {first} to try it first"


def _seen(
    path: Path, boxes: dict[str, list[conf.Table]], now: float
) -> dict[str, list[object]]:
    """This box's record of each other live box, brought up to this pass and written back."""
    old: dict[str, list[object]] = (
        json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    )
    seen = {name: _sight(old.get(name), held, now) for name, held in boxes.items()}
    conf.write_atomic(path, json.dumps(seen) + "\n")
    return seen


def _sight(
    old: list[object] | None, held: list[conf.Table], now: float
) -> list[object]:
    """[kit, since]: the kit every live card of one box shows (None when they differ), and since when this box has seen all
    of them clean on that kit at each pass; None while one is not. Unclean at a pass starts the hour again."""
    kit = held[0].get("kit")
    kit = kit if all(c.get("kit") == kit for c in held) else None
    if not all(_clean(c) for c in held):
        return [kit, None]
    if old is not None and old[0] == kit and isinstance(old[1], float):
        return old
    return [kit, now]


def _clean(card: conf.Table) -> bool:
    """A passing doctor on the card and no feature on it stopped."""
    doctor = card.get("doctor")
    stopped = [f for f in _tables(card.get("features")) if f.get("stopped")]
    return conf.is_table(doctor) and doctor.get("miss") is None and not stopped


def _cards() -> tuple[list[conf.Table], str, list[str]] | None:
    """Every card on the board of each project here, this home's card name and the projects whose board could not be read;
    None without the board plug-in, as its installed `board` tick tells, not a module some earlier import left loaded."""
    found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "board"]
    if not found:
        return None
    rudnik_board = found[0].load()
    cards: list[conf.Table] = []
    unread: list[str] = []
    for name in project.projects():
        try:
            cards += _tables(rudnik_board.entry(name)["boxes"])
        except rudnik_board.READ_FAULTS:
            unread.append(name)
    return cards, rudnik_board.card_name(), unread


def _tables(item: object) -> list[conf.Table]:
    listed: list[object] = list(item) if isinstance(item, list) else []  # pyright: ignore[reportUnknownArgumentType]
    return [each for each in listed if conf.is_table(each)]


def _switch(checkout: Path, folder: Path, running: str, tag: str) -> None:
    """The proved tag installed and run in this process's place; when that fails, the running release put back from its
    tag, and the loop process ended when the put-back fails too."""
    old, carried = f"v{running}", _carried(checkout)
    try:
        _worktree(checkout, folder / old, old)
    except NotYet as why:
        return _say(folder, running, tag, "not-yet", f"{tag} not yet: {why}")
    outcome = _restart(folder, running, tag, carried)
    if outcome is None:
        return None
    failed = _install(folder / old / "tree", carried)
    _say(folder, running, tag, *outcome)
    if failed is None:
        return _board()
    print(f"update: put back failed: {failed}; the loop stops")
    _flush()
    os._exit(1)


def _restart(
    folder: Path, running: str, tag: str, carried: list[Path]
) -> tuple[str, str] | None:
    """The switch to tag: the installed rudnik run in this process's place (os.execv does not return), else the result to
    put back on."""
    failed = _install(folder / tag / "tree", carried)
    if failed is not None:
        return "not-yet", f"{tag} not yet: install failed: {failed}"
    rudnik = _installed()
    try:
        done = _seats_out(_run([str(rudnik), "doctor"], DOCTOR_SECONDS))
    except NotYet as why:
        return "not-yet", f"{tag} not yet: {why}"
    if done.returncode != 0:
        _reject(folder, tag)
        return "rejected", f"{tag} rejected: {_last(done)}"
    _say(folder, running, tag, "switched", f"v{running} -> {tag}")
    # The trial is spent: the next release waits for the board again (spec 273).
    (folder / ONE).unlink(missing_ok=True)
    _back(folder, running, tag, carried)
    restarts = _restarts()
    if restarts is not None:
        watch = {"to": tag, "at": time.time(), "restarts": restarts}
        conf.write_atomic(folder / WATCH, json.dumps(watch))
    _board()
    _flush()
    try:
        os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
    except OSError as err:
        (folder / BACK).unlink(missing_ok=True)
        (folder / WATCH).unlink(missing_ok=True)
        return "not-yet", f"{tag} not yet: restart failed: {err.strerror}"


def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
    """Spec 275: <state>/update/back.sh, the put-back rudnik-back.service runs when the kit switched to cannot start. It
    installs the running release from its tree with this process's PATH and uv folders, restarts a running board within
    BOARD_SECONDS (spec 316), rejects tag, logs `put-back` and deletes itself; the switched kit's first loop tick deletes
    it unrun."""
    old, script = f"v{running}", folder / BACK
    env = "".join(
        f"export {name}={shlex.quote(os.environ[name])}\n"
        for name in CARRIED_ENV
        if os.environ.get(name)
    )
    entry = json.dumps({"at": "%s", "from": running, "to": tag, "result": "put-back"})
    text = (
        f"#!/bin/sh\n# rudnik-back.service (spec 275): {tag} could not start; {old} back.\nset -e\n{env}"
        f"{shlex.join(_install_argv(folder / old / 'tree', carried))}\n"
        f"{shlex.join(['timeout', str(BOARD_SECONDS), *_board_argv()])} || true\n"
        f"echo {tag} >> {shlex.quote(str(folder / 'rejected'))}\n"
        f'printf {shlex.quote(entry + chr(10))} "$(date -u +%Y-%m-%dT%H:%M:%S+00:00)" >> {shlex.quote(str(folder / "log.jsonl"))}\n'
        f"rm -f -- {shlex.quote(str(script))}\n"
    )
    conf.write_atomic(script, text)


def _watch() -> None:
    """Spec 342: the loop's fault check. A switched kit whose loop unit systemd has restarted FAULTS times or more since the
    switch (rudnik.service's NRestarts past the count watch.json took then), within WATCH_SECONDS of it, is put back as
    `rudnik update --back` puts it back, and the loop process then runs the release put back; when its os.execv fails, the
    loop ends (os._exit(1)) and systemd starts the installed kit, the one put back. A watch.json past that time, of another
    release or unreadable is deleted."""
    path = _folder() / WATCH
    if not path.is_file():
        return None
    try:
        watch = json.loads(path.read_text(encoding="utf-8"))
        to, at, restarts = str(watch["to"]), float(watch["at"]), int(watch["restarts"])
    except (ValueError, TypeError, KeyError, OverflowError):
        return path.unlink(missing_ok=True)
    if not 0 <= time.time() - at < WATCH_SECONDS or to != f"v{declared_version()}":
        return path.unlink(missing_ok=True)
    now = _restarts()
    if now is None or now - restarts < FAULTS:
        return None
    path.unlink(missing_ok=True)
    print(
        f"update: {to} faulted: rudnik.service restarted {now - restarts} times since the switch"
    )
    if _guarded(in_loop=False, back=True) == 0:
        rudnik = _installed()
        _flush()
        try:
            os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
        except OSError as err:
            # The kit put back is installed; the loop ends non-zero and systemd (Restart=on-failure) starts it.
            print(
                f"update: {to} put back; restart failed: {err.strerror}; the loop stops for systemd to start the kit put back"
            )
            _flush()
            os._exit(1)
    return None


def _restarts() -> int | None:
    """Spec 342: how many times systemd has restarted the loop's unit (its NRestarts); None when systemctl cannot tell."""
    argv = [
        "systemctl",
        "--user",
        "show",
        "-p",
        "NRestarts",
        "--value",
        UNITS["run"][0],
    ]
    try:
        done = _run(argv, BOARD_SECONDS)
    except NotYet:
        return None
    text = done.stdout.strip()
    return int(text) if done.returncode == 0 and text.isdecimal() else None


def _board_argv() -> list[str]:
    return ["systemctl", "--user", "try-restart", UNITS["board"][0]]


def _board() -> None:
    """Spec 316: a running rudnik-board.service restarted, so the board runs the kit just installed; a box with no such unit
    running, or no systemctl, is left as it is."""
    with suppress(NotYet):
        _ = _run(_board_argv(), BOARD_SECONDS)


def _install_argv(tree: Path, carried: list[Path]) -> list[str]:
    """`uv tool install` of tree with its carried plug-ins."""
    argv = ["uv", "tool", "install", "--force", str(tree)]
    for path in carried:
        argv += ["--with", str(tree / path)]
    return argv


def _install(tree: Path, carried: list[Path]) -> str | None:
    """`uv tool install` of tree with its carried plug-ins; None when it exits 0, else why it failed."""
    try:
        done = _run(_install_argv(tree, carried), SWITCH_SECONDS)
    except NotYet as why:
        return str(why)
    return None if done.returncode == 0 else _last(done)


def _installed() -> Path:
    """The rudnik `uv tool install` writes: in $UV_TOOL_BIN_DIR, else $XDG_BIN_HOME, else ~/.local/bin."""
    folder = os.environ.get("UV_TOOL_BIN_DIR") or os.environ.get("XDG_BIN_HOME")
    found = Path(folder) if folder else Path.home() / ".local" / "bin"
    return found.resolve() / "rudnik"


def _flush() -> None:
    _ = sys.stdout.flush()
    _ = sys.stderr.flush()


def _carried(checkout: Path) -> list[Path]:
    """The path inside the checkout of every installed plug-in (a distribution with a rudnik.* entry point) installed from it."""
    seen: set[str] = {"rudnik"}
    paths: list[Path] = []
    for dist in metadata.distributions():
        name = str(dist.metadata["Name"]).lower().replace("_", "-")
        plugin = any(entry.group.startswith("rudnik.") for entry in dist.entry_points)
        source = _source(dist) if plugin and name not in seen else None
        seen.add(name)
        if source is not None and source.is_relative_to(checkout):
            paths.append(source.relative_to(checkout))
    return paths


def _git(checkout: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Git in checkout; one that cannot run or fails is no verdict."""
    try:
        done = project.run(checkout, *args)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise NotYet(f"git {args[0]} in {checkout}: {err}") from err
    if done.returncode != 0:
        said = cli.one_line(done.stderr) or f"exit {done.returncode}"
        raise NotYet(f"git {args[0]} in {checkout}: {said}")
    return done


def _run(
    argv: list[str], seconds: int, step: bool = False
) -> subprocess.CompletedProcess[str]:
    """argv's run bounded to seconds; one that cannot start, runs past them or is a failed step is no verdict."""
    name = Path(argv[0]).name
    try:
        done = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as err:
        raise NotYet(f"{name} ran past {seconds} s") from err
    except OSError as err:
        raise NotYet(f"{name} cannot start: {err.strerror}") from err
    if step and done.returncode != 0:
        raise NotYet(f"{name} {argv[1]} failed: {_last(done)}")
    return done


def _seats_out(
    done: subprocess.CompletedProcess[str],
) -> subprocess.CompletedProcess[str]:
    """done, unless it is a red doctor whose every miss is a seat's (SEAT_MISSES, `seat-<name>`): that is no verdict."""
    misses = re.findall(r"^MISS (\S+):", done.stdout, re.MULTILINE)
    seats = [m for m in misses if m in SEAT_MISSES or m.startswith("seat-")]
    if done.returncode != 0 and misses and seats == misses:
        raise NotYet(f"its doctor misses only seats: {_last(done)}")
    return done


def _last(done: subprocess.CompletedProcess[str]) -> str:
    lines = done.stdout.strip().splitlines()
    return lines[-1] if lines else f"exit {done.returncode}"
