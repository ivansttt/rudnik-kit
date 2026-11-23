"""The units a branch's files reach (spec 283): opt-in by `reach = true` under `[workers]` in .rudnik.toml.

A unit reaches a file when the file is the unit, or the unit imports it, itself or through the modules it imports, as the
merge's own Python files say (`import a.b`, `from a import b`, `from . import b`; a module is known by its path's dotted
name and by every shorter tail of it, so `import kit` finds tests/kit.py and `import app` finds src/app/__init__.py).
Importing a.b.c imports a and a.b too. A Python file also reads a changed file when one of its strings, or a `/`-separated
piece of one, names it (`_names`): a file that is not Python by its name or its folder's (`"page.html"`, `ROOT / "tests" /
"grants"`), a module loaded by name by its stem (`cli.main(["note", ...])`), a plug-in loaded by its folder by that folder
(`kit.plugin("board", ...)`). A changed `.md` no Python file names is words for people and asks for no unit.

Anything this cannot follow makes the gate run every unit, as without reach: a file that sets up the whole run (WHOLE_NAMES,
requirements*.txt), a deleted file, or a changed file no unit reaches. The night's whole check on main finds what a missed
reading hides.
"""

import ast
import subprocess
from collections import defaultdict
from fnmatch import fnmatch
from pathlib import PurePosixPath

from rudnik import project

WHOLE_NAMES = (
    "conftest.py",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "tox.ini",
    "pytest.ini",
    "justfile",
    "Justfile",
    "Makefile",
    ".rudnik.toml",
    "uv.lock",
    "requirements*.txt",
)
WHOLE: tuple[str, ...] = ()  # RUDNIK_ONLY unset: every unit
HEADER_FIELDS = 3  # `git cat-file --batch`: "<object> <type> <size>"


def units(
    repo: str, merge: str, glob: str, every: list[str], changed: list[str]
) -> tuple[str, ...]:
    """The units among every (the merge's paths) matching glob that the changed paths reach; WHOLE when unsure."""
    code = {p for p in changed if p}
    present = set(every)
    if any(p not in present or _sets_up_the_run(p) for p in code):
        return WHOLE
    sources = _sources(repo, merge, [p for p in every if p.endswith(".py")])
    if sources is None:
        return WHOLE
    graph = _graph(sources, sorted(code))
    return _reaching(graph, [unit for unit in every if fnmatch(unit, glob)], code)


def _reaching(
    graph: dict[str, set[str]], candidates: list[str], code: set[str]
) -> tuple[str, ...]:
    """The candidate units whose closure holds a changed path (a `.md` no Python file names asks for none); WHOLE when
    none does or some changed path is left out."""
    named = {target for targets in graph.values() for target in targets}
    code = {p for p in code if not p.endswith(".md") or p in named}
    closures = {unit: _closure(graph, unit) for unit in candidates}
    found = sorted(unit for unit, seen in closures.items() if seen & code)
    reached = {p for unit in found for p in closures[unit]}
    return tuple(found) if found and code <= reached else WHOLE


def _sets_up_the_run(path: str) -> bool:
    name = PurePosixPath(path).name
    return any(fnmatch(name, whole) for whole in WHOLE_NAMES)


def _closure(graph: dict[str, set[str]], start: str) -> set[str]:
    seen, todo = {start}, [start]
    while todo:
        for target in graph.get(todo.pop(), set()) - seen:
            seen.add(target)
            todo.append(target)
    return seen


def _graph(sources: dict[str, str], others: list[str]) -> dict[str, set[str]]:
    """Each Python path to the Python paths it imports and the paths of others (the changed ones) its strings name."""
    known: defaultdict[str, set[str]] = defaultdict(set)
    for path in sources:
        parts = PurePosixPath(path).with_suffix("").parts
        parts = parts[:-1] if parts[-1] == "__init__" else parts
        for start in range(len(parts)):
            known[".".join(parts[start:])].add(path)
    graph: dict[str, set[str]] = {}
    for path, text in sources.items():
        names, words = _reads(text, list(PurePosixPath(path).parent.parts))
        dotted = {
            ".".join(name.split(".")[:end])
            for name in names
            for end in range(1, name.count(".") + 2)
        }
        imported = {p for name in dotted for p in known.get(name, set())}
        read = {p for p in others if _names(p) & words}
        graph[path] = (imported | read) - {path}
    return graph


def _reads(text: str, package: list[str]) -> tuple[set[str], set[str]]:
    """The dotted names a Python file imports and the words of its strings; none from a file Python cannot parse (a
    broken fixture a unit names is still reached by that name)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return set(), set()
    names: set[str] = set()
    words: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            up = package[: len(package) + 1 - node.level] if node.level else []
            base = ".".join([*up, *([node.module] if node.module else [])])
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            words |= {node.value, *node.value.split("/")}
    return names, words


def _names(path: str) -> set[str]:
    """The words that name path in a string: its name; a Python file's stem, or for a package's __init__.py the folder
    above the package (a plug-in loaded by its folder's name); any other file's folder."""
    at = PurePosixPath(path)
    if at.suffix != ".py":
        return {at.name, at.parent.name} - {""}
    return {at.name, at.parent.parent.name if at.stem == "__init__" else at.stem} - {""}


def _sources(repo: str, merge: str, paths: list[str]) -> dict[str, str] | None:
    """Each path's text at merge, read in one `git cat-file --batch`; None when git fails."""
    asked = "".join(f"{merge}:{path}\n" for path in paths).encode(
        errors="surrogateescape"
    )
    done = subprocess.run(
        ["git", "-C", repo, "cat-file", "--batch"],
        input=asked,
        capture_output=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        return None
    out, at = done.stdout, 0
    texts: dict[str, str] = {}
    for path in paths:
        header_end = out.index(b"\n", at)
        header = out[at:header_end].split()
        if len(header) != HEADER_FIELDS or header[1] != b"blob":
            return None
        size = int(header[2])
        texts[path] = out[header_end + 1 : header_end + 1 + size].decode(
            errors="replace"
        )
        at = header_end + 1 + size + 1
    return texts
