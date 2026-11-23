"""The lock plug-in's freeze judges the locked tests (spec 121, spec 99's rule): the `rudnik.judges` entry point `lock`
of plugins/lock, installed as `uv tool install --with plugins/lock` would, asked as the review asks it, over a project
whose clone lies under the state folder and whose remote (the kit's) holds a lock commit at refs/rudnik/lock/<spec>.

A builder's tree starts its branch from the lock and commits to it; the judge reads what each head holds, with base
where main and the head part. The tree never holds the lock ref itself: the judge fetches it from the project's remote."""

import hashlib
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType
from typing import NamedTuple, cast

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import build, cli, conf, feature, plan, project, role, route

NAME = "frozen-project"
SPEC = "07-the-frozen-test"
UNLOCKED = "08-no-lock-at-all"
FROZEN = "tests/test_frozen.py"
FROZEN_LINE = f"{FROZEN} LOCKED the spec's locked test was changed; put it back as the lock wrote it"
CONFLICT_LINE = f"{FROZEN} LOCKED main's later edit conflicts with the spec's locked test; the lock must be cut again"
SPEC_TEXT = f"# The frozen test\n\n## What\nfrozen.answer() answers 42.\n\n## Files\n- frozen.py\n- {FROZEN}\n"

# The locked file is shared: main holds its head before the lock, and the lock writes its test below it, so main may
# later edit the head's first line, lines apart from the lock's.
DOC = '"""The frozen tests."""'
HEAD = f"{DOC}\n\nfrom frozen import answer\n\n# The spec's locked test lies below.\n"
LOCKED_TEXT = (
    HEAD + "\n\ndef test_frozen_answers_forty_two():\n    assert answer() == 42\n"
)
# main's own test, written where the lock wrote its: the two cannot be laid together.
MAINS_TAIL = "\n\ndef test_frozen_answers_at_all():\n    assert answer() is not None\n"

Judge = Callable[[str, str, Path, str, str], tuple[list[str], list[str]]]


class Setup(NamedTuple):
    judge: Judge
    tree: Path
    lock: str


