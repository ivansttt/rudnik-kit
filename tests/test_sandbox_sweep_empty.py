"""Spec 49: podman's empty listing is no containers; every other listing the sweep cannot read still stops it."""

import json
import os
import sys
from pathlib import Path

import pytest

from rudnik import sandbox

# A podman on PATH: it records each call's arguments, and for `ps` prints the listing the test left beside it.
FAKE_PODMAN = """#!{python}
import json, sys
from pathlib import Path
home = Path({home!r})
with open(home / "calls.jsonl", "a", encoding="utf-8") as out:
    out.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:2] == ["ps"]:
    sys.stdout.write((home / "listing").read_text(encoding="utf-8"))
"""

EMPTY = ("", " \n")
UNREADABLE = ("{", "{}", "[1]")


def test_an_empty_podman_listing_is_no_containers_and_any_other_unreadable_one_ends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owners = sandbox._owners  # pyright: ignore[reportPrivateUsage]

    # Read alone: an empty or blank listing is no containers; one that is not empty and not a list of objects raises.
    for listing in EMPTY:
        assert owners("podman", listing) == [], repr(listing)
    for listing in UNREADABLE:
        with pytest.raises(sandbox.Cannot, match="cannot read"):
            _ = owners("podman", listing)

    # The sweep before a start, on a podman that answers `ps` with nothing.
    home = tmp_path / "podman-home"
    home.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "podman"
    fake.write_text(
        FAKE_PODMAN.format(python=sys.executable, home=str(home)), encoding="utf-8"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(bin_dir), os.environ["PATH"]]))
    calls = home / "calls.jsonl"

    def asked() -> list[list[str]]:
        if not calls.exists():
            return []
        return [
            json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
        ]

    sweep = sandbox._sweep  # pyright: ignore[reportPrivateUsage]
    for listing in EMPTY:
        (home / "listing").write_text(listing, encoding="utf-8")
        before = len(asked())
        assert sweep("podman") == [], repr(listing)
        said = [argv[0] for argv in asked()[before:]]
        assert said == ["ps"], said

    # A listing it cannot read still stops the sweep, and nothing is ended.
    for listing in UNREADABLE:
        (home / "listing").write_text(listing, encoding="utf-8")
        before = len(asked())
        with pytest.raises(sandbox.Cannot, match="cannot read"):
            _ = sweep("podman")
        said = [argv[0] for argv in asked()[before:]]
        assert said == ["ps"], said
