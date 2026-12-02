"""A box's step logs and stops reach every box of the project, when its owner says so (spec 332).

With `logs = true` under `[board]` in config.toml, each card the board's tick pushes is followed by
`refs/rudnik/log/<box>-<id>`: a parentless commit whose tree holds a file per feature of the project on this box, named
for its spec: its step log's last 40 lines, then `stopped <code>: <why>` when it stopped. Unset, nothing leaves the box
(spec 165): a log line can carry anything, so only the owner of a private remote turns it on. `rudnik logs` on a box
that holds no such feature prints its holder's file.
"""

import subprocess
from collections import deque

from rudnik import cli, conf, feature, loop, project

LOGS = "refs/rudnik/log/"
TAIL_LINES = 40


def ship(name: str, card: str) -> None:
    """Push this box's file for each feature of the project to `LOGS<card>`, when `[board] logs` is true."""
    found = conf.load().get("board")
    if not (conf.is_table(found) and found.get("logs") is True):
        return
    rows: list[str] = []
    for held in feature.features(name):
        log, text = held.work / loop.STEP_LOG, ""
        if log.is_file():
            with log.open("rb") as lines:
                text = b"".join(deque(lines, maxlen=TAIL_LINES)).decode(
                    "utf-8", "replace"
                )
        if text and not text.endswith("\n"):
            text += "\n"  # a last line cut short still ends before the stop
        stopped = held.status.get("stopped")
        if conf.is_table(stopped):
            text += f"stopped {stopped.get('code')}: {stopped.get('why')}\n"
        blob = _git(name, "hash-object", "-w", "--stdin", given=text)
        rows.append(f"100644 blob {blob}\t{held.spec}\n")
    tree = _git(name, "mktree", given="".join(rows))
    sha = _git(name, "commit-tree", tree, "-m", "log", given="")
    _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{LOGS}{card}")


def shipped(name: str, box: str, spec: str) -> str | None:
    """The newest file for spec a home of box shipped, fetched now; None when none did or the remote is out of reach."""
    try:  # a stalled or failing git is the remote out of reach: None, and `rudnik logs` falls back
        with conf.locked(project.main(name)):
            fetched = project.git(
                name, "fetch", "-q", "--prune", "origin", f"+{LOGS}*:{LOGS}*"
            )
        if fetched.returncode != 0:
            return None
        listed = _git(
            name, "for-each-ref", "--sort=-committerdate", "--format=%(refname)", LOGS
        )
        for ref in listed.splitlines():
            if ref.removeprefix(LOGS).rpartition("-")[0] == box:
                done = project.git(name, "show", f"{ref}:{spec}")
                if done.returncode == 0:
                    return done.stdout
    except (OSError, subprocess.TimeoutExpired, cli.Refused):
        return None
    return None


def _git(name: str, *args: str, given: str | None = None) -> str:
    identity = ("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost")
    run = ["git", "-C", str(project.main(name)), *identity, *args]
    done = subprocess.run(
        run,
        input=given,
        env=project.env(name),
        capture_output=True,
        text=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        raise cli.Refused(f"board: no log for {name}: {done.stderr.strip()}")
    return done.stdout.strip()
