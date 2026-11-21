"""take never refuses a bundle in silence: a `.rudnik` that is no real folder is named in work/take.log."""

import os
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_tree import (  # the locked walk's own setup
    JUSTFILE,
    NO_HOOKS,
    SPEC,
    _git,  # pyright: ignore[reportPrivateUsage]
    _project,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import build, conf, feature, project

CLAIM = "0a1b2c3d"


def test_take_names_a_handoff_that_is_no_real_folder_in_the_take_log(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env, _, name = _project(tmp_path, {"justfile": JUSTFILE}, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    build.give(f)
    handoff = Path(f.tree) / feature.HANDOFF
    take_log = Path(f.work) / "take.log"
    in_tree = ["-C", str(f.tree), *NO_HOOKS]
    _ = (Path(f.tree) / "work.txt").write_text("the builder's work\n", encoding="utf-8")
    _ = _git(env, *in_tree, "add", "work.txt")
    _ = _git(env, *in_tree, "commit", "-q", "-m", "the builder's commit")

    def lines() -> list[str]:
        if not take_log.exists():
            return []
        return take_log.read_text(encoding="utf-8").splitlines()

    # .rudnik a link to a folder inside the tree: take's sandbox writes out.bundle there, and the host names the link.
    elsewhere = Path(f.tree) / "elsewhere"
    elsewhere.mkdir()
    shutil.rmtree(handoff)
    handoff.symlink_to(elsewhere, target_is_directory=True)
    assert build.take(f) is None
    assert (elsewhere / "out.bundle").exists()
    assert len(lines()) == 1, lines()
    assert ".rudnik is a link" in lines()[0], lines()

    # .rudnik a plain file: no bundle can be read, and the line says why.
    os.unlink(handoff)
    _ = handoff.write_bytes(b"not a folder\n")
    assert build.take(f) is None
    assert len(lines()) == 2, lines()
    assert ".rudnik is not a folder" in lines()[1], lines()
