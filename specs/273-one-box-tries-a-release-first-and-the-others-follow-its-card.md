# One box tries a release first and the others follow its board card

## What
The update plug-in (specs 112, 115) proves the kit's newest origin release beside the running kit and, in the loop, switches
to it when the box is idle. Every box does this on its own, so a release that breaks in use reaches every box within the same
hour. With this change one box goes first: a box switches to a proved release only when the board shows another box has run
that release for an hour clean, or when it is itself the trial box. The trial box is the box whose card sorts first among the
live cards, this home's own card counted only when it is live (no setting), or a box where the user ran `rudnik update --one`.
The cards are the board plug-in's (spec 100) as they are today; no new card field and no new channel. Without the board
plug-in, or with no other live card, a box switches as it does today. A board that cannot be read is not "no other card": the
box waits for it.

All code changes are in plugins/update/rudnik_update/__init__.py:
- The module docstring's second paragraph gains, after `(spec 115).`: ` With other boxes on the board, one box goes first
  (spec 273): the rest switch once its cards have shown the release an hour clean.`
- Below `PASS_SECONDS = 3600`:
```
# How long another box runs a release clean, as this box saw it on the board, before this box takes it (spec 273).
TRIAL_SECONDS = 3600
ONE = "one"  # <state>/update/one: `rudnik update --one` made this box the next release's trial box
SEEN = "seen.json"  # <state>/update/seen.json: per other box, its kit and since when this box has seen it run it clean
```
- `main` takes `--one`:
```
def main(args: list[str]) -> int:
    if args not in ([], ["--one"]):
        raise cli.Refused(f"usage: rudnik update [--one], got {' '.join(args)!r}")
    if args:
        _folder().mkdir(parents=True, exist_ok=True)
        (_folder() / ONE).touch()
        print(
            "update: this box goes first: the loop switches it to the next proved release when idle"
        )
    return _guarded(in_loop=False)
```
- In `_pass`, the branch `elif switch and not _busy():` becomes:
```
    elif switch and not _busy():
        waits = _trial(folder, tag)
        if waits is None:
            _switch(checkout, folder, running, tag)
            return
        result, line = "waiting", f"{tag} proved; {waits}"
```
- Six new functions directly above `_switch`:
```
def _trial(folder: Path, tag: str) -> str | None:
    """Spec 273: None when this box may switch to tag now, else why it waits. It may when `rudnik update --one` made it the
    trial box, when the board shows no other live box, when another live box has been seen running tag clean on every card
    for TRIAL_SECONDS, or when this home's live card sorts first and no other live box runs tag. An unread board waits."""
    read = None if (folder / ONE).exists() else _cards()
    if read is None:
        return None
    cards, mine, unread = read
    if unread:
        return f"waits for the board of {unread[0]}, which cannot be read"
    now, version = time.time(), tag.removeprefix("v")
    boxes: dict[str, list[conf.Table]] = {}
    for c in cards:
        if c.get("silent") is False:
            boxes.setdefault(f"{c.get('box')}-{c.get('id')}", []).append(c)
    here = boxes.pop(mine, None)
    path = folder / SEEN
    old: dict[str, list[object]] = (
        json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    )
    seen = {name: _sight(old.get(name), held, now) for name, held in boxes.items()}
    conf.write_atomic(path, json.dumps(seen) + "\n")
    trying = sorted(name for name in seen if seen[name][0] == version)
    for name in trying:
        since = seen[name][1]
        if isinstance(since, float) and now - since >= TRIAL_SECONDS:
            return None
    if trying:
        return f"waits for {trying[0]} to run it {TRIAL_SECONDS // 60} minutes clean"
    first = min([*boxes, *([mine] if here else [])], default=mine)
    return None if first == mine else f"waits for {first} to try it first"


def _sight(old: list[object] | None, held: list[conf.Table], now: float) -> list[object]:
    """[kit, since]: the kit every live card of one box shows (None when they differ), and since when this box has seen all
    of them clean on that kit at each pass; None while one is not. Unclean at a pass starts the hour again."""
    kit = held[0].get("kit")
    kit = kit if all(c.get("kit") == kit for c in held) else None
    if not all(_clean(c) for c in held):
        return [kit, None]
    if old is not None and old[0] == kit and isinstance(old[1], float):
        return old
    return [kit, now]


def _clean(card: conf.Table) -> bool:
    """A passing doctor on the card and no feature on it stopped."""
    doctor = card.get("doctor")
    stopped = [f for f in _tables(card.get("features")) if f.get("stopped")]
    return conf.is_table(doctor) and doctor.get("miss") is None and not stopped


def _cards() -> tuple[list[conf.Table], str, list[str]] | None:
    """Every card on the board of each project here, this home's card name and the projects whose board could not be read;
    None without the board plug-in."""
    try:
        import rudnik_board  # pyright: ignore[reportMissingImports]  # a plug-in beside this
    except ImportError:
        return None
    cards: list[conf.Table] = []
    unread: list[str] = []
    for name in project.projects():
        try:
            cards += _tables(rudnik_board.entry(name)["boxes"])
        except rudnik_board.READ_FAULTS:
            unread.append(name)
    return cards, rudnik_board.card_name(), unread


