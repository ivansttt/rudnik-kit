"""No module under rudnik/ or tools/ passes its ceiling in tests/module_ceilings.toml (specs 126, 150)."""

import ast
import tomllib
from pathlib import Path

import pytest

from rudnik import ledger, loop, stops

ROOT = Path(__file__).resolve().parent.parent
CAP = 400


def _breaches(root: Path, rules: Path) -> list[str]:
    """Modules over their ceiling (CAP without one); ceilings on one gone or <= CAP."""
    top = tomllib.loads(rules.read_text(encoding="utf-8")) if rules.exists() else {}
    size = {
        p.relative_to(root).as_posix(): p.read_bytes().count(b"\n")
        for p in root.rglob("*.py")
    }
    over = [
        f"{m}: {n} > {top.get(m, CAP)}" for m, n in size.items() if n > top.get(m, CAP)
    ]
    stale = [
        f"{m}: ceiling, {size.get(m, 0)} <= {CAP}" for m in top if size.get(m, 0) <= CAP
    ]
    return sorted(over + stale)


def test_no_module_passes_its_ceiling(tmp_path: Path) -> None:
    src, rules = tmp_path / "src", tmp_path / "ceilings.toml"
    (src / "sub").mkdir(parents=True)
    _ = (src / "sub" / "big.py").write_text("x\n" * 401)
    _ = (src / "small.py").write_text("x\n" * 300)
    _ = (src / "edge.py").write_text("x\n" * 400)
    _ = rules.write_text('# why\n"small.py" = 450\n')
    names = [b.split(":")[0] for b in _breaches(src, rules)]
    assert names == ["small.py", "sub/big.py"]
    (src / "sub" / "big.py").unlink()
    assert _breaches(src, tmp_path / "none.toml") == []
    assert _breaches(ROOT / "rudnik", ROOT / "tests" / "module_ceilings.toml") == []
    assert _breaches(ROOT / "tools", ROOT / "tests" / "module_ceilings.toml") == []
    # Spec 174's --pair rehearsal grows tools/ by +110 at most: 1637 + 110.
    # Spec 195's --words grows tools/ by +20 at most: 1747 + 20.
    # Spec 199's release tool grows tools/ by +100 at most: 1767 + 100.
    assert sum(p.read_bytes().count(b"\n") for p in ROOT.glob("tools/*.*")) <= 1867


# Lines under rudnik/ on main when spec 143 was mended: it may add 20 at most.
# owner, parity: a hand given on any box reaches the holder (164): +34.
# owner, parity: the workflow lands hand-written specs (167): +50.
# owner, parity: a project reaches every box (168): +122.
# rollout review, 19 Nov 2026, a claim no beat ever named is freed (173): +16.
# owner, 20 Nov 2026, a push refused the same way twice stops (184): +8.
# owner, 20 Nov 2026, a freed claim keeps its count and the third free stops the line (187): +1.
# spec 192 grants it, 20 Nov 2026, a box stays the same size for weeks (192): +60.
# owner, 20 Nov 2026, a box back from sleep frees nothing on its first tick (198): +8.
# spec 190's bounded-growth box, 20 Nov 2026, a kill and a clock are waits (190): +25.
# spec 201's bounded-growth box, 20 Nov 2026, a red unit is run again alone and on main (201): +50.
# spec 200's split grants it, 20 Nov 2026, a stopped line on main reads landed: +40.
# owner, 20 Nov 2026, a hung step is named and a dead git lock is cleared (191): +28.
# owner, 20 Nov 2026, doctor proves a headless rootless box (193): +70.
# owner, 20 Nov 2026, main moving under a gated feature costs a turn and the third gate takes the landing lease (186): +30.
# spec 208's ## Size, 20 Nov 2026, a call's egress proxy, 122 lines in the 180 archive (208): +130.
# spec 211's ## Size, 20 Nov 2026, a call's own internal network and proxy, for 211 and 212 (209): +180.
RUDNIK_LINES_BEFORE_143 = 10836


