"""The gate judges a built branch: the project's check, run on the branch merged with main, with no network.

It writes nothing to the status: it runs beside the review, and their parent saves both results (spec 024).
"""

import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from collections.abc import Sequence
from importlib.metadata import EntryPoint
from pathlib import Path

from rudnik import build, cli, conf, detect, feature, project, review, sandbox

GIT_SECONDS = 120
TAIL_LINES = 40
LOG = "gate.log"
WAITING = ("wait - killed ", "wait - out-of-time ")  # a runner passes them on
SIGNAL_CODES = range(129, 160)  # a container client's 128+n: killed by signal n
CONFLICT = (
    "red Main moved and your branch no longer merges: merge host/main, resolve the conflict"
    " with one targeted change, run the tests, commit."
)
# Who writes the merge commit: the kit, whatever the host's git config says.
MERGE_IDENTITY = {
    "GIT_AUTHOR_NAME": "rudnik",
    "GIT_AUTHOR_EMAIL": "rudnik@localhost",
    "GIT_COMMITTER_NAME": "rudnik",
    "GIT_COMMITTER_EMAIL": "rudnik@localhost",
}

Record = dict[str, object]
# Spec 201: a red check names its units in FAILED, each with no whitespace and no control character.
FAILED, FAILED_BYTES, FAILED_UNITS = ".rudnik-failed", 64 * 1024, 100
UNIT = re.compile(r"[^\s\x00-\x1f\x7f-\x9f]{1,200}")
At = tuple[Path, Path, Path, Path]  # tree, deps, setup.log, gate.log
NAMED = ("flaky", "main_red")
KEEP_BYTES = (
    20 * 1024 * 1024
)  # what a run may leave to keep in all (spec 291): shots, never a build


def run(f: feature.Feature) -> tuple[str, Record]:
    """Judge f's branch merged with the project's main as it is now: one line and the record."""
    began = time.monotonic()
    main, head = _fetch_main(f), _head(f)
    record: Record | None = _green_before(f, main, head)
    if record is not None:
        line = "green"
    else:
        merge = _merge(f, main, head)
        line, named = (CONFLICT, {}) if merge is None else _judge(f, main, merge)
        line = _killed_twice(f, head, line)
        verdict = line.split()[2] if line.startswith(WAITING) else line.split()[0]
        record = {"main": main, "head": head, "merge": merge, "verdict": verdict}
        record |= named
    logged = {key: record[key] for key in ("verdict", *NAMED) if key in record}
    f.log("gate", seconds=round(time.monotonic() - began), **logged)
    return line, record


def _killed_twice(f: feature.Feature, head: str, line: str) -> str:
    """A kill of head when the status's gate record is a kill of head already: the kit's stop, else line as it is."""
    before = f.status.get("gated")
    if not line.startswith(WAITING[0]) or not conf.is_table(before):
        return line
    if (before.get("head"), before.get("verdict")) != (head, "killed"):
        return line
    return f"kit the check was killed twice in a row by signal {line.rsplit(maxsplit=1)[-1]}"


def _green_before(f: feature.Feature, main: str, head: str) -> Record | None:
    """The status's gate record when it is green on this very main and head, else None."""
    record = f.status.get("gated")
    if not conf.is_table(record):
        return None
    judged = (record.get("main"), record.get("head"))
    if record.get("verdict") != "green" or judged != (main, head):
        return None
    return dict(record)


def _fetch_main(f: feature.Feature) -> str:
    """Fetch the remote's main and make it f.repo's main; its commit."""
    project.fetch(f.project)
    main = project.git(f.project, "rev-parse", "--verify", "origin/main^{commit}")
    sha = _checked("rev-parse origin/main", main)
    pushed = project.git(
        f.project, "push", "-q", "--force", str(f.repo), f"{sha}:refs/heads/main"
    )
    _ = _checked("push main", pushed)
    return sha


def _head(f: feature.Feature) -> str:
    branch = f"refs/heads/{f.spec}^{{commit}}"
    return _checked(
        "rev-parse the branch", _git(f.repo, "rev-parse", "--verify", branch)
    )


def _merge(f: feature.Feature, main: str, head: str) -> str | None:
    """The merge of main and head as a commit on no branch, made in the object store alone; None on a conflict."""
    tree = _git(f.repo, "merge-tree", "--write-tree", "--no-messages", main, head)
    if tree.returncode == 1:
        return None
    oid = _checked("merge-tree", tree).split("\n", 1)[0]
    message = f"rudnik gate: {f.spec} merged with main"
    made = _git(
        f.repo,
        *("commit-tree", oid, "-p", main, "-p", head, "-m", message),
        identity=True,
    )
    return _checked("commit-tree", made)


