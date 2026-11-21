"""The kit's edges: a remote keeps every file it is given, calls at once each take their own answer, and a relative folder still works."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
kit = importlib.import_module("kit")

CALLS_AT_ONCE = 8


def test_a_remote_keeps_files_its_own_gitignore_would_drop(tmp_path: Path) -> None:
    env = kit.home(tmp_path)
    origin = kit.remote(tmp_path, {".gitignore": "*.txt\n", "a.txt": "one\n"})
    work = kit.clone(origin, tmp_path / "work", env)
    assert (work / "a.txt").read_text(encoding="utf-8") == "one\n"


def test_calls_at_once_each_take_their_own_answer(tmp_path: Path) -> None:
    env = kit.home(tmp_path)
    answers = [f"echo answer-{n}" for n in range(1, CALLS_AT_ONCE + 1)]
    kit.model(tmp_path, "claude", *answers)
    running = [
        subprocess.Popen(
            ["claude", f"--call-{n}"],
            env=env,
            cwd=tmp_path,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        for n in range(CALLS_AT_ONCE)
    ]
    outputs = [
        call.communicate(f"prompt {n}\n", timeout=30)[0]
        for n, call in enumerate(running)
    ]
    assert sorted(outputs) == sorted(
        f"answer-{n}\n" for n in range(1, CALLS_AT_ONCE + 1)
    )
    calls = tmp_path / "calls" / "claude"
    prompts = {p.read_text(encoding="utf-8") for p in calls.glob("*.prompt")}
    assert prompts == {f"prompt {n}\n" for n in range(CALLS_AT_ONCE)}


def test_a_relative_folder_works_from_any_working_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    scratch = Path("scratch")
    env = kit.home(scratch)
    assert Path(env["HOME"]).is_absolute()
    assert Path(env["PATH"].split(":")[0]).is_absolute()
    origin = kit.remote(scratch, {"a.txt": "one\n"})
    assert origin.is_absolute()
    work = kit.clone(origin, scratch / "work", env)
    assert work.is_absolute()
    cli = kit.model(scratch, "claude", "echo first")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    done = subprocess.run(
        [str(cli)],
        input="hi\n",
        env=env,
        cwd=elsewhere,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert (done.returncode, done.stdout) == (0, "first\n"), done
    assert (tmp_path / "scratch" / "calls" / "claude" / "1.prompt").read_text(
        encoding="utf-8"
    ) == "hi\n"
