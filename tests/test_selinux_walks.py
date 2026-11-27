"""Spec 302: a walk's box has SELinux off unless the walk turns it on (tests/conftest.py's _no_host_selinux), so a host with
SELinux on, such as a stock Fedora, runs the units as any other host does; tests/real labels its folders for real."""

from pathlib import Path

import pytest

from rudnik import mounts


def test_a_walk_labels_nothing_whatever_the_hosts_selinux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The probe reads a folder no host has, never the host's selinuxfs.
    assert mounts.SELINUX_FS != Path("/sys/fs/selinux"), mounts.SELINUX_FS
    assert not (mounts.SELINUX_FS / "enforce").exists(), mounts.SELINUX_FS
    # A walk's PATH holds its own stand-ins and no chcon: its folder is left as it is, not refused for want of a label.
    bare = tmp_path / "bin"
    bare.mkdir()
    monkeypatch.setenv("PATH", str(bare))
    tree = tmp_path / "tree"
    tree.mkdir()
    mounts._label_for_containers(tree)  # pyright: ignore[reportPrivateUsage]
