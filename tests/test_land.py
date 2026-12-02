"""A green, reviewed branch lands on `main` as fetched (spec 025): `land.land` walked over a feature started from
the kit's remote with one built commit, judged green by the real gate (no sandbox) and reviewed clean by another
family, while other clones of the remote move `main` and its order line under it."""

import importlib
import io
import json
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit
from test_steps import _home

from rudnik import call, cli, conf, feature, gate, order, project, sandbox

# Imported at the top, so a load record names rudnik/land.py.
try:
    from rudnik import land as _land_module
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    _land_module = None

SPEC = "081-the-tally-counts-each-rivet-once"
SPEC_TEXT = "# The tally counts each rivet once\n\n## What\nOne a rivet.\n\n## Files\n- rivets.py\n"
CLAIM = "0a1b2c3d"
OTHER_CLAIM = "5e6f7a8b"
SAME_BOX_CLAIM = "9c0d1e2f"
OTHER_BOX = "other-box"
BUILDER_MODEL = "kit-claude-builder-7"
REVIEWER_MODEL = "kit-gpt-reviewer-3"
BOX = socket.gethostname().split(".")[0]


def _land() -> ModuleType:
    assert _land_module is not None, "rudnik/land.py does not exist yet"
    return importlib.import_module("rudnik.land")


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _feature(
    tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[feature.Feature, Path, str]:
    """A project added from the kit's remote whose order holds SPEC under this box's CLAIM, and a feature on it
    with one built commit, gated green here and reviewed clean by `openai`; the feature, the remote and the head."""
    env = _home(tmp, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
    monkeypatch.setattr(call, "before", [])
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True)
    codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )
    files = {
        "justfile": "check:\n    echo ok\n",
        ".rudnik.toml": 'check = "true"\n',
        f"specs/{SPEC}.md": SPEC_TEXT,
        order.ORDER: f"next 82\n{SPEC} {BOX} building {CLAIM}\n",
    }
    remote = Path(kit.remote(tmp, files))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    name = remote.name.removesuffix(".git")
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")

    base = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, base, CLAIM)
    work = tmp / "built"
    _ = _git("clone", "-q", "--branch", SPEC, str(f.repo), str(work))
    (work / "rivets.py").write_text("def tally(r): return len(set(r))\n", "utf-8")
    _ = _git("-C", str(work), "add", "rivets.py")
    _ = _git("-C", str(work), "commit", "-q", "-m", "the tally")
    _ = _git("-C", str(work), "push", "-q", "origin", SPEC)
    head = _git("-C", str(work), "rev-parse", "HEAD")
    with f.hold() as status:
        status["head"] = head
        status["round"] = 1
        status["authors"] = ["anthropic"]
        status["builders"] = [BUILDER_MODEL]
        status["waited"] = {"paused": 130}
        status["reviewed"] = {"head": head, "model": REVIEWER_MODEL, "family": "openai"}
    _regate(f)
    return f, remote, head


def _regate(f: feature.Feature) -> None:
    """Run the real gate on the main of now and save its green record, as the loop's judge would."""
    line, record = gate.run(f)
    assert line == "green", line
    with f.hold() as status:
        status["gated"] = record


def _main(remote: Path) -> str:
    return _git("--git-dir", str(remote), "rev-parse", "refs/heads/main")


def _show(remote: Path, rev: str, path: str) -> str:
    return _git("--git-dir", str(remote), "show", f"{rev}:{path}")


def _order_line(remote: Path, rev: str = "main") -> list[str]:
    """The words after SPEC on its line of the order file at rev."""
    words = order.Order(_show(remote, rev, order.ORDER)).specs().get(SPEC)
    assert words is not None, _show(remote, rev, order.ORDER)
    return words


def _other_clone(tmp: Path, remote: Path, name: str) -> Path:
    return kit.clone(remote, tmp / name, kit.home(tmp))


def _change_order(
    tmp: Path, remote: Path, name: str, apply: Callable[[order.Order], object]
) -> str:
    """Another box changes the order on the remote's main; the commit it pushed."""
    clone = _other_clone(tmp, remote, name)
    assert order.change(clone, apply, f"{name} changes the order"), name
    return _main(remote)


def _landed(f: feature.Feature) -> list[dict[str, object]]:
    return [
        record
        for record in feature.records(f.project)
        if record["kind"] == "landed" and record["spec"] == SPEC
    ]


