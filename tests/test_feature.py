"""A feature is one folder and one status file: `rudnik.feature` walked over a project added from the kit's remote."""

import importlib
import io
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

JUSTFILE = "check:\n    echo ok\n"
SPEC = "019-a-feature-is-one-folder-and-one-status-file"
CLAIM = "0a1b2c3d"
COMMON = ("at", "box", "project", "spec", "kind")
WRITERS = 8
CHILD_SECONDS = 30

# A second process on the same status file: it waits for its go file when one is named, then sets key to value in a hold,
# reading nothing before the hold so that the hold alone stands between it and a lost change.
_WRITER = """
import sys, time
from pathlib import Path
from rudnik import feature
project, spec, key, value, go = sys.argv[1:6]
if go:
    while not Path(go).exists():
        time.sleep(0.005)
f = feature.Feature(project, spec)
with f.hold() as status:
    time.sleep(0.02)
    status[key] = value
"""


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _project(
    tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[dict[str, str], str]:
    """The kit's home as this process's environment and a project brought in by `rudnik add` from the kit's remote."""
    kit = importlib.import_module("kit")
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    remote = Path(kit.remote(tmp, {"justfile": JUSTFILE}))
    cli = importlib.import_module("rudnik.cli")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    return env, remote.name.removesuffix(".git")


def _names(listed: Iterable[Any]) -> list[str]:
    """features() as spec names, whether it lists names or Feature objects."""
    return [item if isinstance(item, str) else item.spec for item in listed]


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(ROOT), os.environ.get("PYTHONPATH")])
    )
    return env


def _writer(
    project: str, spec: str, key: str, value: str, go: str = ""
) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-c", _WRITER, project, spec, key, value, go],
        env=_child_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _finish(child: subprocess.Popen[str]) -> None:
    try:
        out, err = child.communicate(timeout=CHILD_SECONDS)
    except subprocess.TimeoutExpired:
        child.kill()
        out, err = child.communicate()
        pytest.fail(f"a writer was still waiting after {CHILD_SECONDS} s: {err}")
    assert child.returncode == 0, (out, err)


