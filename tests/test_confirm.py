"""A blocking finding is confirmed by a third family before it costs a round, when config.toml's [review] confirm is
true (spec 271): a finding the confirmer drops leaves the review clean, one it keeps sends the branch back."""

import shlex
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportPrivateUsage]
    CLEAN,
    JUSTFILE,
    _end_ours,
    _script,
    _until,
)
from test_stops import (  # pyright: ignore[reportPrivateUsage]
    BUG,
    CLAIM,
    _commit,
    _spec,
    _Walk,
)

from rudnik import conf, order

# The kimi seat runs `claude` with its base URL set: this fake answers it from control/<spec>.confirm, one line a call,
# and hands every other call to the walk's own fake claude.
KIMI = """#!/bin/sh
if [ -z "$ANTHROPIC_BASE_URL" ] || [ "$1" = "--version" ]; then exec {claude} "$@"; fi
prompt=$(cat)
for queue in {control}/*.confirm; do
    name=$(basename "$queue" .confirm)
    case "$prompt" in
    *"Kit spec $name."*)
        echo "kimi $name" >> {calls}
        head -n 1 "$queue"
        tail -n +2 "$queue" > "$queue.next" && mv "$queue.next" "$queue"
        exit 0;;
    esac
done
echo "kit: no confirm queued" >&2
exit 1
"""


def test_a_blocking_finding_costs_a_round_only_when_a_third_family_confirms_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    dropped, kept = (
        "001-a-dropped-finding-costs-no-round",
        "002-a-kept-finding-sends-it-back",
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt || test -f kept.txt"\n',
        f"specs/{dropped}.md": _spec(dropped, "feature.txt"),
        f"specs/{kept}.md": _spec(kept, "kept.txt"),
        order.ORDER: f"next 3\n{dropped} ready\n{kept} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        monkeypatch.setenv("KIMI_API_KEY", "kit-kimi-key")
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["review"] = {"confirm": True, "spec": False}
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        real = box.claude.with_name("claude-walk")
        _ = box.claude.rename(real)
        quoted = {"claude": real, "control": box.control, "calls": box.calls}
        _script(
            box.claude,
            KIMI.format(**{k: shlex.quote(str(v)) for k, v in quoted.items()}),
        )

        # 001: Codex finds a BUG, Kimi drops it: clean, landed after one build.
        box.builds(dropped, _commit("feature.txt", "the feature"))
        box.reviews(dropped, BUG)
        _ = (box.control / f"{dropped}.confirm").write_text(CLEAN + "\n", "utf-8")
        # 002: Codex finds a BUG, Kimi keeps it: a round; the fix is reviewed clean with no confirm.
        box.builds(
            kept, _commit("kept.txt", "the feature"), _commit("kept.txt", "fixed")
        )
        box.reviews(kept, BUG, CLEAN)
        _ = (box.control / f"{kept}.confirm").write_text(BUG + "\n", "utf-8")

        def landed() -> bool:
            return all((box.line(s) or [""])[0] == "landed" for s in (dropped, kept))

        assert _until(landed, box.step), (
            [box.line(s) for s in (dropped, kept)],
            " | ".join(box.model_calls()),
        )
        counts = {
            (v, s): box.called(v, s)
            for v in ("claude", "codex", "kimi")
            for s in (dropped, kept)
        }
        assert counts == {
            ("claude", dropped): 1,
            ("codex", dropped): 1,
            ("kimi", dropped): 1,
            ("claude", kept): 2,
            ("codex", kept): 2,
            ("kimi", kept): 1,
        }, counts
        assert CLAIM in box.prompt(kept, 2), box.prompt(kept, 2)
        reviews = [(r["verdict"], r["family"]) for r in box.records(dropped, "review")]
        assert reviews == [("clean", "moonshot")], box.records(dropped, "review")
        reviews = [(r["verdict"], r["family"]) for r in box.records(kept, "review")]
        assert reviews == [("findings", "moonshot"), ("clean", "openai")], box.records(
            kept, "review"
        )
    finally:
        _end_ours(box.tmp)