def check(
    project_name: str,
    repo: Path,
    commit: str,
    base: str,
    folder: Path,
    only: Sequence[str] = (),
    command: str | None = None,
    keep: str = "",
) -> str:
    """The gate's line on commit of repo, cloned into folder/tree and set up into folder/deps, as the gate does; command,
    when given, runs in place of the project's check (spec 287), in the same sandbox; keep, when given, names a folder
    of the tree whose files the run made are copied to folder/keep before the tree goes (spec 291)."""
    state = conf.state_dir().resolve()
    home, tree = state / project_name, folder / "tree"
    if home.parent != state or not folder.resolve().is_relative_to(home):
        return f"cannot {folder} is not inside {home}"
    # A link among them would let the set-up empty, or the sandbox refuse, a folder outside home.
    at = (tree, folder / "deps", folder / "setup.log", folder / LOG)
    linked = [str(path) for path in at if path.is_symlink()]
    if linked:
        return f"cannot {', '.join(linked)} is a link, not inside {home}"
    if keep and (Path(keep).name != keep or keep in (".", "..")):
        return f"cannot keep {keep!r} is not one folder name"
    try:
        return _set_up_and_check(project_name, repo, base, commit, *at, only, command)
    finally:
        if keep:
            _kept(tree / keep, folder / keep)
        _remove(tree)


def _judge(f: feature.Feature, main: str, merge: str) -> tuple[str, Record]:
    """Set up a scratch clone at merge with the network, then run the check in it with none; or the one runner does."""
    runners = cli.plugins(cli.PLUGIN_RUNNERS)
    if len(runners) > 1:
        names = ", ".join(cli.package(entry) for entry in runners)
        return f"cannot two gate runners are installed: {names}", {}
    scratch = Path(tempfile.mkdtemp(prefix="gate-", dir=f.folder))
    try:
        if runners:
            return _run_by(runners[0], f, main, merge, scratch), {}
        at = (scratch / "tree", f.deps / "gate", f.work / "setup.log", f.work / LOG)
        return _run_named(f, main, merge, at)
    finally:
        _remove(scratch)


def _run_named(f: feature.Feature, main: str, merge: str, at: At) -> tuple[str, Record]:
    """The check on merge; its named red units run alone on a fresh merge, then the still red on main (spec 201)."""
    first = _set_up_and_check(f.project, f.repo, main, merge, *at)
    units = _failed(at[0]) if first.startswith("red") else []
    if not units:
        return first, {}
    line = _set_up_and_check(f.project, f.repo, main, merge, *at, units)
    if line == "green":
        return line, {"flaky": units}
    if not line.startswith("red"):
        return line, {}
    units = _failed(at[0]) or units
    line = _set_up_and_check(f.project, f.repo, main, main, *at, units)
    if not line.startswith(("red", "green")):
        return line, {}
    if line == "green" or not set(units) <= set(_failed(at[0])):  # main must name them
        return review.heard(f, first, units), {}
    return "green", {"main_red": units}


