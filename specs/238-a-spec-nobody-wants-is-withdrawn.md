# A spec nobody wants is withdrawn: `rudnik withdraw <spec> [why...]` sets its order line to `withdrawn`

## What
A user whose plan was cut into a spec they do not want, or whose feature stopped on an idea that was wrong, has no way to drop
it. `rudnik retry` builds it again and `rudnik stop` only stops it. The order file already knows the shape `<spec> withdrawn`
(rudnik/order.py `_spec_words`), and a box whose held line loses its claim already ends the feature's child and removes its
folder (rudnik/loop.py `_not_mine`), unless the feature's head is on main. But the only way to write that line is a hand edit
of `specs/ORDER.md` on main, in its exact shape. This spec adds the verb.

In rudnik/order.py, class `Order`, a new method directly after `release`:
```python
    def withdraw(self, spec: str) -> None:
        """Spec's line to `withdrawn` when it reads ready or stopped (spec 238); Taken on any other line."""
        words = self.specs().get(spec)
        if words is None or not (words[:2] in READY or words[1:2] == ["stopped"]):
            raise Taken(f"{spec} is neither ready nor stopped: {words}")
        self._set(spec, ["withdrawn"])
```
So a `ready` line, a `ready freed <n>` line and a `<box> stopped <claim> <why...>` line (this box's or another's) are withdrawn.
A `building`, `retry`, `landed` or `withdrawn` line, or a spec the order does not list, is not.

A new file rudnik/verbs/withdraw.py, with this module docstring as its first line (so `rudnik help` lists it):
`"""Drop a spec for good: `withdraw <spec> [why...]` sets its order line to withdrawn when it reads ready or stopped."""`
- `main(args: list[str]) -> int`. No args: `raise cli.Refused("withdraw takes a spec and, when you like, why")`.
- `why = " ".join(args[1:])`; `name, spec = named(args[0])` with `named` from rudnik/verbs/retry.py (it fetches every project
  in scope and refuses a spec no project holds, or two hold).
- The message is `f"{spec} withdrawn on {loop.BOX}"`, followed by `f": {why}"` when why is not empty.
- `order.change(project.main(name), lambda lines: lines.withdraw(spec), message)`. When it returns False (the line on the fetched
  main is not ready or stopped), raise `cli.Refused` with the text
  `f"{spec} is neither ready nor stopped: its line reads {<the line's words joined by spaces, or nothing>}; rudnik stop {spec} stops one that builds"`,
  the words read with `order.read(project.main(name)).specs().get(spec)` after the change.
- On success print `f"{spec} withdrawn"` to stdout and return 0.

The holder's next tick ends and removes the feature through `_not_mine`. One change there: a stopped feature can hold a head
that is already on main (its landing pushed, then it stopped before the line read landed), and `_not_mine` today keeps such a
folder forever, since the head-on-main branch returns on its stop and the stop is cleared only for a `landed` line. So in
rudnik/loop.py `_not_mine`, the first test becomes
`if line == ["withdrawn"] or not (isinstance(head, str) and _on_main(f.project, head)):` (end the child, remove the folder,
return), and its docstring names it: `"""A feature whose line lost its claim ends, unless it is a landing whose push went: that one
is finished. A withdrawn line (spec 238) ends it always."""`. Nothing else in loop.py changes.

In README.md, the fenced line `rudnik stop <spec> [why...]     # stop a feature by hand` becomes
`rudnik stop <spec> [why...]     # stop a feature by hand; rudnik withdraw <spec> [why...] then drops it for good`.
The README grows by no line (tests/test_creds.py holds it at 152).

## Acceptance
- [x] A new walk `test_a_withdrawn_spec_leaves_the_order_and_its_box_lets_it_go` in tests/test_withdraw.py, built on the
  helpers tests/test_stop_by_hand.py imports (`_Walk`, `_spec`, `_commit` from test_stops; `BOX`, `JUSTFILE`, `_claim`,
  `_end_ours`, `_git` from test_loop) and its own `_hand` and `_running` (copy them from tests/test_stop_by_hand.py, with the
  `SLEEPS` build). The remote holds `.rudnik.toml` `check = "true"`, three specs made by `_spec` (`001-a-wrong-idea`,
  `002-held-elsewhere`, `003-never-wanted`) and the order `next 4\n001-a-wrong-idea ready\n002-held-elsewhere ready\n003-never-wanted withdrawn\n`.
  001 and 002 each build the sleeping script. Two ticks take both and start their builders (`_running` for each).
