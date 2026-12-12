"""A stop at a fault of the kit becomes a spec the fleet can take (spec 320), one spec a shape of fault."""

import re
from collections.abc import Callable

from rudnik import cli, conf, order, project
from rudnik.feature import Feature

PATHS = re.compile(r"(?<![^\s'\"(=:])/?(?:[^\s'/]+/)*([^\s'/]+/[^\s'/]+)")
NUMBERS = re.compile(
    r"(?<![A-Za-z0-9/._-])[0-9]+(?:[-:T.,][0-9]+)*Z?(?![A-Za-z0-9/_-]|[.,][A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])[0-9a-fA-F]{16,}(?![A-Za-z0-9])"
)
# The kit faults known by their words, whatever step or feature they hit (spec 350): a stop whose why says one is that
# fault's one spec, named after it. A fault not here is its shape (`signature`).
KNOWN = {
    "disk-full": r"No space left on device|ENOSPC|[Dd]isk quota exceeded",
    "git-objects": r"objects/\S+ is empty|loose object .* is corrupt",
    "podman-storage": r"containers/storage|[Pp]odman.*\b(?:storage|overlay)\b",
    "seat-login": r"(?i)401 unauthorized|not logged in|invalid api key|run /login",
    "network": r"(?i)could not resolve host|name resolution|network is unreachable",
}
SPEC = """# {number} — fault: {sig}

## What
A feature stopped at a fault of the kit (stop code `kit`, spec 320). What the stop said:

{why}

Fault: {sig}

## Acceptance
- [ ] an existing walk goes on to reproduce the fault, a new test only where no walk reaches it: it fails at the base and passes with the fix

## Files
-

## Depends on
-
"""


def signature(step: str, spec: str, why: str) -> str:
    """One shape of fault whatever feature or number it hit: step, then why's first line with the feature's name,
    numbers and long hex dropped and each path cut to its last two parts; a known fault's name alone (spec 350)."""
    for name, words in KNOWN.items():
        if re.search(words, why):
            return name
    line = (why.strip().splitlines() or [""])[0].replace(spec, "<feature>")
    line = NUMBERS.sub("", PATHS.sub(r"\1", line))
    return f"{step}:{' '.join(line.split())}"[:120].rstrip()


def record(f: Feature, why: str) -> str | None:
    """The fault spec of f's stop, added ready to the project `[faults] project` names when that project is added here
    and no open fault spec holds its `Fault:` line; the spec added, else None."""
    faults = conf.load().get("faults")
    name = faults.get("project") if conf.is_table(faults) else None
    if not isinstance(name, str) or not (project.main(name) / ".git").is_dir():
        return None
    sig = signature(str(f.status.get("step")), f.spec, why)
    added: list[str] = []

    def make(read: Callable[[str], str | None]) -> dict[str, str] | None:
        added.clear()
        if (text := read(order.ORDER)) is None:
            raise cli.Refused(f"{name}: origin/main has no {order.ORDER}")
        lines = order.Order(text)
        for each, words in lines.specs().items():
            body = read(f"specs/{each}.md") if "-fault-" in each else None
            stands = words[:1] not in (["landed"], ["withdrawn"])
            if stands and f"Fault: {sig}" in (body or "").splitlines():
                return None
        slug = re.sub(r"[^a-z0-9]+", "-", sig.lower()).strip("-")[:50].rstrip("-")
        added.append(lines.add(f"fault-{slug}"))
        held = "\n".join(f"    {line}" for line in why.strip().splitlines())
        number = added[0].split("-")[0]
        spec = SPEC.format(number=number, sig=sig, why=held)
        return {order.ORDER: lines.text(), f"specs/{added[0]}.md": spec}

    said = f"a kit fault became a spec: {sig[:60]}"
    _ = order.commit(project.main(name), make, said, project.env(name))
    return added[0] if added else None
