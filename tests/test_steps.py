"""The gate and the review run side by side, and one parent saves (spec 024): `steps.judge` walked over a feature
started from the kit's remote with one built commit, no sandbox and the kit's scripted `codex`; and `project.fetch`
walked with a `git` on the PATH that records each fetch."""

import importlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit
from test_role import _fake, _say

from rudnik import call, cli, conf, feature, gate, project, review, sandbox

# Imported at the top, so a load record names rudnik/steps.py.
try:
    from rudnik import steps as _steps_module
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    _steps_module = None

SPEC = "081-the-tally-counts-each-rivet-once"
SPEC_TEXT = "# The tally counts each rivet once\n\n## What\nOne a rivet.\n\n## Files\n- rivets.py\n"
JUSTFILE = "check:\n    echo ok\n"
CLAIM = "0a1b2c3d"
CLEAN = '{"findings": []}'
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "KIMI_",
    "DEEPSEEK_",
    "MOONSHOT_",
)
OTHER_KEY = "another-process-wrote-this"
GATE_BROKE = "the gate's own disk is gone 3e9f"

# The marks each replaced end carries, so the answer shows whose text it holds.
RED = "RED-the-check-said-5c2a"
CANNOT = "CANNOT-podman-is-gone-8d1e"
GATE_RAISED = "GATE-RAISED-lost-the-merge-1b7f"
FOUND = "FOUND-tally-counts-twice-6a3c"
WAIT = "WAIT-rate-limited-2e9d"
FAILED = "FAILED-no-answer-4f0b"
REVIEW_RAISED = "REVIEW-RAISED-lost-the-clone-9c6e"
UNTIL = "1900000000"


def _steps() -> ModuleType:
    assert _steps_module is not None, "rudnik/steps.py does not exist yet"
    return importlib.import_module("rudnik.steps")


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _home(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The kit's home as this process's environment, with no vendor's variable left."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_", *VENDOR_PREFIXES)):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return env


def _feature(
    tmp: Path,
    check: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[feature.Feature, str]:
    """No sandbox, two ready seats, a project added from the kit's remote whose check is `check`, and a feature
    on it with one built commit that `anthropic` wrote; the feature and its head."""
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
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps(check)}\n",
        f"specs/{SPEC}.md": SPEC_TEXT,
    }
    remote = Path(kit.remote(tmp, files))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    name = remote.name.removesuffix(".git")
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    # The venv a deps folder gets first costs seconds a run and is not what is judged here.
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
        status["authors"] = ["anthropic"]
    return f, head


def _hold_elsewhere(f: feature.Feature, key: str) -> None:
    """Another process adds key to the status in its own hold."""
    script = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "from rudnik import feature\n"
        "with feature.Feature(sys.argv[2], sys.argv[3]).hold() as status:\n"
        "    status[sys.argv[4]] = 'kept'\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script, str(ROOT), f.project, f.spec, key],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr


def _forget(f: feature.Feature, **put: object) -> None:
    """Clear both results from the status, then set put."""
    with f.hold() as status:
        _ = status.pop("gated", None)
        _ = status.pop("reviewed", None)
        status.update(put)


