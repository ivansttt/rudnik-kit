"""RUDNIK_CHANGED is git's listing with quoting forced on, and the words around it say so (spec 50-022)."""

import subprocess
from pathlib import Path

from rudnik import gate

ROOT = Path(__file__).resolve().parent.parent
SPEC_022 = ROOT / "specs" / "022-the-gate-runs-the-projects-check-with-no-network.md"
IDENTITY = (
    *("-c", "user.name=gate-test", "-c", "user.email=gate-test@example.invalid"),
    *("-c", "commit.gpgsign=false"),
)


def _git(work: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(work), *IDENTITY, *args],
        capture_output=True,
        check=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(work: Path, message: str) -> str:
    _ = _git(work, "add", "-A")
    _ = _git(work, "commit", "-q", "--allow-empty", "-m", message)
    return _git(work, "rev-parse", "HEAD")


def test_changed_quotes_a_non_ascii_name_whatever_the_host_says(
    tmp_path: Path,
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    _ = _git(work, "init", "-q")
    _ = (work / "kept.txt").write_text("kept\n", encoding="utf-8")
    main = _commit(work, "main")
    _ = (work / "café.txt").write_text("a non-ASCII name\n", encoding="utf-8")
    merge = _commit(work, "the branch")

    # The host turns quoting off, then on: the listing is git's quoted one either way.
    listings: list[str] = []
    for setting in ("false", "true"):
        _ = _git(work, "config", "core.quotePath", setting)
        listings.append(gate.changed(work / ".git", main, merge))
    assert listings == ['"caf\\303\\251.txt"', '"caf\\303\\251.txt"'], listings


def test_the_words_say_quoting_is_forced() -> None:
    # gate.changed's docstring says quoting is forced on regardless of the host's config.
    doc = " ".join((gate.changed.__doc__ or "").split())
    assert "forced" in doc.lower() and "host" in doc.lower(), doc
    assert "core.quotePath is on whatever the host's config says" not in doc, doc
    # No text in rudnik/gate.py still reads as the host's config deciding whether quoting is on.
    source = " ".join((ROOT / "rudnik" / "gate.py").read_text(encoding="utf-8").split())
    assert "core.quotePath is on whatever the host" not in source

    # Spec 022's RUDNIK_CHANGED line names the -c flag, and the old command is gone.
    words = " ".join(SPEC_022.read_text(encoding="utf-8").split())
    line = words[words.index("`RUDNIK_CHANGED`: ") :]
    line = line[: line.index("A path only `main` changed")]
    assert "git -c core.quotePath=true diff --name-only --no-renames" in line, line
    assert "exactly `git diff --name-only --no-renames" not in words
