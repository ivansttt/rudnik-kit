"""Edges of `rudnik.feature` the locked walk does not reach: a dotted handoff name, and ledger lines that are no record."""

import json
from pathlib import Path

import pytest

from rudnik import feature

PROJECT = "example"
SPEC = "019-a-feature-is-one-folder-and-one-status-file"


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    return tmp_path / "state"


def test_handed_reads_a_dotted_name_and_nothing_outside_the_folder(state: Path) -> None:
    f = feature.Feature(PROJECT, SPEC)
    handoff = f.tree / ".rudnik"
    handoff.mkdir(parents=True)
    (handoff / ".result").write_bytes(b"ok")
    (f.tree / "outside").write_bytes(b"not handed")
    assert feature.handed(f, ".result", 64) == b"ok"
    for name in ("", ".", "..", "../outside", "sub/x", "a\0b"):
        assert feature.handed(f, name, 64) is None, name
    assert state.is_dir()


def test_records_skips_lines_without_the_common_fields(state: Path) -> None:
    ledger = state / PROJECT / "ledger.jsonl"
    ledger.parent.mkdir(parents=True)
    no_kind = {
        "at": "2026-11-13T09:00:00Z",
        "box": "b",
        "project": PROJECT,
        "spec": SPEC,
    }
    numbered = no_kind | {"kind": 7}
    lines = ["{}", "[1]", json.dumps(no_kind), json.dumps(numbered)]
    _ = ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    feature.log(PROJECT, SPEC, "take", claim="c0", round=0)
    assert [r["kind"] for r in feature.records(PROJECT)] == ["take"]
