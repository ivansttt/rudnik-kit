"""A release is proved only when its own tests pass in the sandbox (spec 341).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported: config.toml says
sandbox = "none", so rudnik/sandbox.py runs each release's .rudnik.toml `setup` and `check` on this machine, as it runs a
project's when no container is in use."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    PROVED,
    Box,
)

from rudnik import sandbox


def test_a_release_is_proved_only_when_its_own_tests_pass_in_the_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)

    # v0.2.0 holds an empty `proved`, a doctor-only proof from before spec 341: the pass proves it again. Its check passes
    # only in v0.2.0's tree, run in a clone of it with a repository of its own at the tag, the tree itself left as the
    # switch needs it.
    home = box.updates / "v0.2.0"
    home.mkdir(parents=True)
    (home / "proved").touch()
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    assert sandbox.NO_SANDBOX in said, said
    assert box.log()[-1]["result"] == "proved", box.log()
    assert (home / "proved").read_text(encoding="utf-8") != ""
    assert (home / "check" / ".git").is_dir()
    tag = box.git(box.origin, "rev-parse", "v0.2.0^{commit}")
    assert box.git(home / "check", "rev-parse", "HEAD") == tag
    assert (
        box.git(home / "tree", "status", "--porcelain", "--untracked-files=all") == ""
    )

    # A release whose doctor is green and whose own check fails is rejected with the check's last line, never proved.
    box.release("v0.2.1", 'check = "echo kit-tests-red; exit 1"\n')
    code, said = box.update(capsys)
    assert code == 0, said
    assert "update: v0.2.1 rejected: its tests failed: kit-tests-red" in said, said
    assert box.rejected() == ["v0.2.1"], box.rejected()
    assert not (box.updates / "v0.2.1" / "proved").exists()
    assert box.log()[-1]["result"] == "rejected", box.log()

    # A setup that fails is no verdict: neither proved nor rejected, the next pass tries again.
    box.release("v0.2.2", 'setup = "echo kit-setup-red; exit 1"\ncheck = "true"\n')
    code, said = box.update(capsys)
    assert code == 0, said
    assert "update: v0.2.2 not yet: its setup failed: kit-setup-red" in said, said
    assert "v0.2.2" not in box.rejected()
    assert not (box.updates / "v0.2.2" / "proved").exists()

    # A release whose .rudnik.toml names no check, or does not parse, has no tests to pass: rejected.
    box.release("v0.2.3", "")
    code, said = box.update(capsys)
    assert code == 0, said
    assert "update: v0.2.3 rejected: its .rudnik.toml names no check" in said, said
    box.release("v0.2.5", "check = \n")
    code, said = box.update(capsys)
    assert code == 0, said
    assert "update: v0.2.5 rejected: its .rudnik.toml names no check" in said, said
    assert box.rejected() == ["v0.2.1", "v0.2.3", "v0.2.5"], box.rejected()

    # A check red once and green when run again, as a busy box's timing can make it, proves the release.
    box.release(
        "v0.2.4",
        'check = "test -e .red-once || { touch .red-once; echo kit-flake; exit 1; }"\n',
    )
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.4") in said, said