def _seconds(waited: object) -> object:
    """The seconds a `waited` holds: a number as it is, a table of wait codes summed."""
    if isinstance(waited, dict):
        return sum(v for v in waited.values() if isinstance(v, int | float))
    return waited


def test_a_judged_head_lands_in_one_commit_with_its_order_line_and_its_trailers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    land = _land()
    f, remote, head = _feature(tmp_path, capsys, monkeypatch)
    short = head[:12]

    # A new commit on the remote's main first: moved, and nothing pushed.
    other = _other_clone(tmp_path, remote, "elsewhere")
    (other / "NOTES.md").write_text("another feature landed\n", "utf-8")
    _ = _git("-C", str(other), "add", "NOTES.md")
    _ = _git("-C", str(other), "commit", "-q", "-m", "Land 080-notes")
    _ = _git("-C", str(other), "push", "-q", "origin", "main")
    moved_main = _main(remote)
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == moved_main
    assert f.folder.is_dir()
    assert _landed(f) == []

    # A commit that looks like this feature's landing in all but its order line is no landing of it.
    _ = _git("-C", str(other), "fetch", "-q", str(f.repo), f"refs/heads/{SPEC}")
    _ = _git("-C", str(other), "merge", "-q", "--no-ff", "--no-edit", head)
    tree = _git("-C", str(other), "rev-parse", "HEAD^{tree}")
    fake_message = f"Land {SPEC}\n\nBranch-Commit: {head}\nTested-On: {moved_main}\n"
    fake = _git(
        "-C",
        str(other),
        *("commit-tree", tree, "-p", moved_main, "-p", head, "-m", fake_message),
    )
    _ = _git("-C", str(other), "push", "-q", "origin", f"{fake}:refs/heads/main")
    assert _order_line(remote) == [BOX, "building", CLAIM]
    answer = land.land(f)
    assert answer.split()[0] != "landed", answer
    assert _main(remote) == fake
    assert f.folder.is_dir()
    assert _landed(f) == []

    # Judged again on the main of now, it lands in one commit on top of it.
    _regate(f)
    judged_main = fake
    backup = tmp_path / "folder-before-the-push"
    _ = shutil.copytree(f.folder, backup, symlinks=True)
    answer = land.land(f)
    assert answer.split()[0] == "landed", answer
    landed = _main(remote)
    assert landed != fake
    assert landed.startswith(answer.split()[1]), (answer, landed)
    parents = _git("--git-dir", str(remote), "rev-list", "--parents", "-n1", landed)
    assert parents.split()[1:] == [judged_main, head]
    assert _show(remote, landed, "rivets.py") == "def tally(r): return len(set(r))"
    assert _order_line(remote, landed) == ["landed", short]
    message = _git("--git-dir", str(remote), "log", "-1", "--format=%B", landed)
    assert message.splitlines()[0] == f"Land {SPEC}", message
    trailers = _git(
        "--git-dir",
        str(remote),
        *("log", "-1", "--format=%(trailers:only,unfold)", landed),
    ).splitlines()
    assert f"Branch-Commit: {head}" in trailers, message
    assert f"Tested-On: {judged_main}" in trailers, message
    assert any(
        line.startswith("Built-By:") and BUILDER_MODEL in line for line in trailers
    ), message
    assert any(
        line.startswith("Reviewed-By:") and REVIEWER_MODEL in line for line in trailers
    ), message
    assert not f.folder.exists()
    [record] = _landed(f)
    assert landed.startswith(str(record["commit"])) and len(str(record["commit"])) >= 12
    assert record["claim"] == CLAIM
    assert record["rounds"] == 1
    assert record["authors"] == ["anthropic"]
    assert record["reviewer"] == "openai"
    assert _seconds(record["waited"]) == 130, record

    # The push done and the folder put back as before it: found again, nothing pushed, one record. The builder's
    # home holds a read-only module cache, as `go mod download` leaves one: the folder goes all the same (spec 362).
    _ = shutil.copytree(backup, f.folder, symlinks=True)
    cache = f.homes / "build" / "go" / "pkg" / "mod" / "example.com" / "m@v1.0.0"
    cache.mkdir(parents=True)
    (cache / "go.mod").write_text("module example.com/m\n", "utf-8")
    for folder in (cache, *cache.parents[:3]):
        folder.chmod(0o555)
    answer = land.land(f)
    assert answer.split()[0] == "landed", answer
    assert _main(remote) == landed
    assert len(_landed(f)) == 1
    assert not f.folder.exists()

    # As a crash before the record would leave things: the record is written, once.
    ledger = conf.state_dir() / f.project / feature.LEDGER
    kept = [
        line
        for line in ledger.read_text("utf-8").splitlines()
        if json.loads(line).get("kind") != "landed"
    ]
    ledger.write_text("".join(line + "\n" for line in kept), "utf-8")
    assert _landed(f) == []
    _ = shutil.copytree(backup, f.folder, symlinks=True)
    answer = land.land(f)
    assert answer.split()[0] == "landed", answer
    assert _main(remote) == landed
    [again] = _landed(f)
    assert again["claim"] == CLAIM
    assert landed.startswith(str(again["commit"]))
    assert not f.folder.exists()

    # The landing found again in place of it, the same but for its Branch-Commit trailers (spec 52-025-review-left).
    # Another head's beside this head's: no landing, nothing pushed, nothing written.
    ledger.write_text("".join(line + "\n" for line in kept), "utf-8")
    _ = shutil.copytree(backup, f.folder, symlinks=True)

    def _relanded(extra: str) -> str:
        """landed's tree, parents and message with one more trailer line, made the remote's main."""
        commit = _git(
            "--git-dir",
            str(remote),
            *("commit-tree", f"{landed}^{{tree}}", "-p", judged_main, "-p", head),
            *("-m", f"{message}\n{extra}\n"),
        )
        _ = _git("--git-dir", str(remote), "update-ref", "refs/heads/main", commit)
        return commit

    conflicting = _relanded(f"Branch-Commit: {judged_main}")
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == conflicting
    assert f.folder.is_dir()
    assert _landed(f) == []

    # This head's trailer written twice: this feature's landing, gone on with at step 7 as one with one trailer.
    twice = _relanded(f"Branch-Commit: {head}")
    assert _git(
        "--git-dir",
        str(remote),
        *("log", "-1", "--format=%(trailers:key=Branch-Commit,valueonly)", twice),
    ).splitlines() == [head, head]
    answer = land.land(f)
    assert answer == f"landed {twice}", answer
    assert _main(remote) == twice
    [recovered] = _landed(f)
    assert recovered["commit"] == twice
    assert recovered["claim"] == CLAIM
    assert not f.folder.exists()

    # A remote that is gone: wait.
    _ = shutil.copytree(backup, f.folder, symlinks=True)
    _ = remote.rename(remote.with_name("gone.git"))
    answer = land.land(f)
    assert answer.split()[0] == "wait", answer
    assert f.folder.is_dir()


