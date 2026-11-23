# A held project and a paused box take nothing new: `rudnik hold <project> [why...]|--off` and `rudnik pause <minutes>|--off`

## What
A user who wants a project left alone for a while (a release goes out, main is being reworked by hand) has no word for it:
every box keeps taking its ready specs. A user who wants one box quiet for an hour (they need its cores) can only stop the
service, which also stops the features it holds. Core already has the one place a take asks whether a ready spec may start:
`take.held(name, each)` (spec 97), which `take._first_ready` asks before every take, `rudnik status` prints for every ready spec
it shows (`ready, held by <why>`, `status._not_started`) and the board reads for each ready row. This spec makes both holds
answers of that same function, not a new skip: the project's hold is one line of the order file on main, so every box's take
reads it; the box's pause is one file in this box's state folder. Features a box already holds go on in both cases.

In rudnik/order.py:
- a new constant directly below `NEXT`: `HOLD = re.compile(r"hold(?: (.*))?")  # the project's hold line (spec 247)`. A spec
  line starts with digits (`SPEC`), so no spec line matches it; `Order.specs` already keeps any line of no known shape as it is.
- two new methods of `Order`, directly after `withdraw`:
```
    def hold(self, why: str | None) -> None:
        """The project's one `hold <why>` line first, or none when why is None (spec 247): every box's take reads it."""
        ending = _body(self.lines[0])[1]
        self.lines = [line for line in self.lines if not HOLD.fullmatch(_body(line)[0])]
        if why is not None:
            self.lines.insert(0, f"hold {why}".rstrip() + ending)

    def holding(self) -> str | None:
        """The why of the project's hold line ("" for a bare `hold`), None when there is none."""
        found = (HOLD.fullmatch(_body(line)[0]) for line in self.lines)
        return next((held[1] or "" for held in found if held), None)
```

In rudnik/take.py:
- imports gain `import time` and `from datetime import datetime`; a constant directly below `DEFAULT_SLOTS`:
  `PAUSE = "pause"  # <state>/pause: until when this box takes nothing new (spec 247)`, and below it
  `PAUSE_MAX = 7 * 24 * 60  # the longest pause in minutes, a week (spec 247)`.
- `held(name, each)` asks the two holds first; its docstring and first lines become:
```
def held(name: str, each: str) -> str | None:
    """Why each is held: this box's pause, the project's hold line (spec 247), else "<package>: <answer>" of the first
    plug-in that holds it or a plug-in's fault; None when free."""
    if (until := paused()) is not None:
        return f"this box's pause, until {datetime.fromtimestamp(until).astimezone():%H:%M}"
    if (hold := order.read(project.main(name)).holding()) is not None:
        return f"the project's hold: {hold or 'held'}"
```
  followed by its existing `try:` body, unchanged.
- a new function directly after `held`:
```
def paused() -> float | None:
    """Until when this box takes nothing new (`rudnik pause`, spec 247); None when it is not paused."""
    try:
        until = float((conf.state_dir() / PAUSE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return until if time.time() < until <= time.time() + 60 * PAUSE_MAX else None
```
  A pause whose time has passed holds nothing; its file may stay. A file whose time lies more than PAUSE_MAX minutes
  ahead, or is no finite number (`nan`, `inf`), holds nothing either, so `datetime.fromtimestamp` only ever gets a time
  within a week.
- `_take_one`'s `make`, the claim judged again on the main it goes on: directly after its `if not _free(...)` refusal, the
  two lines
```
            if lines.holding() is not None:
                raise order.Taken(f"{name} is held on main")
```
  so a hold that lands after `_first_ready` asked `held` and before the claim's push stops the claim the same way a spec
  taken meanwhile does (the folder is removed, nothing is pushed). The pause is this box's own file and needs no second look.

