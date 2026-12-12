"""The builder's tree is given, set up and taken as bundles: the host never runs git in the tree (spec 020).

A round gives the tree, sets it up once a feature, asks the build role and takes its commit (spec 021). A family is
an author from the moment it is let write, so the status names it before its attempt starts.

The tree's `.rudnik/` folder is the one place the host and the sandbox exchange files, and a model can write it,
so the host never follows a link in it, reading or writing.
"""

import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial

from rudnik import (
    cli,
    conf,
    creds,
    detect,
    feature,
    plan,
    project,
    review,
    role,
    route,
    spec,
)

from rudnik.handover import _host_git, _repo_git, give, install, setup, take  # noqa: F401  # pyright: ignore[reportPrivateUsage]  # isort: skip

BLOCKED = "BLOCKED"
BLOCKED_CAP_BYTES = 65536
WAITS = ("wait", *role.PAUSES)
TEST_FOLDERS = ("test", "tests")
TEST_NAME_PARTS = ("_test.", ".test.", ".spec.")
OPEN_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def round(f: feature.Feature) -> str:
    """One build round of f: give, set up once a feature, ask the build role, take, let the lock mend (spec 183)."""
    # Each step of f ends with its whole group, so a lock left in f's tree has no holder; a linked .git is not opened.
    with suppress(FileNotFoundError, NotADirectoryError):
        git = os.open(f.tree / ".git", OPEN_FOLDER)
        try:
            os.unlink("index.lock", dir_fd=git)
        finally:
            os.close(git)
    give(f)  # fetches origin, so the list is main's as it stands
    only = project.families(f.project)
    if f.status.get("set_up") is not True:
        why = setup(f, f.tree, f.deps / "build")
        if why is not None:
            return f"cannot setup failed: {cli.one_line(why)}"
        with _hold(f) as status:
            status["set_up"] = True
    with _hold(f) as status:  # a capped turn stops.turn handed on: `<code> <why>`
        code, _, why = str(status.pop("mend", "")).partition(" ")
    if code and (said := plan.mend(f, why, code)) != "again":
        return said
    review.read(f, only)
    status = f.status
    sessions = _sessions(status)
    ask = partial(
        role.ask,
        "build",
        cwd=f.tree,
        box=creds.box(f.tree, "build", f.homes, "build", deps=f.deps / "build"),
        sessions=sessions,
        started=lambda choice: _let_write(f, choice),
        record=lambda fields: f.log("call", **fields),
        only=only,
    )
    got = ask(_build_prompt(f.spec, status), authors=tuple(_words(status, "authors")))
    got = replace(got, why=project.held(f.project, only, got.code, got.why))
    head = take(f)
    for lock in [e.load() for e in cli.plugins(cli.PLUGIN_JUDGES) if e.name == "lock"]:
        head = lock.mended(f, head, ask) if got.state == "ok" else head
    with _hold(f) as held:
        # Whole, not merged, so a removed session stays removed; the old key held made-up Codex ids.
        held["session_ids"] = sessions
    return _answer(f, got, head)


@contextmanager
def _hold(f: feature.Feature) -> Iterator[feature.Status]:
    """f's status held to change: every write drops `sessions`, whose Codex ids the kit made up (spec 54)."""
    with f.hold() as status:
        _ = status.pop("sessions", None)
        yield status


