"""Once a tick: bring in each project another box announced with `rudnik add --all` (spec 168)."""

import sys

from rudnik import cli, conf, project
from rudnik.verbs import add


def tick(name: str) -> None:
    """Fetch the announcements on this project's remote; each url is brought in, or one line on stderr."""
    with conf.locked(project.main(name)):
        fetched = project.git(
            name,
            "fetch",
            "-q",
            "--prune",
            "origin",
            f"+{add.ANNOUNCED}*:{add.ANNOUNCED}*",
        )
    if fetched.returncode != 0:
        raise cli.Refused(f"git fetch for {name}: {fetched.stderr.strip()}")
    listed = project.git(
        name, "for-each-ref", "--format=%(contents:subject)", add.ANNOUNCED
    )
    for url in listed.stdout.splitlines():
        try:
            add.receive(url, name)
        except cli.Refused as refused:
            print(f"rudnik: {name}: spread: {refused}", file=sys.stderr)