- [x] Same walk: `_hand(box, "withdraw", "001-a-wrong-idea")` while it builds exits `cli.EXIT_REFUSED`, its stderr holds
  `neither ready nor stopped` and `rudnik stop 001-a-wrong-idea`, and `box.line("001-a-wrong-idea")` still reads
  `[BOX, "building", <its claim>]`. `_hand(box, "withdraw")` exits `cli.EXIT_REFUSED`.
- [x] Same walk: after `_hand(box, "stop", "001-a-wrong-idea")` exits 0, the walk makes 001's head one main already holds:
  `h = "feedface" * 5`; a fresh clone of the remote (`kit.clone`, as `_Walk.set_line` makes one) pushes with `order.commit`
  a file `landed-001.txt` reading `"pushed\n"`, message `f"Land 001-a-wrong-idea\n\nBranch-Commit: {h}\n"`; then
  `with box.feature("001-a-wrong-idea").hold() as status: status["head"] = h`. Then
  `_hand(box, "withdraw", "001-a-wrong-idea", "no", "longer", "wanted")` exits 0; `box.line` reads `["withdrawn"]`; the subject
  of the remote's `main` (`_git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")`) equals
  `f"001-a-wrong-idea withdrawn on {BOX}: no longer wanted"`. After one `box.tick()` (not `box.step()`: 002's child still
  sleeps, and `step` waits for every child) the folder `box.folder("001-a-wrong-idea")` does not exist,
  `box.started("001-a-wrong-idea") == 1` and `box.called("claude", "001-a-wrong-idea") == 1`.
- [x] Same walk: `box.set_line({"002-held-elsewhere": ["elsewhere", "stopped", "feedbeef", "wrong", "idea"]})`, then
  `_hand(box, "withdraw", "002-held-elsewhere")` exits 0 and its line reads `["withdrawn"]`; the subject of main is
  `f"002-held-elsewhere withdrawn on {BOX}"` (no colon). `box.set_line({"003-never-wanted": ["ready"]})`, then withdraw of it
  exits 0 and its line reads `["withdrawn"]`; after `box.step()`, `box.started("003-never-wanted") == 0` and its folder does not exist.
- [x] Same walk: a second withdraw of `001-a-wrong-idea` exits `cli.EXIT_REFUSED` with `its line reads withdrawn` in stderr, and
  `_hand(box, "withdraw", "009-not-there")` exits `cli.EXIT_REFUSED`; the remote's main does not move for either
  (`box.main()` is the same before and after).
- [x] README.md: `grep -c '' README.md` prints 152, and its fenced line that starts `rudnik stop <spec>` holds `rudnik withdraw <spec>`.
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (at most 40),
  and the line `# a spec nobody wants is withdrawn (238): +<n>.` sits directly below the line
  `# a blocked build goes to the planner once (221): +35.`. No other line of that file changes.
- [x] tests/test_withdraw.py, tests/test_stop_by_hand.py, tests/test_order.py, tests/test_readme.py, tests/test_creds.py,
  tests/test_cli.py, tests/test_privacy_notes.py, tests/test_loop.py, tests/test_stops.py, tests/test_unfinished_stops.py
  and tests/test_module_budget.py pass.

## Inputs
- what: the user's `rudnik withdraw` arguments: a spec name or `<project>/<spec>`, then any words as the why
- from: the user's shell; the order line from the project's `origin/main` as fetched

## Files
- rudnik/order.py
- rudnik/loop.py
- rudnik/verbs/withdraw.py
- README.md
- tests/test_withdraw.py
- tests/test_module_budget.py

## Depends on
-

## Size
about +32 lines under rudnik/ (a trial build of the verb grew it by 29 and `just check` passed: 448 tests; the `_not_mine`
test and docstring add about 3), about +130 in the walk.

## Out of scope
- Withdrawing a `building` or `retry` line: the user stops it first (`rudnik stop`), as the refusal says.
- Undoing a landing whose push went before the withdraw: its commits stay on main; only the feature and its folder go.
- A ledger record for the withdraw, a `withdraw` button on the board page, and a plan line's tick when one of its specs is
  withdrawn: later specs.
- Taking a project off a box: the next spec (`rudnik remove`).
