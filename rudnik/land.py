"""A green, reviewed branch lands on the remote's `main` as fetched, in one commit with its order line (spec 025).

No lock and no queue: the landing commit's first parent is the `main` whose order line was checked, so a `main`
that moved in between refuses the push.
"""

import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from rudnik import cli, conf, feature, gate, order, project
from rudnik.ledger import CAPS

GIT_SECONDS = 120
IDENTITY = gate.MERGE_IDENTITY
SHORT = 12
# One `git log -z` record: hash, parents and subject are one line each (git folds a subject to one), then the
# Branch-Commit trailers as git reads them on one line (\x01 between them), then the trailer block as written, last.
# Git trims and unfolds the values it reads, so only the block as written shows a space or a continuation line.
TRAILER_SEPARATOR = "\x01"
FOUND_FORMAT = (
    "%H%n%P%n%s%n%(trailers:key=Branch-Commit,unfold,separator=%x01)%n%(trailers)"
)
FOUND_FIELDS = 5
# A trailer line that starts with one of these continues the trailer above it.
CONTINUATION = (" ", "\t")
# What git push says when the remote's main is not the main the lease names, or not an ancestor.
MOVED = (*order.MOVED, "(stale info)")
LANDING, LEASE_HOURS = "refs/rudnik/landing", 3  # a lease this old reads free (186)
# A model review's BUG or BLOAT (review._brief) may be left to a spec; a judge's line, SECURITY or DATA-LOSS never is.
LEAVES, SEVERE = re.compile(r"findings \S+ (BUG|BLOAT) "), (" SECURITY ", " DATA-LOSS ")
# Where a left finding points (review._brief): `<file>:<line>`, or `<file>` alone when its line is null.
PLACES = re.compile(r"(\S+?)(?::\d+)? (?:BUG|BLOAT|NOTE) ")
LEFT_BY = "none: the findings it left are a spec"  # the landing's Reviewed-By
LEFT = """# {spec}'s review, after it landed

## What
{spec} landed on its last round with a green gate, after the planner's note; its review still named these findings.
Fix each, and every case of its flaw:

{left}

## Acceptance
- [ ] Each finding above is gone, shown by a test that fails on main before the fix.

## Files
{files}
"""
At = tuple[str, dict[str, str], str, str]  # url, env, main and the landing ref read


def land(f: feature.Feature) -> str:
    """Walk f to the remote's main; one line: `landed <commit>`, or `moved`, `lost`, `wait - remote`, `cannot-land` <why>.

    A git step that fails or never answers, wherever it is, is `wait - remote` (186)."""
    try:
        return _land(f)
    except (cli.Refused, subprocess.TimeoutExpired) as err:
        return f"wait - remote {cli.one_line(str(err))}"


def _land(f: feature.Feature) -> str:
    project.fetch(f.project)
    main = _out(
        project.main(f.project), "rev-parse", "--verify", "origin/main^{commit}"
    )
    url = project.git(f.project, "remote", "get-url", "origin").stdout.strip()
    seen, held = _read(f, url, env := project.env(f.project, url))
    head = _out(f.repo, "rev-parse", "--verify", f"refs/heads/{f.spec}^{{commit}}")
    if (found := _found_again(f, main, head)) is not None:
        return _done(f, found)
    at, status = (url, env, main, seen), f.status
    stale = held or _not_judged(status, main, head)
    if stale is not None:
        return held or _turn(f, at, f"moved {stale}")
    family = _table(status.get("reviewed")).get("family")
    if family in _words(status.get("authors")):
        with f.hold() as gone:
            _ = gone.pop("reviewed", None)
        return _turn(f, at, f"moved the reviewer's family {family} wrote {head}")
    try:
        commit = _commit(f, status, main, head)
    except order.Lost as err:
        return _turn(f, at, f"lost {cli.one_line(str(err))}")
    return _push(f, at, commit, head) or _done(f, commit)


def _read(f: feature.Feature, url: str, env: dict[str, str]) -> tuple[str, str | None]:
    """The landing ref's commit ("" when none) and the wait on another's live `lease <spec>` there, else None."""
    if not _out(f.repo, "ls-remote", url, LANDING, env=env):
        return "", None
    _ = _out(f.repo, "fetch", "-q", url, LANDING, env=env)
    sha, when, *words = _out(f.repo, "log", "--format=%H %ct %s", "FETCH_HEAD").split()
    until = int(when) + LEASE_HOURS * 3600
    if words[:1] != ["lease"] or until < time.time() or sha == f.status.get("lease"):
        return sha, None
    return sha, f"wait {until} remote the landing lease is held by {words[-1]}"


