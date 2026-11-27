"""`rudnik push` with no project named, in a clone whose origin ends in a held project's name, pushes that project (spec 298);
anywhere else on a box of two projects it still asks for the name."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rudnik import cli, project
from rudnik.verbs import push

# The source this file tests, opened at collection: the gate's load record names only what was opened.
SOURCE_TEXT = (ROOT / "rudnik/verbs/push.py").read_text(encoding="utf-8")


def _clone(folder: Path, origin: str | None) -> Path:
    _ = subprocess.run(["git", "init", "-q", str(folder)], check=True)
    if origin is not None:
        _ = subprocess.run(
            ["git", "-C", str(folder), "remote", "add", "origin", origin], check=True
        )
    return folder


def _stalled(*args: object, **kwargs: object) -> object:
    raise subprocess.TimeoutExpired(["git"], project.GIT_TIMEOUT_SECONDS)


def test_push_with_no_name_in_a_clone_lands_its_project_and_elsewhere_asks_for_the_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(project, "projects", lambda: ["rudnik-demo", "toy"])
    landed: list[tuple[str, Path]] = []
    monkeypatch.setattr(
        push, "_commit", lambda name, here: landed.append((name, here)) or 0
    )
    mine = _clone(
        tmp_path / "mine", "git@example.invalid:team/toy"
    )  # any url form: the name decides
    monkeypatch.chdir(mine)
    assert cli.main(["push"]) == 0
    assert landed == [("toy", mine)]

    elsewhere = _clone(tmp_path / "elsewhere", None)
    monkeypatch.chdir(elsewhere)
    _ = capsys.readouterr()
    assert cli.main(["push"]) == cli.EXIT_REFUSED
    assert (
        "push needs a project's name: this box holds rudnik-demo, toy"
        in capsys.readouterr().err
    )
    assert landed == [("toy", mine)]

    # A name given still wins over the clone's origin.
    monkeypatch.chdir(mine)
    assert cli.main(["push", "rudnik-demo"]) == 0
    assert landed[-1] == ("rudnik-demo", mine)

    # A stalled git reading the origin is no such clone: the same refusal, no traceback.
    monkeypatch.setattr(push.subprocess, "run", _stalled)
    assert cli.main(["push"]) == cli.EXIT_REFUSED
    assert (
        "push needs a project's name: this box holds rudnik-demo, toy"
        in capsys.readouterr().err
    )
    assert len(landed) == 2


def test_an_origin_inherited_from_git_config_finds_no_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(project, "projects", lambda: ["rudnik-demo", "toy"])
    landed: list[str] = []
    monkeypatch.setattr(push, "_commit", lambda name, here: landed.append(name) or 0)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "remote.origin.url")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "git@example.invalid:team/toy")
    outside = tmp_path / "outside"
    outside.mkdir()
    for folder in (outside, _clone(tmp_path / "no-origin", None)):
        monkeypatch.chdir(folder)
        _ = capsys.readouterr()
        assert cli.main(["push"]) == cli.EXIT_REFUSED
        assert (
            "push needs a project's name: this box holds rudnik-demo, toy"
            in capsys.readouterr().err
        )
    assert landed == []


def test_an_origin_the_clone_includes_from_its_own_config_finds_its_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project, "projects", lambda: ["rudnik-demo", "toy"])
    landed: list[str] = []
    monkeypatch.setattr(push, "_commit", lambda name, here: landed.append(name) or 0)
    mine = _clone(tmp_path / "mine", None)
    with (mine / ".git/config").open("a", encoding="utf-8") as config:
        _ = config.write("[include]\n\tpath = origin.conf\n")
    _ = (mine / ".git/origin.conf").write_text(
        '[remote "origin"]\n\turl = git@example.invalid:team/toy\n', encoding="utf-8"
    )
    monkeypatch.chdir(mine)
    assert cli.main(["push"]) == 0
    assert landed == ["toy"]


def test_an_origin_with_a_newline_in_its_path_finds_its_project_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project, "projects", lambda: ["rudnik-demo", "toy"])
    landed: list[str] = []
    monkeypatch.setattr(push, "_commit", lambda name, here: landed.append(name) or 0)
    # A newline in a folder's name is part of the url: the record is the whole url, never its lines.
    for origin in (
        "/srv/team\narchive/toy",
        "/srv/rudnik-demo\nlocal\t/srv/archive/toy",
        "/srv/rudnik-demo\nglobal\t/srv/archive/toy",
    ):
        mine = _clone(tmp_path / f"mine-{len(landed)}", origin)
        monkeypatch.chdir(mine)
        assert cli.main(["push"]) == 0
    assert landed == ["toy", "toy", "toy"]
