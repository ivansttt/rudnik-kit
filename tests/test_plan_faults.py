"""plan.check reads headings as the spec reader does and reports every fault, one kind never hiding another."""

import pytest

from rudnik import plan, spec
from rudnik.order import Order

ORDER = "next 7\n004-old landed 0123456789ab\n005-gone withdrawn\n"


def _text(slug: str, *, heading_tail: str = "", tail: str = "") -> str:
    return (
        f"# The {slug}\n\n## Size: ~40 lines{heading_tail}\n\n## What{heading_tail}\nIt does one thing.\n\n"
        f"## Acceptance{heading_tail}\n- [ ] `test_{slug.replace('-', '_')}` passes.\n\n"
        f"## Files{heading_tail}\n- rudnik/{slug}.py\n- tests/test_{slug}.py\n{tail}"
    )


def _spec(sid: str, needs: list[str], **text: str) -> dict[str, object]:
    slug = f"{sid}-part"
    return {"id": sid, "slug": slug, "needs": needs, "text": _text(slug, **text)}


def _check(*specs: dict[str, object]) -> list[str]:
    return plan.check({"specs": list(specs)}, Order(ORDER), set())


@pytest.mark.parametrize("tail", [" ", "  ", "\t"])
def test_a_heading_with_trailing_space_is_the_section_the_reader_reads(
    tail: str,
) -> None:
    given = _spec("a", [], heading_tail=tail)
    assert spec.section(str(given["text"]), "What") == ["It does one thing.", ""]
    assert _check(given) == []


@pytest.mark.parametrize(
    "heading", ["## Depends on", "## Depends on ", "##  Depends on\t"]
)
def test_a_depends_on_of_its_own_is_a_fault_however_its_heading_is_spaced(
    heading: str,
) -> None:
    faults = _check(_spec("a", [], tail=f"\n{heading}\n- 999-absent\n"))
    assert len(faults) == 1
    assert "Depends on" in faults[0]


def test_a_shape_fault_hides_no_bounds_or_reference_fault_of_another_spec() -> None:
    fifth: dict[str, object] = {**_spec("a", []), "files": ["rudnik/a.py"]}
    bare: dict[str, object] = {
        "id": "b",
        "slug": "b-part",
        "needs": ["z"],
        "text": "## What\n",
    }
    faults = _check(fifth, bare)
    assert any("exactly the keys" in f for f in faults), faults
    for missing in (
        "## Size",
        "## Acceptance",
        "## Files",
        "no open box",
        "no test file",
        "'z'",
    ):
        assert any(missing in f for f in faults), (missing, faults)


def test_a_need_of_a_spec_off_its_shape_is_no_dangling_reference() -> None:
    fifth: dict[str, object] = {**_spec("a", []), "files": ["rudnik/a.py"]}
    faults = _check(fifth, _spec("b", ["a"]))
    assert len(faults) == 1
    assert "exactly the keys" in faults[0]


def test_a_dangling_reference_hides_no_cycle() -> None:
    faults = _check(_spec("a", ["z"]), _spec("b", ["c"]), _spec("c", ["b"]))
    assert any("'z'" in f for f in faults), faults
    assert any("cycle" in f and "b" in f and "c" in f for f in faults), faults


def test_a_repeated_id_hides_no_reference_fault_and_makes_no_false_cycle() -> None:
    faults = _check(_spec("a", []), {**_spec("b", ["z"]), "id": "a"})
    assert any("given twice" in f for f in faults), faults
    assert any("'z'" in f for f in faults), faults
    assert not any("cycle" in f for f in faults), faults


def test_a_self_need_is_named_once_not_as_a_cycle_too() -> None:
    faults = _check(_spec("a", ["a"]))
    assert len(faults) == 1
    assert "needs itself" in faults[0]


def test_named_refuses_an_answer_with_a_cycle() -> None:
    with pytest.raises(plan.Faulty, match=r"plan\.check"):
        _ = plan.named({"specs": [_spec("b", ["c"]), _spec("c", ["b"])]}, Order(ORDER))