def test_a_green_gate_and_a_clean_review_are_both_saved_in_either_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = _steps()
    slow_check = tmp_path / "slow-check"
    check = f"if [ -e {shlex.quote(str(slow_check))} ]; then sleep 2; fi; true"
    f, head = _feature(tmp_path, check, capsys, monkeypatch)
    status_path = Path(f.work) / feature.STATUS
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(
        tmp_path,
        "codex",
        _say(CLEAN),
        f"sleep 2; {_say(CLEAN)}",
        _say(CLEAN),
        _say(CLEAN),
    )

    # Every write of the status file this process makes, when and from which thread.
    writes: list[float] = []
    real_write = conf.write_atomic

    def write(path: Path, text: str, mode: int = 0o600) -> None:
        if Path(path).resolve() == status_path.resolve():
            writes.append(time.monotonic())
        real_write(path, text, mode)

    monkeypatch.setattr(conf, "write_atomic", write)

    # When each task started and returned; while the gate's task runs, another process holds the status.
    spans: dict[str, tuple[float, float]] = {}
    real_gate, real_review = gate.run, review.run

    def gate_run(g: feature.Feature) -> Any:
        began = time.monotonic()
        got = real_gate(g)
        _hold_elsewhere(g, OTHER_KEY)
        spans["gate"] = (began, time.monotonic())
        return got

    def review_run(g: feature.Feature) -> Any:
        began = time.monotonic()
        got = real_review(g)
        spans["review"] = (began, time.monotonic())
        return got

    monkeypatch.setattr(gate, "run", gate_run)
    monkeypatch.setattr(review, "run", review_run)

    for case, first in (("the check sleeps", "review"), ("codex sleeps", "gate")):
        if case == "the check sleeps":
            slow_check.touch()
        else:
            slow_check.unlink()
        _forget(f)
        with f.hold() as status:
            _ = status.pop(OTHER_KEY, None)
        writes.clear()
        spans.clear()

        answer = steps.judge(f)

        assert answer == "green", (case, answer)
        assert set(spans) == {"gate", "review"}, (case, spans)
        last = "gate" if first == "review" else "review"
        assert spans[first][1] < spans[last][1], (case, spans)
        # Side by side: each started before the other returned.
        assert spans["gate"][0] < spans["review"][1], (case, spans)
        assert spans["review"][0] < spans["gate"][1], (case, spans)
        status = f.status
        gated, reviewed = status.get("gated"), status.get("reviewed")
        assert isinstance(gated, dict) and gated.get("head") == head, (case, status)
        assert gated.get("verdict") == "green", (case, status)
        assert isinstance(reviewed, dict) and reviewed.get("head") == head, (
            case,
            status,
        )
        # judge's own hold wrote once, after both tasks had returned; the other process's key is still there.
        assert len(writes) == 1, (case, writes)
        assert writes[0] >= max(end for _, end in spans.values()), (case, writes, spans)
        assert status.get(OTHER_KEY) == "kept", (case, status)

    # A gate that raises: raised with its line, no gated, and the review's clean result still saved.
    def gate_raises(g: feature.Feature) -> Any:
        raise cli.Refused(GATE_BROKE)

    monkeypatch.setattr(gate, "run", gate_raises)
    _forget(f)
    answer = steps.judge(f)
    assert answer.startswith("raised ") and GATE_BROKE in answer, answer
    status = f.status
    assert "gated" not in status, status
    reviewed = status.get("reviewed")
    assert isinstance(reviewed, dict) and reviewed.get("head") == head, status

    # The table: each of the gate's four ends beside each of the review's, a review that raises among them.
    old_review = {"head": head, "model": "kit-old", "family": "openai"}
    new_review = {"head": head, "model": "kit-new", "family": "openai"}

    def gate_end(end: str) -> Any:
        lines = {
            "green": "green",
            "red": f"red the check exited 1\n{RED}",
            "cannot": f"cannot {CANNOT}",
        }

        def run(g: feature.Feature) -> Any:
            if end == "raised":
                raise RuntimeError(GATE_RAISED)
            record = {"main": "m" * 40, "head": head, "merge": "g" * 40}
            return lines[end], {**record, "verdict": end}

        return run

    def review_end(end: str) -> Any:
        lines = {
            "findings": f"findings\nrivets.py:1 BUG {FOUND} (tally([7, 7]) is 2)",
            "wait": f"wait {UNTIL} rate_limit {WAIT}",
            "failed": f"failed error: {FAILED}",
        }

        def run(g: feature.Feature) -> Any:
            if end == "raises":
                raise RuntimeError(REVIEW_RAISED)
            if end == "clean":
                return "clean", dict(new_review)
            return lines[end], None

        return run

    for g_end in ("green", "red", "cannot", "raised"):
        for r_end in ("clean", "findings", "wait", "failed", "raises"):
            case = (g_end, r_end)
            monkeypatch.setattr(gate, "run", gate_end(g_end))
            monkeypatch.setattr(review, "run", review_end(r_end))
            _forget(f, reviewed=dict(old_review))

            answer = steps.judge(f)

            assert isinstance(answer, str), (case, answer)
            if g_end == "cannot":
                assert answer.startswith("cannot ") and CANNOT in answer, (case, answer)
            elif g_end == "red" and r_end == "findings":
                assert answer.startswith("red"), (case, answer)
                assert RED in answer and FOUND in answer, (case, answer)
                assert answer.index(RED) < answer.index(FOUND), (case, answer)
            elif g_end == "red":
                assert answer.startswith("red") and RED in answer, (case, answer)
                for mark in (WAIT, FAILED, REVIEW_RAISED):
                    assert mark not in answer, (case, answer)
            elif r_end == "findings":
                assert answer.startswith("findings") and FOUND in answer, (case, answer)
            elif g_end == "raised":
                assert answer.startswith("raised ") and GATE_RAISED in answer, (
                    case,
                    answer,
                )
            elif r_end == "failed":
                assert answer.startswith("failed ") and FAILED in answer, (case, answer)
            elif r_end == "raises":
                assert answer.startswith("failed ") and REVIEW_RAISED in answer, (
                    case,
                    answer,
                )
            elif r_end == "wait":
                assert answer.split()[:3] == ["wait", UNTIL, "rate_limit"], (
                    case,
                    answer,
                )
                assert WAIT in answer, (case, answer)
            else:
                assert answer == "green", (case, answer)

            status = f.status
            if g_end == "raised":
                assert "gated" not in status, (case, status)
            else:
                gated = status.get("gated")
                assert isinstance(gated, dict) and gated.get("verdict") == g_end, (
                    case,
                    status,
                )
            if r_end == "clean":
                assert status.get("reviewed") == new_review, (case, status)
            else:
                assert "reviewed" not in status, (case, status)


