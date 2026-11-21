"""A section heading matches exactly: a colon names no section but `## Size: ~N lines`."""

from rudnik import spec

SHADOWED = """# Two headings that start alike

## Files: obsolete
- wrong.py

## Files
- right.py

## Depends on: none yet
- 002-wrong

## Depends on
- 003-right

## Acceptance: draft
- [ ] `test_wrong` is no box.

## Acceptance
- [ ] `test_right` is the box.

## Size: ~12 lines
"""


def test_a_heading_with_a_colon_is_not_the_section_before_it() -> None:
    assert spec.files(SHADOWED) == ["right.py"]
    assert spec.depends(SHADOWED) == ["003-right"]
    assert spec.tests(SHADOWED) == ["test_right"]
    assert spec.section(SHADOWED, "Files: obsolete") == ["- wrong.py", ""]
    assert spec.section(SHADOWED, "Size") == []
    assert spec.size(SHADOWED) == 12