def _tables(item: object) -> list[conf.Table]:
    listed: list[object] = list(item) if isinstance(item, list) else []  # pyright: ignore[reportUnknownArgumentType]
    return [each for each in listed if conf.is_table(each)]
```
  (The builder may reshape these for pyright and `just fmt`; the behaviour above is the lock.)
- In `_restart`, directly after `_say(folder, running, tag, "switched", f"v{running} -> {tag}")`:
```
    # The trial is spent: the next release waits for the board again (spec 273).
    (folder / ONE).unlink(missing_ok=True)
```

Why the hour is this box's own record and not a card field: a card is one commit force-pushed each minute and says only what
is true now. Keeping, per other box, the kit it showed and since when this box has seen it run that kit clean (seen.json) gives
"has run it an hour clean" without touching the board plug-in's files. The record starts again whenever the box's kit changes
(the trial box put back) or any of its cards is seen unclean at a pass. The update pass runs at most once an hour, so "an hour
clean" is the cards this box saw: clean at its first sight and at each pass after it, at least an hour apart; a box switches
between one and two hours after the trial box's first clean card.

One box, many cards: a home pushes one card per project under the same `<box>-<id>`. They are one box here: its kit is the kit
all its live cards agree on (None when they differ mid-switch), and it is clean only when every one of them is, so a clean card
of one project never hides a stopped feature on another, whatever order the projects are read in.

"Clean" is what a card already carries: the card's `doctor` (spec 263) is a table whose `miss` is None (the update switch runs
the new kit's doctor, so that verdict is the new kit's), and no feature on the card has a `stopped` code. A silent card (the
board's `silent`, older than five minutes) is neither a trial box nor a witness, and this home is a candidate for the trial box
only while its own card is live.

Fail closed: a project whose board fetch or read raises one of the board's `READ_FAULTS` makes the pass wait, naming it; an
unreadable board must not read as "no other box" and release every box at once. With no project at all, the card list is
empty and the box switches as today.

## Acceptance
- [x] A new tests/test_update_trial.py holds one walk, `test_one_box_tries_a_release_first_and_the_others_follow_its_card`,
  exactly as below. It reuses tests/test_update_release.py's `Box`, `PROVED` and tests/kit.py's `plugin`, `remote`, `clone`.
- [x] `test_one_box_tries_a_release_first_and_the_others_follow_its_card` passes, and tests/test_update_switch.py,
  tests/test_update_putback.py and tests/test_update_release.py pass unchanged (no board plug-in installed there: a box
  alone switches as before).
- [x] No line is added under rudnik/ or tools/: no grant file; tests/test_module_budget.py does not change.

The walk (tests/test_update_trial.py), whole:
```python
"""One box tries a release first and the others follow its board card (spec 273).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; the board plug-in is
installed beside the update plug-in, and project demo is a clone of a temp remote whose cards the walk writes as the board's
tick does. The loop's pass is the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a process whose
sys.argv is `rudnik run`; os.execv and os._exit are stubbed to record their calls and return, so the running kit stays v0.1.0
and every pass after a switch may switch again. The stamp is moved back an hour between passes."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_update_release import PROVED, Box  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, loop

PROJECT = "demo"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HERE_BOX = "mbox"  # this box's name, loop.BOX, for the walk
FIRST = "aa-11111111"  # sorts before this home's `<box>-<id>`
LAST = "zz-22222222"  # sorts after it


def test_one_box_tries_a_release_first_and_the_others_follow_its_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    assert kit.plugin("board", box.tmp / "site", monkeypatch) == "rudnik_board"
    remote = kit.remote(box.tmp, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(remote, box.state / PROJECT / "main", box.env)

    execs: list[object] = []
    exits: list[int] = []
    monkeypatch.setattr(os, "execv", lambda path, args: execs.append((path, args)))  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setattr(os, "_exit", exits.append)
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
    monkeypatch.setattr(loop, "BOX", HERE_BOX)

    def card(name: str, kit_word: str, ago: int = 0, **more: object) -> None:
        """A card on the remote as the board's tick writes it: an empty-tree commit of one JSON object at refs/rudnik/card/<name>."""
        made, _, made_id = name.rpartition("-")
        body = {
            "box": made,
            "id": made_id,
            "at": int(time.time()) - ago,
            "kit": kit_word,
        }
        body |= {"machine": {}, "seats": [], "features": [], "doctor": None} | more
        bare = ["git", "--git-dir", str(remote)]
        sha = subprocess.run(
            [*bare, "commit-tree", EMPTY_TREE, "-m", json.dumps(body)],
            capture_output=True,
            text=True,
            env=box.env,
            check=True,
        ).stdout.strip()
        _ = subprocess.run(
            [*bare, "update-ref", f"{CARDS}{name}", sha], env=box.env, check=True
        )

    def tick() -> str:
        """One loop pass an hour after the last: the plug-in's `update` tick; what it printed."""
        stamp = box.updates / "stamp"
        if stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    def installs() -> int:
        return sum(call["argv"][:2] == ["tool", "install"] for call in stand.uv_calls())  # pyright: ignore[reportIndexIssue]

    def waits(why: str) -> None:
        """A pass that switches nothing: logged waiting with why, no `uv tool install`, no execv."""
        before, ran = installs(), len(execs)
        said = tick()
        assert f"update: v0.2.0 proved; {why}" in said, said
        assert box.log()[-1]["result"] == "waiting", box.log()
        assert (installs(), len(execs)) == (before, ran), stand.uv_calls()

    def switches() -> None:
        """A pass that switches: logged switched and one execv more."""
        ran = len(execs)
        said = tick()
        assert "-> v0.2.0" in said, said
        assert box.log()[-1]["result"] == "switched", box.log()
        assert len(execs) == ran + 1, execs

    def seen_back(name: str, seconds: int) -> None:
        """This box's record of since when the card ran clean moved back seconds."""
        path = box.updates / "seen.json"
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen[name][1] -= seconds
        _ = path.write_text(json.dumps(seen), encoding="utf-8")

    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    with box.use():
        mine = __import__("rudnik_board").card_name()
    assert FIRST < mine < LAST and mine.startswith(f"{HERE_BOX}-"), mine

    # A board that cannot be read is not an empty one: this box waits for it.
    aside = remote.with_name(f"{remote.name}.aside")
    _ = remote.rename(aside)
    waits(f"waits for the board of {PROJECT}, which cannot be read")
    _ = aside.rename(remote)

    # A live card that sorts first and runs v0.1.0 is the trial box: this box waits for it.
    card(FIRST, "0.1.0")
    waits(f"waits for {FIRST} to try it first")

    # The trial box runs v0.2.0: this box waits until it has seen it run an hour clean.
    passed = {"miss": None, "at": int(time.time())}
    card(FIRST, "0.2.0", doctor=passed)
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    seen_back(FIRST, 1800)
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    seen_back(FIRST, 3600)
    # A stopped feature or a failing doctor seen at a pass starts the hour again, however long it ran clean before.
    card(FIRST, "0.2.0", doctor=passed, features=[{"spec": "7-x", "stopped": "rounds"}])
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    card(FIRST, "0.2.0", doctor={"miss": "image", "at": int(time.time())})
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    card(FIRST, "0.2.0", doctor=passed)
    waits(f"waits for {FIRST} to run it 60 minutes clean")

    # An hour clean since: a passing doctor and no stopped feature at each pass. The others switch.
    seen_back(FIRST, 3600)
    switches()

    # The trial box put back to v0.1.0: its record starts again, and this box waits once more.
    card(FIRST, "0.1.0")
    waits(f"waits for {FIRST} to try it first")
    assert (
        json.loads((box.updates / "seen.json").read_text(encoding="utf-8"))[FIRST][0]
        == "0.1.0"
    )

    # `rudnik update --one` makes this box the trial box: the next pass switches it, and the mark is spent.
    with box.use():
        assert cli.main(["update", "--one", "--two"]) == cli.EXIT_REFUSED
        assert cli.main(["update", "--one"]) == 0
    assert (box.updates / "one").exists()
    switches()
    assert not (box.updates / "one").exists()
    waits(f"waits for {FIRST} to try it first")

    # A silent card holds nothing: with the first card silent, a live one after this home's and this home's own card
    # silent, the live one goes first; once this home's card is live, this box goes first.
    card(FIRST, "0.1.0", ago=600)
    card(LAST, "0.1.0")
    card(mine, "0.1.0", ago=600)
    waits(f"waits for {LAST} to try it first")
    card(mine, "0.1.0")
    switches()
    assert exits == [], exits
```

## Inputs
- what: the board's cards of each project on this box (box, id, kit, doctor, features, silent), which projects' boards could not be read, and this home's card name, read through the board plug-in's `entry`, `READ_FAULTS` and `card_name`; the update plug-in's own folder in the state folder (its trial mark and its seen file)
- from: this box and the project remotes the board already fetches

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_trial.py

## Depends on
-

## Size
About +95 in the update plug-in (no budget: plugins/ is outside rudnik/ and tools/), about +180 in the new walk. A trial build
of the earlier shape on main (at spec 271) passed `just check`: 463 tests, +75 in the plug-in; this mend adds the per-box
grouping, the clean reset and the unread wait to it.

## Out of scope
- The put-back when the new kit cannot even start (a back unit beside `rudnik service`'s unit): the next spec.
- A README line for `rudnik update --one`: the README is in a ready spec's files; a wrong argument prints `usage: rudnik update [--one]`.
- Naming the trial box from another box (`--one <box>` from a controller): rudnik has no controller; run it on the box.
- A longer or configurable trial: one hour, a constant.
- Watching a card between passes: the hour is what this box sees at its hourly passes, not a stream.
