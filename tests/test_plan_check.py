"""The planner names its specs by id, and code checks the references: `rudnik.plan.check` and `rudnik.plan.named` on answers written here."""

import copy
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ORDER = "next 7\n004-old landed 0123456789ab\n005-gone withdrawn\n"


def _text(
    slug: str,
    files: list[str],
    *,
    boxes: list[str] | None = None,
    what: int = 1,
    tail: str = "",
) -> str:
    """A spec text inside the bounds unless the arguments push it out of them."""
    shown = (
        boxes
        if boxes is not None
        else [
            f"- [ ] `test_{slug.replace('-', '_')}` passes.",
            "- [ ] `just check` is green.",
        ]
    )
    lines = [
        f"# The {slug}",
        "",
        "## Size: ~40 lines",
        "",
        "## What",
        *[f"The {slug} does one thing, line {n}." for n in range(what)],
        "",
        "## Acceptance",
        *shown,
        "",
        "## Files",
        *[f"- {path}" for path in files],
    ]
    return "\n".join(lines) + "\n" + tail


def _spec(
    sid: str, slug: str, needs: list[str], files: list[str], **text: object
) -> dict:
    return {"id": sid, "slug": slug, "needs": needs, "text": _text(slug, files, **text)}


def _faults(plan: object, answer: dict, order: object, taken: set[str]) -> list[str]:
    before = order.text()
    faults = plan.check(answer, order, taken)
    assert order.text() == before, "check is pure: it does not change the order"
    assert all(isinstance(f, str) and f and "\n" not in f for f in faults), faults
    return list(faults)


def _headings(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("## ")]


def test_ids_become_names_in_an_order_that_builds_and_a_dangling_reference_is_a_fault() -> (
    None
):
    plan = importlib.import_module("rudnik.plan")
    order_mod = importlib.import_module("rudnik.order")
    spec = importlib.import_module("rudnik.spec")

    a = _spec("a", "alpha-part", [], ["rudnik/alpha.py", "tests/test_alpha.py"])
    b = _spec("b", "beta-part", ["a"], ["rudnik/beta.py", "tests/test_beta.py"])
    c = _spec(
        "c", "gamma-part", ["b", "004-old"], ["rudnik/gamma.py", "tests/test_gamma.py"]
    )
    answer = {"specs": [c, b, a]}
    order = order_mod.Order(ORDER)

    assert _faults(plan, answer, order, set()) == []

    written = dict(plan.named(copy.deepcopy(answer), order))
    assert sorted(written) == [
        "specs/007-alpha-part.md",
        "specs/008-beta-part.md",
        "specs/009-gamma-part.md",
    ]
    states = order.specs()
    assert {name: words for name, words in states.items() if words == ["ready"]} == {
        "007-alpha-part": ["ready"],
        "008-beta-part": ["ready"],
        "009-gamma-part": ["ready"],
    }
    assert states["004-old"][0] == "landed" and states["005-gone"] == ["withdrawn"]
    assert "next 10" in order.text().splitlines()
    assert "next 7" not in order.text().splitlines()

    first = written["specs/007-alpha-part.md"]
    second = written["specs/008-beta-part.md"]
    third = written["specs/009-gamma-part.md"]
    for text, given in ((first, a), (second, b), (third, c)):
        assert _headings(text)[-1] == "## Depends on", text
        assert _headings(text).count("## Depends on") == 1, text
        assert spec.files(text) == spec.files(given["text"])
        assert spec.section(text, "What") == spec.section(given["text"], "What")
        assert spec.boxes(text) == spec.boxes(given["text"])
    assert spec.depends(second) == ["007-alpha-part"]
    assert sorted(spec.depends(third)) == ["004-old", "008-beta-part"]
    held = [line.strip() for line in spec.section(first, "Depends on") if line.strip()]
    assert held in (["- -"], ["-"]), held
    assert spec.depends(first) in ([], ["-"])

    def faulty(*specs: dict) -> list[str]:
        return _faults(plan, {"specs": list(specs)}, order_mod.Order(ORDER), set())

    def need(base: dict, needs: list[str]) -> dict:
        return {**base, "needs": needs}

    assert faulty(need(a, ["z"]), b, c), "a need that is no id and no spec"
    assert faulty(need(a, ["005-gone"]), b, c), "a need of a withdrawn spec"
    assert faulty(need(a, ["a"]), b, c), "a spec that needs itself"
    assert faulty(need(a, ["b"]), b, c), "a needs b and b needs a"
    assert faulty(a, {**b, "id": "a", "needs": []}), "two specs with one id"
    assert faulty(a, {**b, "slug": "alpha-part"}), "two specs with one slug"
    assert faulty(a, b, c) == []