def test_a_landing_needs_its_claim_and_a_reviewer_that_never_wrote(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    land = _land()
    f, remote, _ = _feature(tmp_path, capsys, monkeypatch)

    # The line freed and taken by another box under a new claim, then judged again here on that main: lost.
    def to_other(o: order.Order) -> None:
        o.free({CLAIM})
        o.take(SPEC, OTHER_BOX, OTHER_CLAIM)

    taken = _change_order(tmp_path, remote, "other", to_other)
    _regate(f)
    answer = land.land(f)
    assert answer.split()[0] == "lost", answer
    assert _main(remote) == taken
    assert _order_line(remote) == [OTHER_BOX, "building", OTHER_CLAIM]
    assert f.folder.is_dir()

    # The line taken again under this very box's name with a new claim: lost as well.
    def to_same_box(o: order.Order) -> None:
        o.free({OTHER_CLAIM})
        o.take(SPEC, BOX, SAME_BOX_CLAIM)

    retaken = _change_order(tmp_path, remote, "same", to_same_box)
    _regate(f)
    answer = land.land(f)
    assert answer.split()[0] == "lost", answer
    assert _main(remote) == retaken
    assert _order_line(remote) == [BOX, "building", SAME_BOX_CLAIM]

    # The claim back as this feature's, but its reviewer's family among the authors: moved, the review removed.
    def back(o: order.Order) -> None:
        o.free({SAME_BOX_CLAIM})
        o.take(SPEC, BOX, CLAIM)

    mine = _change_order(tmp_path, remote, "back", back)
    _regate(f)
    with f.hold() as status:
        status["authors"] = ["anthropic", "openai"]
    answer = land.land(f)
    assert answer.split()[0] == "moved", answer
    assert _main(remote) == mine
    assert _order_line(remote) == [BOX, "building", CLAIM]
    assert "reviewed" not in f.status
    assert f.folder.is_dir()
    assert _landed(f) == []