def _turn(f: feature.Feature, at: At, answer: str) -> str:
    """answer, f's lease freed first or a second `moved` taking it, unless a take that timed out already holds it;
    held until the ref lets it go (186). A lease another landing cleared as stale leaves the status (207)."""
    own = at[3] if f.status.get("lease") == at[3] else None  # a sha, never ""
    if own is None and "lease" in f.status:
        with f.hold() as status:
            _ = status.pop("lease", None)
    turns = _table(f.status.get("failures")).get("moved")
    if (own is None) != (answer[:5] == "moved" and turns == 1):
        return answer
    repo, says = project.main(f.project), "free" if own else f"lease {f.spec}"
    made = _out(repo, "commit-tree", f"{at[2]}^{{tree}}", "-m", says, env=IDENTITY)
    with f.hold() as status:
        status["lease"] = own or made
    lease = f"--force-with-lease={LANDING}:{at[3]}"
    pushed = _git(repo, "push", "-q", lease, at[0], f"{made}:{LANDING}", env=at[1])
    now, held = (made, None) if not pushed.returncode else _read(f, *at[:2])
    if not own and now == made:
        return answer
    if own and now == own:
        return f"wait - remote the lease stands: {cli.one_line(pushed.stderr)}"
    with f.hold() as status:
        _ = status.pop("lease", None)
    took = f"wait - remote the lease take: {cli.one_line(pushed.stderr)}"
    return answer if own is not None else held or took


def _found_again(f: feature.Feature, main: str, head: str) -> str | None:
    """The commit on main's first-parent line that is this head's landing, or None."""
    listed = _raw(
        project.main(f.project),
        *("log", "-z", "--first-parent", "--fixed-strings"),
        *(f"--grep=Branch-Commit: {head}", f"--format={FOUND_FORMAT}", main),
    )
    if listed.returncode != 0:
        raise cli.Refused(f"git log origin/main: {_text(listed.stderr).strip()}")
    for entry in filter(None, _text(listed.stdout).split("\0")):
        fields = entry.split("\n", FOUND_FIELDS - 1)
        if len(fields) < FOUND_FIELDS:
            continue
        commit, parents, subject, read, written = fields
        if (
            subject == f"Land {f.spec}"
            and _only_head_trailers(read, written, head)
            and parents.split()[1:2] == [head]
            and _order_line(f, commit) == ["landed", head[:SHORT]]
        ):
            return commit
    return None


def _only_head_trailers(read: str, written: str, head: str) -> bool:
    """Whether the Branch-Commit trailers are one or more and every one is written exactly `Branch-Commit: <head>`.

    Each trailer git reads must be such a line in the block as written, no continuation line below it.
    """
    exact = f"Branch-Commit: {head}"
    found = read.split(TRAILER_SEPARATOR)
    # Split on "\n" alone: str.splitlines would also cut at \r or \x85 and so take `<head>\x85` for `<head>`.
    lines = written.split("\n")
    whole = sum(
        1
        for line, below in zip(lines, [*lines[1:], ""], strict=True)
        if line == exact and not below.startswith(CONTINUATION)
    )
    return set(found) == {exact} and whole == len(found)


def _order_line(f: feature.Feature, commit: str) -> list[str] | None:
    shown = _raw(project.main(f.project), "cat-file", "blob", f"{commit}:{order.ORDER}")
    if shown.returncode != 0:
        return None
    return order.Order(_text(shown.stdout)).specs().get(f.spec)


def _not_judged(status: feature.Status, main: str, head: str) -> str | None:
    """Why the gate's and the review's records do not judge head on main, or None when they do."""
    gated = _table(status.get("gated"))
    if gated.get("main") != main:
        return f"main is {main}, the gate judged {gated.get('main')}"
    if gated.get("verdict") != "green":
        return f"the gate is {gated.get('verdict')}"
    if gated.get("head") != head:
        return f"the gate judged {gated.get('head')}, the head is {head}"
    reviewed = _table(status.get("reviewed"))
    if reviewed.get("head") != head:
        return f"the review judged {reviewed.get('head')}, the head is {head}"
    return None


def left(f: feature.Feature, said: str) -> bool:
    """Whether a review's findings land with f, to be a ready spec of their own (`_commit`): at its last round, the
    planner's mend spent, the gate green on its head, the first finding a model review's BUG or BLOAT and none
    SECURITY or DATA-LOSS."""
    with f.hold() as status:
        at, head = status.get("round"), status.get("head")
        gated = _table(status.get("gated"))
        last = isinstance(at, int) and at + 1 >= CAPS["rounds"] and "mended" in status
        green = (gated.get("verdict"), gated.get("head")) == ("green", head)
        severe = any(word in said for word in SEVERE)
        if not (last and green and LEAVES.match(said)) or severe:
            return False
        rest = said.partition(" ")[2]
        status["reviewed"] = {"head": head, "model": LEFT_BY, "left": rest}
    return True


