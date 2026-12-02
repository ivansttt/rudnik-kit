"""Spec 307: collecting the privacy walk opens the specs folder, so the gate's load record of tests/test_privacy_specs.py names
specs/ and a change to any spec, one newer than the record too, runs that walk in its gate."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WALK = ROOT / "tests" / "test_privacy_specs.py"

# A child that runs a file's module code, as a collection does, and prints every path it opened (the audit event the
# gate's load records are made from).
OPENED = (
    "import os, runpy, sys\n"
    "seen = []\n"
    "sys.addaudithook(lambda event, args: seen.append(args[0]) if event == 'open' else None)\n"
    "runpy.run_path(sys.argv[1])\n"
    "print(*(os.fsdecode(p) for p in seen if isinstance(p, (str, bytes, os.PathLike))), sep='\\n')\n"
)


def test_collecting_the_privacy_walk_opens_the_specs_folder() -> None:
    done = subprocess.run(
        [sys.executable, "-c", OPENED, str(WALK)],
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )
    assert done.returncode == 0, done.stderr
    assert str(ROOT / "specs") in done.stdout.splitlines(), done.stdout
