"""The gpu hold (spec 108): a spec whose `## Needs` names `gpu` or `wsl` waits `ready` until a box that has it takes it.

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/gpu`.
"""

from rudnik import conf, project, sandbox, spec

KNOWN = ("gpu", "wsl")


def hold(project_name: str, spec_name: str) -> str | None:
    """Why this box must not take spec_name, or None; a malformed section holds on every box alike."""
    text = project.show(project_name, f"specs/{spec_name}.md")
    needs = _needs(spec.section(text, "Needs")) if text is not None else []
    if isinstance(needs, str):
        return needs
    # A word with a colon is another plug-in's need, as `bench:<name>` is the bench judge's (spec 287).
    needs = [word for word in needs if ":" not in word]
    unknown = [word for word in needs if word not in KNOWN]
    if unknown:
        return f"needs {unknown[0]}, which no box is known to have"
    has = _has()
    lacked = [word for word in needs if word not in has]
    return f"needs {lacked[0]}, which this box has not" if lacked else None


def _needs(lines: list[str]) -> list[str] | str:
    """The word of each `- <word>` line, blank lines skipped; the reason to hold when a line is anything else."""
    words: list[str] = []
    for line in lines:
        match line.split():
            case []:
                continue
            case ["-", word]:
                words.append(word)
            case _:
                return f'## Needs line "{line.strip()}" is not one word'
    return words


def _has() -> set[str]:
    """What this box has of KNOWN: gpu when a gate here gets one, wsl when the found machine says so."""
    found = conf.found().get("machine")
    machine = found if conf.is_table(found) else {}
    has: set[str] = set()
    if sandbox.gives_gpu():
        has.add("gpu")
    if machine.get("wsl") is True:
        has.add("wsl")
    return has
