"""A dated note and a private spec number are refused outside specs/; each is joined from parts here."""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "privacy.py"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit


def _j(*parts: str) -> str:
    return "".join(parts)


def _git(env: dict[str, str], cwd: Path, *args: str) -> None:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)


def _check(env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess[str]:
    # As the gate runs it: no argument, the tracked files, a home with no private list.
    return subprocess.run(
        [sys.executable, str(TOOL)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )


def test_a_dated_note_or_a_private_number_is_refused_outside_specs(
    tmp_path: Path,
) -> None:
    env = kit.home(tmp_path)
    work = kit.clone(
        kit.remote(tmp_path, {"README.md": "# demo\n"}), tmp_path / "work", env
    )

    # Each refused line, its own file, its rule; the refused fragment must never be printed.
    refused = {
        "owner.py": (
            "dated-note",
            _j("# a slow test fails (owner, 27 O", "ct 2026: never allow it)"),
            _j("27 O", "ct"),
        ),
        "lead.py": (
            "dated-note",
            _j("# 15 N", "ov 2026 (spec 86): why"),
            _j("15 N", "ov"),
        ),
        "lock.py": (
            "private-spec",
            _j("# the lock (spec ", "1233)"),
            _j("spec ", "1233"),
        ),
        "note.md": ("private-spec", _j("see NO", "TE.270715 B"), _j("NO", "TE.270715")),
    }
    # The same lines under specs/, and the shapes that pass everywhere.
    kept = {
        f"specs/{i:03d}-record.md": text + "\n"
        for i, (_, text, _) in enumerate(refused.values(), start=1)
    }
    kept |= {
        "dst.md": "New York springs forward on 8 Mar 2026\n",
        "day.md": "(day 1 is 2 November 2026)\n",
        "core.md": "spec 040\n",
    }
    for name, (_, text, _) in refused.items():
        _ = (work / name).write_text(text + "\n", encoding="utf-8")
    for name, text in kept.items():
        (work / name).parent.mkdir(parents=True, exist_ok=True)
        _ = (work / name).write_text(text, encoding="utf-8")
    _git(env, work, "add", "-A")
    _git(env, work, "commit", "-q", "-m", "plant")

    out = (hit := _check(env, work)).stdout + hit.stderr
    assert hit.returncode == 1, out
    assert hit.stdout.splitlines() == sorted(
        f"{name}:1: {rule}" for name, (rule, _, _) in refused.items()
    ), out
    for _, text, fragment in refused.values():
        assert fragment not in out, out
        assert not any(text in line for line in out.splitlines()), out

    # Without the refused files, specs/ keeps its dates and numbers and the passing shapes stay clean.
    _git(env, work, "rm", "-q", *refused)
    _git(env, work, "commit", "-q", "-m", "unplant")
    clean = _check(env, work)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert clean.stdout == "", clean.stdout
