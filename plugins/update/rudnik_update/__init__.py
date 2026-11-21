"""Prove the kit's newest origin release beside the running kit and record the verdict.

The loop's tick also switches the box to a proved release when it is idle, and puts the running release back when the
new one fails (spec 115).
"""

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from urllib.parse import unquote, urlparse

from rudnik import cli, conf, feature, project
from rudnik.verbs.version import declared_version

DOCTOR_SECONDS = 300
GIT_SECONDS = 120
INSTALL_SECONDS = 600
SWITCH_SECONDS = 300
PASS_SECONDS = 3600
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


class CannotRun(Exception):
    """The pass could not run: it prints why and exits 2, and logs nothing."""


class NotYet(Exception):
    """The proof gave no verdict: the next pass proves the tag again."""


def main(args: list[str]) -> int:
    if args:
        raise cli.Refused(f"update takes no arguments, got {' '.join(args)!r}")
    return _guarded(in_loop=False)


def tick(_project: str) -> None:
    """The loop's pass, one an hour at most however many projects tick it; only the loop process (`rudnik run`) switches."""
    stamp = _folder() / "stamp"
    if stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < PASS_SECONDS:
        return
    _ = _guarded(in_loop=True, switch=sys.argv[1:2] == ["run"])


def _guarded(in_loop: bool, switch: bool = False) -> int:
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
            _pass(checkout, folder, switch)
    except CannotRun as why:
        print(f"update: {why}")
        return cli.EXIT_REFUSED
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


def _pass(checkout: Path, folder: Path, switch: bool) -> None:
    running = declared_version()
    tags = _tags(checkout)
    tag = _newest(tags, folder, running)
    if tag is None:
        result, line = "none", f"v{running} is the newest"
    elif not (folder / tag / "proved").exists():
        result, line = _prove(checkout, folder / tag, tag)
    elif switch and f"v{running}" not in tags:
        result, line = "waiting", f"{tag} proved; no v{running} on origin to put back"
    elif switch and not _busy():
        _switch(checkout, folder, running, tag)
        return
    else:
        result, line = "waiting", f"{tag} proved; the loop switches it"
    _say(folder, running, tag, result, line)


def _say(folder: Path, running: str, tag: str | None, result: str, line: str) -> None:
    """The pass's line printed and its result appended to log.jsonl."""
    print(f"update: {line}")
    entry = {"at": datetime.now(UTC).isoformat(), "from": running, "to": tag}
    with open(folder / "log.jsonl", "a", encoding="utf-8") as log:
        _ = log.write(json.dumps({**entry, "result": result}) + "\n")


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
    """Check tag out beside the running kit, install it with the carried plug-ins into a venv and run its doctor."""
    tree, venv = home / "tree", home / "venv"
    install = ["uv", "pip", "install", "--python", str(venv), str(tree)]
    try:
        install += [str(tree / path) for path in _carried(checkout)]
        _worktree(checkout, home, tag)
        _ = _run(["uv", "venv", str(venv)], INSTALL_SECONDS, step=True)
        _ = _run(install, INSTALL_SECONDS, step=True)
        done = _run([str(venv / "bin" / "rudnik"), "doctor"], DOCTOR_SECONDS)
    except NotYet as why:
        return "not-yet", f"{tag} not yet: {why}"
    if done.returncode != 0:
        _reject(home.parent, tag)
        return "rejected", f"{tag} rejected: {_last(done)}"
    (home / "proved").touch()
    notes = "".join(f"\n  {note}" for note in _notes(tree, tag))
    return "proved", f"{tag} proved; the loop switches it{notes}"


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


def _worktree(checkout: Path, home: Path, tag: str) -> None:
    """Origin's tag checked out afresh as a worktree at home/tree; the tree the running kit was installed from (a release the
    loop switched to) is only read, never changed or deleted, and must stand at the tag with no local changes."""
    if checkout.is_relative_to(home):
        _ = _git(checkout, "fetch", "--no-tags", "origin", f"refs/tags/{tag}")
        at = _git(checkout, "rev-parse", "HEAD^{commit}", "FETCH_HEAD^{commit}")
        if checkout != home / "tree" or len(set(at.stdout.split())) != 1:
            raise NotYet(f"the running kit's checkout {checkout} is not {tag}")
        # The flags override any status.showUntrackedFiles or status.ignoreSubmodules in the user's git config.
        status = ["--porcelain", "--untracked-files=normal", "--ignore-submodules=none"]
        if _git(checkout, "status", *status).stdout.strip():
            raise NotYet(f"the running kit's checkout {checkout} has local changes")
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
        return None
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
        done = _run([str(rudnik), "doctor"], DOCTOR_SECONDS)
    except NotYet as why:
        return "not-yet", f"{tag} not yet: {why}"
    if done.returncode != 0:
        _reject(folder, tag)
        return "rejected", f"{tag} rejected: {_last(done)}"
    _say(folder, running, tag, "switched", f"v{running} -> {tag}")
    _flush()
    try:
        os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
    except OSError as err:
        return "not-yet", f"{tag} not yet: restart failed: {err.strerror}"


def _install(tree: Path, carried: list[Path]) -> str | None:
    """`uv tool install` of tree with its carried plug-ins; None when it exits 0, else why it failed."""
    argv = ["uv", "tool", "install", "--force", str(tree)]
    for path in carried:
        argv += ["--with", str(tree / path)]
    try:
        done = _run(argv, SWITCH_SECONDS)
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
    return _run(["git", "-C", str(checkout), *args], GIT_SECONDS, step=True)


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


def _last(done: subprocess.CompletedProcess[str]) -> str:
    lines = done.stdout.strip().splitlines()
    return lines[-1] if lines else f"exit {done.returncode}"
