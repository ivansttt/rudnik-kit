"""Lift a stop: `retry <spec> [note...]` builds a stopped feature again, the note its builder's and reviewer's ruling."""

from collections.abc import Callable

from rudnik import cli, feature, order, project, stops
from rudnik.feature import Feature, Status

FINISHING = "finishing"


def main(args: list[str]) -> int:
    if not args:
        raise cli.Refused("retry takes a spec and, when you like, a note")
    note = " ".join(args[1:])
    noted = ", with your note" if note else ""
    name, spec = named(args[0])
    f = Feature(name, spec)
    status = _status(name, spec)
    held = order.read(project.main(name)).held(spec)
    if _owes_record(status) and held is None:
        _finish(f, note)
        print(
            f"{spec}: on main already: this box writes its landed record at its next tick"
        )
        return 0
    if status is None or held is None or held[2] != status.get("claim"):
        travel(
            name,
            spec,
            held,
            "stopped",
            lambda lines, claim: lines.retry(spec, claim, note),
        )
        holder = held[0] if held else ""  # travel refuses a line no box holds
        print(
            f"{spec}: retry written on its line for {holder}: that box lifts its stop at its next tick{noted}"
        )
        return 0
    claim = status.get("claim")
    if status.get("stopped") is None or not isinstance(claim, str):
        raise cli.Refused(
            f"{spec} is not stopped: it is {status.get('step')} here, its line reads {_line(name, spec)}"
        )
    if not order.change(
        project.main(name), stops.resume(spec, claim), f"{spec} retried on {stops.BOX}"
    ):
        raise cli.Refused(
            f"{spec} no longer carries claim {claim}: its line reads {_line(name, spec)}"
        )
    stops.lift(f, note)
    print(
        f"{spec}: retried on {stops.BOX}: its stop is lifted, and this box takes it up at its next tick{noted}"
    )
    return 0


def _finish(f: Feature, note: str) -> None:
    """A landing on main, its line held by no box, owes only its record: the next tick lands again; the order stays."""
    if note:
        raise cli.Refused(
            f"{f.spec} is on main and owes only its landed record: nothing is built again, so a note has nowhere to go"
        )
    with f.hold() as held:
        _ = held.pop("stopped", None)
        held[FINISHING] = 0


def travel(
    name: str,
    spec: str,
    held: tuple[str, str, str] | None,
    state: str,
    hand: Callable[[order.Order, str], None],
) -> None:
    """A hand given where spec's line is not held under this box's claim travels on that line, in state, under the
    holder's claim for the holder to apply (spec 164)."""
    if held is None or held[1] != state:
        raise cli.Refused(f"{spec} is not {state}: its line reads {_line(name, spec)}")

    def apply(lines: order.Order) -> None:
        if lines.held(spec) != held:
            raise order.Lost(f"{spec} is no longer {' '.join(held)}")
        hand(lines, held[2])

    if not order.change(project.main(name), apply, f"{spec}: a hand from {stops.BOX}"):
        raise cli.Refused(
            f"{spec} is no longer {' '.join(held)}: its line reads {_line(name, spec)}"
        )


def _line(name: str, spec: str) -> str:
    words = order.read(project.main(name)).specs().get(spec)
    return " ".join(words) if words else "nothing"


def named(name: str, here: bool = False) -> tuple[str, str]:
    """(project, spec) for the user's `<spec>` or `<project>/<spec>`, refused when no project holds the spec (in its
    order or as a feature here) or when two do, both listed (spec 029).

    Every project in the name's scope is fetched first; a failed fetch leaves its order as last fetched, and refuses
    nothing for a feature here that owes only its landed record. Two holders are refused with both forms all the
    same, but any other answer that rests on an order this box could not fetch is refused;
    with here, an answer that is a feature on this box rests on its status, so a failed fetch does not refuse it
    (spec 65: a stop must stand and end its child while the remote is unreachable)."""
    spec = name.rpartition("/")[2]
    scope = _scope(name)
    unfetched: dict[str, cli.Refused] = {}
    for each in scope:
        try:
            project.fetch(each)
        except cli.Refused as err:
            if not _owes_record(_status(each, spec)):
                unfetched[each] = err
    found = [each for each in scope if _holds(each, spec)]
    if len(found) > 1:
        both = " and ".join(f"{each}/{spec}" for each in found)
        raise cli.Refused(f"{spec} is held by more than one project: name it as {both}")
    if unfetched and not (here and found and _status(found[0], spec) is not None):
        failed, err = next(iter(unfetched.items()))
        raise cli.Refused(
            f"{spec}: {err}; {failed}'s order is unknown, so name the project as <project>/{spec}"
        ) from err
    if not found:
        raise cli.Refused(f"no project here holds {name}")
    return found[0], spec


def _scope(name: str) -> list[str]:
    """The projects a name may be in: the one it names, else every project here."""
    wanted = name.rpartition("/")[0]
    return [each for each in project.projects() if not wanted or each == wanted]


def _status(name: str, spec: str) -> Status | None:
    """The feature's status here, None when this box holds no such feature."""
    f = Feature(name, spec)
    return f.status if (f.work / feature.STATUS).is_file() else None


def _owes_record(status: Status | None) -> bool:
    """A feature stopped after its landing reached main (spec 026): only its landed record is owed."""
    return (
        status is not None
        and status.get("stopped") is not None
        and bool(status.get(FINISHING))
    )


def _holds(name: str, spec: str) -> bool:
    """The project's order as last fetched lists the spec, or this box holds it as a feature."""
    return (
        spec in order.read(project.main(name)).specs()
        or _status(name, spec) is not None
    )
