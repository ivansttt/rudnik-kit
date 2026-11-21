"""The freeze (spec 121, spec 99's rule): a branch that changes a spec's locked test goes back before any model reviews
it. It judges what head holds against the lock commit on the remote, main's own later edits laid onto the lock's."""

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from rudnik import build, feature, project, role

LOCK = "refs/rudnik/lock/"
FROZEN = "LOCKED the spec's locked test was changed; put it back as the lock wrote it"
CONFLICT = "LOCKED main's later edit conflicts with the spec's locked test; the lock must be cut again"
# A path's kind by its mode, else ls-tree's type (a tree, a submodule's commit); "" for absent.
KINDS = {"100644": "file", "100755": "file", "120000": "link"}
BLOBS = set(
    KINDS.values()
)  # the kinds whose object is a blob, judged by its bytes alone
TRAILERS = "--format=%(trailers:key=Locked,valueonly)"
Entry = tuple[str, str]  # what lies at a path: its kind and object id
Run = subprocess.CompletedProcess[bytes]
Ask = Callable[..., role.Result]  # build.round's build call, its prompt and authors
MERGE_ERROR = 255  # git merge-file's exit on an error; below, its count of conflicts


def judge(
    project_name: str, spec: str, tree: Path, base: str, head: str
) -> tuple[list[str], list[str]]:
    """A blocking line per locked path head holds otherwise than the lock (and main's later edit) wrote it."""
    lock = _fetched_lock(project_name, spec, tree)
    if lock is None:
        return [], []
    descends = _out(project_name, tree, "merge-base", "--is-ancestor", lock, head)
    trailers = _out(project_name, tree, "log", "-1", TRAILERS, lock)
    if descends is None or trailers is None:
        return [], []
    paths = [each.strip() for each in trailers.splitlines() if each.strip()]
    commits = (head, lock, f"{lock}^", base)  # head, the lock, its parent, main
    said = [(path, _line(project_name, tree, commits, path)) for path in paths]
    return [f"{path} {line}" for path, line in said if line], []


def mended(f: feature.Feature, head: str | None, ask: Ask) -> str | None:
    """Spec 183: the build call asked once more to put back a FROZEN test; its head if no line blocks (CONFLICT too), else head."""
    base = str(f.status["base"])
    said = judge(f.project, f.spec, f.repo, base, head)[0] if head else []
    frozen = "\n".join(line for line in said if line.endswith(FROZEN))
    authors = tuple(build._words(f.status, "authors"))  # pyright: ignore[reportPrivateUsage]
    asked = ask(f"{f.spec}: {frozen}\nCommit.", authors=authors) if frozen else None
    new = build.take(f) if asked is not None and asked.state == "ok" else None
    return new if new and not judge(f.project, f.spec, f.repo, base, new)[0] else head


def _line(name: str, tree: Path, commits: tuple[str, ...], path: str) -> str | None:
    """FROZEN or CONFLICT for path; None when head holds it as the lock and main wrote it, or git cannot tell."""
    held, locked, ancestor, mains = [_entry(name, tree, each, path) for each in commits]
    if held is None or locked is None or ancestor is None or mains is None:
        return None  # git cannot tell
    if (
        held[1] == locked[1]
    ):  # by blob: a link whose target is the lock's text is the lock's
        return None
    if ancestor[1] == mains[1]:
        return FROZEN
    merged = _merged(name, tree, [locked, ancestor, mains])
    if merged is None or merged.returncode >= MERGE_ERROR:
        return None
    if merged.returncode != 0:
        return CONFLICT
    if held[0] not in BLOBS:
        return FROZEN  # a directory, a submodule or nothing in the file's place
    return None if _content(name, tree, held) in (None, merged.stdout) else FROZEN


def _fetched_lock(name: str, spec: str, tree: Path) -> str | None:
    """The remote's lock commit for spec, fetched into tree; None when it cannot be fetched or read."""
    url = _out(name, project.main(name), "config", "--get", "remote.origin.url")
    if not url:
        return None
    if _out(name, tree, "fetch", "-q", "--no-tags", url, LOCK + spec) is None:
        return None
    commit = _out(name, tree, "rev-parse", "-q", "--verify", "FETCH_HEAD^{commit}")
    return commit or None


def _entry(name: str, tree: Path, commit: str, path: str) -> Entry | None:
    """(kind, object id) at path: a blob's id judges it; the kind tells a blob from a tree, a submodule or nothing."""
    done = _git(name, tree, "ls-tree", "-z", commit, "--", path)
    if done is None or done.returncode != 0:
        return None
    entry = done.stdout.decode().partition("\0")[0]  # empty when absent: ("", "")
    mode, _, kind_and_id = entry.partition("\t")[0].partition(" ")
    kind, _, object_id = kind_and_id.partition(" ")
    return KINDS.get(mode, kind), object_id


def _content(name: str, tree: Path, entry: Entry) -> bytes | None:
    """A side's bytes for the merge: a file's or link's blob, empty for absent, a tree or a submodule."""
    kind, object_id = entry
    if kind not in BLOBS:
        return b""
    done = _git(name, tree, "cat-file", "blob", object_id)
    return done.stdout if done is not None and done.returncode == 0 else None


def _merged(name: str, tree: Path, sides: list[Entry]) -> Run | None:
    """`git merge-file -p` of the lock's side, their ancestor and main's; None when a side cannot be read."""
    texts = [_content(name, tree, each) for each in sides]
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / each for each in ("lock", "ancestor", "main")]
        for file, text in zip(files, texts, strict=True):
            if text is None:
                return None
            _ = file.write_bytes(text)
        return _git("", None, "merge-file", "-p", *[str(file) for file in files])


def _out(name: str, where: Path, *args: str) -> str | None:
    """Git's output in where, stripped; None when git fails or does not answer in time."""
    done = _git(name, where, *args)
    if done is None or done.returncode != 0:
        return None
    return done.stdout.decode().strip()


def _git(name: str, where: Path | None, *args: str) -> Run | None:
    """Git's bytes in where, in the project's environment (none named: inherited); None on its timeout."""
    try:
        return subprocess.run(
            ["git", *(["-C", str(where)] if where is not None else []), *args],
            env=project.env(name) if name else None,
            capture_output=True,
            check=False,
            timeout=project.GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return None
