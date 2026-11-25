"""The order file on the remote's main is the state of every spec, and a push that lands is the claim."""

import os
import re
import secrets
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from rudnik import cli, conf

ORDER = "specs/ORDER.md"
ATTEMPTS = 5
GIT_TIMEOUT_SECONDS = 120
SPEC = re.compile(r"\d+-\S+")
NEXT = re.compile(r"next (\d+)")
HOLD = re.compile(r"hold(?: (.*))?")  # the project's hold line (spec 259)
CLAIM = re.compile(r"[0-9a-f]{8}")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
WORD = re.compile(r"\S+")
MOVED = ("(fetch first)", "(non-fast-forward)")
HELD = ("building", "stopped", "retry", "noted")
CR = "\r"
LANDED_WORDS = 2  # landed <sha>
HELD_WORDS = 3  # <box> <state> <claim>, then a stopped line's why or a retry's note
READY = (["ready"], ["ready", "freed"])  # a ready line's first words (spec 187)
FREES = 3  # a ready or building line carries `freed <n>`, and the beat's FREES-th free stops it (spec 187)


class Taken(Exception):
    """The spec is not ready: another box holds it, or it landed or was withdrawn."""


class Lost(Exception):
    """The line no longer carries the claim the caller holds."""


class Busy(cli.Refused):
    """Main moved under every one of the attempts to push."""


def claim() -> str:
    """A new id for one take of a spec: eight random hex characters."""
    return secrets.token_hex(4)


def _spec_words(line: str) -> tuple[str, list[str]] | None:
    """The spec and its words when the line has one of the order's shapes, else None."""
    name, *words = line.split(" ")
    bare = words[:-2] if words[-2:-1] == ["freed"] and words[-1].isdecimal() else words
    if not SPEC.fullmatch(name):
        return None
    if bare == ["ready"] or words == ["withdrawn"]:
        return name, words
    if len(words) == LANDED_WORDS and words[0] == "landed":
        return name, words
    if len(bare) == HELD_WORDS and bare[1] == "building":
        return name, words
    if len(words) >= HELD_WORDS and words[1] in HELD[1:]:
        return name, words
    return None


def moving(words: list[str]) -> bool:
    """A line's words, as `Order.specs` gives them: building, or a retry its holder has not applied yet (spec 164)."""
    return words[1:2] in (["building"], ["retry"], ["noted"])


def _body(line: str) -> tuple[str, str]:
    """A line without its carriage return, and that return ("" on a bare-newline line), so a change keeps the line's ending."""
    body = line.removesuffix(CR)
    return body, line[len(body) :]


def _decode(raw: bytes) -> str:
    """Git's bytes as text that encodes back to the very same bytes, non-UTF-8 and carriage returns included."""
    return raw.decode("utf-8", errors="surrogateescape")


def _encode(text: str) -> bytes:
    return text.encode("utf-8", errors="surrogateescape")


