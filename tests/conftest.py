"""A unit over the bound fails `just check` here, in the builder's own run, before any gate sees it: the owner
rules out slow tests, and no allowance list exists. The bound is FLEET_UNIT_SECONDS (60 by default); a project that
needs another number states it in its justfile's check recipe. No plugin: a hook of pytest's own."""

import os
import sysconfig
from pathlib import Path

import pytest

os.environ["RUDNIK_NO_ALERTS"] = "1"
# Spec 318: no walk shows a token to Claude's usage endpoint.
os.environ["RUDNIK_NO_CLAUDE_USAGE"] = "1"
# Spec 202: a plug-in installed in this interpreter's site folders never answers a walk; a walk's own site folder does.
os.environ["RUDNIK_PLUGINS_SKIP"] = os.pathsep.join(
    dict.fromkeys(
        os.path.realpath(sysconfig.get_paths()[k]) for k in ("purelib", "platlib")
    )
)

BOUND = float(os.environ.get("FLEET_UNIT_SECONDS", "60"))
REAL = Path(__file__).resolve().parent / "real"


@pytest.fixture(autouse=True)
def _no_host_selinux(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A walk's box has SELinux off unless the walk turns it on (test_sandbox's stand-in): on a host where it is on, mounts
    would label each walk's folders with the host's chcon, which a walk's own PATH lacks. tests/real labels for real."""
    if REAL not in Path(request.node.path).resolve().parents:
        monkeypatch.setattr("rudnik.mounts.SELINUX_FS", Path(os.devnull) / "selinux")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    if rep.when == "call" and rep.passed and call.duration > BOUND:
        rep.outcome = "failed"
        rep.longrepr = f"{item.nodeid} took {call.duration:.0f} s, over the {BOUND:.0f} s bound: a slow test is a defect"
