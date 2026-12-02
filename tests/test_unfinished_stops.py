"""An unfinished stop is finished by the next tick (spec 62): the walk of spec 026 with the fakes of spec 027,
ticked by `rudnik run --once` in this process.

The `rudnik` the loop starts its children by notes each start, and a child of a spec with control/<spec>.<step>.die
dies with no answer at that step alone. While the test puts a folder where the project's ledger was, no record can be
read or written; the ledger is put back as it was."""

import contextlib
import shlex
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    ANOTHER_CLAIM,
    BOX,
    JUSTFILE,
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _script,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _commit,  # pyright: ignore[reportPrivateUsage]
    _one_stop,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, feature, order, stops

REFUSED = "001-a-stop-the-remote-refused"
UNRECORDED = "002-a-stop-the-ledger-would-not-take"
LANDS = "003-a-landing-keeps-its-folder"
RETAKEN = "004-a-stop-taken-again"
ALL = (REFUSED, UNRECORDED, LANDS, RETAKEN)
WHY_REFUSED = "stopped while the remote refused"
WHY_UNRECORDED = "stopped while the ledger was a folder"
MOST_TICKS = 6
FINISHING_STARTS = 3
LATER_TICKS = 10

# The `rudnik` the loop starts its children by: each start noted by its spec; a step told to die dies with no answer.
RUDNIK = """#!/bin/sh
if [ "$1" = step ]; then
    echo "$3" >> {starts}
    step=$(grep -o '"step": *"[a-z]*"' work/status.json | sed 's/.*"\\([a-z]*\\)"$/\\1/')
    if [ -e {control}/"$3".$step.die ]; then exit 3; fi
fi
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""
# The fake `codex` as `codex app-server` ends at once with no reading (spec 032's probe, once a tick), rather than
# hold each tick for its two seconds: the walk's ticks are many, and the probe is no part of it.
APP_SERVER = 'if [ "$1" = app-server ]; then exit 0; fi\n'


def _ledger(box: _Walk) -> Path:
    return conf.state_dir() / box.name / feature.LEDGER


def _ledger_away(box: _Walk) -> None:
    """A folder where the ledger was: no record can be read or appended."""
    ledger = _ledger(box)
    _ = ledger.rename(ledger.with_name(f"{ledger.name}.aside"))
    ledger.mkdir()


def _ledger_back(box: _Walk) -> None:
    ledger = _ledger(box)
    shutil.rmtree(ledger)
    _ = ledger.with_name(f"{ledger.name}.aside").rename(ledger)


def test_an_unfinished_stop_is_finished_and_a_landed_one_keeps_its_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        order.ORDER: "next 5\n" + "".join(f"{s} ready\n" for s in ALL),
    }
    for spec in ALL:
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    _script(
        box.tmp / "bin" / "rudnik",
        RUDNIK.format(
            python=shlex.quote(sys.executable),
            starts=shlex.quote(str(box.starts)),
            control=shlex.quote(str(box.control)),
        ),
    )
    codex = box.codex.read_text(encoding="utf-8")
    _script(box.codex, codex.replace("#!/bin/sh\n", "#!/bin/sh\n" + APP_SERVER, 1))
    try:
        box.builds(LANDS, _commit("003.txt", "the feature"))
        (box.control / f"{LANDS}.landing.die").touch()

        # One tick takes all four; none of them has started a child yet.
        _ = box.step()
        claims = {spec: _claim(box, spec) for spec in ALL}
        assert [box.started(s) for s in ALL] == [0, 0, 0, 0]

        # A stop of a feature whose line was taken again under another claim: nothing on the remote, no record.
        box.set_line({RETAKEN: [BOX, "building", ANOTHER_CLAIM]})
        before = box.main()
        with contextlib.suppress(cli.Refused, order.Lost, OSError):
            stops.stop(box.feature(RETAKEN), "blocked", "taken again under another")
        assert box.main() == before
        assert box.line(RETAKEN) == [BOX, "building", ANOTHER_CLAIM]
        assert box.records(RETAKEN, "stop") == []

        # A stop made while the remote refuses pushes: it stands in the status, and the line still says building.
        (box.control / "refuse-push").touch()
        with contextlib.suppress(cli.Refused, OSError):
            stops.stop(box.feature(REFUSED), "blocked", WHY_REFUSED)
        (box.control / "refuse-push").unlink()
        held = box.stopped(REFUSED)
        assert held.get("code") == "blocked", held
        assert held.get("claim") == claims[REFUSED], held
        assert box.line(REFUSED) == [BOX, "building", claims[REFUSED]]
        assert box.records(REFUSED, "stop") == []

        # A stop made while a folder stands where the ledger was: the line says stopped, and no record could be written.
        _ledger_away(box)
        with contextlib.suppress(cli.Refused, OSError):
            stops.stop(box.feature(UNRECORDED), "blocked", WHY_UNRECORDED)
        stopped_words = {
            REFUSED: [BOX, "stopped", claims[REFUSED], *WHY_REFUSED.split()],
            UNRECORDED: [BOX, "stopped", claims[UNRECORDED], *WHY_UNRECORDED.split()],
        }
        assert box.line(UNRECORDED) == stopped_words[UNRECORDED]
        assert box.stopped(UNRECORDED).get("claim") == claims[UNRECORDED]
        _ledger_back(box)
        assert box.records(UNRECORDED, "stop") == []

        # The next tick, the remote and the ledger back, finishes both: `stopped` pushed, one `stop` record each.
        # The feature taken again ends as in spec 026, and no record is written for it.
        _ = box.step()
        for spec in (REFUSED, UNRECORDED):
            assert box.line(spec) == stopped_words[spec], (spec, box.line(spec))
            stop = _one_stop(box, spec, claims[spec])
            assert stop.get("code") == "blocked", stop
            assert stop.get("stopped") == box.stopped(spec).get("at"), stop
        assert not box.folder(RETAKEN).exists(), box.held()
        assert box.line(RETAKEN) == [BOX, "building", ANOTHER_CLAIM]
        assert box.records(RETAKEN, "stop") == []

        # Two more ticks: no second record, nothing pushed, no child for a stopped feature.
        pushed = box.main()
        for _ in range(2):
            _ = box.step()
            assert box.main() == pushed
            for spec in (REFUSED, UNRECORDED):
                _ = _one_stop(box, spec, claims[spec])
                assert box.line(spec) == stopped_words[spec], (spec, box.line(spec))
                assert box.started(spec) == 0, spec

        # A landing child that dies with no answer before its push: `landing` again, the round as it was, main
        # unmoved.
        lands = box.feature(LANDS)
        ticks = 0
        while lands.status.get("step") != "landing":
            ticks += 1
            assert ticks <= MOST_TICKS, lands.status
            _ = box.step()
        status = lands.status
        assert status.get("stopped") is None, status
        round_before = status.get("round")
        assert isinstance(round_before, int), status
        assert box.main() == pushed
        assert box.line(LANDS) == [BOX, "building", claims[LANDS]]

        # The next child lands it; its push is held while the folder is copied as it was before its record.
        starts = box.started(LANDS)
        (box.control / f"{LANDS}.landing.die").unlink()
        (box.control / "hold-push").touch()
        _ = box.tick()
        status = lands.status
        assert status.get("step") == "landing", status
        assert status.get("round") == round_before, status
        assert status.get("stopped") is None, status
        assert _until((box.control / "push-waiting").exists), lands.status
        assert box.started(LANDS) == starts + 1
        backup = box.tmp / "a-landing-before-its-record"
        _ = shutil.copytree(lands.folder, backup, symlinks=True)
        (box.control / "hold-push").unlink()
        assert _until(lambda: not lands.folder.exists()), box.held()
        landed_words = box.line(LANDS)
        assert landed_words is not None and landed_words[0] == "landed", landed_words
        [landed] = box.records(LANDS, "landed")
        assert landed.get("claim") == claims[LANDS], landed
        assert landed.get("rounds") == round_before, landed
        landed_main = box.main()
        box.settle()

        # A landing child that died after its push and before its record, as in spec 026's walk, while a folder
        # stands where the ledger was: three children are started and each dies, and the folder is never lost.
        _ = shutil.copytree(backup, lands.folder, symlinks=True)
        box.cut(LANDS, "landed")
        _ledger_away(box)
        starts = box.started(LANDS)
        said: list[str] = []
        while lands.status.get("stopped") is None:
            assert len(said) <= FINISHING_STARTS + 1, (
                box.started(LANDS) - starts,
                lands.status,
                said,
            )
            said.append(box.step())
            assert lands.folder.is_dir(), (len(said), said)
        assert box.started(LANDS) - starts == FINISHING_STARTS, said

        # Its stop: `cannot-check`, its record tried once and said on one line; ten more ticks start no child.
        held = box.stopped(LANDS)
        assert held.get("code") == "cannot-check", held
        for _ in range(LATER_TICKS):
            said.append(box.step())
        mentions = [
            line
            for text in said[-(LATER_TICKS + 1) :]
            for line in text.splitlines()
            if LANDS in line
        ]
        assert len(mentions) == 1, said[-(LATER_TICKS + 1) :]
        assert box.started(LANDS) - starts == FINISHING_STARTS
        assert lands.folder.is_dir()
        assert box.stopped(LANDS).get("code") == "cannot-check"
        assert lands.status.get("round") == round_before, lands.status
        assert box.line(LANDS) == landed_words
        assert box.main() == landed_main

        # The ledger back, the stop cleared and `finishing` at 0 in a hold: the next child writes the one `landed`
        # record, and then the folder is gone.
        _ledger_back(box)
        with lands.hold() as status:
            _ = status.pop("stopped", None)
            status["finishing"] = 0
        _ = box.step()
        assert box.started(LANDS) - starts == FINISHING_STARTS + 1
        [again] = box.records(LANDS, "landed")
        for field in ("commit", "claim", "rounds", "authors", "reviewer"):
            assert again.get(field) == landed.get(field), (field, again, landed)
        assert not lands.folder.exists(), box.held()
        assert box.records(LANDS, "stop") == []
        assert box.main() == landed_main

        # However many ticks it took, each stop was recorded once.
        for spec in (REFUSED, UNRECORDED):
            _ = _one_stop(box, spec, claims[spec])
    finally:
        _end_ours(box.tmp)