def test_a_spec_past_the_bounds_and_an_answer_off_its_shape_are_faults() -> None:
    plan = importlib.import_module("rudnik.plan")
    order_mod = importlib.import_module("rudnik.order")

    taken = {"rudnik/taken.py", "tests/test_taken.py", "rudnik/a.py"}

    def faults(answer: dict) -> list[str]:
        return _faults(plan, answer, order_mod.Order(ORDER), taken)

    def one(files: list[str], **text: object) -> dict:
        return {"specs": [_spec("a", "alpha-part", [], files, **text)]}

    good = ["rudnik/alpha.py", "tests/test_alpha.py"]
    other = _spec("b", "beta-part", ["a"], ["rudnik/beta.py", "tests/test_beta.py"])
    assert faults(one(good)) == []
    assert faults({"specs": [*one(good)["specs"], other]}) == []

    assert faults(one([*good, "rudnik/one.py", "rudnik/two.py"])), "four files"
    assert faults(one(["rudnik/taken.py", "tests/test_alpha.py"])), "a file in taken"
    shared = _spec("b", "beta-part", [], ["rudnik/alpha.py", "tests/test_beta.py"])
    assert faults({"specs": [*one(good)["specs"], shared]}), "a file two specs share"
    ticked = ["- [x] `test_alpha_part` passed.", "- [x] `just check` is green."]
    assert faults(one(good, boxes=ticked)), "no open box"
    three = [
        "- [ ] `test_one` passes.",
        "- [ ] `test_two` passes.",
        "- [ ] `test_three` passes.",
    ]
    assert faults(one(good, boxes=three)), "three named tests"
    assert faults(one(["rudnik/alpha.py", "docs/alpha.md"])), "no test file"

    dotted = {"specs": [_spec("dotted", "alpha-part", [], ["./rudnik/a.py", good[1]])]}
    spelled = [f for f in faults(dotted) if "dotted" in f and "./rudnik/a.py" in f]
    assert any(f.count("rudnik/a.py") >= 2 for f in spelled), (
        "./rudnik/a.py is rudnik/a.py, which an open spec names: a fault naming both"
    )
    climbed = _spec(
        "b", "beta-part", [], ["rudnik/x/../alpha.py", "tests/test_beta.py"]
    )
    assert faults({"specs": [*one(good)["specs"], climbed]}), "one file, two spellings"
    nonsense = _spec("unsized", "alpha-part", [], good)
    nonsense["text"] = nonsense["text"].replace(
        "## Size: ~40 lines", "## Size: nonsense"
    )
    assert "## Size: nonsense" in nonsense["text"]
    assert any("unsized" in f for f in faults({"specs": [nonsense]})), "a size unread"

    long = one(good, what=0)
    short = len(long["specs"][0]["text"].splitlines())
    long = one(good, what=121 - short)
    assert len(long["specs"][0]["text"].splitlines()) == 121
    assert faults(long), "121 lines"

    tail = "\n## Depends on\n- 004-old\n"
    assert faults(one(good, tail=tail)), "a ## Depends on section in the text"

    question = {
        "question": "Which store should the cache use?",
        "options": ["disk", "memory"],
    }
    assert faults(question) == []
    assert faults({**one(good), **question}), "an answer with both specs and question"
    assert faults({**question, "options": ["disk"]}), "a question with one option"
    fifth = {**one(good)["specs"][0], "files": good}
    assert faults({"specs": [fifth]}), "a spec with a fifth key"


def test_a_spec_names_a_file_an_open_spec_names_only_when_it_needs_that_spec() -> None:
    plan = importlib.import_module("rudnik.plan")
    order_mod = importlib.import_module("rudnik.order")

    order = order_mod.Order(
        ORDER + "006-lower-words ready\n007-colour-module ready\n008-words-help ready\n"
    )
    texts = {
        "specs/006-lower-words.md": _text(
            "lower-words", ["words.py", "tests/test_words.py"]
        ),
        "specs/007-colour-module.md": _text(
            "colour-module", ["colour.py", "tests/test_colour.py"]
        ),
        "specs/008-words-help.md": _text(
            "words-help", ["./words.py", "tests/test_help.py"]
        ),
        "specs/004-old.md": _text("old", ["old.py", "tests/test_old.py"]),
    }
    taken = plan.taken(texts.get, order)
    assert taken == {
        "words.py": {"006-lower-words"},
        "./words.py": {"008-words-help"},
        "tests/test_words.py": {"006-lower-words"},
        "colour.py": {"007-colour-module"},
        "tests/test_colour.py": {"007-colour-module"},
        "tests/test_help.py": {"008-words-help"},
    }, "each open spec's files, with its name; a landed spec holds none"

    def faults(*specs: dict) -> list[str]:
        return _faults(plan, {"specs": list(specs)}, order, taken)

    files = ["words.py", "tests/test_words_colour.py"]
    every = ["006-lower-words", "007-colour-module", "008-words-help"]
    assert faults(_spec("a", "colour-wiring", every, files)) == []
    unneeded = faults(_spec("a", "colour-wiring", every[1:], files))
    assert (
        unneeded and "words.py" in unneeded[0] and "006-lower-words" in unneeded[0]
    ), unneeded
    one_holder = faults(_spec("a", "colour-wiring", every[:2], files))
    assert one_holder and "008-words-help" in one_holder[0], (
        "a file two open specs name, spelt two ways, needs both of them"
    )
    shadow = _spec(
        "006-lower-words", "lower-shadow", [], ["shadow.py", "tests/test_s.py"]
    )
    shadowed = faults(shadow, _spec("a", "colour-wiring", every, files))
    assert any("words.py" in f and "006-lower-words" in f for f in shadowed), (
        "a need that is an id of the answer is no need of the open spec of that name"
    )
    elsewhere = _spec(
        "a", "colour-wiring", ["006-lower-words"], ["colour.py", "tests/test_x.py"]
    )
    assert faults(elsewhere), (
        "needing one open spec frees only the files that spec names"
    )
    bare = _faults(
        plan, {"specs": [_spec("a", "colour-wiring", every, files)]}, order, set(taken)
    )
    assert any("words.py" in f for f in bare), (
        "a bare set of taken files knows no holder: a fault for every spec, as today"
    )
