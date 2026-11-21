"""give refuses, as cli.Refused, when the host may not look at the tree's handoff folder."""

import importlib
import os
from pathlib import Path

import pytest

from rudnik import cli, conf
from tests.test_tree import CLAIM, JUSTFILE, SPEC, _build, _project


def test_a_handoff_the_host_may_not_look_at_is_a_refusal_of_give_not_a_crash(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    _env, _remote, name = _project(
        tmp_path, {"justfile": JUSTFILE}, capsys, monkeypatch
    )
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    handoff = os.path.abspath(Path(f.tree) / feature.HANDOFF)
    real_lstat = os.lstat

    def lstat(path: str | os.PathLike[str], **options: int | None) -> os.stat_result:
        if os.path.abspath(path) == handoff:
            raise PermissionError(13, "Permission denied", str(path))
        return real_lstat(path, **options)

    monkeypatch.setattr(os, "lstat", lstat)
    with pytest.raises(cli.Refused, match="handed no bundle: Permission denied"):
        build.give(f)