A new file rudnik/verbs/hold.py, its module docstring first (so `rudnik help` lists it):
`"""Hold a project on every box: `hold <project> [why...]`; `hold <project> --off` lifts it. Features it holds go on."""`
```
def main(args: list[str]) -> int:
    if not args or args[0] not in project.projects():
        raise cli.Refused("hold takes a project rudnik status lists, then why or --off")
    name, off = args[0], args[1:] == ["--off"]
    why = None if off else " ".join(args[1:])
    if why is not None and not why.isprintable():
        raise cli.Refused("hold takes its why on one line of printable text")
    said = f"{name} held on {loop.BOX}" + (f": {why}" if why else "")
    said = f"{name} hold lifted on {loop.BOX}" if off else said
    _ = order.change(project.main(name), lambda lines: lines.hold(why), said)
    print(said)
    return 0
```
(imports `from rudnik import cli, loop, order, project`). A second hold replaces the first line; `--off` with no hold line
pushes nothing (`order.change` pushes no unchanged file). A why with a newline, carriage return, tab or any other
unprintable character is refused before anything is pushed, so the hold is always exactly one line of the order file.

A new file rudnik/verbs/pause.py, its module docstring first:
`"""Pause this box: `pause <minutes>` takes nothing new here until then; `pause --off` ends it. Features it holds go on."""`
```
def main(args: list[str]) -> int:
    path, word = conf.state_dir() / take.PAUSE, args[0] if len(args) == 1 else ""
    minutes = int(word) if word.isascii() and word.isdigit() and len(word) < 6 else 0
    if word == "--off":
        path.unlink(missing_ok=True)
    elif not 1 <= minutes <= take.PAUSE_MAX:
        raise cli.Refused(f"pause takes 1 to {take.PAUSE_MAX} minutes to take nothing new for, or --off")
    else:
        conf.write_atomic(path, f"{time.time() + 60 * minutes:.0f}\n")
    print(f"paused for {minutes} minutes" if minutes else "this box takes specs again")
    return 0
```
(imports `import time`, `from rudnik import cli, conf, take`). At most five digits are read, so no word reaches `int`'s
digit limit, and 1 to PAUSE_MAX minutes is the one range written.

rudnik/verbs/status.py `main`, directly after `if held: print(held)`:
```
    if (until := take.paused()) is not None:
        print(f"paused: this box takes nothing new until {_when(until, False)}; rudnik pause --off")
```
(the ready rows already say `held by this box's pause, until HH:MM` or `held by the project's hold: <why>` through `take.held`).

The board card: in plugins/board/rudnik_board/__init__.py `tick`, directly after the `card |= {"machine": ...}` line, the two
lines `# Until when this box takes nothing new (spec 247), else None.` and `card["paused"] = take.paused()`; in `_box`, the
keys tuple becomes `("box", "id", "kit", "machine", "seats", "paused")`. In plugins/board/rudnik_board/page.html `box(b, states)`,
the muted machine line's `joined([...])` gains, after `"kit " + b.kit`, the item
`b.paused && "takes nothing new until " + new Date(b.paused * 1000).toLocaleTimeString()` (on a line of its own).

In README.md, the fenced line `rudnik run                  # then, for the demo or your own: ticks every project every 20 seconds; --once ticks once`
becomes `rudnik run                  # then, for the demo or your own: ticks every project every 20 seconds; --once ticks once; rudnik pause <minutes>|--off stops this box taking specs, rudnik hold <project> [why...]|--off every box for one project`.
The README grows by no line (tests/test_creds.py holds it at 152).

## Acceptance
- [ ] A new walk `test_a_held_project_and_a_paused_box_take_nothing_new` in tests/test_hold.py, built on `_Walk`, `_commit`
  and `_spec` from tests/test_stops.py and `BOX`, `JUSTFILE`, `_end_ours`, `_git` from tests/test_loop.py (imported as
  tests/test_withdraw.py imports them), with its own `_hand(box, *args)` returning (exit code, stdout, stderr) of
  `cli.main(list(args))` in this process. The remote holds `.rudnik.toml` `check = "true"`, one spec `001-after-the-release`
  made by `_spec` (file `001.txt`), built by `_commit("001.txt", "after the release")`, and the order
  `next 2\n001-after-the-release ready\n`.
- [ ] Same walk, hold: `_hand(box, "hold", box.name, "the", "release", "goes", "out", "first")` exits 0; the first line of
  `specs/ORDER.md` on the remote's main is `hold the release goes out first`; main's subject
  (`_git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")`) is
  `f"{box.name} held on {BOX}: the release goes out first"`. After two `box.step()`, `box.started("001-after-the-release") == 0`
  and its line reads `["ready"]`; `rudnik status` exits 0 and its stdout holds the line
  `  001-after-the-release  ready, held by the project's hold: the release goes out first`.
