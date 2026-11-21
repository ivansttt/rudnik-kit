"""Edges of the landing (spec 025) beside its locked walk: a main moved to the head itself under the push, look-alike
landings with an odd trailer or subject, a remote that never answers, and one that refuses the same way twice (184);
main moving under a gated feature, a turn, the second taking the landing lease (186)."""

import os
import subprocess
import time
from pathlib import Path

import pytest

from rudnik import feature, land, ledger, loop, order, project, stops
from tests.test_land import (
    BOX,
    CLAIM,
    SPEC,
    _feature,
    _git,
    _landed,
    _main,
    _other_clone,
    _regate,
)

# What the remote's pre-receive hook says to every push (spec 184).
REFUSED = "main takes no push from this kit"
# The line the budget of rudnik/ gives this spec, above `RUDNIK_LINES_BEFORE_143` in tests/test_module_budget.py (186).
GRANT = (
    "# owner, 20 Nov 2026, main moving under a gated feature costs a turn and the third gate takes the landing lease"
    " (186): +30."
)
ROOT = Path(__file__).resolve().parent.parent
# The ref on the remote that holds the landing lease, or `free` (spec 186), and the specs of the walk's other features.
LANDING = "refs/rudnik/landing"
MOVER = "082-the-gauge-reads-each-dial-once"
WAITER = "083-the-ledger-sums-each-shift-once"
LATE = "084-the-crane-lifts-each-beam-once"


def _lookalike(
    tmp: Path, remote: Path, f: feature.Feature, head: str, name: str, message: bytes
) -> str:
    """Push to the remote's main a merge of main and head whose order line is `landed <head[:12]>`, with message."""
    clone = _other_clone(tmp, remote, name)
    before = _git("-C", str(clone), "rev-parse", "HEAD")
    _ = _git("-C", str(clone), "fetch", "-q", str(f.repo), f"refs/heads/{SPEC}")
    _ = _git("-C", str(clone), "merge", "-q", "--no-ff", "--no-edit", head)
    path = clone / order.ORDER
    text = path.read_text("utf-8").replace(
        f"{BOX} building {CLAIM}", f"landed {head[:12]}"
    )
    _ = path.write_text(text, "utf-8")
    _ = _git("-C", str(clone), "commit", "-q", "-am", "the order line")
    tree = _git("-C", str(clone), "rev-parse", "HEAD^{tree}")
    made = subprocess.run(
        [
            "git",
            "-C",
            str(clone),
            "commit-tree",
            tree,
            "-p",
            before,
            "-p",
            head,
            "-F",
            "-",
        ],
        input=message,
        capture_output=True,
        check=True,
    )
    commit = made.stdout.decode().strip()
    _ = _git("-C", str(clone), "push", "-q", "origin", f"{commit}:refs/heads/main")
    return commit


def _another(
    tmp: Path, remote: Path, f: feature.Feature, spec: str, claim: str
) -> feature.Feature:
    """Another feature of f's project: spec and its order line under this box's claim pushed to the remote's main,
    one built commit, reviewed clean as f is and at `landing`; not gated."""
    clone = _other_clone(tmp, remote, f"take-{claim}")
    (clone / "specs" / f"{spec}.md").write_text(f"# {spec}\n", "utf-8")
    with (clone / order.ORDER).open("a", encoding="utf-8") as lines:
        _ = lines.write(f"{spec} {BOX} building {claim}\n")
    _ = _git("-C", str(clone), "add", "-A")
    _ = _git("-C", str(clone), "commit", "-q", "-m", f"{spec} taken")
    _ = _git("-C", str(clone), "push", "-q", "origin", "HEAD:refs/heads/main")
    project.fetch(f.project)
    base = project.git(f.project, "rev-parse", "origin/main").stdout.strip()
    g = feature.start(f.project, spec, base, claim)
    work = tmp / f"built-{claim}"
    _ = _git("clone", "-q", "--branch", spec, str(g.repo), str(work))
    (work / f"part_{claim}.py").write_text(f"PART = {claim!r}\n", "utf-8")
    _ = _git("-C", str(work), "add", "-A")
    _ = _git("-C", str(work), "commit", "-q", "-m", "the part")
    _ = _git("-C", str(work), "push", "-q", "origin", spec)
    head = _git("-C", str(work), "rev-parse", "HEAD")
    with g.hold() as status:
        status["step"] = "landing"
        status["head"] = head
        status["authors"] = ["anthropic"]
        status["builders"] = ["kit-claude-builder-7"]
        status["reviewed"] = {"head": head, "model": "kit-gpt-3", "family": "openai"}
    return g


