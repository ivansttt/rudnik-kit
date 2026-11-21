"""The gate and the review run side by side, and one parent saves (spec 024).

Neither task writes the status: each returns its result, and `judge` saves both in one hold after both returned,
so no task's old copy of the status can erase the other's result.
"""

import copy
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from rudnik import conf, gate, review
from rudnik.feature import Feature, Status

Record = dict[str, object]
Result = tuple[str, Record | None]


def _last_line(err: Exception) -> str:
    """The exception's last non-empty line, else its type's name."""
    lines = [line.strip() for line in str(err).splitlines() if line.strip()]
    return lines[-1] if lines else type(err).__name__


def _ended(task: Callable[[Feature], Result], f: Feature, raised: str) -> Result:
    """The task's line and record; a task that raised answers `<raised> <its last line>` with no record."""
    try:
        return task(f)
    except Exception as err:  # noqa: BLE001 - a raise is one of the task's ends, the table answers it
        return f"{raised} {_last_line(err)}", None


def _answer(gate_line: str, review_line: str) -> str:
    """The first row of the spec's table that applies: the first thing that must happen next."""
    gate_end = gate_line.split(maxsplit=1)[0]
    review_end = review_line.split(maxsplit=1)[0]
    if gate_end in ("cannot", "wait", "kit"):
        return gate_line
    if gate_end == "red":
        return f"{gate_line}\n{review_line}" if review_end == "findings" else gate_line
    if review_end == "findings":
        return review_line
    if gate_end == "raised" or review_end == "clean":
        return gate_line
    return review_line


class _Pinned(Feature):
    """f as one task sees it: its status is the copy taken when the task began, so judge knows the head it judged.

    The hold still reads and writes the status file as it is now.
    """

    def __init__(self, f: Feature, status: Status) -> None:
        super().__init__(f.project, f.spec)
        vars(self).update(vars(f))
        self._pinned: Status = status

    @property
    def status(self) -> Status:
        return copy.deepcopy(self._pinned)

    @contextmanager
    def hold(self) -> Iterator[Status]:
        with Feature(self.project, self.spec).hold() as status:
            yield status


def _review(f: Feature) -> tuple[object, Result]:
    """The head the review judged and its end: the review sees one copy of the status, read here."""
    pinned = _Pinned(f, f.status)
    return pinned.status.get("head"), _ended(review.run, pinned, "failed")


def judge(f: Feature) -> str:
    """Gate and review f's head at once, save both results in one hold, and answer one line."""
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="judge") as pool:
        gating = pool.submit(_ended, gate.run, f, "raised")
        reviewing = pool.submit(_review, f)
        gate_line, gated = gating.result()
        review_head, (review_line, reviewed) = reviewing.result()
    with f.hold() as status:
        _save_gated(status, gated)
        _save_reviewed(
            status, review_head, reviewed if review_line == "clean" else None
        )
    return _answer(gate_line, review_line)


def _save_gated(status: Status, gated: Record | None) -> None:
    """The gate's record, when it gave one of the status's head: a record of a moved head erases nothing."""
    if gated is not None and gated.get("head") == status.get("head"):
        status["gated"] = gated


def _save_reviewed(
    status: Status, review_head: object, reviewed: Record | None
) -> None:
    """A clean review's record of the status's head; a review that is not clean removes a `reviewed` of its head.

    reviewed is None unless the review was clean; review_head is the head the review judged, so no end of it
    touches another head's `reviewed`.
    """
    if reviewed is not None:
        if reviewed.get("head") == status.get("head"):
            status["reviewed"] = reviewed
        return
    old = status.get("reviewed")
    if conf.is_table(old) and old.get("head") == review_head:
        _ = status.pop("reviewed")
