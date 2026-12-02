"""No module under rudnik/ or tools/ passes its ceiling in tests/module_ceilings.toml (specs 126, 150)."""

import ast
import re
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
    # Spec 262: a grant is a file of its own, tests/grants/<spec>.txt, one `<tree> +<n> <why>` a line; other files are not
    # grants, a missing folder grants nothing and a line of another shape fails.
    grants = tmp_path / "grants"
    assert granted("rudnik", grants) == 0
    grants.mkdir()
    _ = (grants / "900-one.txt").write_text(
        "rudnik +12 a verb\ntools +3 its rehearsal\n"
    )
    _ = (grants / "901-two.txt").write_text("rudnik +5 a check\n")
    _ = (grants / "902-notes.md").write_text("rudnik +1000 not a grant file\n")
    assert (granted("rudnik", grants), granted("tools", grants)) == (17, 3)
    _ = (grants / "903-bad.txt").write_text("rudnik 7 no plus\n")
    with pytest.raises(AssertionError, match="no plus"):
        _ = granted("rudnik", grants)
    # Spec 174's --pair rehearsal grows tools/ by +110 at most: 1637 + 110.
    # Spec 195's --words grows tools/ by +20 at most: 1747 + 20.
    # Spec 199's release tool grows tools/ by +100 at most: 1767 + 100.
    # Spec 227's guest upgrade and pair verdict grow tools/ by +30 at most: 1867 + 30.
    # Spec 242's Codex login judged as the kit judges it grows tools/ by +10 at most: 1897 + 10.
    assert sum(
        p.read_bytes().count(b"\n") for p in ROOT.glob("tools/*.*")
    ) <= 1907 + granted("tools")


GRANTS = ROOT / "tests" / "grants"
GRANT = re.compile(r"(rudnik|tools) \+([1-9]\d*) \S.*")


def granted(tree: str, folder: Path = GRANTS) -> int:
    """Lines granted to tree (rudnik or tools) by every file tests/grants/<spec>.txt (spec 262): one grant a line,
    `<tree> +<n> <why>`. A spec that grows a tree adds its own file, so two specs never edit one line; a line of
    another shape fails the test."""
    rows = [
        row
        for p in sorted(folder.glob("*.txt"))
        for row in p.read_text(encoding="utf-8").splitlines()
    ]
    bad = [row for row in rows if not GRANT.fullmatch(row)]
    assert not bad, bad
    return sum(
        int(m[2]) for row in rows if (m := GRANT.fullmatch(row)) and m[1] == tree
    )