def _landing(remote: Path) -> tuple[str, str] | None:
    """The remote's landing ref: its commit and that commit's message, or None when there is no such ref."""
    done = subprocess.run(
        ["git", "--git-dir", str(remote), "log", "-1", "--format=%H%n%B", LANDING],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return None
    commit, message = done.stdout.split("\n", 1)
    return commit, message.strip()


def _turns(f: feature.Feature) -> dict[str, object]:
    """f's counted turns (spec 185)."""
    held = f.status.get("failures")
    return dict(held) if isinstance(held, dict) else {}  # pyright: ignore[reportUnknownArgumentType]


def _move(clone: Path, n: int) -> str:
    """A commit pushed from clone straight to the remote's main, by no landing; the main it made."""
    _ = _git("-C", str(clone), "pull", "-q", "--rebase", "origin", "main")
    _ = _git("-C", str(clone), "commit", "-q", "--allow-empty", "-m", f"move {n}")
    _ = _git("-C", str(clone), "push", "-q", "origin", "HEAD:refs/heads/main")
    return _git("-C", str(clone), "rev-parse", "HEAD")


def _moved_twice(mover: Path, m: feature.Feature) -> None:
    """Main moved under m twice: each land.land answers moved and the settle counts a `moved` turn and goes to gated."""
    for n in (1, 2):
        _ = _move(mover, n)
        with m.hold() as status:
            status["step"] = "landing"
        answer = land.land(m)
        assert answer.split()[0] == "moved", answer
        loop.settle(m, answer)
        assert _turns(m).get("moved") == n, m.status
        assert m.status.get("step") == "gated" and m.status.get("stopped") is None


def test_a_main_moved_to_the_head_under_the_push_is_moved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, remote, head = _feature(tmp_path, capsys, monkeypatch)
    made = land._commit

    def then_main_moves(*args: object) -> str:
        commit = made(*args)  # pyright: ignore[reportArgumentType]
        _ = _git(
            "-C", str(f.repo), "push", "-q", str(remote), f"{head}:refs/heads/main"
        )
        return commit

    monkeypatch.setattr(land, "_commit", then_main_moves)
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == head
    assert f.folder.is_dir()
    assert _landed(f) == []


@pytest.mark.parametrize(
    "message",
    [
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head} extra\n",
            id="a trailer with more than the head",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head} extra\n {head}\n",
            id="a trailer whose continuation line is the head",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head}\n extra\n",
            id="a trailer whose continuation line adds to the head",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: other\nBranch-Commit: {head}\n",
            id="a second trailer beside the head's",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head}\nBranch-Commit:\n {head}\n",
            id="a second head trailer on a continuation line",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head}\nBranch-Commit: {head} \n",
            id="a second head trailer with a trailing space",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit:  {head}\nBranch-Commit: {head}\n",
            id="a second head trailer with a space before the head",
        ),
        pytest.param(
            b"Land %s\n\nBranch-Commit: {head}\x1e\n",
            id="a trailer whose value ends in a line separator",
        ),
        pytest.param(
            b"Land %s \x1f odd\n\nBranch-Commit: {head}\n",
            id="a unit separator in the subject",
        ),
        pytest.param(
            b"Land %s \xff\n\nBranch-Commit: {head}\n", id="a subject that is no UTF-8"
        ),
    ],
)
def test_a_lookalike_landing_is_no_landing_and_breaks_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    message: bytes,
) -> None:
    f, remote, head = _feature(tmp_path, capsys, monkeypatch)
    text = (message % SPEC.encode()).replace(b"{head}", head.encode())
    fake = _lookalike(tmp_path, remote, f, head, "lookalike", text)
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == fake
    assert f.folder.is_dir()
    assert _landed(f) == []


