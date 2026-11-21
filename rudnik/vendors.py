"""The vendor table, assembled from one TOML fragment per feature in rudnik/vendors.toml.d/."""

import tomllib
from pathlib import Path

VendorTable = dict[str, dict[str, object]]

SHIPPED = Path(__file__).resolve().parent / "vendors.toml.d"


def _read(fragment: Path) -> VendorTable:
    """One fragment's tables; a fragment that is not valid TOML is refused by name."""
    try:
        with fragment.open("rb") as handle:
            return tomllib.load(handle)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
        raise ValueError(f"{fragment}: not valid TOML: {err}") from err


def load(folder: Path | None = None) -> VendorTable:
    """Merge every *.toml in folder (the shipped fragments when None) in file-name order into vendor -> table."""
    folder = SHIPPED if folder is None else folder
    if not folder.is_dir():
        return {}
    table: VendorTable = {}
    source: dict[str, Path] = {}
    for fragment in sorted(folder.glob("*.toml")):
        for vendor, entry in _read(fragment).items():
            if vendor in source:
                raise ValueError(
                    f"vendor {vendor!r} is in both {source[vendor]} and {fragment}"
                )
            table[vendor] = entry
            source[vendor] = fragment
    return table
