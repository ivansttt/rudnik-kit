"""The workers plug-in's entry points, put together at build time from one fragment per feature in pyproject.toml.d (spec 110)."""

import tomllib
from pathlib import Path
from typing import Any

MetadataHookInterface: Any
try:
    from hatchling.metadata.plugin.interface import (  # pyright: ignore[reportMissingImports] # Only required at build time.
        MetadataHookInterface,
    )
except ImportError:
    MetadataHookInterface = object


def _fragment(path: Path) -> dict[str, dict[str, str]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    message = f'{path}: a fragment holds only [project.entry-points."<group>"] tables of string values'
    for key in ("project", "entry-points"):
        if not isinstance(data, dict) or set(data) != {key}:
            raise ValueError(message)
        data = data[key]
    if not isinstance(data, dict) or any(
        not isinstance(entries, dict)
        or any(not isinstance(value, str) for value in entries.values())
        for entries in data.values()
    ):
        raise ValueError(message)
    return data


def entry_points(root: Path | str) -> dict[str, dict[str, str]]:
    """Every root/pyproject.toml.d/*.toml in file-name order, as {group: {name: value}}; a name given twice in a group fails."""
    found: dict[str, dict[str, str]] = {}
    origin: dict[tuple[str, str], Path] = {}
    for path in sorted((Path(root) / "pyproject.toml.d").glob("*.toml")):
        for group, entries in _fragment(path).items():
            for name, value in entries.items():
                if (group, name) in origin:
                    raise ValueError(
                        f"{group} {name} is given by both {origin[group, name].name} and {path.name}"
                    )
                origin[group, name] = path
                found.setdefault(group, {})[name] = value
    return found


class CustomMetadataHook(MetadataHookInterface):
    def update(self, metadata: dict[str, object]) -> None:
        metadata["entry-points"] = entry_points(self.root)
