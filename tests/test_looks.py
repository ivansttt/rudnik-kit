"""The looks judge (spec 291): a spec's open `**you:**` box naming a page gets the project's `[looks] command` run in the
gate's sandbox, one `<page>:<width>` unit each in RUDNIK_ONLY, and the PNG files it writes kept for the owner.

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
# A stand-in for a project's headless browser: a PNG a unit, its bytes naming the unit; and, as an untrusted run may, a link
# to a file outside the tree among them.
SHOOT = """import os, sys
os.makedirs(".rudnik-looks", exist_ok=True)
for unit in os.environ.get("RUDNIK_ONLY", "").split():
    page, width = unit.rsplit(":", 1)
    name = page.strip("/").replace("/", "_") or "home"
    with open(f".rudnik-looks/{name}-{width}.png", "wb") as shot:
        shot.write(b"\\x89PNG " + unit.encode())
os.symlink(sys.argv[1], ".rudnik-looks/leak.png")
"""


def _spec(box: str) -> str:
    return f"# A calm page\n\n## Acceptance\n- [x] GET /thing is 200\n- [ ] {box}\n\n## Files\n- x\n"


def _settings(command: str | None) -> str:
    table = f"\n[looks]\ncommand = {json.dumps(command)}\n" if command else ""
    return walk._settings("true") + table


def test_a_you_box_about_a_page_gets_its_shots_kept_for_the_owner(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = tmp_path / "outside.png"
    _ = secret.write_bytes(b"not the project's")
    files = {
        "justfile": walk.JUSTFILE,
        ".rudnik.toml": _settings(f"python3 shoot.py {secret}"),
        "specs/ORDER.md": walk.ORDER,
        f"specs/{SPEC}.md": _spec(
            "**you:** /thing at 1440px and 375 px: does it read as one calm page?"
        ),
        "shoot.py": SHOOT,
    }
    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, walk.CLAIM)
    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
    (tmp_path / "site").mkdir()
    assert walk.kit.plugin("looks", tmp_path / "site", monkeypatch) == "rudnik_looks"
    (entry,) = [e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "looks"]
    judge = entry.load().judge
    folder = conf.state_dir() / name / "looks" / SPEC
    kept = folder / ".rudnik-looks"

    def judged(changes: dict[str, str | None]) -> tuple[list[str], list[str]]:
        head = hands.head(sha, changes)
        project.fetch(name)
        return judge(name, SPEC, hands.branch_work, sha, head)

    # The page at both widths the box names: two shots kept, and nothing else of the run (not its link, not its tree).
    shots = "thing-1440.png, thing-375.png"
    assert judged({}) == (
        [],
        [
            f"looks: 2 shots of /thing:1440 /thing:375 kept for the owner in {kept}: {shots}"
        ],
    )
    assert sorted(p.name for p in kept.rglob("*")) == [
        "thing-1440.png",
        "thing-375.png",
    ]
    assert (kept / "thing-375.png").read_bytes() == b"\x89PNG /thing:375"
    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))

    # The next build's shots replace the last: a box naming no width gets a desk and a phone.
    box = "**you:** the page /a/b: does it read?"
    assert judged({f"specs/{SPEC}.md": _spec(box)}) == (
        [],
        [
            f"looks: 2 shots of /a/b:1440 /a/b:375 kept for the owner in {kept}: a_b-1440.png, a_b-375.png"
        ],
    )
    assert sorted(p.name for p in kept.glob("*.png")) == ["a_b-1440.png", "a_b-375.png"]

    # A run that writes no shot, and a project with no [looks] command: a note, never a block.
    _ = hands.main({".rudnik.toml": _settings("exit 0")})
    assert judged({})[1] == [
        "looks: no shot of /thing:1440 /thing:375 was kept; the run gave: green"
    ]
    _ = hands.main({".rudnik.toml": _settings(None)})
    assert judged({}) == (
        [],
        [
            "looks: /thing:1440 /thing:375 asked for, and .rudnik.toml has no [looks] command"
        ],
    )

    # A ticked **you:** box, or one that names no page, takes no shot.
    assert judged({f"specs/{SPEC}.md": _spec("**you:** the colours: calm?")}) == (
        [],
        [],
    )
    ticked = _spec("**you:** /thing at 375px: calm?").replace(
        "- [ ] **you:**", "- [x] **you:**"
    )
    assert judged({f"specs/{SPEC}.md": ticked}) == ([], [])
