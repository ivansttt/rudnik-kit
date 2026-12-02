"""Once a day, each tool the kit runs that updates itself takes its newest release with its own updater (spec 333): `claude
update`, `uv self update`, and `uv tool upgrade` of the analysers uv installs. Only a tool on PATH from inside the home is
upgraded: one outside it is a system package, the system's to move; a seat config.toml switches off is not run (spec 143).
A failed upgrade is one line, and the day stands."""

import shutil
import subprocess
import time
from pathlib import Path

from rudnik import conf, detect, take

DAY, UPGRADE_SECONDS = 86400, 600
STAMP = "upgraded"  # <state>/upgraded: its mtime is this box's last daily upgrade
UPDATERS = {
    "claude": ["claude", "update"],
    "uv": ["uv", "self", "update"],
    "ruff": ["uv", "tool", "upgrade", "ruff"],
    "basedpyright": ["uv", "tool", "upgrade", "basedpyright"],
}


def tick(name: str) -> None:
    stamp = conf.state_dir() / STAMP
    with conf.locked(stamp):  # one loop claims the day; the rest find the stamp
        age = time.time() - stamp.stat().st_mtime if stamp.is_file() else DAY
        if age < 0:  # the clock went back: the day counts from now, never runs again
            stamp.touch()
        if age < DAY:
            return
        stamp.touch()
    for tool, argv in UPDATERS.items():
        found = shutil.which(tool)
        if (
            found is None
            or not Path(found).is_relative_to(Path.home())
            or detect.off(tool, "file")
        ):
            continue
        try:
            done = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=UPGRADE_SECONDS,
            )
        except (OSError, subprocess.SubprocessError) as err:
            take.say(name, f"upgrade: {' '.join(argv)}: {err}")
            continue
        if done.returncode != 0:
            said = (done.stderr or done.stdout).strip()[-200:]
            take.say(name, f"upgrade: {' '.join(argv)} failed: {said}")
