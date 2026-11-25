"""A red the gate's reruns leave standing is read by a family that did not write it, when config.toml's [review] red is
true (spec 274): its kit verdict stops the feature as the kit's, its feature verdict sends the red back with its why."""

import json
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
from test_stops import _commit, _spec, _Walk  # pyright: ignore[reportPrivateUsage]

from rudnik import conf, order

# The judge's prompt names the red units: this fake answers it from control/<spec>.judge, one line a call, and hands
# every other call (the reviews) to the walk's own fake codex.
JUDGE = """#!/bin/sh
if [ "$1" = "--version" ]; then exec {codex} "$@"; fi
prompt=$(cat)
case "$prompt" in
*"The red units:"*)
    for queue in {control}/*.judge; do
        name=$(basename "$queue" .judge)
        case "$prompt" in
        *"Kit spec $name."*)
            echo "judge $name" >> {calls}
            head -n 1 "$queue"
            tail -n +2 "$queue" > "$queue.next" && mv "$queue.next" "$queue"
            exit 0;;
        esac
    done;;
esac
printf '%s' "$prompt" | exec {codex} "$@"
"""
# Red while red.txt is in the tree, naming its unit; main never holds red.txt, so main never names it.
CHECK = (
    'if [ -e red.txt ]; then echo "unit_red failed: red.txt is here"; echo unit_red > "$RUDNIK_FAILED"; exit 1; fi; '
    "test -f feature.txt || test -f kit.txt"
)
BROKE = "red.txt makes unit_red fail"


def test_a_red_the_reruns_leave_standing_is_judged_by_another_family(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    mine_red, kits = "001-a-red-the-branch-made", "002-a-red-the-kit-made"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps(CHECK)}\n",
        f"specs/{mine_red}.md": _spec(mine_red, "feature.txt"),
        f"specs/{kits}.md": _spec(kits, "kit.txt"),
        order.ORDER: f"next 3\n{mine_red} ready\n{kits} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        mine["review"] = {"red": True, "spec": False}
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
        real = box.codex.with_name("codex-walk")
        _ = box.codex.rename(real)
        quoted = {"codex": real, "control": box.control, "calls": box.calls}
        _script(
            box.codex,
            JUDGE.format(**{k: shlex.quote(str(v)) for k, v in quoted.items()}),
        )

        # 001: red.txt turns the check red twice; the judge says the branch broke it; the next build takes it out.
        box.builds(
            mine_red,
            "printf 'x\\n' > red.txt && git add red.txt && "
            + _commit("feature.txt", "the feature"),
            "git rm -q red.txt && " + _commit("feature.txt", "fixed"),
        )
        box.reviews(mine_red, CLEAN, CLEAN)
        _ = (box.control / f"{mine_red}.judge").write_text(
            json.dumps({"verdict": "feature", "why": BROKE}) + "\n", "utf-8"
        )
        # 002: the same red; the judge says the kit broke it: the feature stops as the kit's, with no second build.
        box.builds(
            kits,
            "printf 'x\\n' > red.txt && git add red.txt && "
            + _commit("kit.txt", "kit"),
        )
        box.reviews(kits, CLEAN)
        _ = (box.control / f"{kits}.judge").write_text(
            json.dumps({"verdict": "kit", "why": "the runner lost its disk"}) + "\n",
            "utf-8",
        )

        def settled() -> bool:
            line = box.line(kits) or ["", ""]
            stopped = (
                line[1:2] == ["stopped"] and box.status(kits).get("stopped") is not None
            )
            return (box.line(mine_red) or [""])[0] == "landed" and stopped

        assert _until(settled, box.step), (
            [box.line(s) for s in (mine_red, kits)],
            " | ".join(box.model_calls()),
        )
        assert box.called("judge", mine_red) == 1, box.model_calls()
        assert box.called("claude", mine_red) == 2, box.model_calls()
        second = box.prompt(mine_red, 2)
        assert (
            "unit_red failed" in second
            and f"A judge of another family: {BROKE}" in second
        ), second
        assert box.called("judge", kits) == 1, box.model_calls()
        assert box.called("claude", kits) == 1, box.model_calls()
        stop = box.stopped(kits)
        assert stop.get("code") == "kit", stop
        assert "the runner lost its disk" in str(stop.get("why")), stop
    finally:
        _end_ours(box.tmp)
