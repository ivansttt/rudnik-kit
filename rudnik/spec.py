"""The one reader of a spec's text: its sections, files, waits, size, boxes and tests."""

import re

_HEADING = "## "
_SIZE_DIGITS = (
    6  # a size past 999999 lines is no size: int() of thousands of digits raises
)
_SIZE = re.compile(rf"^## Size: ~(\d{{1,{_SIZE_DIGITS}}}) lines\b", re.MULTILINE)
_BOX = re.compile(r"^- \[([ xX])\] ?(.*)$")
_TEST = re.compile(r"`(test_\w+)`")
_YOURS = "**you:**"
_PATH = re.compile(r"\.?[\w*-]+(?:[./][\w*-]+)+/?")
_SLUG = re.compile(r"\d+-[a-z0-9-]+")
_SIZE_NAME = "Size"


def _heading_name(line: str) -> str:
    """A heading's exact text; only `## Size: <value>` carries a value, so it is the section `Size`."""
    name = line[len(_HEADING) :].strip()
    return _SIZE_NAME if name.startswith(f"{_SIZE_NAME}:") else name


def headings(text: str) -> list[str]:
    """The name of each `## ` heading, in order, as section() reads it."""
    return [
        _heading_name(line) for line in text.splitlines() if line.startswith(_HEADING)
    ]


def section(text: str, name: str) -> list[str]:
    """The lines under `## <name>` up to the next `## ` heading; [] when there is no such section."""
    lines: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith(_HEADING):
            if inside:
                break
            inside = _heading_name(line) == name
            continue
        if inside:
            lines.append(line)
    return lines


def _bullets(text: str, name: str, bare: re.Pattern[str]) -> list[str]:
    """Each `- ` bullet's first word in a section, backticks removed; a lone `-`, or `- -` (none), gives nothing.
    An unindented line whose first word is bare (a path, a slug) gives that word too; prose, nothing (spec 337)."""
    words: list[str] = []
    for line in section(text, name):
        parts = line.split()
        if len(parts) > 1 and parts[0] == "-" and parts[1] != "-":
            words.append(parts[1].strip("`"))
        elif parts and line == line.lstrip() and bare.fullmatch(parts[0].strip("`")):
            words.append(parts[0].strip("`"))
    return words


def files(text: str) -> list[str]:
    return _bullets(text, "Files", _PATH)


def depends(text: str) -> list[str]:
    return _bullets(text, "Depends on", _SLUG)


def size(text: str) -> int | None:
    found = _SIZE.search(text)
    return int(found.group(1)) if found else None


def boxes(text: str) -> list[tuple[bool, bool, str]]:
    """Each acceptance box as (ticked, yours, text), its indented lines joined on."""
    found: list[tuple[bool, bool, str]] = []
    for line in section(text, "Acceptance"):
        box = _BOX.match(line)
        if box:
            body = box.group(2).strip()
            found.append((box.group(1) != " ", body.startswith(_YOURS), body))
        elif found and line.startswith((" ", "\t")) and line.strip():
            ticked, yours, body = found[-1]
            found[-1] = (ticked, yours, f"{body} {line.strip()}")
    return found


def tests(text: str) -> list[str]:
    """The test names the open boxes quote in backticks, in order, each once."""
    names: list[str] = []
    for ticked, _, body in boxes(text):
        if ticked:
            continue
        quoted: list[str] = _TEST.findall(body)
        names.extend(name for name in quoted if name not in names)
    return names