def _imports(root: Path) -> dict[str, set[str]]:
    """Each module of rudnik/ and the plug-ins' packages, to the package modules it imports anywhere in its tree."""
    files: dict[str, Path] = {}
    for pkg in [
        root / "rudnik",
        *(p.parent for p in root.glob("plugins/*/*/__init__.py")),
    ]:
        for p in pkg.rglob("*.py"):
            parts = p.relative_to(pkg.parent).with_suffix("").parts
            files[".".join(parts[:-1] if parts[-1] == "__init__" else parts)] = p
    graph: dict[str, set[str]] = {}
    for name, p in files.items():
        here = name.split(".")[: None if p.name == "__init__.py" else -1]
        graph[name] = set()
        for node in ast.walk(ast.parse(p.read_bytes())):
            if isinstance(node, ast.Import):
                wanted = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                up = here[: len(here) + 1 - node.level] if node.level else []
                base = ".".join([*up, *([node.module] if node.module else [])])
                wanted = [f"{base}.{a.name}" for a in node.names]
            else:
                continue
            for target in wanted:
                while target and target not in files:
                    target = target.rpartition(".")[0]
                if target and target != name:
                    graph[name].add(target)
    return graph


def _cycle(graph: dict[str, set[str]]) -> list[str]:
    """One import cycle as [a, b, ..., a], or [] when the modules import one way."""
    done: set[str] = set()

    def walk(name: str, path: list[str]) -> list[str]:
        if name in path:
            return [*path[path.index(name) :], name]
        if name in done:
            return []
        for target in sorted(graph[name]):
            if found := walk(target, [*path, name]):
                return found
        done.add(name)
        return []

    return next((c for name in sorted(graph) if (c := walk(name, []))), [])


def test_the_core_imports_one_way_and_the_ledger_owns_its_codes(tmp_path: Path) -> None:
    # A cycle closed by an import inside a function is a cycle, and a plug-in's own imports are edges.
    _ = (tmp_path / "rudnik").mkdir()
    _ = (tmp_path / "rudnik" / "__init__.py").write_text("")
    _ = (tmp_path / "rudnik" / "a.py").write_text(
        "def f():\n    from rudnik import b\n"
    )
    _ = (tmp_path / "rudnik" / "b.py").write_text("from . import a\n")
    plug = tmp_path / "plugins" / "x" / "rudnik_x"
    plug.mkdir(parents=True)
    _ = (plug / "__init__.py").write_text("from rudnik import a\nfrom . import seat\n")
    _ = (plug / "seat.py").write_text("import rudnik.b\n")
    _ = (plug / "parts.py").write_text("from . import NAME, seat\n")
    graph = _imports(tmp_path)
    assert graph["rudnik_x"] == {"rudnik.a", "rudnik_x.seat"}
    assert graph["rudnik_x.seat"] == {"rudnik.b"}
    assert graph["rudnik_x.parts"] == {"rudnik_x", "rudnik_x.seat"}
    assert _cycle(graph) == ["rudnik.a", "rudnik.b", "rudnik.a"]
    _ = (tmp_path / "rudnik" / "b.py").write_text("x = 1\n")
    assert _cycle(_imports(tmp_path)) == []

    graph = _imports(ROOT)
    cycle = _cycle(graph)
    assert cycle == [], "an import cycle: " + " -> ".join(cycle)
    assert _breaches(ROOT / "rudnik", ROOT / "tests" / "module_ceilings.toml") == []

    # The stop and wait codes are the ledger's contract: it defines them and imports nothing of the package.
    tree = ast.parse((ROOT / "rudnik" / "ledger.py").read_bytes())
    defined = {
        t.id
        for n in tree.body
        if isinstance(n, ast.Assign)
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    assert {"STOPS", "WAITS"} <= defined
    inside = [
        n for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) for n in ast.walk(f)
    ]
    assert not [n for n in inside if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert graph["rudnik.ledger"] == set()
    assert loop.STOPS is ledger.STOPS is stops.STOPS and "blocked" in loop.STOPS
    assert loop.WAITS is ledger.WAITS is stops.WAITS and "paused" in loop.WAITS
    ledger.check("stop", {"code": "blocked", "why": "", "round": 1})
    with pytest.raises(ValueError, match="paused"):
        ledger.check("stop", {"code": "paused", "why": "", "round": 1})

    grown = sum(
        p.read_bytes().count(b"\n")
        for p in (ROOT / "rudnik").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    assert grown - RUDNIK_LINES_BEFORE_143 <= 20, (
        f"rudnik/ grew {grown - RUDNIK_LINES_BEFORE_143} lines"
    )
