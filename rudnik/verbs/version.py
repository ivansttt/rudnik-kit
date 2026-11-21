"""Print the version of rudnik."""

import tomllib
from importlib import metadata
from pathlib import Path

from rudnik import cli

CHECKOUT_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def declared_version() -> str:
    """The checkout's pyproject.toml when run from one, else the installed package's metadata."""
    if CHECKOUT_PYPROJECT.is_file():
        project = tomllib.loads(CHECKOUT_PYPROJECT.read_text(encoding="utf-8")).get(
            "project", {}
        )
        if project.get("name") == "rudnik":
            return str(project["version"])
    return metadata.version("rudnik")


def main(args: list[str]) -> int:
    if args:
        raise cli.Refused(f"version takes no arguments, got {' '.join(args)!r}")
    print("rudnik", declared_version())
    return 0