def test_a_feature_keeps_its_state_in_one_file_and_its_history_in_the_ledger(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env, name = _project(tmp_path, capsys, monkeypatch)
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    state = tmp_path / "state"
    folder = state / name / "features" / SPEC

    # The branch starts at a commit that is not the clone's tip: the kit's own commit, under the one `add` pushed.
    tip = project.git(name, "rev-parse", "origin/main").stdout.strip()
    sha = project.git(name, "rev-parse", "origin/main^").stdout.strip()
    assert sha and sha != tip, (sha, tip)

    assert SPEC not in _names(feature.features(name))
    feature.start(name, SPEC, sha, CLAIM)
    f = feature.Feature(name, SPEC)
    assert folder.is_dir()
    for part in ("repo", "tree", "work", "homes", "deps"):
        where = Path(getattr(f, part)).resolve()
        assert where.is_relative_to(folder.resolve()), (part, where)
    assert _git(env, "--git-dir", str(f.repo), "rev-parse", f"refs/heads/{SPEC}") == sha
    assert (
        _git(env, "--git-dir", str(f.repo), "rev-parse", "--is-bare-repository")
        == "true"
    )
    status = f.status
    assert status["claim"] == CLAIM, status
    assert status["authors"] == [], status
    assert (status["step"], status["round"], status["base"]) == ("building", 0, sha), (
        status
    )
    assert (
        json.loads((Path(f.work) / "status.json").read_text(encoding="utf-8")) == status
    )
    assert SPEC in _names(feature.features(name))

    # Two records, one from the module and one from the feature, each with the five common fields and its own.
    feature.log(name, SPEC, "take", claim="c0", round=0)
    f.log("take", claim="c1", round=1)
    records = list(feature.records(name))
    assert [r["kind"] for r in records] == ["take", "take"], records
    for record in records:
        assert all(field in record for field in COMMON), record
        assert (record["project"], record["spec"]) == (name, SPEC), record
    assert [r["round"] for r in records] == [0, 1], records

    # A crash left half a line; the next record is still a line of its own, and the torn one is skipped.
    ledgers = [
        p for p in (state / name).rglob("ledger.jsonl") if not p.is_relative_to(folder)
    ]
    assert len(ledgers) == 1, ledgers
    ledger = ledgers[0]
    with ledger.open("a", encoding="utf-8") as handle:
        _ = handle.write('{"at": "2026-11-13T09:00:00Z", "kind": "gat')
    f.log("gate", verdict="green", seconds=1, green=True)
    last = json.loads(ledger.read_text(encoding="utf-8").splitlines()[-1])
    assert (last["kind"], last["green"], last["spec"]) == ("gate", True, SPEC), last
    assert [r["kind"] for r in feature.records(name)] == ["take", "take", "gate"]

    # The sandbox hands files in tree/.rudnik/: a regular file within the cap is read; a link out, or a file over the cap, is not.
    handoff = Path(f.tree) / ".rudnik"
    handoff.mkdir(parents=True, exist_ok=True)
    (handoff / "note").write_bytes(b"done\n")
    assert feature.handed(f, "note", 64) == b"done\n"
    secret = tmp_path / "secret"
    secret.write_bytes(b"the host's own file\n")
    (handoff / "link").symlink_to(secret)
    assert feature.handed(f, "link", 1024) is None
    (handoff / "big").write_bytes(b"x" * 65)
    assert feature.handed(f, "big", 64) is None
    assert feature.handed(f, "big", 65) == b"x" * 65

    # The landing removes the folder; the history stays in the ledger.
    f.remove()
    assert not folder.exists()
    assert secret.read_bytes() == b"the host's own file\n"
    assert SPEC not in _names(feature.features(name))
    assert [r["kind"] for r in feature.records(name)] == ["take", "take", "gate"]


def test_two_writers_of_one_status_both_keep_their_change(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, name = _project(tmp_path, capsys, monkeypatch)
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    feature.start(name, SPEC, sha, CLAIM)
    f = feature.Feature(name, SPEC)
    status_file = Path(f.work) / "status.json"

    # This process read the status a while ago; another sets `gated` since; this one's hold keeps both.
    stale = f.status
    _finish(_writer(name, SPEC, "gated", "green"))
    assert "gated" not in stale
    assert f.status["gated"] == "green"
    with f.hold() as status:
        status["reviewed"] = "clean"
    on_disk = json.loads(status_file.read_text(encoding="utf-8"))
    assert (on_disk["gated"], on_disk["reviewed"]) == ("green", "clean"), on_disk
    assert on_disk["claim"] == CLAIM, on_disk

    # Eight processes let go at once, each adding its own key: all eight keys are there.
    go = tmp_path / "go"
    children = [
        _writer(name, SPEC, f"writer{n}", str(n), str(go)) for n in range(WRITERS)
    ]
    time.sleep(0.3)
    go.touch()
    for child in children:
        _finish(child)
    status = f.status
    assert {k: status.get(k) for k in (f"writer{n}" for n in range(WRITERS))} == {
        f"writer{n}": str(n) for n in range(WRITERS)
    }, status
    assert (status["gated"], status["reviewed"]) == ("green", "clean"), status

    # A hold that raises writes nothing, and the lock is free for the next process and for this one.
    before = status_file.read_bytes()
    with pytest.raises(RuntimeError), f.hold() as status:
        status["broken"] = "half"
        status["claim"] = "ffffffff"
        raise RuntimeError("the step died inside its hold")
    assert status_file.read_bytes() == before
    _finish(_writer(name, SPEC, "after", "yes"))
    with f.hold() as status:
        status["mine"] = "too"
    status = f.status
    assert (status["after"], status["mine"], status["claim"]) == ("yes", "too", CLAIM)
    assert "broken" not in status

    # The status is a copy to read: changing it, or setting it, writes nothing; there is no save, only the hold.
    before = status_file.read_bytes()
    copy = f.status
    copy["round"] = 99
    try:
        f.status = {"step": "landed"}
    except AttributeError:
        pass
    assert status_file.read_bytes() == before
    assert feature.Feature(name, SPEC).status["round"] == 0
    writers = [
        attr
        for attr in dir(feature.Feature)
        if any(word in attr.lower() for word in ("save", "write", "dump"))
    ]
    assert writers == [], writers
