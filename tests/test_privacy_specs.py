"""The specs ship: the privacy check, given the boxes' names as its private list, finds none of them in specs/.

Every entry is written in its bracketed form, so this file passes the check it drives.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "privacy.py"

# The five entries of the spec's grep, each a pattern that never matches its own text.
PRIVATE = ("okn[o]-", "[Š]ef", "buldoze[r]", "fleet.s sea[t]", "private flee[t]")


def test_the_specs_name_no_box_of_ours(tmp_path: Path) -> None:
    listed = tmp_path / "private-words"
    listed.write_text("".join(f"{entry}\n" for entry in PRIVATE), encoding="utf-8")

    names = subprocess.run(
        ["git", "ls-files", "specs/*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    specs = [name for name in names if name != "specs/ORDER.md"]
    assert specs, "git ls-files lists no spec"

    env = {**os.environ, "RUDNIK_PRIVATE_WORDS": str(listed)}
    done = subprocess.run(
        [sys.executable, str(TOOL), *specs],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )
    assert done.returncode == 0 and not done.stdout.strip(), done.stdout + done.stderr
