"""Spec 109: docs/plugins.md is assembled from one fragment per feature in docs/plugins.md.d/ by tools/plugins_md.py."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "plugins_md.py"
SHIPPED = ROOT / "docs" / "plugins.md.d"

DEFINITION = re.compile(r"^\[\^(c\d+)\]:", re.MULTILINE)

# The page's headings before the split, in the order it had them.
HEADINGS = [
    "# Plug-ins",
    "## `rudnik.verbs`: a verb",
    "## `rudnik.ticks`: work once a tick",
    "## What happened: the ledger and the beats",
    "## What may leave the box",
]
OPENING = "A plug-in is a separate Python package that extends Rudnik with no change to the core: it adds verbs, it does"
LEDGER_TABLE = """\
  | kind | fields |
  |---|---|
  | `take`, `freed` | `claim` |
  | `call` | `role`, `seat`, `model`, `family`, `state` (the call's end state), `seconds` |
  | `gate` | `verdict` (first word of the gate's line, e.g. `green`), `seconds` |
  | `review` | `verdict`, `blocking`, `model`, `family` |
  | `wait` | `code` (in `ledger.WAITS`), `why`, `until` (epoch seconds, or null) |
  | `stop` | `code` (in `ledger.STOPS`), `why`, `round` |
  | `landed` | `commit`, `claim`, `rounds`, `authors`, `reviewer`, `waited` |
  | `cut` | `specs`, `question` |
"""


def assemble(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_shipped_fragments_assemble_into_the_page_it_was(tmp_path: Path) -> None:
    """Box 1: the shipped fragments print the old page: its opening, four sections in order, the ledger table, c1-c23 once each."""
    assert SHIPPED.is_dir(), f"{SHIPPED} holds the page as fragments"

    # DIR defaults to docs/plugins.md.d/ under the repository root, wherever the assembler is run from.
    run = assemble(cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    assert run.stderr == "", run.stderr
    page = run.stdout
    named = assemble(str(SHIPPED), cwd=ROOT)
    assert named.returncode == 0, named.stderr
    assert named.stdout == page, (
        "the default folder and the named one print the same page"
    )

    # The title, the opening paragraph and the four sections, in the order the page had them.
    lines = page.splitlines()
    for heading in HEADINGS:
        assert lines.count(heading) == 1, f"{heading!r} once in the page:\n{page}"
    at = [lines.index(heading) for heading in HEADINGS]
    assert at == sorted(at), f"headings out of order: {list(zip(HEADINGS, at))}"
    opening = page.index(OPENING)
    assert page.index("# Plug-ins") < opening < page.index(HEADINGS[1]), (
        "the opening paragraph sits between the title and the first section"
    )

    # The ledger table, whole, inside What happened.
    table = page.index(LEDGER_TABLE)
    assert page.index(HEADINGS[3]) < table < page.index(HEADINGS[4]), (
        "the ledger table is in What happened"
    )

    # Footnotes c1 to c23, each defined exactly once and each cited.
    defined = DEFINITION.findall(page)
    assert sorted(defined, key=lambda label: int(label[1:])) == [
        f"c{n}" for n in range(1, 24)
    ], f"footnote definitions: {defined}"
    for n in range(1, 24):
        assert re.search(rf"\[\^c{n}\](?!:)", page), f"[^c{n}] is cited in the page"


def test_a_new_fragment_joins_the_page_and_a_redefined_footnote_is_refused(
    tmp_path: Path,
) -> None:
    """Box 2: a feature's fragment lands after What may leave the box, in number order; a footnote defined twice exits 1 naming both files."""
    folder = tmp_path / "plugins.md.d"
    shutil.copytree(SHIPPED, folder)

    (folder / "89-x.md").write_text(
        '## rudnik.x\n\nA plug-in that does x.[^c90]\n\n[^c90]: rudnik/x.py "x"\n',
        encoding="utf-8",
    )
    # Ordered by the leading number, not the name: 04 < 89 < 103.
    (folder / "103-y.md").write_text(
        '## rudnik.y\n\nA plug-in that does y.[^c91]\n\n[^c91]: rudnik/y.py "y"\n',
        encoding="utf-8",
    )
    run = assemble(str(folder), cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    page = run.stdout
    lines = page.splitlines()
    last = lines.index("## What may leave the box")
    assert "## rudnik.x" in lines, page
    x = lines.index("## rudnik.x")
    assert last < x, "89-x.md comes after What may leave the box"
    assert any(line.startswith("[^c90]:") for line in lines[x:]), (
        "the fragment's footnote comes with it"
    )
    assert "A plug-in that does x.[^c90]" in page
    assert "## rudnik.y" in lines, page
    assert x < lines.index("## rudnik.y"), "89-x.md comes before 103-y.md"
    defined = DEFINITION.findall(page)
    assert len(defined) == len(set(defined)) == 25, defined

    # Which shipped fragment defines c1: the one a redefinition collides with.
    owners = [
        fragment.name
        for fragment in sorted(SHIPPED.glob("*.md"))
        if "c1" in DEFINITION.findall(fragment.read_text(encoding="utf-8"))
    ]
    assert len(owners) == 1, owners

    (folder / "90-dup.md").write_text(
        '## rudnik.dup\n\nAgain.[^c1]\n\n[^c1]: rudnik/dup.py "dup"\n',
        encoding="utf-8",
    )
    refused = assemble(str(folder), cwd=tmp_path)
    assert refused.returncode == 1, (refused.returncode, refused.stderr)
    assert refused.stdout == "", "a refused page prints nothing on stdout"
    assert "plugins.md.d: footnote" in refused.stderr, refused.stderr
    assert re.search(r"\bc1\b", refused.stderr), refused.stderr
    assert owners[0] in refused.stderr, refused.stderr
    assert "90-dup.md" in refused.stderr, refused.stderr
