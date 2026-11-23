"""`remove` takes a project off this box (spec 239): spec 65's walk, ticked by `rudnik run --once` in this process,
with the user's `rudnik remove` given between ticks.

The fakes are spec 027's. A build that sleeps notes its pid in control/<spec>.pid and sleeps, so the feature's child,
`rudnik step <project> <spec>`, runs until something ends it."""

import json
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    _alive,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_stop_by_hand import SLEEPS  # pyright: ignore[reportImplicitRelativeImport]
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, feature, order, project, take

SPEC = "001-a-feature"
# A moment long enough for a call that is not waiting on a lock to have ended.
WAITS_SECONDS = 1.0


def _hand(box: _Walk, *args: str) -> tuple[int, str, str]:
    """`rudnik <args>` in this process: its exit code, its stdout and its stderr."""
    _ = box.capsys.readouterr()
    code = cli.main(list(args))
    said = box.capsys.readouterr()
    return code, said.out, said.err


def _builds(box: _Walk) -> bool:
    """Whether the sleeping build has noted a pid that is alive."""
    noted = box.control / f"{SPEC}.pid"
    return noted.exists() and _alive(int(noted.read_text(encoding="utf-8")))


def _under_the_taking_lock(
    box: _Walk, call: Callable[[], object], held: Callable[[], bool] = lambda: True
) -> list[object]:
    """Run call in a thread while this thread holds the project's taking lock: it must wait for the lock (held still
    true meanwhile), then end. What it returned, or what it raised."""
    got: list[object] = []

    def run() -> None:
        try:
            got.append(call())
        except BaseException as err:  # noqa: BLE001 - the walk reads what was raised
            got.append(err)

    worker = threading.Thread(target=run, daemon=True)
    with conf.locked(conf.state_dir() / box.name / "features"):
        worker.start()
        time.sleep(WAITS_SECONDS)
        assert worker.is_alive() and got == [], ("did not wait on the taking lock", got)
        assert held(), "acted before it had the taking lock"
    worker.join(timeout=60)
    assert not worker.is_alive(), "still waits after the taking lock was let go"
    return got


def test_remove_takes_a_project_off_this_box_and_add_brings_it_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{SPEC}.md": _spec(SPEC, "001.txt"),
        order.ORDER: f"next 2\n{SPEC} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(SPEC, SLEEPS.format(control=box.control, spec=SPEC))

        # One tick takes the spec and the next starts its builder, which sleeps.
        _ = box.tick()
        _ = box.tick()
        assert _until(lambda: _builds(box)), (box.held(), box.model_calls())

        # A project whose feature this box holds is not removed: the refusal names it and says to withdraw it.
        code, out, err = _hand(box, "remove", box.name)
        assert code == cli.EXIT_REFUSED, (code, out, err)
        assert SPEC in err and "withdraw" in err, err
        assert box.name in project.projects(), project.projects()
        # No project, two, and one this box has not: each refused by the verb itself.
        for args in ([], [box.name, "another"]):
            code, out, err = _hand(box, "remove", *args)
            assert code == cli.EXIT_REFUSED, (args, code, out, err)
            assert "remove takes one project" in err, (args, err)
        code, out, err = _hand(box, "remove", "not-here")
        assert code == cli.EXIT_REFUSED, (code, out, err)
        assert "no project 'not-here' here" in err, err
        assert box.name in project.projects(), project.projects()

        # The line withdrawn, the next tick ends the feature; the ledger stays.
        box.set_line({SPEC: ["withdrawn"]})
        _ = box.step()
        assert feature.features(box.name) == [], box.held()
        ledger = conf.state_dir() / box.name / feature.LEDGER
        assert ledger.is_file(), ledger

        # `remove` waits for the taking lock, then deletes the clone and nothing else.
        got = _under_the_taking_lock(
            box,
            lambda: _hand(box, "remove", box.name),
            lambda: box.name in project.projects(),
        )
        assert len(got) == 1 and isinstance(got[0], tuple), got
        code, out, err = got[0]  # pyright: ignore[reportUnknownVariableType]
        assert code == 0, (code, out, err)
        assert out.startswith(f"{box.name}: removed from this box"), out
        assert str(box.remote) not in out + err, (out, err)
        assert box.name not in project.projects(), project.projects()
        assert not project.main(box.name).exists()
        assert ledger.is_file(), ledger

        # A tick after it ticks nothing of the project; the board does not show it; a second remove is refused.
        before = box.main()
        _ = box.tick()
        assert box.main() == before
        code, out, err = _hand(box, "status")
        assert code == 0, (code, out, err)
        shown = [row for row in out.splitlines() if row.startswith(box.name)]
        assert shown == [], out
        code, out, err = _hand(box, "remove", box.name)
        assert code == cli.EXIT_REFUSED, (code, out, err)
        assert "no project" in err, err

        # A take that reaches the project as its clone has gone waits for the taking lock, then takes nothing.
        got = _under_the_taking_lock(
            box,
            lambda: take._take_one(box.name, SPEC, "origin/main", BOX),  # pyright: ignore[reportPrivateUsage]
        )
        assert got == [None], got
        assert feature.features(box.name) == [], box.held()
        assert box.main() == before

        # `add` of the same url brings it back, its ledger found again.
        code, out, err = _hand(box, "add", str(box.remote), "--yes")
        assert code == 0, (code, out, err)
        assert box.name in project.projects(), project.projects()
        assert ledger.is_file(), ledger
    finally:
        _end_ours(box.tmp)

    # The README's demo line names the verb, and the README grows by no line.
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(text.split("\n")) - text.endswith("\n") == 152
    demo = [row for row in text.split("\n") if row.startswith("rudnik demo")]
    assert len(demo) == 1 and "rudnik remove <project>" in demo[0], demo