def _git(where: Path, *args: str) -> str:
    """Git's output in where, as a builder who commits as itself; any failure fails the test."""
    done = subprocess.run(
        ["git", "-c", "user.name=Builder", "-c", "user.email=builder@example.invalid"]
        + ["-C", str(where), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _commit(
    tree: Path,
    message: str,
    files: Mapping[str, str | None],
    links: Mapping[str, str] | None = None,
) -> str:
    """Commit files (path to text, None to delete it) and links (path to a symlink's target, which git keeps as the
    link's blob) on the tree's current branch, each written in place of what lay there; the new head."""
    for path, text in files.items():
        if text is None:
            _ = _git(tree, "rm", "-q", "--", path)
            continue
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).unlink(
            missing_ok=True
        )  # a link in the file's place is replaced, not written through
        _ = (tree / path).write_text(text, encoding="utf-8")
        _ = _git(tree, "add", "--", path)
    for path, target in (links or {}).items():
        (tree / path).unlink(missing_ok=True)
        (tree / path).symlink_to(target)
        _ = _git(tree, "add", "--", path)
    _ = _git(tree, "commit", "-q", "--allow-empty", "-m", message)
    return _git(tree, "rev-parse", "HEAD")


def _setup(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> Setup:
    """The kit's remote with a lock for SPEC, the project's clone of it under the state folder, the lock plug-in
    installed and its judge loaded by the entry point, and a builder's tree on the branch `built` at the lock."""
    for name in [each for each in os.environ if each.startswith(("GIT_", "RUDNIK_"))]:
        monkeypatch.delenv(name)
    for name, value in kit.home(tmp).items():
        monkeypatch.setenv(name, value)
    # No spec read (spec 264): the faked role.ask below answers the build role alone.
    conf.write_atomic(conf.mine_path(), "[review]\nspec = false\n")
    remote = kit.remote(
        tmp,
        {
            "frozen.py": "def answer():\n    return 41\n",
            FROZEN: HEAD,
            f"specs/{SPEC}.md": SPEC_TEXT,
        },
    )
    # The lock: cut on main by its own session, its trailers naming the spec's hash and the one locked path.
    cutter = kit.clone(remote, tmp / "cutter", dict(os.environ))
    sha = hashlib.sha256(SPEC_TEXT.encode("utf-8")).hexdigest()
    (cutter / FROZEN).write_text(LOCKED_TEXT, encoding="utf-8")
    _ = _git(cutter, "add", "--", FROZEN)
    message = f"Lock {SPEC}\n\nSpec-Sha256: {sha}\nLocked: {FROZEN}\n"
    _ = _git(cutter, "commit", "-q", "-m", message)
    lock = _git(cutter, "rev-parse", "HEAD")
    _ = _git(cutter, "push", "-q", "origin", f"{lock}:refs/rudnik/lock/{SPEC}")
    _ = kit.clone(remote, project.main(NAME), dict(os.environ))

    (tmp / "site").mkdir()
    _ = kit.plugin("lock", tmp / "site", monkeypatch)
    found = [entry for entry in cli.plugins(cli.PLUGIN_JUDGES) if entry.name == "lock"]
    assert [(cli.package(each), each.value) for each in found] == [
        ("rudnik-lock", "rudnik_lock.freeze")
    ]
    judge = cast(Judge, found[0].load().judge)

    # The builder's tree: main as the remote has it, and the branch fetched from the lock under a name of its own.
    tree = kit.clone(remote, tmp / "builder", dict(os.environ))
    _ = _git(tree, "fetch", "-q", "origin", f"refs/rudnik/lock/{SPEC}:refs/heads/built")
    _ = _git(tree, "checkout", "-q", "built")
    assert _git(tree, "rev-parse", "HEAD") == lock
    assert not _git(tree, "for-each-ref", "refs/rudnik")
    return Setup(judge, tree, lock)


def _judged(s: Setup, spec: str = SPEC) -> tuple[list[str], list[str]]:
    """The judge's answer for the tree's head, base where main and the head part."""
    head = _git(s.tree, "rev-parse", "HEAD")
    base = _git(s.tree, "merge-base", "main", head)
    return s.judge(NAME, spec, s.tree, base, head)


def test_a_branch_that_edits_its_locked_test_is_blocked_and_one_that_puts_it_back_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = _setup(tmp_path.resolve(), monkeypatch)
    assert _judged(s) == ([], [])

    loosened = LOCKED_TEXT.replace("== 42", "> 0")
    _ = _commit(s.tree, "the builder loosens the locked test", {FROZEN: loosened})
    assert _judged(s) == ([FROZEN_LINE], [])

    _ = _commit(s.tree, "the builder puts it back", {FROZEN: LOCKED_TEXT})
    assert _git(s.tree, "rev-parse", f"HEAD:{FROZEN}") == _git(
        s.tree, "rev-parse", f"{s.lock}:{FROZEN}"
    )
    assert _judged(s) == ([], [])

    code = {"frozen.py": "def answer():\n    return 42\n", "notes.md": "done\n"}
    _ = _commit(s.tree, "the builder writes the code", code)
    assert _judged(s) == ([], [])

    # The locked path judged by its blob (spec 121): a symlink whose target is the lock's very text has the lock's blob.
    _ = _commit(s.tree, "the builder links the locked test", {}, {FROZEN: LOCKED_TEXT})
    assert _git(s.tree, "ls-tree", "HEAD", "--", FROZEN).split()[0] == "120000"
    assert _git(s.tree, "rev-parse", f"HEAD:{FROZEN}") == _git(
        s.tree, "rev-parse", f"{s.lock}:{FROZEN}"
    )
    assert _judged(s) == ([], [])

    # A link to any other text is a change like any other.
    _ = _commit(s.tree, "the builder links it elsewhere", {}, {FROZEN: loosened})
    assert _judged(s) == ([FROZEN_LINE], [])

    _ = _commit(s.tree, "the builder deletes the locked test", {FROZEN: None})
    assert _judged(s) == ([FROZEN_LINE], [])

    # A spec whose lock the remote does not hold: nothing to judge by, and nothing raised.
    assert _judged(s, UNLOCKED) == ([], [])

    # A head off main that never took the lock, its own edit of the file aside, is not the lock's to judge.
    _ = _git(s.tree, "checkout", "-q", "-b", "elsewhere", "main")
    _ = _commit(s.tree, "a branch of its own edits the file", {FROZEN: HEAD + "# x\n"})
    assert _judged(s) == ([], [])

    # Spec 183: build.round judges the head it takes, and asks the builder once more, in the same round, to mend it.
    _ = _git(s.tree, "checkout", "-q", "built")
    mains = _git(s.tree, "rev-parse", "main")
    calls: list[tuple[str, dict[str, str]]] = []

    def taken(f: feature.Feature) -> str | None:
        """The take, faked: the tree's new head fetched into the feature's repository, None when there is none."""
        head = _git(s.tree, "rev-parse", "HEAD")
        if head == _git(f.repo, "rev-parse", f"refs/heads/{SPEC}"):
            return None
        _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
        return head

    def rounded(session: bool, mend: str) -> tuple[str, feature.Status]:
        """One round from the lock: the builder loosens the test and writes the code; asked again, it writes mend."""
        _ = _git(s.tree, "reset", "-q", "--hard", s.lock)
        for held in feature.features(NAME):
            held.remove()
        f = feature.start(NAME, SPEC, mains, "claim")
        _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
        with f.hold() as status:
            status["set_up"] = True
        calls.clear()

        def asked(name: str, prompt: str, **kwargs: object) -> role.Result:
            sessions = cast(dict[str, str], kwargs["sessions"])
            calls.append((prompt, sessions))
            assert name == "build" and len(calls) <= 2, calls
            if len(calls) == 1:
                if session:
                    sessions["claude"] = "the-builders-session"
                _ = _commit(
                    s.tree, "the builder loosens it", {FROZEN: loosened, **code}
                )
            else:
                _ = _commit(s.tree, "the builder answers the mend", {FROZEN: mend})
            return role.Result(
                "ok", seat="claude", model="kit-model", family="anthropic"
            )

        monkeypatch.setattr(role, "ask", asked)
        monkeypatch.setattr(build, "give", lambda f: None)
        monkeypatch.setattr(build, "take", taken)
        return build.round(f), f.status

    for session in (True, False):
        answer, status = rounded(session, LOCKED_TEXT)
        mended = _git(s.tree, "rev-parse", "HEAD")
        assert (answer, status["head"], len(calls)) == ("built", mended, 2)
        prompt, sessions = calls[1]
        assert SPEC in prompt and FROZEN_LINE in prompt, prompt
        assert sessions is calls[0][1]
        assert sessions == ({"claude": "the-builders-session"} if session else {})
        assert s.judge(NAME, SPEC, s.tree, mains, mended) == ([], [])

    # Broken again on the mend: answered as today, with the first head, and review's judge still sends it back.
    answer, status = rounded(True, LOCKED_TEXT.replace("== 42", "!= 0"))
    first = _git(s.tree, "rev-parse", "HEAD^")
    assert (answer, status["head"], len(calls)) == ("built", first, 2)
    assert s.judge(NAME, SPEC, s.tree, mains, first) == ([FROZEN_LINE], [])


def test_mains_later_edit_merged_in_is_not_blamed_and_a_bad_resolution_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = _setup(tmp_path.resolve(), monkeypatch)
    code = {"frozen.py": "def answer():\n    return 42\n"}
    _ = _commit(s.tree, "the builder writes the code", code)
    assert _judged(s) == ([], [])

    def merge_main(doc: str, resolved: Callable[[str], str], tail: str = "") -> None:
        """main's own commit writing the locked file as HEAD with doc its first line and tail after it, merged into
        the branch with the file resolved as resolved makes it of main's."""
        mains = HEAD.replace(DOC, doc) + tail
        _ = _git(s.tree, "checkout", "-q", "main")
        _ = _commit(s.tree, f"main writes {doc}", {FROZEN: mains})
        _ = _git(s.tree, "checkout", "-q", "built")
        _ = _git(s.tree, "merge", "-q", "-s", "ours", "--no-commit", "main")
        _ = _commit(s.tree, f"merge main: {doc}", {FROZEN: resolved(mains)})
        parents = _git(s.tree, "rev-list", "--parents", "-n", "1", "HEAD").split()
        assert parents[2] == _git(s.tree, "rev-parse", "main")

    def both(doc: str) -> str:
        return LOCKED_TEXT.replace(DOC, doc)

    # main edits the head's first line, apart from the lock's lines: the merge that keeps both sides holds.
    doc = '"""The frozen tests, as main says it."""'
    merge_main(doc, lambda mains: both(doc))
    assert _judged(s) == ([], [])

    # Head's file byte-equal to the merge is no line, whatever kind of entry holds those bytes: a symlink whose target
    # is the merge's text has the merge's blob.
    _ = _commit(s.tree, "the builder links the merged test", {}, {FROZEN: both(doc)})
    assert _git(s.tree, "ls-tree", "HEAD", "--", FROZEN).split()[0] == "120000"
    assert _judged(s) == ([], [])
    _ = _commit(
        s.tree,
        "the builder links it to main's file alone",
        {},
        {FROZEN: HEAD.replace(DOC, doc)},
    )
    assert _judged(s) == ([FROZEN_LINE], [])
    _ = _commit(s.tree, "the builder writes the merged file back", {FROZEN: both(doc)})
    assert _judged(s) == ([], [])

    # A resolution that keeps main's file alone drops the lock's lines.
    doc = '"""The frozen tests, as main says it again."""'
    merge_main(doc, lambda mains: mains)
    assert _judged(s) == ([FROZEN_LINE], [])

    # A resolution that adds a line of its own to the two-sided merge is no lock either.
    doc = '"""The frozen tests, as main says it once more."""'
    merge_main(doc, lambda mains: both(doc) + "\n\nassert True\n")
    assert _judged(s) == ([FROZEN_LINE], [])

    # main writes its own test where the lock wrote its: the two cannot be laid together, whatever the merge keeps.
    doc = '"""The frozen tests, and at all."""'
    merge_main(doc, lambda mains: both(doc) + MAINS_TAIL, MAINS_TAIL)
    assert _judged(s) == ([CONFLICT_LINE], [])


def test_a_mend_that_leaves_a_conflict_keeps_the_first_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lock of two paths: the builder loosens one (FROZEN); asked to mend, it puts that one back but takes main's
    clashing edit of the other (CONFLICT). The mend is asked, and its head is not built: the first head stays."""
    s = _setup(tmp_path.resolve(), monkeypatch)
    other, top = "tests/test_other.py", '"""Another locked test."""\n'
    locks = top + "\n\ndef test_the_locks():\n    assert True\n"
    mains = top + "\n\ndef test_mains():\n    assert 1\n"
    # The lock cut again over both paths, on a main that first wrote the other's top; main then writes its own test
    # where the lock wrote its.
    _ = _git(s.tree, "checkout", "-q", "main")
    parent = _commit(s.tree, "main writes the other's top", {other: top})
    _ = _commit(
        s.tree,
        f"Lock {SPEC}\n\nLocked: {FROZEN}\nLocked: {other}",
        {FROZEN: LOCKED_TEXT, other: locks},
    )
    lock = _git(s.tree, "rev-parse", "HEAD")
    _ = _git(s.tree, "push", "-q", "-f", "origin", f"{lock}:refs/rudnik/lock/{SPEC}")
    _ = _git(s.tree, "checkout", "-q", "-B", "main", parent)
    base = _commit(s.tree, "main writes its own test", {other: mains})
    _ = _git(s.tree, "push", "-q", "-f", "origin", "main")
    _ = _git(project.main(NAME), "fetch", "-q", "origin", "main")
    _ = _git(s.tree, "checkout", "-q", "-B", "built", lock)

    f = feature.start(NAME, SPEC, base, "claim")
    _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
    with f.hold() as status:
        status["set_up"] = True
    loosened = LOCKED_TEXT.replace("== 42", "> 0")
    writes = [{FROZEN: loosened}, {FROZEN: LOCKED_TEXT, other: mains}]
    prompts: list[str] = []

    def asked(name: str, prompt: str, **passed: object) -> role.Result:
        assert name == "build", name
        assert writes, (prompts, passed)
        prompts.append(prompt)
        _ = _commit(s.tree, f"the builder's call {len(prompts)}", writes.pop(0))
        return role.Result("ok", seat="claude", model="kit-model", family="anthropic")

    def taken(f: feature.Feature) -> str:
        _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
        return _git(s.tree, "rev-parse", "HEAD")

    monkeypatch.setattr(role, "ask", asked)
    monkeypatch.setattr(build, "give", lambda f: None)
    monkeypatch.setattr(build, "take", taken)
    answer = build.round(f)
    assert len(prompts) == 2, prompts
    assert prompts[1] == f"{SPEC}: {FROZEN_LINE}\nCommit."
    mended = _git(s.tree, "rev-parse", "HEAD")
    first = _git(s.tree, "rev-parse", "HEAD^")
    assert s.judge(NAME, SPEC, s.tree, base, first) == ([FROZEN_LINE], [])
    conflict = CONFLICT_LINE.replace(FROZEN, other)
    assert s.judge(NAME, SPEC, s.tree, base, mended) == ([conflict], [])
    assert (answer, f.status["head"]) == ("built", first)


def test_a_builders_dispute_of_a_locked_test_is_heard_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A builder of a locked spec writes BLOCKED: a family that did not build hears it once. `keep` rules its why and the
    round goes on with no mend; a second BLOCKED goes to the planner's mend unheard; with the hearing undone, `lift`
    leaves the BLOCKED to the mend."""
    s = _setup(tmp_path.resolve(), monkeypatch)
    base = _git(s.tree, "rev-parse", "main")
    f = feature.start(NAME, SPEC, base, "claim")
    _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
    with f.hold() as status:
        status["set_up"] = True
    claim = "test_frozen_answers_forty_two asks for 42 and the spec for 41"
    verdicts = [("keep", "the spec says frozen.answer() answers 42"), ("lift", "no")]
    hearings: list[tuple[str, tuple[str, ...]]] = []
    mends: list[str] = []

    def asked(name: str, prompt: str, **passed: object) -> role.Result:
        if name == "review":
            hearings.append((prompt, cast(tuple[str, ...], passed["authors"])))
            verdict, why = verdicts.pop(0)
            answer: dict[str, object] = {"verdict": verdict, "why": why}
            return role.Result("ok", answer=answer, family="openai")
        assert name == "build", name
        cast(Callable[[route.Choice], None], passed["started"])(
            route.Choice("claude", "kit-model", "anthropic")
        )
        (f.tree / feature.HANDOFF).mkdir(parents=True, exist_ok=True)
        _ = (f.tree / feature.HANDOFF / build.BLOCKED).write_text(claim + "\n")
        return role.Result("ok", seat="claude", model="kit-model", family="anthropic")

    def mended(f: feature.Feature, why: str, *rest: str) -> str:
        mends.append(why)
        return f"blocked {why}"

    monkeypatch.setattr(role, "ask", asked)
    monkeypatch.setattr(build, "give", lambda f: None)
    monkeypatch.setattr(build, "take", lambda f: None)
    monkeypatch.setattr(plan, "mend", mended)
    lock = _found_lock()

    # Kept: the why is the builder's ruling, the BLOCKED set aside, and the round ends as one with no commit.
    assert build.round(f) == "failed the round left no new commit"
    assert len(hearings) == 1 and mends == [], (hearings, mends)
    prompt, authors = hearings[0]
    assert claim in prompt and FROZEN in prompt and SPEC_TEXT.strip() in prompt, prompt
    assert authors == ("anthropic",), authors
    assert f.status["heard"] == "keep: the spec says frozen.answer() answers 42"
    rulings = cast(list[str], f.status["rulings"])
    assert rulings[-1] == lock.KEPT + "the spec says frozen.answer() answers 42", (
        rulings
    )
    assert feature.handed(f, build.BLOCKED, build.BLOCKED_CAP_BYTES) is None

    # Heard once: the next BLOCKED goes to the mend as before, and no one hears it.
    assert build.round(f) == f"blocked {claim}"
    assert len(hearings) == 1 and mends == [claim], (hearings, mends)

    # Lifted: the BLOCKED stays and goes to the mend; the hearing is kept in the status.
    with f.hold() as status:
        _ = status.pop("heard")
    assert build.round(f) == f"blocked {claim}"
    assert len(hearings) == 2 and mends == [claim, claim], (hearings, mends)
    assert f.status["heard"] == "lift: no"


def _found_lock() -> ModuleType:
    """The lock plug-in's freeze module, as its `rudnik.judges` entry point loads it."""
    found = [entry for entry in cli.plugins(cli.PLUGIN_JUDGES) if entry.name == "lock"]
    return cast(ModuleType, found[0].load())
