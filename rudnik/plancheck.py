"""A planner's answer read and checked by code, then named: ids become names from the order's counter."""

import posixpath
import re
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import PurePosixPath
from typing import NamedTuple

from rudnik import spec
from rudnik.order import Order

NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SPEC_KEYS = {"id", "slug", "needs", "text"}
QUESTION_KEYS = {"question", "options"}
MIN_OPTIONS, MAX_OPTIONS = 2, 4
MAX_TESTS, MAX_FILES, MAX_LINES = 2, 3, 120
SECTIONS = ("Size", "What", "Acceptance", "Files")
DEPENDS = "## Depends on"
NO_DEPENDS = "- -"


class Faulty(ValueError):
    """named was given an answer that plan.check finds faults in."""

    def __init__(self) -> None:
        super().__init__("the answer has faults; plan.check names them")


class Planned(NamedTuple):
    """One spec of the answer, its shape checked."""

    id: str
    slug: str
    needs: list[str]
    text: str


def _list(value: object) -> list[object] | None:
    """A JSON list as a list of objects, each to be narrowed by its reader; None when value is no list."""
    if not isinstance(value, list):
        return None
    items: list[object] = value  # pyright: ignore[reportUnknownVariableType] JSON list narrowed item by item
    return items


def _texts(value: object) -> list[str] | None:
    """value as a list of strings, or None when it is not one."""
    items = _list(value)
    if items is None:
        return None
    texts = [item for item in items if isinstance(item, str)]
    return texts if len(texts) == len(items) else None


def _question(question: object, options: object) -> list[str]:
    faults = (
        [] if isinstance(question, str) and question else ["the question is no text"]
    )
    shown = _texts(options)
    if shown is None or not MIN_OPTIONS <= len(shown) <= MAX_OPTIONS:
        faults.append(
            f"a question has {MIN_OPTIONS} to {MAX_OPTIONS} options as texts: {options!r}"
        )
    return faults


def _fields(value: object) -> dict[str, object] | None:
    """A JSON object as a dict of objects, each to be narrowed by its reader; None when value is no object."""
    if not isinstance(value, dict):
        return None
    fields: dict[str, object] = value  # pyright: ignore[reportUnknownVariableType] JSON object narrowed key by key
    return fields


def _planned(item: object) -> Planned | str:
    """The spec, or the fault of its shape."""
    fields = _fields(item)
    if fields is None or set(fields) != SPEC_KEYS:
        return f"a spec has exactly the keys {sorted(SPEC_KEYS)}: {item!r}"[:200]
    sid, slug, text, needs = (
        fields["id"],
        fields["slug"],
        fields["text"],
        _texts(fields["needs"]),
    )
    for key, value in (("id", sid), ("slug", slug)):
        if not isinstance(value, str) or not NAME.fullmatch(value):
            return f"{key} {value!r} is not lower-case words joined by '-'"
    if needs is None or not isinstance(text, str):
        return f"spec {sid!r}: needs is a list of texts and text a text"
    return Planned(str(sid), str(slug), needs, text)


def _built(specs: list[Planned]) -> tuple[list[Planned], list[Planned]]:
    """The specs each after the ids it needs, otherwise as given; then those a cycle of needs leaves unplaced."""
    ids = {s.id for s in specs}
    placed: list[Planned] = []
    waiting = list(specs)
    while waiting:
        done = {s.id for s in placed}
        ready = next((s for s in waiting if ids & set(s.needs) - {s.id} <= done), None)
        if ready is None:
            break
        placed.append(ready)
        waiting.remove(ready)
    return placed, waiting


def _references(specs: list[Planned], ids: set[str], order: Order) -> list[str]:
    held = order.specs()
    open_names = {name for name, words in held.items() if words[:1] != ["withdrawn"]}
    known = ids | open_names
    faults = [f"spec {s.id!r} needs itself" for s in specs if s.id in s.needs]
    faults += [
        f"spec {s.id!r} needs {need!r}: no id of this answer and no open spec of the order"
        for s in specs
        for need in s.needs
        if need not in known
    ]
    stuck = _built(specs)[1]
    if stuck:
        faults.append(f"the needs of {', '.join(s.id for s in stuck)} make a cycle")
    return faults


def _path(path: str) -> str:
    """One spelling of a path: `./a.py`, `a.py` and `x/../a.py` are `a.py`."""
    return posixpath.normpath(path)


# The files open specs name: each with the open specs naming it (plan.taken), or a bare set when none is known.
Taken = Mapping[str, AbstractSet[str]] | AbstractSet[str]


def _held(taken: Taken) -> dict[str, tuple[str, set[str]]]:
    """Each spelling of a file open specs name, as one of them names it, with every open spec naming it."""
    holders = taken if isinstance(taken, Mapping) else {p: set[str]() for p in taken}
    held: dict[str, tuple[str, set[str]]] = {}
    for p, who in sorted(holders.items()):
        held.setdefault(_path(p), (p, set()))[1].update(who)
    return held