def _failed(tree: Path) -> list[str]:
    """The units a red check named in tree's FAILED, sorted; none when the file is not a small regular file of units."""
    try:
        fd = os.open(tree / FAILED, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return []
    with os.fdopen(fd, "rb") as file:
        regular = stat.S_ISREG(os.fstat(fd).st_mode)
        data = file.read(FAILED_BYTES + 1) if regular else b""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []
    # Lines end at \n alone; strip() takes the whitespace UNIT forbids (both are str.isspace), so one inside spoils the file.
    units = sorted({row.strip() for row in text.split("\n")} - {""})
    fits = len(data) <= FAILED_BYTES and len(units) <= FAILED_UNITS
    return units if fits and all(UNIT.fullmatch(unit) for unit in units) else []


def _run_by(
    entry: EntryPoint, f: feature.Feature, main: str, merge: str, scratch: Path
) -> str:
    """The runner's normalised line; one that gave no gate line, or a wait its check never gave, answers `raised`."""
    gave: list[str] = []  # a wait stands only as one of these: none is invented

    def checked(units: Sequence[str]) -> str:
        gave.append(check(f.project, f.repo, merge, main, scratch, units))
        return gave[-1]

    try:
        said = entry.load().run(f.project, f.spec, merge, main, checked)
        line = said.strip() if isinstance(said, str) else ""
        first = line.split(maxsplit=1)[0] if line else ""
        known = first in ("green", "red", "cannot") or line in map(str.strip, gave)
        if not known or (first == "green" != line):
            raise TypeError(f"not a gate line: {said!r}")
    except cli.PLUGIN_FAULTS as err:
        return f"raised runner {cli.package(entry)} {entry.name}: {cli.one_line(cli.fault(err))}"
    return line


def _clone(repo: Path, commit: str, tree: Path) -> None:
    """A clone of repo at commit that owns its objects: no hard link, no alternates."""
    _ = _checked(
        "clone",
        _git(
            None,
            "clone",
            "-q",
            "--no-local",
            "--no-hardlinks",
            "--no-checkout",
            str(repo),
            str(tree),
        ),
    )
    _ = _checked(
        "fetch the merge", _git(tree, "fetch", "-q", "--no-tags", "origin", commit)
    )
    _ = _checked("checkout the merge", _git(tree, "checkout", "-q", "--detach", commit))


def _set_up_and_check(
    project_name: str,
    repo: Path,
    base: str,
    commit: str,
    tree: Path,
    deps: Path,
    setup_log: Path,
    log: Path,
    only: Sequence[str] = (),
    command: str | None = None,
) -> str:
    """Clone repo at commit into tree, set it up into deps with the network, then run the check in it with none."""
    try:
        _remove(tree)
        _clone(repo, commit, tree)
        _remove(tree / FAILED)  # one the commit carries names no unit
        failed = build.install(project_name, tree, deps, setup_log)
        if failed is not None:
            return f"cannot setup failed: {failed}"
        env = {"RUDNIK_BASE": base, "RUDNIK_CHANGED": changed(repo, base, commit)}
        env |= {"RUDNIK_FAILED": FAILED}
        env |= {"RUDNIK_ONLY": " ".join(only)} if only else {}
        minutes = _minutes()
        start = log.stat().st_size if log.exists() else 0
        code = sandbox.run(
            ["sh", "-c", command or str(project.settings(project_name)["check"])],
            tree,
            "gate",
            timeout=minutes * 60,
            log=log,
            env=env,
            deps=deps,
            project=project_name,
        )
    except sandbox.Cannot as err:
        return f"cannot {cli.one_line(str(err))}"
    if code == 0:
        return "green"
    if code == sandbox.TIMED_OUT:
        return f"{WAITING[1]}the check ran past its {minutes:g} minutes"
    if code < 0 or code in SIGNAL_CODES:
        return f"{WAITING[0]}the check was killed by signal {-code if code < 0 else code - 128}"
    return red(log, start, code)


def changed(repo: Path, main: str, merge: str) -> str:
    """What landing merge changes on main: git's own `diff --name-only` lines, quoted as git quotes, sorted.

    Quoting is forced on (`-c core.quotePath=true`) regardless of the host's config: an environment
    variable cannot carry a byte that is not UTF-8, every line stays one ASCII line, and the same
    merge gives the same RUDNIK_CHANGED on every host.
    """
    listed = _git(
        repo,
        *("-c", "core.quotePath=true", "diff", "--name-only", "--no-renames"),
        *(main, merge),
    )
    lines = _checked("diff", listed, strip=False).splitlines()
    return "\n".join(sorted(line for line in lines if line))


def red(log: Path, start: int, code: int) -> str:
    """The red of a check that exited code: the last lines it appended to log past start, as they are."""
    with log.open("rb") as out:
        _ = out.seek(start)
        text = out.read().decode("utf-8", errors="replace")
    if not text:
        return f"red the check exited {code} with no output"
    return "red " + "\n".join(text.splitlines()[-TAIL_LINES:])


def _minutes() -> float:
    limits = conf.load().get("limits")
    table = limits.get("gate") if conf.is_table(limits) else None
    minutes = (
        table.get("minutes", detect.GATE_MINUTES)
        if conf.is_table(table)
        else detect.GATE_MINUTES
    )
    if not isinstance(minutes, int | float) or minutes <= 0:
        raise cli.Refused(
            f"{conf.mine_path()}: limits.gate.minutes is not a positive number"
        )
    return float(minutes)


def _kept(made: Path, to: Path) -> None:
    """to holds made's regular files alone, as the untrusted run left them: no link, nothing past KEEP_BYTES in all."""
    _remove(to)
    room = KEEP_BYTES
    for root, _, files in (
        os.walk(made) if made.is_dir() and not made.is_symlink() else []
    ):
        for path in (Path(root) / name for name in sorted(files)):
            size = path.lstat().st_size
            if path.is_symlink() or not path.is_file() or size > room:
                continue
            room -= size
            (to / path.relative_to(made)).parent.mkdir(parents=True, exist_ok=True)
            _ = shutil.copyfile(path, to / path.relative_to(made))


def _remove(scratch: Path) -> None:
    """Delete the scratch folder, a folder the check made read-only too, or a file; never following a link; none is no-op."""
    if scratch.is_symlink() or not scratch.is_dir():
        scratch.unlink(missing_ok=True)
        return
    for root, folders, _ in os.walk(scratch):
        for name in folders:
            path = Path(root) / name
            if not path.is_symlink():
                path.chmod(stat.S_IRWXU)
    scratch.chmod(stat.S_IRWXU)
    shutil.rmtree(scratch)


def _git(
    where: Path | None, *args: str, identity: bool = False
) -> subprocess.CompletedProcess[str]:
    """Git in where, a bare repository or a work tree, or anywhere when None."""
    at = [] if where is None else ["-C", str(where)]
    env = {**os.environ, **MERGE_IDENTITY} if identity else None
    return subprocess.run(
        ["git", *at, *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_SECONDS,
    )


def _checked(
    what: str, done: subprocess.CompletedProcess[str], *, strip: bool = True
) -> str:
    if done.returncode != 0:
        raise cli.Refused(f"git {what}: {cli.one_line(done.stderr.strip())}")
    return done.stdout.strip() if strip else done.stdout