def _commit(f: feature.Feature, status: feature.Status, main: str, head: str) -> str:
    """The landing commit in f.repo: the gate's merge tree with main's order line landed, and
    the spec of the findings it leaves (`left`) added; order.Lost when not ours."""
    shown = _raw(f.repo, "cat-file", "blob", f"{main}:{order.ORDER}")
    if shown.returncode != 0:
        raise cli.Refused(f"{main} in {f.repo} has no {order.ORDER}")
    line = order.Order(_text(shown.stdout))
    line.land(f.spec, head[:SHORT], str(status.get("claim")))
    reviewed = _table(status.get("reviewed"))
    files: dict[str, str] = {}
    gated = _table(status.get("gated"))
    if isinstance(found := reviewed.get("left"), str):
        name = line.add(f"{f.spec.split('-', 1)[0]}-review-left")
        tree = _out(
            f.repo, "ls-tree", "-r", "--name-only", f"{gated.get('merge')}^{{tree}}"
        )
        paths = sorted(set(tree.splitlines()).intersection(PLACES.findall(found)))
        listed = "\n".join(f"- {path}" for path in paths) or "-"
        text = LEFT.format(spec=f.spec, left=found.strip(), files=listed)
        files[f"specs/{name}.md"] = text
    files[order.ORDER] = line.text()
    with tempfile.TemporaryDirectory() as scratch:
        index = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
        _ = _out(f.repo, "read-tree", f"{gated.get('merge')}^{{tree}}", env=index)
        for path, text in files.items():
            written = _raw(f.repo, "hash-object", "-w", "--stdin", stdin=_bytes(text))
            if written.returncode != 0:
                raise cli.Refused(f"git hash-object: {_text(written.stderr)}")
            entry = f"100644,{_text(written.stdout).strip()},{path}"
            _ = _out(f.repo, "update-index", "--add", "--cacheinfo", entry, env=index)
        tree = _out(f.repo, "write-tree", env=index)
    message = "\n".join(
        [
            f"Land {f.spec}",
            "",
            f"Branch-Commit: {head}",
            f"Tested-On: {main}",
            *(f"Built-By: {model}" for model in _words(status.get("builders"))),
            f"Reviewed-By: {reviewed.get('model')}",
        ]
    )
    return _out(
        f.repo,
        *("commit-tree", tree, "-p", main, "-p", head, "-m", message),
        env=gate.MERGE_IDENTITY,
    )


def _push(f: feature.Feature, at: At, commit: str, head: str) -> str | None:
    """Push commit to the remote's main while it is main, the commit checked: None when it went, else the answer.

    The lease, not the fast-forward, says main has not moved: a main moved to the head is an ancestor of commit too.
    A refused atomic push names every ref, so the landing ref read again says whether a lease stands (186)."""
    url, env, main, seen = at
    free = _out(f.repo, "commit-tree", f"{main}^{{tree}}", "-m", "free", env=IDENTITY)
    pushed = _git(
        f.repo,
        *("push", "--porcelain", "--atomic", url, f"{commit}:refs/heads/main"),
        *(f"--force-with-lease=refs/heads/main:{main}", f"{free}:{LANDING}"),
        f"--force-with-lease={LANDING}:{seen}",
        env=env,
    )
    if pushed.returncode == 0:
        return None
    seen, held = _read(f, url, env)
    if held or any(word in pushed.stdout for word in MOVED):
        return held or _turn(f, (*at[:3], seen), "moved main moved under the push")
    said = cli.one_line((pushed.stderr or pushed.stdout).strip())
    with f.hold() as status:
        again = status.get("refused") == [said, main, head]
        status["refused"] = [said, main, head]
    return _turn(f, at, f"cannot-land {said}") if again else f"wait - remote {said}"


def _done(f: feature.Feature, commit: str) -> str:
    """Write the one `landed` record of this claim, remove the feature's folder; the answer."""
    status = f.status
    claim = status.get("claim")
    written = any(
        record.get("kind") == "landed"
        and record.get("spec") == f.spec
        and record.get("claim") == claim
        for record in feature.records(f.project)
    )
    if not written:
        f.log(
            "landed",
            commit=commit,
            claim=claim,
            rounds=status.get("round"),
            authors=_words(status.get("authors")),
            reviewer=_table(status.get("reviewed")).get("family"),
            waited=status.get("waited", {}),
        )
    f.remove()
    return f"landed {commit}"


def _table(value: object) -> dict[str, object]:
    return dict(value) if conf.is_table(value) else {}


def _words(value: object) -> list[str]:
    return [str(word) for word in value] if isinstance(value, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _text(raw: bytes) -> str:
    """Git's bytes as text that encodes back to the same bytes: an order file's CRLF and odd bytes kept."""
    return raw.decode("utf-8", errors="surrogateescape")


def _bytes(text: str) -> bytes:
    return text.encode("utf-8", errors="surrogateescape")


def _raw(
    repo: Path, *args: str, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Git in repo in bytes both ways."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin,
        capture_output=True,
        check=False,
        timeout=GIT_SECONDS,
    )


def _git(
    repo: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Git in repo; env, when given, over this process's environment."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        env=None if env is None else {**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_SECONDS,
    )


def _out(
    repo: Path,
    *args: str,
    env: dict[str, str] | None = None,
) -> str:
    done = _git(repo, *args, env=env)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} in {repo}: {cli.one_line(done.stderr)}")
    return done.stdout.strip()