def _bounds(
    planned: Planned, taken: Taken, others: set[str], ids: set[str]
) -> list[str]:
    lines, sid, paths, tests = (
        planned.text.splitlines(),
        planned.id,
        spec.files(planned.text),
        spec.tests(planned.text),
    )
    headings = spec.headings(planned.text)
    missing = [name for name in SECTIONS if name not in headings]
    faults = [f"spec {sid!r} has no ## {name}" for name in missing]
    # A spec that needs every open spec naming a file is taken only once they land (take._free), so it may name it.
    # A need that is an id of this answer is that spec, never the open spec of the same name (named).
    held, needed = _held(taken), set(planned.needs) - ids
    for p in paths:
        shown, who = held.get(_path(p), ("", set()))
        missing = ", ".join(sorted(who - needed))
        if shown and (not who or missing):
            needs = f": it needs {missing} to name it" if missing else ""
            faults.append(
                f"spec {sid!r} names {p}, which an open spec names as {shown}{needs}"
            )
    faults += [
        f"spec {sid!r} names {p}, which another spec of this answer names"
        for p in paths
        if _path(p) in others
    ]
    checks = (
        ("Depends on" in headings, f"has its own {DEPENDS}; the kit writes it"),
        (all(ticked for ticked, _, _ in spec.boxes(planned.text)), "has no open box"),
        (len(tests) > MAX_TESTS, f"names {len(tests)} tests, more than {MAX_TESTS}"),
        (
            not any(PurePosixPath(p).name.startswith("test_") for p in paths),
            "names no test file",
        ),
        (len(paths) > MAX_FILES, f"names {len(paths)} files, more than {MAX_FILES}"),
        (len(lines) > MAX_LINES, f"runs to {len(lines)} lines, more than {MAX_LINES}"),
        (
            "Size" in headings and spec.size(planned.text) is None,
            "has a ## Size that is not ~<n> lines",
        ),
    )
    return faults + [f"spec {sid!r} {fault}" for broken, fault in checks if broken]


def _given_ids(listed: list[object]) -> set[str]:
    """Every string id the answer gives, a spec off its shape included, so a need of it is no dangling one."""
    fields = [_fields(item) for item in listed]
    return {
        sid for f in fields if f is not None and isinstance(sid := f.get("id"), str)
    }


def _parsed(items: object) -> tuple[list[Planned], set[str], list[str]]:
    """The specs whose shape holds, every id given, and a fault for each spec off its shape or repeating an id or slug."""
    listed = _list(items)
    if not listed:
        return [], set(), ["specs is a non-empty list"]
    found = [_planned(item) for item in listed]
    specs = [s for s in found if isinstance(s, Planned)]
    faults = [s for s in found if isinstance(s, str)]
    for key, values in (
        ("id", [s.id for s in specs]),
        ("slug", [s.slug for s in specs]),
    ):
        faults += [
            f"{key} {v!r} is given twice"
            for v in sorted(set(values))
            if values.count(v) > 1
        ]
    return specs, _given_ids(listed), faults


def _specs(items: object, order: Order, taken: Taken) -> list[str]:
    specs, ids, faults = _parsed(items)
    faults += _references(specs, ids, order)
    for planned in specs:
        others = {
            _path(p) for s in specs if s is not planned for p in spec.files(s.text)
        }
        faults += _bounds(planned, taken, others, ids)
    return faults


def check(answer: object, order: Order, taken: Taken) -> list[str]:
    """Every fault of the answer, one line each; [] when it is well formed. Changes nothing."""
    fields = _fields(answer)
    if fields is None:
        return [f"the answer is a JSON object, not {type(answer).__name__}"]
    if set(fields) == QUESTION_KEYS:
        return _question(fields["question"], fields["options"])
    if set(fields) == {"specs"}:
        return _specs(fields["specs"], order, taken)
    return [
        f"the answer has exactly the keys ['specs'] or {sorted(QUESTION_KEYS)}, not {sorted(fields)}"
    ]


def named(answer: dict[str, object], order: Order) -> dict[str, str]:
    """The spec files to write, by path, each named from the order's counter; the order gains a ready line each."""
    specs, _, faults = _parsed(answer["specs"])
    built, stuck = _built(specs)
    if faults or stuck or any(s.id in s.needs for s in specs):
        raise Faulty
    names: dict[str, str] = {}
    written: dict[str, str] = {}
    for planned in built:
        name = names[planned.id] = order.add(planned.slug)
        lines = [f"- {names.get(need, need)}" for need in planned.needs] or [NO_DEPENDS]
        written[f"specs/{name}.md"] = (
            "\n".join([planned.text.rstrip("\n"), "", DEPENDS, *lines]) + "\n"
        )
    return written
