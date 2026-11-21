"""The loop's verbs in this process (spec 026): `rudnik run --once` takes a ready spec, and `rudnik step` builds it
and answers `built` in work/step.result, so the loop, its verbs and rudnik.ticks run where the test can see them.

The walk also shows each fact judged again where it is acted on: a take is refused when another box takes a spec
that shares a file after this box fetched, and a child whose pid no status recorded (a loop that died after its
spawn) is found by its command line, so it is neither started twice nor left running when its line is withdrawn."""

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    ANOTHER_CLAIM,
    BOX,
    JUSTFILE,
    _alive,
    _Box,
    _claim,
    _end_ours,
    _ours,
    _spec,
    _takes,
    _until,
)

from rudnik import call, cli, conf, feature, loop, order, project

RIVAL_BOX = "another-box"
CHILD_END_SECONDS = 10
# The in-process round and the round of the child no status recorded; a second builder would make it three.
BUILD_CALLS = 2


def test_run_once_takes_a_ready_spec_and_its_step_builds_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = "001-the-feature-says-what-it-is"
    rival = "002-another-box-takes-a-shared-file"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt"\n',
        f"specs/{spec}.md": _spec("The feature says what it is", ["feature.txt"]),
        f"specs/{rival}.md": _spec("Another box takes it", ["feature.txt"]),
        order.ORDER: f"next 3\n{spec} ready\n{rival} ready\n",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    children: list[subprocess.Popen[bytes]] = []
    monkeypatch.setattr(call, "before", [])
    try:
        # Another box takes the rival, which shares feature.txt, just after this tick fetched: the push is judged
        # on the main it goes on, so the spec is not taken and its folder is gone.
        fetch = project.fetch

        def fetch_then_rival(name: str) -> None:
            fetch(name)
            monkeypatch.setattr(project, "fetch", fetch)
            box.set_line({rival: [RIVAL_BOX, "building", ANOTHER_CLAIM]})

        monkeypatch.setattr(project, "fetch", fetch_then_rival)
        assert cli.main(["run", "--once"]) == 0, capsys.readouterr().err
        assert box.line(spec) == ["ready"]
        assert box.line(rival) == [RIVAL_BOX, "building", ANOTHER_CLAIM]
        assert box.held() == []
        assert box.records(spec, "take") == []

        box.set_line({rival: ["withdrawn"]})
        # The rival withdrawn, one tick takes the spec: its folder, its claim on the order line, one take record; no child yet.
        assert cli.main(["run", "--once"]) == 0, capsys.readouterr().err
        claim = _claim(box, spec)
        assert box.line(spec) == [BOX, "building", claim]
        assert box.held() == [spec]
        assert len(_takes(box, spec, claim)) == 1
        f = feature.Feature(box.name, spec)
        assert f.status.get("step") == "building"
        assert "child" not in f.status

        # The step's child, run here: the build round commits and the answer is one line in work/step.result.
        assert cli.main(["step", box.name, spec]) == 0, capsys.readouterr().err
        assert (f.work / loop.RESULT).read_text(encoding="utf-8") == "built\n"
        assert f"claude {spec}" in box.model_calls()
        assert any(
            record.get("role") == "build" and record.get("state") == "ok"
            for record in box.records(spec, "call")
        ), box.records(spec, "call")

        # A loop that died after its spawn and before it recorded the pid: the status names a child with no pid.
        (box.control / f"{spec}.sleep").touch()
        (f.work / loop.RESULT).unlink()
        with f.hold() as status:
            status["child"] = {}
        child = subprocess.Popen(
            ["rudnik", "step", box.name, spec],
            cwd=f.folder,
            env=box.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        children.append(child)
        assert _until(lambda: box.sleeping(spec) is not None), f.status
        sleeper = box.sleeping(spec)
        assert sleeper is not None

        # The next tick finds it by its command line and records it; it starts no second builder.
        assert cli.main(["run", "--once"]) == 0, capsys.readouterr().err
        recorded = f.status.get("child")
        assert conf.is_table(recorded), f.status
        assert recorded.get("pid") == child.pid, (recorded, child.pid)
        assert box.model_calls().count(f"claude {spec}") == BUILD_CALLS, (
            box.model_calls()
        )

        # Its line withdrawn, the next tick ends it, its claude with it, and removes the folder.
        box.set_line({spec: ["withdrawn"]})
        assert cli.main(["run", "--once"]) == 0, capsys.readouterr().err
        assert not f.folder.exists()
        assert not _alive(sleeper)
        assert _ours(box.tmp, within=f.folder) == []
        assert child.wait(timeout=CHILD_END_SECONDS) != 0
    finally:
        _end_ours(box.tmp)
        for each in children:
            _ = each.wait(timeout=CHILD_END_SECONDS)
