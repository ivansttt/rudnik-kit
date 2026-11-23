"""The bench judge (spec 287): a spec whose `## Needs` names `bench:<name>` gets the project's `[bench] command` run on the
base and on the head through `gate.check`, in place of the check, and a slower head past the threshold blocks.

The walk reuses spec 022's project (tests/test_gate.py): the kit's home, a project brought in by `rudnik add` from the kit's
remote, its two hands, and the gate's sandbox set to none, as that walk does."""

import importlib
import json
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from rudnik import cli, conf, feature, project, sandbox

walk = importlib.import_module("test_gate")

SPEC = walk.SPEC
# The bench: for each name RUDNIK_ONLY gives, eight samples a little apart around the number in speed.txt, in ms.
BENCH = """import json, os
speed = float(open("speed.txt").read())
for name in os.environ.get("RUDNIK_ONLY", "").split():
    print(json.dumps({"bench": name, "unit": "ms", "samples": [speed + n / 100 for n in range(8)]}))
print("the bench's own talk")
"""
NEEDS = "# A faster parse\n\n## Needs\n- bench:rows\n\n## What\nParse rows.\n"


def _settings(command: str | None) -> str:
    table = f"\n[bench]\ncommand = {json.dumps(command)}\n" if command else ""
    return walk._settings("true") + table


def test_a_spec_that_names_a_bench_gets_it_measured_on_main_and_here(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files = {
        "justfile": walk.JUSTFILE,
        ".rudnik.toml": _settings("python3 bench.py"),
        "specs/ORDER.md": walk.ORDER,
        f"specs/{SPEC}.md": NEEDS,
        "bench.py": BENCH,
        "speed.txt": "10\n",
    }
    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, walk.CLAIM)
    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
    (tmp_path / "site").mkdir()
    assert walk.kit.plugin("bench", tmp_path / "site", monkeypatch) == "rudnik_bench"
    (entry,) = [e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "bench"]
    judge = entry.load().judge
    tree = hands.branch_work

    def judged(changes: dict[str, str | None]) -> tuple[list[str], list[str]]:
        head = hands.head(sha, changes)
        project.fetch(name)
        return judge(name, SPEC, tree, sha, head)

    # Twice as slow: the bench the spec asked for blocks, naming both medians; its run left the state folder's tree.
    blocking, notes = judged({"speed.txt": "20\n"})
    assert (blocking, notes) == (
        [
            "bench rows: median 10.035 ms on main, 20.035 ms here (+99.7 %, Mann-Whitney p = 0.0005, 8 and 8 samples)"
        ],
        [],
    ), (blocking, notes)
    folder = conf.state_dir() / name / "bench" / SPEC
    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))

    # Within the threshold (5 % by default): a note with the numbers, so the reviewer sees them; nothing blocks.
    blocking, notes = judged({"speed.txt": "10.2\n"})
    assert (blocking, notes) == (
        [],
        [
            "bench rows: median 10.035 ms on main, 10.235 ms here (+2.0 %, Mann-Whitney p = 0.0005, 8 and 8 samples)"
        ],
    ), (blocking, notes)

    # A threshold of 1 % in .rudnik.toml at main makes the same head block.
    _ = hands.main({".rudnik.toml": _settings("python3 bench.py") + "threshold = 1\n"})
    project.fetch(name)
    assert (
        judge(name, SPEC, tree, sha, hands.head(sha, {"speed.txt": "10.2\n"}))[0] != []
    )

    # A bench that fails, or a project with no [bench] command: a note, never a block.
    _ = hands.main({".rudnik.toml": _settings("exit 3")})
    blocking, notes = judged({"speed.txt": "20\n"})
    assert blocking == [] and len(notes) == 1, notes
    assert notes[0].startswith("bench: no verdict, the run on main gave: red"), notes
    _ = hands.main({".rudnik.toml": _settings(None)})
    assert judged({"speed.txt": "20\n"}) == (
        [],
        ["bench: rows asked for, and .rudnik.toml has no [bench] command"],
    )

    # The gpu hold (spec 108) leaves a `bench:` need to this judge: a spec that needs a bench is taken by any box.
    assert walk.kit.plugin("gpu", tmp_path / "site", monkeypatch) == "rudnik_gpu"
    (hold,) = [e for e in entry_points(group=cli.PLUGIN_HOLDS) if e.name == "gpu"]
    assert hold.load().hold(name, SPEC) is None

    # A spec whose ## Needs names no bench is not measured.
    assert judged(
        {"speed.txt": "20\n", f"specs/{SPEC}.md": "# Plain\n\n## What\nIt.\n"}
    ) == ([], [])
