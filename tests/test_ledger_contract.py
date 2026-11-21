"""The ledger holds to one contract (spec 64): every record a whole walk writes has the common fields, `v` and its
kind's fields, and the writer refuses a record off its shape.

The walk is spec 027's box (spec 026's walk ticked in this process): one spec lands, reviewed clean; one builder writes
BLOCKED and stops; one child answers a wait. Then a plan line is cut into the planner's question."""

import importlib
import json
import os
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    JUSTFILE,
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    BLOCKED_TEXT,
    NO_TIME_WAIT,
    _blocked,  # pyright: ignore[reportPrivateUsage]
    _commit,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import conf, feature, loop, order, plan

LANDS = "001-it-lands"
STOPS = "002-it-stops"
WAITS = "003-it-waits"
CUT = "cutme"
PLAN_TEXT = (
    f"# Plan\n\n## The notes\n\n- [ ] Kit spec {CUT}. Keep the notes somewhere.\n"
)
QUESTION = "Which store keeps the notes?"
ASKED = json.dumps({"question": QUESTION, "options": ["plain files", "sqlite"]})
COMMON = ("at", "box", "project", "spec", "kind")
VERDICTS = ("clean", "findings", "wait", "failed")
# The spec's table: each kind and the fields it must carry.
TABLE: dict[str, tuple[str, ...]] = {
    "take": ("claim",),
    "freed": ("claim",),
    "call": ("role", "seat", "model", "family", "state", "seconds"),
    "gate": ("verdict", "seconds"),
    "review": ("verdict", "blocking", "model", "family"),
    "wait": ("code", "why", "until"),
    "stop": ("code", "why", "round"),
    "landed": ("commit", "claim", "rounds", "authors", "reviewer", "waited"),
    "cut": ("specs", "question"),
}


def test_every_record_of_a_whole_walk_fits_the_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: "next 4\n"
        + "".join(f"{s} ready\n" for s in (LANDS, STOPS, WAITS)),
    }
    for spec in (LANDS, STOPS, WAITS):
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(LANDS, _commit("001.txt", "the feature"))
        box.builds(STOPS, _blocked(BLOCKED_TEXT))
        # The waiting spec's child answers a wait with no time each time it starts (spec 027).
        _ = (box.control / f"{WAITS}.answer").write_text(NO_TIME_WAIT + "\n", "utf-8")

        def walked() -> bool:
            return (
                (box.line(LANDS) or [""])[0] == "landed"
                and not box.folder(LANDS).exists()
                and bool(box.records(STOPS, "stop"))
                and bool(box.records(WAITS, "wait"))
            )

        assert _until(walked, box.step), (
            box.line(LANDS),
            box.held(),
            [r["kind"] for r in feature.records(box.name)],
        )

        # A plan line on main, cut by the planner's question.
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        roles = mine.get("roles")
        assert conf.is_table(roles), mine
        roles["plan"] = ["codex"]
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        _ = (box.control / f"{CUT}.review").write_text(ASKED + "\n", "utf-8")
        writer = kit.clone(box.remote, box.tmp / "writer", dict(os.environ))
        assert (
            order.commit(writer, lambda _read: {plan.PLAN: PLAN_TEXT}, "a plan")
            is not None
        )
        cut = plan.cut(box.name)
        assert cut.state == "asked", cut

        ledger = importlib.import_module("rudnik.ledger")
        assert ledger.V == 1
        assert set(ledger.KINDS) == set(TABLE), ledger.KINDS
        for kind, fields in TABLE.items():
            assert set(fields) <= set(ledger.KINDS[kind]), (kind, ledger.KINDS[kind])

        records = feature.records(box.name)
        kinds = {str(r["kind"]) for r in records}
        assert set(TABLE) - {"freed"} <= kinds, kinds
        for record in records:
            for field in COMMON:
                assert isinstance(record.get(field), str), (field, record)
            assert record.get("v") == 1, record
            kind = str(record["kind"])
            assert kind in ledger.KINDS, record
            for field in ledger.KINDS[kind]:
                assert field in record, (field, record)
            if kind == "review":
                assert record["verdict"] in VERDICTS, record
                blocking = record["blocking"]
                assert isinstance(blocking, int) and not isinstance(blocking, bool), (
                    record
                )

        [review] = [r for r in records if r["kind"] == "review" and r["spec"] == LANDS]
        assert review["verdict"] == "clean" and review["blocking"] == 0, review
        [stop] = box.records(STOPS, "stop")
        assert stop["code"] == "blocked" and stop["round"] == 0, stop
        assert BLOCKED_TEXT in str(stop["why"]), stop
        waited = box.records(WAITS, "wait")
        assert waited and all(r["code"] == "remote" for r in waited), waited
        [asked] = [r for r in records if r["kind"] == "cut"]
        assert asked["specs"] == [] and QUESTION in str(asked["question"]), asked

        # The writer refuses a record off its shape, and writes nothing of it.
        held = feature.Feature(box.name, STOPS)
        with pytest.raises(ValueError):
            held.log("nope")
        with pytest.raises(ValueError):
            feature.log(box.name, STOPS, "gate", seconds=1)
        with pytest.raises(ValueError):
            held.log("stop", code="other", why="the test's own stop", round=0)
        assert "other" not in loop.STOPS
        assert feature.records(box.name) == records
    finally:
        _end_ours(box.tmp)
