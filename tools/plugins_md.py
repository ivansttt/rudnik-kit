#!/usr/bin/env python3
"""Print docs/plugins.md as one page from its fragments (spec 109).

usage: plugins_md.py [DIR]

DIR (default docs/plugins.md.d/ under the repository root) holds one `*.md` fragment per part of the page.
They are printed ordered by leading number, then by name, one blank line between. A footnote label defined
in more than one fragment prints one stderr line per label, nothing on stdout, and exits 1.
"""

import re
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "docs" / "plugins.md.d"
LEADING_NUMBER = re.compile(r"^(\d+)")
# A footnote definition as Markdown reads one: up to three spaces of indent, a label matched without case.
DEFINITION = re.compile(r"^ {0,3}\[\^([^\]]+)\]:", re.MULTILINE)


def order(fragment: Path) -> tuple[int, int, str]:
    """A numbered fragment by its number then name; one with no leading number after every numbered one."""
    number = LEADING_NUMBER.match(fragment.name)
    if number is None:
        return (1, 0, fragment.name)
    return (0, int(number.group(1)), fragment.name)


def clashes(texts: dict[str, str]) -> list[str]:
    """One line for each footnote label defined more than once, naming the fragments that define it."""
    owners: dict[str, list[str]] = {}
    spellings: dict[str, str] = {}
    for name, text in texts.items():
        for found in DEFINITION.finditer(text):
            label = found.group(1)
            _ = spellings.setdefault(label.casefold(), label)
            owners.setdefault(label.casefold(), []).append(name)
    return [
        f"plugins.md.d: footnote {spellings[key]} in {', '.join(names)}"
        for key, names in owners.items()
        if len(names) > 1
    ]


def main(args: list[str]) -> int:
    if len(args) > 1:
        print("usage: plugins_md.py [DIR]", file=sys.stderr)
        return 2
    folder = Path(args[0]) if args else DEFAULT
    if not folder.is_dir():
        print(f"plugins.md.d: no folder {folder}", file=sys.stderr)
        return 2
    texts = {
        fragment.name: fragment.read_text(encoding="utf-8")
        for fragment in sorted(folder.glob("*.md"), key=order)
    }
    refused = clashes(texts)
    if refused:
        print("\n".join(refused), file=sys.stderr)
        return 1
    page = "\n\n".join(text.strip("\n") for text in texts.values())
    if page:
        _ = sys.stdout.write(page + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