- [ ] Same walk, hold off and pause: `_hand(box, "hold", box.name, "--off")` exits 0, the order on main holds no `hold`, and
  main's subject is `f"{box.name} hold lifted on {BOX}"`. Then `_hand(box, "pause", "30")` exits 0; after one `box.step()`
  the spec is still not started and reads `["ready"]`; `rudnik status`'s stdout holds
  `paused: this box takes nothing new until ` and `  001-after-the-release  ready, held by this box's pause, until `.
- [ ] Same walk, refusals: `pause` (no minutes), `pause 0`, `pause soon`, `pause 10081`, `pause` with `"9" * 5000`, a bare
  `hold`, `hold not-here why` and `_hand(box, "hold", box.name, "two\nlines")`: all eight exit `cli.EXIT_REFUSED`, and
  `box.main()` does not move across them. Then the walk writes `"1e300\n"` to `conf.state_dir() / take.PAUSE` (the
  walk's own state folder), and `rudnik status` exits 0 with no `paused:` line (a time beyond a week holds nothing).
- [ ] Same walk, pause off: `_hand(box, "pause", "--off")` exits 0, and after one `box.step()` the spec's line starts
  `[BOX, "building"]`.
- [ ] tests/test_board.py `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats`: home a runs
  `cli.main(["pause", "30"])` (inside `a.use()`) before its first `a.tick()` and `cli.main(["pause", "--off"])` right after it,
  before `b.tick()`; in the `board --json` snapshot, the box whose machine os is `Arch Linux` has `paused` a float between
  29 and 31 minutes after the walk's `started`, and the `Fedora Linux` box has `paused` None. The walk's bound on the board's
  `__init__.py` plus `page.html` lines rises by exactly 3 (`319 + 69 + 12 + 55 + 70 + 3`), its comment naming spec 247.
- [ ] README.md: `grep -c '' README.md` prints 152, and its fenced line that starts `rudnik run ` holds `rudnik pause <minutes>`
  and `rudnik hold <project>`.
- [ ] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (after
  `just fmt`; the trial grew it by 67 before the mend: order.py +13, take.py +17, verbs/status.py +4, verbs/hold.py 15, verbs/pause.py 18;
  the mend adds about 7: take.py +3 (PAUSE_MAX and the claim's look at the hold), verbs/hold.py +2, verbs/pause.py +2 if
  the formatter wraps; at
  most 78), and the line `# a project held on every box and a box paused (247): +<n>.` is added directly below the last grant
  comment that follows the constant on main. No other line of that file changes.
- [ ] tests/test_hold.py, tests/test_board.py, tests/test_status.py, tests/test_order.py, tests/test_loop.py,
  tests/test_stops.py, tests/test_withdraw.py, tests/test_remove.py, tests/test_readme.py, tests/test_creds.py,
  tests/test_cli.py and tests/test_module_budget.py pass.

## Inputs
- what: the user's `rudnik hold` arguments (a project name as `rudnik status` prints it, then words or `--off`) and
  `rudnik pause` arguments (whole minutes in ASCII digits, or `--off`)
- from: the user's shell; the order file from the project's `origin/main` as fetched; `<state>/pause` written only by
  `rudnik pause`

## Files
- rudnik/order.py
- rudnik/take.py
- rudnik/verbs/hold.py
- rudnik/verbs/pause.py
- rudnik/verbs/status.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- README.md
- tests/test_hold.py
- tests/test_board.py
- tests/test_module_budget.py

## Depends on
-

## Size
+67 lines under rudnik/ and +3 in the board plug-in in the trial build (`just check` passed: 451 tests), about +110 in the
walks; the mend (the hold judged again at the claim, a one-line why, a pause of at most a week) adds about 7 under rudnik/
and 6 in the walk. The diff only grows: two verbs where none were; the hold itself is three lines of `take.held`.

## Out of scope
- Holding the plan's cut, the night run or a feature a box already holds: a hold and a pause stop new takes only.
- A hold until a date, a commit or another spec's landing (the private kit's `hold until <condition>`): a later spec.
- Judging the pause again at the claim: the pause is this box's own file, read in the same tick just before.
- Pausing every box at once: that is `rudnik hold` per project.
- Buttons for hold and pause on the board page: the board group's spec.
