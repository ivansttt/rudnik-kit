"""Spec 014's edges: a builder's home that could not be set aside stays stuck whatever its container does to it."""

import contextlib
import errno
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import cast

import pytest

from rudnik import conf, creds, sandbox

LEFT = "left-by-the-stuck-call"


def test_a_stuck_home_whose_container_cleared_its_mode_is_never_a_builders_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The container outlives its call and, as the home's owner, sets its home back to mode 700 after the kit
    failed to rename it: the next Codex build still starts in a new home (the review of spec 48, dbf7db38291b)."""
    tmp = tmp_path.resolve()
    for name, place in (
        ("HOME", "home"),
        ("RUDNIK_CONFIG", "config"),
        ("RUDNIK_STATE", "state"),
    ):
        monkeypatch.setenv(name, str(tmp / place))
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    state = conf.state_dir().resolve()
    tree = state / "trees" / "f"
    homes = state / "features" / "f" / "homes"
    for folder in (tree, homes):
        folder.mkdir(parents=True)
    build = homes / "build-codex"
    boxed = creds.box(tree, "build", homes, "build")
    real = sandbox.wrapper
    renamed = os.rename

    @contextlib.contextmanager
    def would_not_end(
        tree: Path,
        kind: str,
        home: Path | None = None,
        deps: Path | None = None,
        hosts: list[str] | None = None,
    ) -> Iterator[sandbox.Wrap]:
        with real(tree, kind, home, deps, hosts) as wrap:
            yield wrap
        raise sandbox.Cannot("the container would not end")

    def denied(src: object, *args: object, **kwargs: object) -> object:
        name = os.fsdecode(cast("str", src))
        if "build-codex" in name:
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), name)
        return cast("Callable[..., object]", renamed)(src, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(sandbox, "wrapper", would_not_end)
        patch.setattr(os, "rename", denied)
        with pytest.raises(sandbox.Cannot), boxed("codex"):
            _ = (build / LEFT).write_text("the stuck call\n", encoding="utf-8")
    # The surviving container clears any mark the kit put on the home it still holds.
    build.chmod(creds.HOME_MODE)

    with boxed("codex"):
        assert not (build / LEFT).exists(), "the next build ran in the stuck home"
    stuck = sorted(homes.glob("stuck-build-codex-*"))
    assert len(stuck) == 1, sorted(p.name for p in homes.iterdir())
    assert (stuck[0] / LEFT).read_text(encoding="utf-8") == "the stuck call\n"
