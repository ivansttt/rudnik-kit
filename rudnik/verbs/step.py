"""Run one step of a feature and write its one-line answer; the loop runs it as its child.

Spec 026."""

from collections.abc import Callable

from rudnik import build, cli, conf, image, land, loop, project, steps
from rudnik.feature import Feature

STEPS: dict[str, Callable[[Feature], str]] = {
    "building": build.round,
    "gated": steps.judge,
    "landing": land.land,
}
ARGS = 2  # <project> <spec>


def _image(f: Feature, step: str) -> str | None:
    """The answer of a step whose project's image, built from the main it fetched first, failed (spec 276); else None."""
    if step == "landing":  # the landing runs no sandbox and builds nothing
        return None
    project.fetch(f.project)
    try:
        image.for_project(f.project)
    except image.Failed as err:
        return f"{'raised' if step == 'gated' else 'failed'} {err}"
    return None


def main(args: list[str]) -> int:
    if len(args) != ARGS:
        raise cli.Refused(f"step takes a project and a spec, got {' '.join(args)!r}")
    f = Feature(args[0], args[1])
    step = f.status.get("step")
    run = STEPS.get(str(step))
    if run is None:
        raise cli.Refused(f"{f.spec} is at no step the loop knows: {step!r}")
    answer = cli.one_line(_image(f, str(step)) or run(f))
    # A landing that landed removed the folder, work with it: a folder gone is its answer.
    if f.work.is_dir():
        conf.write_atomic(f.work / loop.RESULT, answer + "\n")
    return 0