class Order:
    """The lines of the order file, changed in place; any line of no known shape is kept as it is."""

    def __init__(self, text: str) -> None:
        self.lines: list[str] = text.split("\n")

    def text(self) -> str:
        return "\n".join(self.lines)

    def specs(self) -> dict[str, list[str]]:
        found = (_spec_words(_body(line)[0]) for line in self.lines)
        return dict(filter(None, found))

    def held(self, spec: str) -> tuple[str, str, str] | None:
        """(box, state, claim) of a building, stopped or retried spec, else None."""
        words = self.specs().get(spec)
        if words is None or len(words) < HELD_WORDS or words[1] not in HELD:
            return None
        return words[0], words[1], words[2]

    def _set(self, spec: str, words: list[str]) -> None:
        for index, line in enumerate(self.lines):
            body, ending = _body(line)
            found = _spec_words(body)
            if found and found[0] == spec:
                self.lines[index] = " ".join([spec, *words]) + ending
                return
        raise KeyError(f"{spec} is not in {ORDER}")

    def _hold(self, spec: str, claim: str, *states: str) -> str:
        """The box holding spec under claim, in one of states; Lost when the line no longer carries the claim."""
        held = self.held(spec)
        if held is None or held[2] != claim:
            raise Lost(
                f"{spec} no longer carries claim {claim}: {self.specs().get(spec)}"
            )
        box, state, _ = held
        if state not in states:
            raise ValueError(
                f"{spec} is {state} under {claim}, not {' or '.join(states)}"
            )
        return box

    def take(self, spec: str, box: str, claim: str) -> None:
        if not WORD.fullmatch(box) or not CLAIM.fullmatch(claim):
            raise ValueError(
                f"a box is one word and a claim eight hex: {box!r} {claim!r}"
            )
        words = self.specs().get(spec)
        if words is None or words[:2] not in READY:
            raise Taken(f"{spec} is not ready: {words}")
        self._set(spec, [box, "building", claim, *words[1:]])

    def land(self, spec: str, sha: str, claim: str, *held: str) -> None:
        # A noted line under the claim is a note on its way (spec 245): the landing takes it.
        _ = self._hold(spec, claim, *(held or ("building", "noted")))
        self._set(spec, ["landed", sha])

    def reopen(self, spec: str, sha: str) -> None:
        """Spec's one line, landed at sha, back to ready just above the first ready line; Lost on anything else."""
        found = [_spec_words(_body(line)[0]) for line in self.lines]
        named = [at for at, words in enumerate(found) if words and words[0] == spec]
        if len(named) != 1 or found[named[0]] != (spec, ["landed", sha]):
            raise Lost(
                f"{spec} is not one line landed {sha}: {[found[at] for at in named]}"
            )
        at = named[0]
        ready = [up for up, w in enumerate(found[:at]) if w and w[1][:2] in READY]
        ending = _body(self.lines.pop(at))[1]
        self.lines.insert(ready[0] if ready else at, f"{spec} ready{ending}")

    def stop(self, spec: str, why: str, claim: str) -> None:
        box = self._hold(spec, claim, "building")
        self._set(spec, [box, "stopped", claim, *why.split()])

    def retry(self, spec: str, claim: str, note: str) -> None:
        box = self._hold(spec, claim, "stopped")
        self._set(spec, [box, "retry", claim, *note.split()])

    def note(self, spec: str, claim: str, words: str) -> None:
        """A note to a building line under claim (spec 245): it reads noted, with the words, until its holder reads it."""
        box = self._hold(spec, claim, "building")
        self._set(spec, [box, "noted", claim, *words.split()])

    def resume(self, spec: str, claim: str) -> None:
        box = self._hold(spec, claim, "stopped", "retry", "noted")
        self._set(spec, [box, "building", claim])

    def release(self, spec: str, claim: str) -> None:
        self._hold(spec, claim, *HELD)
        self._set(spec, ["ready"])

    def withdraw(self, spec: str) -> None:
        """Spec's line to `withdrawn` when it reads ready or stopped (spec 238); Taken on any other line."""
        words = self.specs().get(spec)
        if words is None or not (words[:2] in READY or words[1:2] == ["stopped"]):
            raise Taken(f"{spec} is neither ready nor stopped: {words}")
        self._set(spec, ["withdrawn"])

    def hold(self, why: str | None) -> None:
        """The project's one `hold <why>` line first, or none when why is None (spec 259): every box's take reads it."""
        ending = _body(self.lines[0])[1]
        self.lines = [line for line in self.lines if not HOLD.fullmatch(_body(line)[0])]
        if why is not None:
            self.lines.insert(0, f"hold {why}".rstrip() + ending)

    def holding(self) -> str | None:
        """The why of the project's hold line ("" for a bare `hold`), None when there is none."""
        found = (HOLD.fullmatch(_body(line)[0]) for line in self.lines)
        return next((held[1] or "" for held in found if held), None)

    def free(self, claims: set[str], counted: bool = False) -> dict[str, list[str]]:
        """Every moving line whose claim is in claims back to ready, counted as the beat frees (FREES); their old words."""
        freed = {s: w for s, w in self.specs().items() if moving(w) and w[2] in claims}
        for spec, words in freed.items():
            n = int(words[-1]) + 1 if words[1] == "building" and words[3:] else 1
            held = [words[0], "stopped", words[2]] if n >= FREES else ["ready"]
            self._set(spec, [*held, "freed", str(n)] if counted else ["ready"])
        return freed

    def add(self, slug: str) -> str:
        """Append `<n>-<slug> ready` with n from the next line, raise the counter and give the new spec."""
        if not SLUG.fullmatch(slug):
            raise ValueError(f"a slug is lowercase words joined by '-': {slug!r}")
        for index, line in enumerate(self.lines):
            body, ending = _body(line)
            counter = NEXT.fullmatch(body)
            if counter:
                number = int(counter.group(1))
                spec = f"{number:03d}-{slug}"
                self.lines[index : index + 1] = [
                    f"{spec} ready{ending}",
                    f"next {number + 1}{ending}",
                ]
                return spec
        raise ValueError(f"{ORDER} has no `next <n>` line")


