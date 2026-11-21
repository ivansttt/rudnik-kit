"""The tree given, set up and taken (spec 020), moved from build (spec 132), with the git it runs on the host."""

import os
import secrets
import shutil
import stat
import subprocess
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from rudnik import cli, feature, project, sandbox

SETUP_SECONDS = 900
BUNDLE_CAP_BYTES = 268435456  # 256 MiB
GIT_SECONDS = 120
TREE_GIT_SECONDS = 600
IN_BUNDLE = "in.bundle"
OUT_BUNDLE = "out.bundle"
# What a setup keeps of the deps folder: download caches, nothing run from them (spec 012).
CACHES = ("pip", "npm-cache")
# Run in the tree in a gate sandbox, the branch as $1: fetch what the host gave as host/*, and on the first round
# make the tree and check out the branch. Nothing is ever merged into the branch. The tree's config holds the kit's
# identity, so a builder's `git commit` works whatever the image holds (spec 56); set each round, for an older tree too.
GIVE_SCRIPT = (
    "set -e; "
    "if [ -e .git ]; then first=; else git init -q; first=1; fi; "
    "git config user.name rudnik; git config user.email rudnik@localhost; "
    "mkdir -p .git/info; "
    "grep -qxF .rudnik/ .git/info/exclude 2>/dev/null || echo .rudnik/ >> .git/info/exclude; "
    'git fetch -q --no-tags .rudnik/in.bundle "+refs/heads/*:refs/remotes/host/*"; '
    'if [ -n "$first" ]; then git checkout -q --no-track -B "$1" "host/$1"; fi'
)
# Run in the tree in a gate sandbox: the branch's commits since host/main, as .rudnik/out.bundle.
TAKE_SCRIPT = (
    "rm -f .rudnik/out.bundle; "
    'exec git bundle create -q .rudnik/out.bundle "refs/heads/$1" ^refs/remotes/host/main'
)


def give(f: feature.Feature) -> None:
    """Hand the feature's branch and the remote's main to the builder's tree as `.rudnik/in.bundle`."""
    project.fetch(f.project)
    main = "refs/remotes/origin/main:refs/heads/main"
    _host_git(
        "push", project.git(f.project, "push", "-q", "--force", str(f.repo), main)
    )
    bundle = f.work / IN_BUNDLE
    made = _repo_git(
        f, "bundle", "create", "-q", str(bundle), _branch(f), "refs/heads/main"
    )
    _host_git("bundle create", made)
    try:
        f.tree.mkdir(parents=True, exist_ok=True)
        _publish(f.tree / feature.HANDOFF, IN_BUNDLE, bundle.read_bytes())
    except OSError as err:
        raise cli.Refused(
            f"the tree of {f.spec} was handed no bundle: {err.strerror}"
        ) from err
    log = f.work / "give.log"
    start = _size(log)
    code = sandbox.run(
        ["sh", "-c", GIVE_SCRIPT, "sh", f.spec],
        f.tree,
        "gate",
        timeout=TREE_GIT_SECONDS,
        log=log,
    )
    if code != 0:
        raise cli.Refused(
            f"the tree of {f.spec} took no bundle (exit {code}): {_appended_last_line(log, start)}"
        )


def setup(f: feature.Feature, tree: Path, deps: Path) -> str | None:
    """Install f's project's dependencies into tree and deps, with the output in f's setup.log."""
    return install(f.project, tree, deps, f.work / "setup.log")


def install(project_name: str, tree: Path, deps: Path, log: Path) -> str | None:
    """Install the project's dependencies into tree and deps, whole; None on success, else one line why not."""
    _empty_but_caches(deps)
    line = _setup_line(project_name)
    if line is None:
        return None
    start = _size(log)
    code = sandbox.run(
        ["sh", "-c", line],
        tree,
        "setup",
        deps=deps,
        timeout=SETUP_SECONDS,
        log=log,
        project=project_name,
    )
    if code == 0:
        return None
    if code == sandbox.TIMED_OUT:
        return f"setup ran past {SETUP_SECONDS} s"
    return _appended_last_line(log, start) or f"setup exited {code} with no output"


