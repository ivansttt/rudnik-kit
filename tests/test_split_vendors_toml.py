"""Spec 43: the vendor table is assembled from one TOML fragment per feature in rudnik/vendors.toml.d/."""

import importlib
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SHIPPED = ROOT / "rudnik" / "vendors.toml.d"


def test_vendors_assembled_from_fragments(tmp_path: Path) -> None:
    """Boxes 1 and 3: fragments merge into one table; a duplicate, a broken fragment and a missing folder are handled."""
    vendors = importlib.import_module("rudnik.vendors")
    folder = tmp_path / "fragments"
    folder.mkdir()

    # A folder that holds no fragment yields an empty table.
    (folder / "notes.txt").write_text(
        "[w]\nfamily = 'not a fragment'\n", encoding="utf-8"
    )
    assert vendors.load(folder) == {}

    # Two fragments, one table each, both come back; notes.txt is not read.
    (folder / "a.toml").write_text('[x]\nfamily = "ex"\n', encoding="utf-8")
    (folder / "b.toml").write_text(
        '[y]\nfamily = "why"\nlogin = "y login"\n', encoding="utf-8"
    )
    assert vendors.load(folder) == {
        "x": {"family": "ex"},
        "y": {"family": "why", "login": "y login"},
    }

    # A third fragment adds its table without touching the first two.
    (folder / "c.toml").write_text('[z]\nfamily = "zed"\n', encoding="utf-8")
    assert vendors.load(folder) == {
        "x": {"family": "ex"},
        "y": {"family": "why", "login": "y login"},
        "z": {"family": "zed"},
    }

    # The same vendor in two fragments is refused, and the message names both files.
    dup = folder / "dup.toml"
    dup.write_text('[x]\nfamily = "other"\n', encoding="utf-8")
    with pytest.raises(ValueError) as refused:
        vendors.load(folder)
    message = str(refused.value)
    assert "a.toml" in message, message
    assert "dup.toml" in message, message
    dup.unlink()

    # A fragment that is not valid TOML is refused, and the message names that file.
    broken = folder / "broken.toml"
    broken.write_text("[x\n", encoding="utf-8")
    with pytest.raises(ValueError) as refused:
        vendors.load(folder)
    assert "broken.toml" in str(refused.value), str(refused.value)
    broken.unlink()

    # With the bad fragments gone the table is whole again; a missing folder yields an empty table.
    assert set(vendors.load(folder)) == {"x", "y", "z"}
    assert vendors.load(tmp_path / "no-such-folder") == {}


def test_vendors_shipped_list_unchanged() -> None:
    """Box 2: load() is exactly the merge of the shipped fragments, and no single vendors.toml exists."""
    vendors = importlib.import_module("rudnik.vendors")

    assert SHIPPED.is_dir(), f"{SHIPPED} is the shipped fragment folder"
    assert not (ROOT / "rudnik" / "vendors.toml").exists(), (
        "rudnik/vendors.toml must not exist: the table is split"
    )

    merged: dict[str, dict] = {}
    for fragment in sorted(SHIPPED.glob("*.toml")):
        with fragment.open("rb") as handle:
            merged.update(tomllib.load(handle))

    assert vendors.load() == merged
