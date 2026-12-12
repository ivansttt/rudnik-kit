"""A spec is read one way: `rudnik.spec` gives a spec's files, waits, size, boxes and tests from its text."""

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SPEC = """# A reader under test

## Size: ~40 lines

## What
A spec to read. `test_not_a_box` is quoted here, outside `## Acceptance`.

## Files and more
- not/this.py
- `nor/this.py`

## Acceptance
- [x] `test_already_landed` was ticked long ago.
- [ ] `test_the_open_machine_box` reads the first line,
  then the second line
  and the third line.
- [ ] **you:** the words read well to the owner.

## Files
- rudnik/reader.py
- `tests/test_reader.py` -- the reader's walk
- docs/reader.md

## Depends on
- 001-a-package-that-installs-and-names-its-verbs
- `009-a-spec-before-this-one`
"""

NONE = """# A spec with nothing to touch

## Size: small

## Files
-

## Depends on
-
"""


def _joined(lines: str | list[str]) -> str:
    return lines if isinstance(lines, str) else "\n".join(lines)


def test_a_spec_gives_its_files_its_waits_its_size_and_its_boxes() -> None:
    spec = importlib.import_module("rudnik.spec")

    assert spec.files(SPEC) == [
        "rudnik/reader.py",
        "tests/test_reader.py",
        "docs/reader.md",
    ]
    assert spec.files(NONE) == []

    assert spec.depends(SPEC) == [
        "001-a-package-that-installs-and-names-its-verbs",
        "009-a-spec-before-this-one",
    ]
    assert spec.depends(NONE) == []

    assert spec.size(SPEC) == 40
    assert spec.size(NONE) is None

    boxes = spec.boxes(SPEC)
    assert [(ticked, yours) for ticked, yours, _ in boxes] == [
        (True, False),
        (False, False),
        (False, True),
    ]
    open_box = " ".join(boxes[1][2].split())
    assert "reads the first line, then the second line and the third line." in open_box
    assert "the words read well to the owner." in boxes[2][2]

    assert spec.tests(SPEC) == ["test_the_open_machine_box"]

    files = _joined(spec.section(SPEC, "Files"))
    assert "rudnik/reader.py" in files
    assert "this.py" not in files
    assert "not/this.py" in _joined(spec.section(SPEC, "Files and more"))


HAND = """# A hand-written spec

## Files
The two paths below, one per line.
rudnik/shared.py
`tests/test_shared.py`   # its walk

## Depends on
101-the-landed-one   # it adds the reader
Spec 99 (landed) changed this file first.
"""


def test_a_hand_written_spec_waits_for_a_building_spec_on_its_bare_file_lines() -> None:
    spec = importlib.import_module("rudnik.spec")
    take = importlib.import_module("rudnik.take")
    order = importlib.import_module("rudnik.order")
    ready = "102-a-hand-written-spec"

    def lines(dep: str):
        return order.Order(
            f"next 103\n100-the-building-one box1 building c1\n101-the-landed-one {dep}\n{ready} ready\n"
        )

    def reader(building: str):
        texts = {f"specs/{ready}.md": HAND, "specs/100-the-building-one.md": building}
        return texts.get

    shared = reader("# Building\n\n## Files\nrudnik/shared.py\n\n## Depends on\n-\n")
    assert not take._free(ready, lines("landed abc123def456"), shared)
    other = reader("# Building\n\n## Files\n- rudnik/other.py\n\n## Depends on\n-\n")
    assert take._free(ready, lines("landed abc123def456"), other)
    assert not take._free(ready, lines("ready"), other)

    assert spec.files(HAND) == ["rudnik/shared.py", "tests/test_shared.py"]
    assert spec.depends(HAND) == ["101-the-landed-one"]

    both = ["101-the-landed-one", "100-the-building-one"]
    waits = "- 101-the-landed-one, 100-the-building-one"
    assert spec.depends(f"## Depends on\n{waits}\n") == both
    bare = "101-the-landed-one,100-the-building-one   # both"
    assert spec.depends(f"## Depends on\n{bare}\n") == both
    aside = "- `101-the-landed-one` (as 100-the-building-one, said)"
    assert spec.depends(f"## Depends on\n{aside}\n") == ["101-the-landed-one"]
    prose = "Spec 101-the-landed-one, then 100-the-building-one."
    assert spec.depends(f"## Depends on\n{prose}\n") == []

    listed = f"# Listed\n\n## Files\n- rudnik/listed.py\n\n## Depends on\n{waits}\n"
    read = {f"specs/{ready}.md": listed}.get
    assert not take._free(ready, lines("landed abc123def456"), read)
    landed = order.Order(
        f"next 103\n100-the-building-one landed abc123def456\n"
        f"101-the-landed-one landed abc123def456\n{ready} ready\n"
    )
    assert take._free(ready, landed, read)