def take(f: feature.Feature) -> str | None:
    """The branch's new head fetched from the tree's `.rudnik/out.bundle`, or None; a refused bundle is logged."""
    _ = sandbox.run(
        ["sh", "-c", TAKE_SCRIPT, "sh", f.spec],
        f.tree,
        "gate",
        timeout=TREE_GIT_SECONDS,
        log=f.work / "take-tree.log",
    )
    data = feature.handed(f, OUT_BUNDLE, BUNDLE_CAP_BYTES)
    if data is None:
        why = _not_handed(f.tree / feature.HANDOFF)
        if why is not None:
            _refused(f, why)
        return None
    bundle = f.work / OUT_BUNDLE
    _ = bundle.write_bytes(data)
    listed = _repo_git(f, "bundle", "list-heads", str(bundle), _branch(f))
    heads = listed.stdout.split()
    if listed.returncode != 0 or heads[1:] != [_branch(f)]:
        _refused(f, f"is no bundle of {_branch(f)}")
        return None
    old = _repo_git(f, "rev-parse", "--verify", "-q", _branch(f)).stdout.strip()
    if heads[0] == old:
        _refused(f, "holds no commit past the branch's head")
        return None
    fetched = _repo_git(
        f, "fetch", "-q", "--no-tags", str(bundle), f"{_branch(f)}:{_branch(f)}"
    )
    if fetched.returncode != 0:
        _refused(f, f"was not fetched: {_last_line(fetched.stderr)}")
        return None
    return heads[0]


def _branch(f: feature.Feature) -> str:
    return f"refs/heads/{f.spec}"


def _publish(handoff: Path, name: str, data: bytes) -> None:
    """Write data as handoff/name through handoff's descriptor, never through a link, replacing what was there."""
    with suppress(FileNotFoundError):
        if not stat.S_ISDIR(os.lstat(handoff).st_mode):
            os.unlink(handoff)
    with suppress(FileExistsError):
        os.mkdir(handoff)
    folder = os.open(handoff, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        temporary = f".{name}.{secrets.token_hex(6)}"
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o644,
            dir_fd=folder,
        )
        with os.fdopen(descriptor, "wb") as out:
            _ = out.write(data)
        os.rename(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        os.close(folder)


def _not_handed(handoff: Path) -> str | None:
    """Why out.bundle was not read, or None only when nothing is there; looked at without following a link."""
    try:
        mode = os.lstat(handoff).st_mode
    except FileNotFoundError:
        return None
    except OSError as err:
        return f"was not looked for: {feature.HANDOFF} could not be looked at: {err.strerror}"
    if not stat.S_ISDIR(mode):
        what = "a link" if stat.S_ISLNK(mode) else "not a folder"
        return f"was not looked for: {feature.HANDOFF} is {what}"
    try:
        folder = os.open(handoff, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as err:
        return f"was not looked for: {feature.HANDOFF} did not open: {err.strerror}"
    try:
        facts = os.stat(OUT_BUNDLE, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as err:
        return f"could not be looked at: {err.strerror}"
    finally:
        os.close(folder)
    if stat.S_ISLNK(facts.st_mode):
        return "is a link"
    if not stat.S_ISREG(facts.st_mode):
        return "is not a regular file"
    if facts.st_size > BUNDLE_CAP_BYTES:
        return f"is {facts.st_size} bytes, over the cap of {BUNDLE_CAP_BYTES}"
    return "changed while it was read"


def _refused(f: feature.Feature, why: str) -> None:
    at = datetime.now(UTC).isoformat(timespec="seconds")
    with (f.work / "take.log").open("a", encoding="utf-8") as out:
        _ = out.write(f"{at} {OUT_BUNDLE} refused: {cli.one_line(why)}\n")


def _empty_but_caches(deps: Path) -> None:
    """Delete everything in deps but its download caches, so a setup installs whole."""
    deps.mkdir(parents=True, exist_ok=True)
    for entry in os.scandir(deps):
        if entry.name in CACHES and entry.is_dir(follow_symlinks=False):
            continue
        if entry.is_dir(follow_symlinks=False):
            shutil.rmtree(entry.path)
        else:
            os.unlink(entry.path)


def _setup_line(project_name: str) -> str | None:
    line = project.settings(project_name).get("setup")
    if line is None or line == "":
        return None
    if not isinstance(line, str):
        raise cli.Refused(
            f'{project_name}: {project.SETTINGS} has a setup that is not "..."'
        )
    return line


def _size(log: Path) -> int:
    try:
        return log.stat().st_size
    except FileNotFoundError:
        return 0


def _appended_last_line(log: Path, start: int) -> str:
    """The last non-blank line written to log past start, or "" when none was."""
    with log.open("rb") as out:
        _ = out.seek(start)
        return _last_line(out.read().decode("utf-8", errors="replace"))


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _repo_git(f: feature.Feature, *args: str) -> subprocess.CompletedProcess[str]:
    """Git in the feature's bare repository, which only the host writes, run from its work folder.

    Git's paths and files are bytes: one that is not UTF-8 is read as U+FFFD, never raised on. Everything the host
    matches in the output (shas, ref names, digits, tabs, NULs, test-file markers) is ASCII.
    """
    return subprocess.run(
        ["git", "--git-dir", str(f.repo), *args],
        cwd=f.work,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        timeout=GIT_SECONDS,
    )


def _host_git(what: str, done: subprocess.CompletedProcess[str]) -> None:
    if done.returncode != 0:
        raise cli.Refused(f"git {what}: {done.stderr.strip()}")