# Lines under rudnik/ on main when spec 143 was mended: it may add 20 at most.
# Since spec 262 a spec's grant is its own file in tests/grants/ (see granted()); the lines below and the constant stay.
# a hand given on any box reaches the holder (164): +34.
# the workflow lands hand-written specs (167): +50.
# a project reaches every box (168): +122.
# a claim no beat ever named is freed (173): +16.
# a push refused the same way twice stops (184): +8.
# a freed claim keeps its count and the third free stops the line (187): +1.
# a box stays the same size for weeks (192): +60.
# a box back from sleep frees nothing on its first tick (198): +8.
# a kill and a clock are waits (190): +25.
# a red unit is run again alone and on main (201): +50.
# a stopped line on main reads landed (200): +40.
# a hung step is named and a dead git lock is cleared (191): +28.
# doctor proves a headless rootless box (193): +70.
# main moving under a gated feature costs a turn and the third gate takes the landing lease (186): +30.
# a call's egress proxy, 122 lines in the 180 archive (208): +130.
# a call's own internal network and proxy, for 211 and 212 (209): +180.
# doctor names a plug-in's unset setting (219): +20.
# the spec skill `rudnik add` installs in a project (225): +48.
# status names a project add did not finish (230): +4.
# sweep ends a client on a Python without pidfd (232): +33.
# a call's proxy resolves outside names on a new podman (241): +13.
# doctor names the reboot a kernel upgrade needs (226): +12.
RUDNIK_LINES_BEFORE_143 = 11509
# a blocked build goes to the planner once (221): +35.
# a spec nobody wants is withdrawn (238): +32.
# remove takes a project off this box (239): +30.
# `rudnik add` installs a second skill, rudnik-plan (244): +43.
# a word to the next build: note and reject (245): +80.
# an announcement brings no removed project back (248): +10.
# a model server is a family of its own (249): +141.
# a spec stopped three times is split by the planner (255): +99.
# `rudnik push` lands a hand commit through the gate (250): +73.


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
    assert stops.STOPS is ledger.STOPS and "blocked" in ledger.STOPS
    assert stops.WAITS is ledger.WAITS and "paused" in ledger.WAITS
    # Spec 360: loop.py hands on no name of children, stops or take; each reader names the module a name lives in.
    moved = "Cannot Listing ZOMBIE ps_listing end BOX ISO_Z ISO_Z_SHAPE STOPS WAITS wait stop lift end_ending"
    moved += " ONE_FAMILY free_slots two_families"
    assert sorted(set(moved.split()) & vars(loop).keys()) == []
    ledger.check("stop", {"code": "blocked", "why": "", "round": 1})
    with pytest.raises(ValueError, match="paused"):
        ledger.check("stop", {"code": "paused", "why": "", "round": 1})

    grown = sum(
        p.read_bytes().count(b"\n")
        for p in (ROOT / "rudnik").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    )
    budget = RUDNIK_LINES_BEFORE_143 + granted("rudnik")
    assert grown - budget <= 20, f"rudnik/ grew {grown - budget} lines"

    # Spec 262: the constant and its grant comments stay as history, the note on the grant files sits below the first one,
    # and no other walk reads this file's layout or the constant.
    rows = Path(__file__).read_text(encoding="utf-8").splitlines()
    at = rows.index(
        "# Lines under rudnik/ on main when spec 143 was mended: it may add 20 at most."
    )
    assert rows[at + 1] == (
        "# Since spec 262 a spec's grant is its own file in tests/grants/ (see granted()); "
        "the lines below and the constant stay."
    ), rows[at + 1]
    comment = re.compile(r"# .+ \((\d+)\): \+(\d+)\.")
    held = {(int(m[1]), int(m[2])) for row in rows if (m := comment.fullmatch(row))}
    before = "164+34 167+50 168+122 173+16 184+8 187+1 192+60 198+8 190+25 201+50 200+40 191+28 193+70 186+30 208+130"
    before += " 209+180 219+20 225+48 230+4 232+33 241+13 226+12 221+35 238+32 239+30 244+43 245+80 248+10 249+141 255+99"
    lost = {g for g in before.split() if tuple(map(int, g.split("+"))) not in held}
    assert not lost, lost
    # A spec built beside this one may still raise the constant: a larger budget, never a smaller one.
    constants = [r for r in rows if r.startswith("RUDNIK_LINES_BEFORE_143 = ")]
    assert len(constants) == 1 and int(constants[0].split("=")[1]) >= 11436, constants
    pinned = re.compile(
        r"RUDNIK_LINES_BEFORE_143|test_module_budget|OVER_BEFORE_|GRANT_2"
    )
    readers = [
        f"{p.relative_to(ROOT)}:{n}"
        for p in sorted((ROOT / "tests").rglob("*"))
        if p.is_file()
        and "__pycache__" not in p.parts
        and p != Path(__file__).resolve()
        for n, row in enumerate(
            p.read_text(encoding="utf-8", errors="replace").splitlines(), 1
        )
        if pinned.search(row)
    ]
    assert readers == [], readers
    # CLAUDE.md tells a builder where a grant goes, right after the line on waiting for a long job.
    guide = (ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    wait = next(
        n
        for n, row in enumerate(guide)
        if row.startswith("- Wait for a long job in one call")
    )
    assert "tests/grants/<spec>.txt" in guide[wait + 1], guide[wait + 1]
