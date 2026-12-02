"""A feature is one folder and one status file: everything the kit writes for a spec a box has taken.

The loop, a step's child and the user's `retry` share one status file, so nobody writes a copy of it:
every change is made in `Feature.hold()`, under the feature's lock, on the file as it is at that moment.
"""

import json
import os
import re
import shutil
import socket
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from rudnik import cli, conf, ledger, project

# A spec name is one path segment: it can name no folder outside the feature's.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
HANDOFF = ".rudnik"
STATUS = "status.json"
LEDGER = "ledger.jsonl"
# The fields every ledger record carries, each a string.
COMMON = ("at", "box", "project", "spec", "kind")
# Names that are no file of a folder: handed() reads one entry of tree/.rudnik/, never the folder or its parent.
NOT_ENTRIES = ("", ".", "..")

Status = dict[str, object]


def _checked(spec: str) -> str:
    if not NAME.fullmatch(spec):
        raise cli.Refused(
            f"a spec name is one word of letters, digits, . _ -: {spec!r}"
        )
    return spec


def _object(loaded: object) -> Status:
    """A parsed JSON value that must be an object with string keys."""
    if not isinstance(loaded, dict):
        raise TypeError("not a JSON object")
    return {str(k): v for k, v in loaded.items()}


class Feature:
    def __init__(self, project_name: str, spec: str) -> None:
        self.project: str = project_name
        self.spec: str = _checked(spec)
        self.folder: Path = conf.state_dir() / project_name / "features" / spec
        self.repo: Path = self.folder / "repo"
        self.tree: Path = self.folder / "tree"
        self.work: Path = self.folder / "work"
        self.homes: Path = self.folder / "homes"
        self.deps: Path = self.folder / "deps"

    @property
    def status(self) -> Status:
        """The status as it is now on disk; a copy to read, never written back."""
        return _object(json.loads((self.work / STATUS).read_text(encoding="utf-8")))

    @contextmanager
    def hold(self) -> Iterator[Status]:
        """The one way to change the status: under the lock, on the file as it is; an exception writes nothing."""
        path = self.work / STATUS
        with conf.locked(path):
            status = self.status
            yield status
            conf.write_atomic(path, json.dumps(status, indent=2, sort_keys=True) + "\n")

    def log(self, kind: str, **fields: object) -> None:
        log(self.project, self.spec, kind, **fields)

    def remove(self) -> None:
        """The landing's last step; a stopped feature is never removed."""
        remove_folder(self.folder)


def remove_folder(folder: Path) -> None:
    """folder removed whole, its read-only folders (a Go module cache in a home) made writable first (spec 362)."""
    # os.walk enters the folder it starts at even when a link: a linked folder is left to rmtree, which refuses it
    if not folder.is_symlink():
        for root, folders, _ in os.walk(folder):
            for name in folders:
                if not (path := Path(root) / name).is_symlink():
                    path.chmod(stat.S_IRWXU)
    shutil.rmtree(folder)


def _ledger(project_name: str) -> Path:
    return conf.state_dir() / project_name / LEDGER


def log(project_name: str, spec: str, kind: str, **fields: object) -> None:
    """Append one record to the project's ledger in one write, after a newline when a crash tore the last line.

    A record off the ledger's contract raises ValueError and writes nothing."""
    ledger.check(kind, fields)
    common: dict[str, object] = {
        "at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "box": socket.gethostname(),
        "project": project_name,
        "spec": spec,
        "kind": kind,
        "v": ledger.V,
    }
    record = common | {k: v for k, v in fields.items() if k not in common}
    line = (json.dumps(record) + "\n").encode()
    path = _ledger(project_name)
    with conf.locked(path):
        descriptor = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            size = os.fstat(descriptor).st_size
            if size and os.pread(descriptor, 1, size - 1) != b"\n":
                line = b"\n" + line
            _ = os.write(descriptor, line)
        finally:
            os.close(descriptor)


def records(project_name: str) -> list[dict[str, object]]:
    """The ledger's records in order, a line that is not one skipped."""
    path = _ledger(project_name)
    if not path.exists():
        return []
    found: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = _object(json.loads(line))
        except (json.JSONDecodeError, TypeError):
            continue
        if all(isinstance(record.get(field), str) for field in COMMON):
            found.append(record)
    return found


def _git(project_name: str, *args: str) -> None:
    done = project.git(project_name, *args)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} for {project_name}: {done.stderr.strip()}")


def start(project_name: str, spec: str, sha: str, claim: str) -> Feature:
    """The feature's folder, its bare repository with the branch <spec> at sha, and its first status."""
    f = Feature(project_name, spec)
    f.folder.mkdir(parents=True)
    try:
        for folder in (f.work, f.homes, f.deps / "build", f.deps / "gate"):
            folder.mkdir(parents=True)
        _git(project_name, "init", "-q", "--bare", str(f.repo))
        _git(project_name, "push", "-q", str(f.repo), f"{sha}:refs/heads/{spec}")
        status: Status = {
            "step": "building",
            "round": 0,
            "base": sha,
            "claim": claim,
            "authors": [],
        }
        conf.write_atomic(
            f.work / STATUS, json.dumps(status, indent=2, sort_keys=True) + "\n"
        )
    except BaseException:
        shutil.rmtree(f.folder, ignore_errors=True)
        raise
    return f


def features(project_name: str) -> list[Feature]:
    """The features this box holds: every folder with a status."""
    root = conf.state_dir() / project_name / "features"
    if not root.is_dir():
        return []
    return [
        Feature(project_name, folder.name)
        for folder in sorted(root.iterdir())
        if NAME.fullmatch(folder.name) and _holds_status(folder)
    ]


def _holds_status(folder: Path) -> bool:
    """folder/work/status.json is a file; an entry that cannot be searched holds none (spec 363)."""
    try:
        return (folder / "work" / STATUS).is_file()
    except OSError:
        return False


def handed(f: Feature, name: str, cap: int) -> bytes | None:
    """A regular file of tree/.rudnik/ of at most cap bytes, never through a link; else None."""
    if name in NOT_ENTRIES or "/" in name or "\0" in name:
        return None
    try:
        handoff = os.open(
            f.tree / HANDOFF, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        )
    except OSError:
        return None
    try:
        descriptor = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=handoff
        )
    except OSError:
        return None
    finally:
        os.close(handoff)
    try:
        facts = os.fstat(descriptor)
        if not stat.S_ISREG(facts.st_mode) or facts.st_size > cap:
            return None
        data = os.read(descriptor, cap + 1)
    finally:
        os.close(descriptor)
    return data if len(data) <= cap else None