def _sessions(status: feature.Status) -> dict[str, str]:
    held = status.get("session_ids")
    if not isinstance(held, dict):
        return {}
    return {str(seat): str(session) for seat, session in held.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _words(status: feature.Status, key: str) -> list[str]:
    held = status.get(key)
    return [str(word) for word in held] if isinstance(held, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _build_prompt(name: str, status: feature.Status) -> str:
    """The rulings first, then the brief and its one fix when there is one, else the first round's work."""
    reading = f"Read specs/{name}.md, and AGENTS.md if there is one."
    brief = status.get("brief")
    if isinstance(brief, str) and brief.strip():
        body = [
            brief.strip(),
            "Fix this with one targeted change, run the tests it names, and commit.",
            f"If this feature is new to you, first: {reading}",
        ]
    else:
        body = [
            f"{reading} Implement the spec and the tests it names, run them, and commit.",
            "Keep to the files under the spec's ## Files. A **you:** box is the owner's to judge and never a reason to stop.",
            f"If a test the spec names cannot pass, write {feature.HANDOFF}/{BLOCKED} saying what you tried, and stop.",
            "Never weaken, skip or delete a test.",
        ]
    return "\n\n".join([*_words(status, "rulings"), *body, _clock()])


def _clock() -> str:
    """The limit a round's timeout is made of, rounded down so the words never promise time past the cut (spec 398)."""
    limit = conf.limit("build", "minutes", default=detect.BUILD_MINUTES)
    # Rounded from the minutes as set: a huge limit times 60 overflows to inf.
    minutes = int(limit)
    span = f"{minutes} minutes" if minutes else f"{int(limit * 60)} seconds"
    return f"This round is cut at {span}: commit what stands before then."


def _let_write(f: feature.Feature, choice: route.Choice) -> None:
    """Before an attempt starts: its family an author and its model a builder, never taken out again."""
    with _hold(f) as status:
        for key, word in (("authors", choice.family), ("builders", choice.model)):
            words = _words(status, key)
            status[key] = words if word in words else [*words, word]


def _answer(f: feature.Feature, got: role.Result, head: str | None) -> str:
    if got.state in WAITS:
        until = "-" if got.until is None else _iso(got.until)
        why = cli.one_line(got.why or got.said) or got.state
        return f"wait {until} {got.code or 'paused'} {why}"
    blocked = _blocked(f)
    if blocked is not None:
        return plan.mend(f, blocked)
    if got.state == "timeout" and head:
        return "again cut off by the clock"
    if got.state == "timeout":
        return "failed cut off by the clock with no new commit"
    if got.state != "ok":
        return f"failed {got.state}: {cli.one_line(got.why or got.said)}"
    if head is None:
        return "failed the round left no new commit"
    over = too_big(f, head)
    if over is not None:
        return over
    with _hold(f) as status:
        status["head"] = head
    return "built"


def _iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _blocked(f: feature.Feature) -> str | None:
    """The text of .rudnik/BLOCKED, moved aside so no later round reads it again; None when none was handed."""
    data = feature.handed(f, BLOCKED, BLOCKED_CAP_BYTES)
    if data is None:
        return None
    folder = os.open(f.tree / feature.HANDOFF, OPEN_FOLDER)
    try:
        aside = f"{BLOCKED}.{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}.{secrets.token_hex(3)}"
        os.rename(BLOCKED, aside, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        os.close(folder)
    return cli.one_line(data.decode("utf-8", errors="replace")) or "with no text"


def too_big(f: feature.Feature, head: str) -> str | None:
    """`again too big: ...` when the branch adds over twice the spec's size outside tests, else None."""
    text = _repo_git(f, "show", f"refs/heads/main:specs/{f.spec}.md")
    size = spec.size(text.stdout) if text.returncode == 0 else None
    if size is None:
        return None
    diff = _repo_git(f, "diff", "--numstat", "-z", f"refs/heads/main...{head}")
    _host_git("diff --numstat", diff)
    added = added_outside_tests(diff.stdout)
    if added <= 2 * size:
        return None
    return f"again too big: {added} lines added outside tests, over twice the spec's ~{size}"


def added_outside_tests(numstat: str) -> int:
    """The added lines of `git diff --numstat -z` output in files that are no test; a binary file adds 0.

    A path is read as git wrote it, never quoted; a rename is one entry, its count kept by its new path.
    """
    fields = numstat.split("\0")
    added = 0
    at = 0
    while at < len(fields):
        count, _, path = fields[at].partition("\t")
        path = path.partition("\t")[2]
        at += 1
        if not count:
            continue
        if not path:
            # A rename: the empty path is followed by the old path and the new one.
            path = fields[at + 1] if at + 1 < len(fields) else ""
            at += 2
        if count.isdigit() and not _is_test(path):
            added += int(count)
    return added


def _is_test(path: str) -> bool:
    *folders, name = path.split("/")
    return (
        any(folder in TEST_FOLDERS for folder in folders)
        or name.startswith("test_")
        or any(part in name for part in TEST_NAME_PARTS)
    )
