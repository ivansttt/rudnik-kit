"""The looks judge (spec 291): a spec's open `**you:**` box that names a page (a word starting `/`, as `/thing`) gets that
page's screenshots taken before the review, so the owner judges the box by looking. The project's `[looks] command` in
.rudnik.toml (its own headless browser in its own image, `from`) runs in the gate's sandbox through `gate.check`, with
one unit a page and width in `RUDNIK_ONLY` (`/thing:1440 /thing:375`: the box's `<n>px` widths, else WIDTHS), and writes
PNG files into SHOTS in its tree; the gate keeps them in `<state>/<project>/looks/<spec>/.rudnik-looks/`, each build's in
place of the last. It never blocks: a note names the shots, or why there are none.

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/looks`.
"""

import re
from pathlib import Path

from rudnik import conf, gate, project, spec

SHOTS = ".rudnik-looks"
WIDTHS = (1440, 375)  # a desk and a phone, when the box names none
PAGE = re.compile(r"(?<![\w/])/[\w./~-]*")
WIDTH = re.compile(r"\b(\d{3,4}) ?px\b")


def judge(
    project_name: str, spec_name: str, tree: Path, base: str, head: str
) -> tuple[list[str], list[str]]:
    """Spec 89's judge: never a blocking line; a note naming the shots kept for the owner, or why none were."""
    try:
        text = (tree / "specs" / f"{spec_name}.md").read_text(encoding="utf-8")
    except OSError:
        return [], []
    units = _units(text)
    if not units:
        return [], []
    table = project.settings(project_name).get("looks")
    command = table.get("command") if conf.is_table(table) else None
    if not isinstance(command, str) or not command.strip():
        return [], [
            f"looks: {' '.join(units)} asked for, and .rudnik.toml has no [looks] command"
        ]
    folder = conf.state_dir() / project_name / "looks" / spec_name
    folder.mkdir(parents=True, exist_ok=True)
    line = gate.check(project_name, tree, head, base, folder, units, command, SHOTS)
    shots = sorted(
        p.relative_to(folder / SHOTS).as_posix()
        for p in (folder / SHOTS).rglob("*.png")
    )
    if not shots:
        return [], [
            f"looks: no shot of {' '.join(units)} was kept; the run gave: {line}"
        ]
    return [], [
        f"looks: {len(shots)} shots of {' '.join(units)} kept for the owner in {folder / SHOTS}: {', '.join(shots)}"
    ]


def _units(text: str) -> list[str]:
    """`<page>:<width>` for each page an open **you:** box names, at each width it names (WIDTHS when none), in order."""
    units: list[str] = []
    for ticked, yours, body in spec.boxes(text):
        if ticked or not yours:
            continue
        widths = [int(w) for w in WIDTH.findall(body)] or list(WIDTHS)
        for page in PAGE.findall(body):
            units.extend(
                u for w in widths if (u := f"{page.rstrip('.')}:{w}") not in units
            )
    return units
