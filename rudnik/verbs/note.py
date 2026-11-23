"""A word to a feature that builds: `note <spec> <words...>`; its builder reads it at its next round, and nothing stops."""

from rudnik import cli, feature, order, project, stops
from rudnik.feature import Feature
from rudnik.verbs.retry import named, travel


def main(args: list[str]) -> int:
    if len(args) < 2:
        raise cli.Refused("note takes a spec and the words its builder reads")
    words = " ".join(args[1:])
    name, spec = named(args[0])
    f = Feature(name, spec)
    held = order.read(project.main(name)).held(spec)
    here = (f.work / feature.STATUS).is_file()
    if not (here and held is not None and held[2] == f.status.get("claim")):
        # Held elsewhere: the note travels on the line, noted, under the holder's claim (spec 164).
        travel(name, spec, held, "building", lambda each, c: each.note(spec, c, words))
    elif held[1] not in ("building", "noted") or f.status.get("stopped") is not None:
        raise cli.Refused(
            f"{spec} is stopped: rudnik retry {spec} <note> builds it again with the note"
        )
    else:
        with f.hold() as status:
            stops.rule(status, words)
    print(f"{spec}: noted; its builder reads it at its next round")
    return 0
