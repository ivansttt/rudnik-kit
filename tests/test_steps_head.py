"""steps.judge saves each result by the head that result judged: when another process moves the head while the gate
and the review run, the old head's results erase none of the new head's records, and the new head's results are
saved (spec 024)."""

import threading
from pathlib import Path

import pytest

from rudnik import conf, feature, gate, review, steps

OLD_HEAD = "1" * 40
NEW_HEAD = "2" * 40
NEW_GATED = {"main": "m" * 40, "head": NEW_HEAD, "merge": "g" * 40, "verdict": "green"}
NEW_REVIEWED = {"head": NEW_HEAD, "model": "kit-new", "family": "openai"}


@pytest.mark.parametrize(
    ("review_line", "review_record"),
    [
        ("findings\nrivets.py:1 BUG the tally counts twice", None),
        ("failed error: no answer", None),
        ("raises", None),
        ("clean", {"head": OLD_HEAD, "model": "kit-old", "family": "openai"}),
    ],
)
def test_a_head_moved_while_judging_keeps_the_new_heads_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    review_line: str,
    review_record: dict[str, object] | None,
) -> None:
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    f = feature.Feature("rivets", "081-the-tally-counts-each-rivet-once")
    f.work.mkdir(parents=True)
    conf.write_atomic(f.work / feature.STATUS, f'{{"head": "{OLD_HEAD}"}}\n')

    def gate_run(_: feature.Feature) -> tuple[str, dict[str, object]]:
        return "red the check exited 1", {"head": OLD_HEAD, "verdict": "red"}

    def review_run(g: feature.Feature) -> tuple[str, dict[str, object] | None]:
        # Another hold moves the head and saves the new head's results while this review of the old head runs.
        with g.hold() as status:
            status.update(
                head=NEW_HEAD, gated=dict(NEW_GATED), reviewed=dict(NEW_REVIEWED)
            )
        if review_line == "raises":
            raise RuntimeError("the reviewer went away")
        return review_line, review_record

    monkeypatch.setattr(gate, "run", gate_run)
    monkeypatch.setattr(review, "run", review_run)

    answer = steps.judge(f)

    assert answer.startswith("red"), answer
    status = f.status
    assert status["head"] == NEW_HEAD, status
    assert status.get("gated") == NEW_GATED, status
    assert status.get("reviewed") == NEW_REVIEWED, status


def test_a_head_moved_before_the_tasks_read_it_saves_the_new_heads_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    f = feature.Feature("rivets", "081-the-tally-counts-each-rivet-once")
    f.work.mkdir(parents=True)
    conf.write_atomic(f.work / feature.STATUS, f'{{"head": "{OLD_HEAD}"}}\n')
    moved = threading.Event()

    def gate_run(g: feature.Feature) -> tuple[str, dict[str, object]]:
        # Another process moves the branch and the status to the new head; the gate reads the new branch.
        with g.hold() as status:
            status["head"] = NEW_HEAD
        moved.set()
        return "green", dict(NEW_GATED)

    def review_run(_: feature.Feature) -> tuple[str, dict[str, object]]:
        assert moved.wait(timeout=10)
        return "clean", dict(NEW_REVIEWED)

    monkeypatch.setattr(gate, "run", gate_run)
    monkeypatch.setattr(review, "run", review_run)

    answer = steps.judge(f)

    assert answer == "green", answer
    status = f.status
    assert status["head"] == NEW_HEAD, status
    assert status.get("gated") == NEW_GATED, status
    assert status.get("reviewed") == NEW_REVIEWED, status
