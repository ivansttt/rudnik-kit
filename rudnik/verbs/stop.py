"""Stop a feature by hand: `stop <spec> [why...]` stops it first, then ends its child.

Spec 65."""

from rudnik import children, cli, feature, order, project, stops
from rudnik.feature import Feature
from rudnik.verbs.retry import named, travel

BY_HAND = "stopped by hand"


def main(args: list[str]) -> int:
    if not args:
        raise cli.Refused("stop takes a spec and, when you like, why")
    why = " ".join(args[1:]) or BY_HAND
    # The feature here is stopped even when a fetch fails: the order as last fetched names its claim.
    name, spec = named(args[0], here=True)
    f = Feature(name, spec)
    held = order.read(project.main(name)).held(spec)
    here = (f.work / feature.STATUS).is_file()
    if not (here and held is not None and held[2] == f.status.get("claim")):
        travel(
            name,
            spec,
            held,
            "building",
            lambda lines, claim: lines.stop(spec, why, claim),
        )
        return 0
    try:
        stops.stop(f, "by-hand", why)
    finally:
        # The stop is written first, so no tick starts a successor to the child ended here.
        try:
            stops.end_ending(f)
        except children.Cannot as err:
            raise cli.Refused(
                f"{spec} is stopped, but its child was not ended: {err}"
            ) from err
    return 0