def test_a_remote_that_never_answers_is_a_wait(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    before = _main(remote)

    def stalled_fetch(name: str) -> None:
        raise subprocess.TimeoutExpired(["git", "fetch", name], 120)

    with monkeypatch.context() as patch:
        patch.setattr(project, "fetch", stalled_fetch)
        answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer

    run = land._git

    def stalled_push(
        repo: Path, *args: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == "push":
            raise subprocess.TimeoutExpired(["git", *args], 120)
        return run(repo, *args, env=env)

    with monkeypatch.context() as patch:
        patch.setattr(land, "_git", stalled_push)
        answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    assert _main(remote) == before
    assert f.folder.is_dir()
    assert _landed(f) == []

    # A remote that refuses every push (spec 184): the first refusal waits, the same words on the same heads stop.
    hook = remote / "hooks" / "pre-receive"
    _ = hook.write_text(f"#!/bin/sh\necho '{REFUSED}' >&2\nexit 1\n", "utf-8")
    hook.chmod(0o755)
    answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    assert REFUSED in answer, answer
    loop.settle(f, answer)
    assert f.status.get("stopped") is None
    answer = land.land(f)
    assert answer.split()[0] == "cannot-land" and REFUSED in answer, answer
    assert _main(remote) == before
    assert f.folder.is_dir()
    assert _landed(f) == []

    # The loop settles it as the stop of that name; the hook gone, its order line and its record carry the words.
    hook.unlink()
    loop.settle(f, answer)
    stopped = f.status.get("stopped")
    assert isinstance(stopped, dict), f.status
    assert stopped.get("code") == "cannot-land", stopped
    assert REFUSED in str(stopped.get("why")), stopped
    records = [
        r
        for r in feature.records(f.project)
        if r["kind"] == "stop" and r["spec"] == SPEC
    ]
    assert [r["code"] for r in records] == ["cannot-land"], records
    assert REFUSED in str(records[0]["why"]), records

    # Main moving under a gated feature is a turn, and the second takes the landing lease (spec 186): the spec's f is
    # m here, its g is w.
    assert ledger.CAPS["moved"] == 3 and "moved" in ledger.STOPS
    m = _another(tmp_path, remote, f, MOVER, "1a2b3c4d")
    w = _another(tmp_path, remote, f, WAITER, "2b3c4d5e")
    _regate(m)
    assert _landing(remote) is None
    _moved_twice(_other_clone(tmp_path, remote, "mover"), m)
    held = _landing(remote)
    assert held is not None and held[1].split() == ["lease", MOVER], held
    assert m.status.get("lease") == held[0], m.status

    # Every other landing, gated on that same main, waits on the lease until its time and LEASE_HOURS; main stays,
    # and the wait spends no turn.
    main = _main(remote)
    _regate(w)
    answer = land.land(w)
    words = answer.split()
    assert words[0] == "wait" and words[2] == "remote" and MOVER in answer, answer
    until = stops._moment(words[1])  # pyright: ignore[reportPrivateUsage]
    assert until is not None, answer
    assert abs(until - time.time() - land.LEASE_HOURS * 3600) < 600, answer
    assert _main(remote) == main
    assert _landing(remote) == held
    assert w.folder.is_dir()
    loop.settle(w, answer)
    assert "moved" not in _turns(w) and w.status.get("stopped") is None, w.status

    # The third gate, on this main: m lands and its push frees the ref.
    _regate(m)
    with m.hold() as status:
        status["step"] = "landing"
    answer = land.land(m)
    assert answer == f"landed {_main(remote)}" and _main(remote) != main, answer
    assert not m.folder.exists()
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free", freed

    # m's landing moved main under w: w's first `moved` turn, which takes no lease; gated again on the new main, it lands.
    landed = _main(remote)
    with w.hold() as status:
        status["step"] = "landing"
    answer = land.land(w)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == landed
    assert _landing(remote) == freed
    assert "lease" not in w.status, w.status
    loop.settle(w, answer)
    assert _turns(w).get("moved") == 1, w.status
    assert w.status.get("step") == "gated" and w.status.get("stopped") is None
    _regate(w)
    with w.hold() as status:
        status["step"] = "landing"
    answer = land.land(w)
    assert answer == f"landed {_main(remote)}" and _main(remote) != landed, answer
    assert not w.folder.exists()
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free", freed
    assert "cannot-land" in loop.STOPS
    assert loop.STOPS is ledger.STOPS is stops.STOPS

    # This walk counts no lines of rudnik/: the one budget does, and grants this spec +30 in the grants right above its
    # base (a later spec's grant may follow it there, spec 208).
    lines = (ROOT / "tests" / "test_module_budget.py").read_text("utf-8").splitlines()
    base = next(
        n
        for n, line in enumerate(lines)
        if line.startswith("RUDNIK_LINES_BEFORE_143 = ")
    )
    first = base
    while first > 0 and lines[first - 1].startswith("# "):
        first -= 1
    assert GRANT in lines[first:base], lines[base - 3 : base + 1]


def test_a_move_under_the_lease_stops_and_a_lease_left_behind_goes_stale(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    w = _another(tmp_path, remote, f, WAITER, "2b3c4d5e")
    late = _another(tmp_path, remote, f, LATE, "3c4d5e6f")
    mover = _other_clone(tmp_path, remote, "mover")

    # f holds the lease after two moves, and main is moved anyway under its third gate: moved, the ref free, and the
    # settle stops f as `moved` on its third turn. No fourth gate, no landing.
    _moved_twice(mover, f)
    _regate(f)
    moved = _move(mover, 3)
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == moved
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free", freed
    assert "lease" not in f.status, f.status
    loop.settle(f, answer)
    stopped = f.status.get("stopped")
    assert isinstance(stopped, dict) and stopped.get("code") == "moved", f.status
    assert f.status.get("step") == "landing", f.status
    assert _landed(f) == []

    # A lease left behind LEASE_HOURS + 1 h ago is stale: the next landing lands and its push frees the ref.
    tree = _git("--git-dir", str(remote), "rev-parse", "main^{tree}")
    back = f"@{int(time.time() - (land.LEASE_HOURS + 1) * 3600)} +0000"
    dated = {**os.environ, "GIT_COMMITTER_DATE": back, "GIT_AUTHOR_DATE": back}
    stale = subprocess.run(
        ["git", "--git-dir", str(remote), "commit-tree", tree, "-m", f"lease {MOVER}"],
        env=dated,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    _ = _git("--git-dir", str(remote), "update-ref", LANDING, stale)
    _regate(w)
    answer = land.land(w)
    assert answer == f"landed {_main(remote)}", answer
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free" and freed[0] != stale, freed

    # A landing that read the ref free, and a second clone takes the lease before its push: the push is refused whole,
    # a wait on the remote, main as it was and no `moved` turn.
    _regate(late)
    main = _main(remote)
    made = land._commit  # pyright: ignore[reportPrivateUsage]

    def then_the_lease_is_taken(*args: object) -> str:
        commit = made(*args)  # pyright: ignore[reportArgumentType]
        taker = _other_clone(tmp_path, remote, "taker")
        taken = _git(
            "-C", str(taker), "commit-tree", "HEAD^{tree}", "-m", f"lease {MOVER}"
        )
        _ = _git("-C", str(taker), "push", "-q", "-f", "origin", f"{taken}:{LANDING}")
        return commit

    monkeypatch.setattr(land, "_commit", then_the_lease_is_taken)
    answer = land.land(late)
    words = answer.split()
    assert words[0] == "wait" and words[2] == "remote", answer
    assert _main(remote) == main
    held = _landing(remote)
    assert held is not None and held[1].split() == ["lease", MOVER], held
    loop.settle(late, answer)
    assert "moved" not in _turns(late), late.status
    assert late.status.get("stopped") is None and late.status.get("step") == "landing"
    assert late.folder.is_dir()

    # A landing that read the ref free, and a second clone moves main before its push, the ref left free: the push is
    # refused whole, but no lease stands, so it is moved, one `moved` turn, and the ref as it was.
    tree = _git("--git-dir", str(remote), "rev-parse", "main^{tree}")
    free = _git("--git-dir", str(remote), "commit-tree", tree, "-m", "free")
    _ = _git("--git-dir", str(remote), "update-ref", LANDING, free)

    def then_main_moves(*args: object) -> str:
        commit = made(*args)  # pyright: ignore[reportArgumentType]
        _ = _move(mover, 4)
        return commit

    monkeypatch.setattr(land, "_commit", then_main_moves)
    with late.hold() as status:
        status["step"] = "landing"
    answer = land.land(late)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) != main and _landed(late) == []
    assert _landing(remote) == (free, "free")
    loop.settle(late, answer)
    assert _turns(late).get("moved") == 1, late.status
    assert late.status.get("step") == "gated" and late.status.get("stopped") is None


def test_a_lease_step_the_remote_refuses_or_never_answers_is_a_wait(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 186's review: every landing-ref step that fails is `wait - remote`, and a lease stays held until freed."""
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    late = _another(tmp_path, remote, f, LATE, "3c4d5e6f")
    w = _another(tmp_path, remote, f, WAITER, "2b3c4d5e")
    mover = _other_clone(tmp_path, remote, "mover")

    # The holder's free is refused by the remote: it keeps its lease and waits, then frees it and stops.
    _moved_twice(mover, f)
    held = _landing(remote)
    assert held is not None and held[1].split() == ["lease", SPEC], held
    hook = remote / "hooks" / "pre-receive"
    _ = hook.write_text(
        f'#!/bin/sh\nwhile read -r _ _ ref; do [ "$ref" = {LANDING} ] && exit 1; done\nexit 0\n',
        "utf-8",
    )
    hook.chmod(0o755)
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    assert _landing(remote) == held and f.status.get("lease") == held[0], f.status
    loop.settle(f, answer)
    assert f.status.get("stopped") is None and _turns(f).get("moved") == 2, f.status
    hook.unlink()
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free" and "lease" not in f.status, freed
    loop.settle(f, answer)
    stopped = f.status.get("stopped")
    assert isinstance(stopped, dict) and stopped.get("code") == "moved", f.status

    # The ref read again after a refused push never answers: a wait, main as it was, no turn.
    _regate(late)
    run, made = land._git, land._commit  # pyright: ignore[reportPrivateUsage]
    pushes: list[str] = []
    moved: list[str] = []

    def then_main_moves(*args: object) -> str:
        commit = made(*args)  # pyright: ignore[reportArgumentType]
        moved.append(_move(mover, 3))
        return commit

    def stalled_read(
        repo: Path, *args: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        pushes.extend(args[:1] if args[0] == "push" else [])
        if args[0] == "ls-remote" and pushes:
            raise subprocess.TimeoutExpired(["git", *args], 120)
        return run(repo, *args, env=env)

    with monkeypatch.context() as patch:
        patch.setattr(land, "_commit", then_main_moves)
        patch.setattr(land, "_git", stalled_read)
        answer = land.land(late)
    assert answer.split()[:3] == ["wait", "-", "remote"] and pushes, answer
    assert [_main(remote)] == moved and _landed(late) == []
    loop.settle(late, answer)
    assert "moved" not in _turns(late) and late.status.get("stopped") is None

    # The push that takes the lease never answers: a wait, and the next landing takes it.
    _regate(w)
    _ = _move(mover, 4)
    answer = land.land(w)
    assert answer.split()[0] == "moved", answer
    loop.settle(w, answer)
    _ = _move(mover, 5)

    def stalled_push(
        repo: Path, *args: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == "push":
            raise subprocess.TimeoutExpired(["git", *args], 120)
        return run(repo, *args, env=env)

    with w.hold() as status:
        status["step"] = "landing"
    with monkeypatch.context() as patch:
        patch.setattr(land, "_git", stalled_push)
        answer = land.land(w)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    assert _landing(remote) == freed
    answer = land.land(w)
    assert answer.split()[0] == "moved", answer
    taken = _landing(remote)
    assert taken is not None and taken[1].split() == ["lease", WAITER], taken
    assert w.status.get("lease") == taken[0], w.status


def test_a_refused_lease_take_on_a_free_ref_is_a_wait_and_spends_no_turn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 207: a second `moved` whose lease take the remote refuses, no other lease standing, takes no turn."""
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    mover = _other_clone(tmp_path, remote, "mover")
    _ = _move(mover, 1)
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    loop.settle(f, answer)
    assert _turns(f).get("moved") == 1 and "lease" not in f.status, f.status

    # Main moves again with the ref free, and a pre-receive hook refuses every push to the ref: no lease was taken, so
    # the answer is a wait on the remote, not `moved`, and the settle counts no second turn.
    tree = _git("--git-dir", str(remote), "rev-parse", "main^{tree}")
    free = _git("--git-dir", str(remote), "commit-tree", tree, "-m", "free")
    _ = _git("--git-dir", str(remote), "update-ref", LANDING, free)
    hook = remote / "hooks" / "pre-receive"
    _ = hook.write_text(
        f'#!/bin/sh\nwhile read -r _ _ ref; do [ "$ref" = {LANDING} ] && exit 1; done\nexit 0\n',
        "utf-8",
    )
    hook.chmod(0o755)
    _ = _move(mover, 2)
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    assert _landing(remote) == (free, "free") and "lease" not in f.status, f.status
    loop.settle(f, answer)
    assert _turns(f).get("moved") == 1 and f.status.get("stopped") is None, f.status

    # The remote takes the push again: the take goes, then `moved`, and the settle counts turn two.
    hook.unlink()
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    taken = _landing(remote)
    assert taken is not None and taken[1].split() == ["lease", SPEC], taken
    assert f.status.get("lease") == taken[0], f.status
    loop.settle(f, answer)
    assert _turns(f).get("moved") == 2, f.status
    assert f.status.get("step") == "gated" and f.status.get("stopped") is None


def test_a_holder_whose_stale_lease_was_cleared_takes_none_on_its_third_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 207: the holder's third gate outlives LEASE_HOURS, another landing clears its lease and lands; the holder's
    third `moved` takes no new lease, so the stopped feature blocks no landing."""
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    w = _another(tmp_path, remote, f, WAITER, "2b3c4d5e")
    mover = _other_clone(tmp_path, remote, "mover")
    _moved_twice(mover, f)
    _regate(f)

    # f's lease, dated LEASE_HOURS + 1 h back: stale, as after a third gate that long.
    tree = _git("--git-dir", str(remote), "rev-parse", "main^{tree}")
    back = f"@{int(time.time() - (land.LEASE_HOURS + 1) * 3600)} +0000"
    dated = {**os.environ, "GIT_COMMITTER_DATE": back, "GIT_AUTHOR_DATE": back}
    stale = subprocess.run(
        ["git", "--git-dir", str(remote), "commit-tree", tree, "-m", f"lease {SPEC}"],
        env=dated,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    _ = _git("--git-dir", str(remote), "update-ref", LANDING, stale)
    with f.hold() as status:
        status["lease"] = stale

    # w reads the lease stale, lands, and its atomic push frees the ref.
    _regate(w)
    answer = land.land(w)
    assert answer == f"landed {_main(remote)}", answer
    freed = _landing(remote)
    assert freed is not None and freed[1] == "free", freed

    # f's third land: main moved under its gate, the ref free and not its own. `moved`, no lease taken, f stopped.
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    after = _landing(remote)
    assert after is not None and after[1] == "free", after
    assert "lease" not in f.status, f.status
    loop.settle(f, answer)
    stopped = f.status.get("stopped")
    assert isinstance(stopped, dict) and stopped.get("code") == "moved", f.status
    assert _landed(f) == []


def test_a_lease_take_that_timed_out_yet_went_through_is_kept_on_the_retry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 207's review: the second `moved`'s take reaches the remote but never answers; the retry keeps that lease."""
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)
    mover = _other_clone(tmp_path, remote, "mover")
    assert _move(mover, 1) == _main(remote)
    with f.hold() as status:
        status["step"] = "landing"
    loop.settle(f, land.land(f))
    assert _turns(f).get("moved") == 1, f.status
    run = land._git  # pyright: ignore[reportPrivateUsage]

    def pushed_then_stalled(
        repo: Path, *args: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        done = run(repo, *args, env=env)
        if args[0] == "push":
            raise subprocess.TimeoutExpired(["git", *args], 120)
        return done

    assert _move(mover, 2) == _main(remote)
    with f.hold() as status:
        status["step"] = "landing"
    with monkeypatch.context() as patch:
        patch.setattr(land, "_git", pushed_then_stalled)
        answer = land.land(f)
    assert answer.split()[:3] == ["wait", "-", "remote"], answer
    taken = _landing(remote)
    assert taken is not None, remote
    assert taken[1].split() == ["lease", SPEC], taken
    assert f.status.get("lease") == taken[0], f.status
    loop.settle(f, answer)

    # The retry finds its own lease on the ref: it keeps it and answers `moved`, and the settle counts turn two.
    with f.hold() as status:
        status["step"] = "landing"
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _landing(remote) == taken
    assert f.status.get("lease") == taken[0], f.status
    loop.settle(f, answer)
    assert _turns(f).get("moved") == 2, f.status
    assert f.status.get("step") == "gated"
