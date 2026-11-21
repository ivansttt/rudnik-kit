# Show names a feature's box and step from any box, and logs tails its step on the box that holds it

## What
19 Nov 2026, the parity audit (S2) found that `rudnik show 007-x` and `rudnik logs 007-x` both print "no verb ..." and exit 2. It was reproduced the same day on main 0e9ae89 in a temp HOME. The owner works from one box and asks "where is this feature and what is it doing", then follows the output of its step. The kit answers with `fleet show` and `fleet logs` over SSH. Rudnik has neither.

Each box's card (spec 100) already reaches every box. `_row` in plugins/board/rudnik_board/__init__.py already finds a spec's holder box from the order, and finds that box's step and round on the newest card from that box that names the spec. So `show` has almost everything it needs. It lacks only the wait and stop codes and the card's age. `_features` already puts those codes on the card, and the card already carries `at`.

The audit asked for the stop's words and a step.log tail on the card. That would break spec 100's rule ("Never a reason, a path or a tool's words: the codes are the core's fixed words") and docs/plugins.md.d/04-what-may-leave-the-box.md, because a log line can carry anything. So the log stays on its box: `show` names that box, and `logs` runs there.

The change:
- `_row` also returns `wait`, `until` and `stopped` from the card entry that names the held feature, and that card's `at`. Each key is None when no card names the feature. `rudnik board --json` carries them too.
- New plugins/board/rudnik_board/show.py, `rudnik show [<project>/]<spec>`. It fetches each project through `_entry` and finds the spec's row. A spec in no project is refused with the core's `cli.Refused` words. A spec in two projects asks for the `<project>/` form, as `rudnik retry` does. It prints up to two lines, and each part appears only when its value is there:
  - Line 1 always starts `<project>/<spec>  <state>`.
  - A spec with no holder (ready, landed: `box` is None) gets nothing more and no second line.
  - A held spec adds `  on <box>`. Then, if a card names it, it adds `  step <step> round <round>` (each when present), `  wait <code> until <HH:MM>` (local time of `until`) or `  stopped <code>`, and `  card <N>s old` (now minus that card's `at`). If no card names it yet, it adds `  no card names it yet` instead, and no age.
  - A held spec always gets line 2: `log: on <box>, rudnik logs <project>/<spec>`. This is always the qualified form, so following it never hits the two-projects question.
- New plugins/board/rudnik_board/logs.py, `rudnik logs [<project>/]<spec> [-f]`. It resolves the spec over the projects' orders (`order.read(project.main(name)).specs()`) the same way show does: refused when the spec is in no project, asks for `<project>/` when it is in two.
  - This box holds the feature when `Feature(project, spec).work` exists. Then logs prints the last 40 lines of `work / loop.STEP_LOG` and exits 0. `-f` keeps printing what the file gains until interrupted.
  - When this box holds the feature but the step log does not exist yet (`feature.start` makes none; `loop._start` makes it when it starts a child), logs prints `no step log yet for <project>/<spec> on this box` and exits 0. With `-f`, it waits for the file to appear and then follows it.
  - A box that holds no such feature says `this box holds no <project>/<spec>`, adds `; held on <box>` when the order names a holder, and exits 1.
- plugins/board/pyproject.toml: `rudnik.verbs` gains `show = "rudnik_board.show"` and `logs = "rudnik_board.logs"`. Each module's first doc line is its help line.

## Acceptance
- [ ] Test first: extend `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` in `tests/test_board.py`. After both homes tick:
  - Home b's `cli.main(["show", SPEC])` exits 0. It prints `loop.BOX` (both homes share it; the order names it), `step building round 2`, `stopped blocked`, `card ` and `rudnik logs {b.name}/{SPEC}`, and never prints STOP_WHY.
  - Home b's `cli.main(["show", LANDED])` exits 0 and prints `done` and no `log:` line.
  - Home b's `cli.main(["logs", f"{b.name}/{BUILDING}"])` prints `no step log yet` and exits 0, before any step.log exists.
  - Home b then writes a known line to BUILDING's `work/step.log`, and `cli.main(["logs", BUILDING])` prints that line and exits 0.
  - Home a's `cli.main(["logs", BUILDING])` exits 1, saying this box holds no such feature and naming the holder from the order.
  - On main today, `show` and `logs` exit 2 ("no verb").
- [ ] `uv run pytest tests/test_board.py tests/test_module_budget.py` passes.
- [ ] Bounded growth: `git diff --stat main -- rudnik/` is empty, so the core stays at its 10004-line cap. show.py and logs.py are under 70 lines each, and `__init__.py` grows by at most 8 lines.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/show.py
- plugins/board/rudnik_board/logs.py
- plugins/board/pyproject.toml
- tests/test_board.py

## Size
~130 lines added in the plug-in (two small verb modules, `_row` +8), ~20 lines added to the existing walk; no new test.

## Out of scope
- A log tail or a stop's words on the card, or any other way off the box (spec 100's rule; docs "What may leave the box").
- Reaching another box's log from here: rudnik has no notion of a box's address. The owner runs `logs` where `show` points.
- Follow-newest with no id (the kit's `fleet logs` with no argument): `rudnik board` already lists what is moving.