def _git_wrapper(tmp: Path, real: str, log: Path) -> Path:
    """tmp/wrap/git: a fetch records its start, sleeps a second, runs the real git and records its end."""
    folder = tmp / "wrap"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(
        f"#!{sys.executable}\n"
        "import os, sys, time\n"
        f"LOG, REAL = {str(log)!r}, {real!r}\n"
        "def note(what):\n"
        "    with open(LOG, 'a', encoding='utf-8') as out:\n"
        "        out.write(f'{what} {os.getpid()} {time.time():.6f}\\n')\n"
        "if 'fetch' not in sys.argv[1:]:\n"
        "    os.execv(REAL, [REAL, *sys.argv[1:]])\n"
        "import subprocess\n"
        "note('start')\n"
        "time.sleep(1)\n"
        "code = subprocess.run([REAL, *sys.argv[1:]]).returncode\n"
        "note('end')\n"
        "sys.exit(code)\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return folder


def _fetches(log: Path) -> list[tuple[float, float]]:
    """Each fetch's span, from its start to its end, in the order they started."""
    begun: dict[str, float] = {}
    spans: list[tuple[float, float]] = []
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    for line in lines:
        what, pid, at = line.split()
        if what == "start":
            begun[pid] = float(at)
        else:
            spans.append((begun.pop(pid), float(at)))
    assert not begun, f"a fetch never ended: {lines}"
    return sorted(spans)


def test_two_fetches_of_one_clone_run_one_after_the_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _home(tmp_path, monkeypatch)
    remote = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    name = "rivets"
    clone = project.main(name)
    clone.parent.mkdir(parents=True)
    _ = kit.clone(remote, clone, env)
    real = shutil.which("git")
    assert real is not None
    log = tmp_path / "fetches.log"
    wrap = _git_wrapper(tmp_path, real, log)
    monkeypatch.setenv("PATH", os.pathsep.join([str(wrap), os.environ["PATH"]]))

    # Two threads fetch the one clone at once: both succeed, one after the other.
    raised: list[BaseException] = []
    ready = threading.Barrier(2)

    def fetch() -> None:
        try:
            _ = ready.wait(timeout=30)
            project.fetch(name)
        except BaseException as err:  # noqa: BLE001 - the test reports whatever the fetch raised
            raised.append(err)

    threads = [threading.Thread(target=fetch) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=50)
    assert not any(thread.is_alive() for thread in threads), "a fetch never returned"
    assert not raised, raised
    spans = _fetches(log)
    assert len(spans) == 2, spans
    (_, first_end), (second_start, _) = spans
    assert first_end <= second_start, f"the two fetches overlapped: {spans}"

    # While another thread holds the clone's lock, a fetch does not start its git until the hold ends.
    log.unlink()
    waiting: list[BaseException] = []

    def fetch_later() -> None:
        try:
            project.fetch(name)
        except BaseException as err:  # noqa: BLE001 - the test reports whatever the fetch raised
            waiting.append(err)

    with conf.locked(project.main(name)):
        later = threading.Thread(target=fetch_later)
        later.start()
        time.sleep(1.5)
        assert not log.exists(), "a fetch ran its git while the clone's lock was held"
        released = time.time()
    later.join(timeout=30)
    assert not later.is_alive(), "the fetch never returned after the hold"
    assert not waiting, waiting
    spans = _fetches(log)
    assert len(spans) == 1, spans
    assert spans[0][0] >= released, (spans, released)
