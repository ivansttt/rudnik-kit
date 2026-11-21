"""Spec 113: every test environment turns the phone off. The conftest sets RUDNIK_NO_ALERTS for the whole run, the kit's
scratch home keeps it while it strips every other RUDNIK_* variable, and the real kit's environment holds it from its
constructor on, so no test can reach a phone (fake alerts once did)."""

import importlib.util
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Protocol, cast

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _HasEnv(Protocol):
    env: dict[str, str]


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_test_environment_turns_the_phone_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The run itself: tests/conftest.py set it at import, before this test began.
    assert "RUDNIK_NO_ALERTS" in os.environ, (
        "the test run's own environment does not turn the phone off"
    )

    # The scratch home: it strips every RUDNIK_* of the caller's, yet keeps the phone off.
    kit = _load("spec113_kit", HERE / "kit.py")
    monkeypatch.setenv("RUDNIK_FOO", "caller's")
    home = cast(Callable[[Path], dict[str, str]], kit.home)
    env = home(tmp_path / "scratch")
    assert "RUDNIK_FOO" not in env, "kit.home kept a RUDNIK_* variable of the caller's"
    assert "RUDNIK_NO_ALERTS" in env, (
        "kit.home builds an environment that can reach a phone"
    )

    # The real kit, constructed and not entered: its environment holds the variable from the constructor on.
    # The gate has no podman or docker; a stand-in on PATH lets the constructor run, and it calls no runtime.
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    podman = fake_bin / "podman"
    _ = podman.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    podman.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(fake_bin), os.environ["PATH"]]))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    real = _load("spec113_real_kit", HERE / "real" / "kit.py")
    made = cast(Callable[[], _HasEnv], real.Kit)()
    made_env = made.env
    assert "RUDNIK_NO_ALERTS" in made_env, (
        "the real kit's environment can reach a phone"
    )