def _git(
    repo: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None
) -> str:
    done = _run(repo, *args, env=env, stdin=stdin)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} in {repo}: {_decode(done.stderr).strip()}")
    return _decode(done.stdout).strip()


def _run(
    repo: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Git in bytes both ways: text mode would turn a file's CRLF into LF on the way in."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        input=None if stdin is None else _encode(stdin),
        env=env,
        capture_output=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )


def _identity(repo: Path, base: Mapping[str, str]) -> dict[str, str]:
    """base, with `rudnik` at `localhost` where neither it nor the repository names one."""
    env = dict(base)
    for key, default in (("name", "rudnik"), ("email", "rudnik@localhost")):
        if _run(repo, "config", "--get", f"user.{key}").returncode == 0:
            continue
        for role in ("AUTHOR", "COMMITTER"):
            env.setdefault(f"GIT_{role}_{key.upper()}", default)
    return env


def _reader(repo: Path, base: str) -> Callable[[str], str | None]:
    def read(path: str) -> str | None:
        done = _run(repo, "show", f"{base}:{path}")
        return _decode(done.stdout) if done.returncode == 0 else None

    return read


def _tree(repo: Path, base: str, files: dict[str, str]) -> str:
    """The tree of base with files written over it, built in a scratch index."""
    for path in files:
        if not path or "\0" in path:
            raise ValueError(f"git cannot hold the path {path!r}")
    blobs = [
        _git(repo, "hash-object", "-w", "--stdin", stdin=text)
        for text in files.values()
    ]
    entries = "".join(
        f"100644 {blob}\t{path}\0" for blob, path in zip(blobs, files, strict=True)
    )
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        _git(repo, "read-tree", base, env=env)
        _git(repo, "update-index", "-z", "--index-info", env=env, stdin=entries)
        return _git(repo, "write-tree", env=env)


def commit(
    repo: Path,
    make: Callable[[Callable[[str], str | None]], dict[str, str] | None],
    message: str,
    remote_env: Mapping[str, str] | None = None,
) -> str | None:
    """Push make's files on top of origin/main, making them again on each newer main; the pushed sha, or None for no change.

    remote_env is git's environment for the fetch and the push (this process's when None)."""
    remote = dict(os.environ if remote_env is None else remote_env)
    env = _identity(repo, remote)
    for _ in range(ATTEMPTS):
        with conf.locked(repo):  # the clone's lock, as project.fetch takes it
            _git(repo, "fetch", "-q", "origin", "main", env=remote)
        base = _git(repo, "rev-parse", "origin/main")
        files = make(_reader(repo, base))
        if files is None:
            return None
        tree = _tree(repo, base, files)
        sha = _git(repo, "commit-tree", tree, "-p", base, "-m", message, env=env)
        to = f"{sha}:refs/heads/main"
        with conf.locked(repo):  # a push moves origin/main in the clone too
            pushed = _run(repo, "push", "--porcelain", "origin", to, env=remote)
            if pushed.returncode == 0:
                _git(repo, "update-ref", "refs/remotes/origin/main", sha)
                return sha
        said = _decode(pushed.stdout)
        if not any(word in said for word in MOVED):
            words = (_decode(pushed.stderr) or said).strip()
            raise cli.Refused(f"git push from {repo}: {words}")
    raise Busy(f"main moved under each of {ATTEMPTS} pushes from {repo}")


def change(repo: Path, apply: Callable[[Order], object], message: str) -> bool:
    """Commit apply's change to the order file; False, with nothing pushed, when apply finds the spec taken or the claim lost."""

    def make(read: Callable[[str], str | None]) -> dict[str, str] | None:
        order = _order(read, repo)
        text = order.text()
        _ = apply(order)
        return None if order.text() == text else {ORDER: order.text()}

    try:
        commit(repo, make, message)
    except (Taken, Lost):
        return False
    return True


def _order(read: Callable[[str], str | None], repo: Path) -> Order:
    text = read(ORDER)
    if text is None:
        raise cli.Refused(f"origin/main in {repo} has no {ORDER}")
    return Order(text)


def read(repo: Path) -> Order:
    """The order at origin/main as last fetched."""
    return _order(_reader(repo, "origin/main"), repo)
