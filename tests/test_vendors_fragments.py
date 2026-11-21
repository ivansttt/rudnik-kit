"""Spec 43, beyond the locked walk: a fragment that cannot be decoded is refused by name."""

from pathlib import Path

import pytest

from rudnik import vendors


def test_fragment_with_invalid_utf8_refused_by_name(tmp_path: Path) -> None:
    """Bytes that are not UTF-8 are not valid TOML: ValueError names the fragment."""
    _ = (tmp_path / "a.toml").write_text('[x]\nfamily = "ex"\n', encoding="utf-8")
    _ = (tmp_path / "broken.toml").write_bytes(b'[y]\nname = "\xff"\n')
    with pytest.raises(ValueError, match=r"broken\.toml"):
        _ = vendors.load(tmp_path)
