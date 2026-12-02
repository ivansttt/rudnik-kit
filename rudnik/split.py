"""A spec that stopped three times is cut again (spec 255): the planner splits it into smaller specs, checked and
written by the cut's own code (rudnik.plancheck), and the same commit withdraws its line (spec 238)."""

import functools
import subprocess
from pathlib import PurePosixPath

from rudnik import cli, feature, order, plan, project
from rudnik.plancheck import MAX_FILES, MAX_LINES, MAX_TESTS, check, named
from rudnik.stops import BOX

STOPS = 3  # the stops of a spec on this box, by hand not counted, before the planner splits it
SPLIT = """This spec stopped three times on this box without landing. Cut it into smaller specs a builder can land one
at a time, or ask one question. Its stops, the last first:"""
# What leaves a split unwritten: main moved under it, a refused push or ask, a timeout. Its cut record is kept.
FAILED = (order.Lost, order.Taken, cli.Refused, subprocess.TimeoutExpired, OSError)
Seen = tuple[list[str] | None, str | None]


def _stops(name: str) -> tuple[dict[str, list[str]], set[str]]:
    """Each spec's stop whys in the project's ledger, by hand left out, and the specs a cut record names."""
    whys: dict[str, list[str]] = {}
    cut: set[str] = set()
    for record in feature.records(name):
        named_spec = str(record.get("spec"))
        if record["kind"] == "stop" and record.get("code") != "by-hand":
            whys.setdefault(named_spec, []).append(str(record.get("why")))
        elif record["kind"] == "cut":
            cut.add(named_spec)
    return whys, cut


def due(name: str) -> str | None:
    """The first spec this box holds stopped, with STOPS stops in its ledger and no split asked for it yet."""
    whys, cut = _stops(name)
    held = order.read(project.main(name)).specs().items()
    mine = [each for each, words in held if words[:2] == [BOX, "stopped"]]
    return next(
        (s for s in mine if len(whys.get(s, [])) >= STOPS and s not in cut), None
    )


def _without(
    read: plan.Read, stopped: str
) -> tuple[order.Order, dict[str, set[str]], Seen]:
    """The order with stopped withdrawn, the files its open specs name (stopped's own left out, no other's), and
    stopped's line and text as they were: what an answer is checked against, on each main it may land on."""
    held = plan.order_of(read)
    seen = held.specs().get(stopped), read(f"specs/{stopped}.md")
    held.withdraw(stopped)
    return held, plan.taken(read, held), seen


def split(name: str, stopped: str) -> plan.Cut:
    """The planner's split of stopped: its specs added and stopped withdrawn in one commit, else its question or
    nothing. Its cut record names stopped whatever came of it, so a spec is put to the planner once."""
    held, taken, seen = _without(functools.partial(project.show, name), stopped)
    whys = reversed(_stops(name)[0].get(stopped, [])[-STOPS:])
    bounds = f"Bounds: a spec names at most {MAX_FILES} files and {MAX_TESTS} tests, and runs to at most {MAX_LINES} lines."
    needs = "It needs only ids of the answer or open specs, never this spec: the same commit withdraws it."
    files = f"Files open specs name: {plan.holding(taken)}"
    prompt = "\n".join(
        [SPLIT, *whys, "", plan.SHAPES, bounds, needs, files, "", seen[1] or ""]
    )
    answer: dict[str, object] | None = None
    names: list[str] = []
    failed = ""

    def make(read: plan.Read) -> dict[str, str]:
        now, now_taken, now_seen = _without(read, stopped)
        if answer is None or now_seen != seen or check(answer, now, now_taken):
            raise order.Lost(
                f"{stopped} or the specs beside it changed while the planner split it"
            )
        written = named(answer, now)
        names[:] = [PurePosixPath(path).stem for path in written]
        return {**written, order.ORDER: now.text()}

    try:
        got = plan._ask(name, prompt, lambda a: check(a, held, taken))  # pyright: ignore[reportPrivateUsage]
        answer = got.answer if got.state == "ok" else None
        if answer is not None and "question" not in answer:
            message = f"{stopped} withdrawn: split after {STOPS} stops on {BOX}"
            _ = order.commit(project.main(name), make, message, project.env(name))
    except FAILED as error:
        names.clear()
        failed = f"{stopped}: the split was not written: {error}"
    question = answer.get("question") if answer else None
    feature.log(name, stopped, "cut", specs=names, question=question)
    if failed:
        return plan.Cut("lost", failed)
    if names:
        return plan.Cut("specs", f"{stopped}: split into {', '.join(names)}")
    asks = f"the planner asks: {question}" if question else "the planner gave no split"
    return plan.Cut("asked" if question else "none", f"{stopped}: {asks}")
