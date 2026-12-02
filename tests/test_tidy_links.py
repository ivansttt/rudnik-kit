"""The daily tidy takes the mount links whose folders are gone (spec 317).

The kit's home is tests/test_steps.py's `_home`; the temporary folder, where the links folder lies, is one of the test's
own. The links are made and given again as a run gets them, by `mounts._link_to`; the tidy is the loop's `tidy.tick`."""

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import conf, mounts
from rudnik.ticks import tidy


def test_the_daily_tidy_takes_a_mount_link_whose_folder_is_gone_a_day_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = _home(tmp_path, monkeypatch)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    (conf.state_dir() / "demo").mkdir(parents=True)
    work = tmp_path / "work"
    folders = {name: work / name for name in ("kept", "gone", "fresh", "old", "given")}
    for folder in folders.values():
        folder.mkdir(parents=True)
    link_to = mounts._link_to  # pyright: ignore[reportPrivateUsage]
    links = {name: link_to(folder) for name, folder in folders.items()}
    assert {link.parent for link in links.values()} == {
        temp / mounts.MOUNT_LINKS.format(uid=os.getuid())
    }, links
    two_days = time.time() - 2 * tidy.DAY
    for name in ("gone", "old", "given"):
        os.utime(links[name], (two_days, two_days), follow_symlinks=False)
    # A run given a link made two days ago gets that same link, stamped now.
    assert link_to(folders["given"]) == links["given"], links["given"]
    for name in ("gone", "fresh", "given"):
        shutil.rmtree(folders[name])

    tidy.tick("demo")

    # A link made two days ago whose folder is gone goes; one whose folder is there stays, however old; a link made or
    # given today stays though its folder is gone, as a run may be about to mount it.
    left = {name for name, link in links.items() if link.is_symlink()}
    assert left == {"kept", "fresh", "old", "given"}, left
    assert links["kept"].readlink() == folders["kept"], links["kept"]

    # The tidy is once a day: a second tick the same day takes nothing.
    os.utime(links["fresh"], (two_days, two_days), follow_symlinks=False)
    tidy.tick("demo")
    assert links["fresh"].is_symlink(), links["fresh"]
