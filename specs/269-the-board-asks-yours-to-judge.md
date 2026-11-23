# Yours to judge on the board: a landed spec's open `**you:**` boxes listed with yes and no; a no sends it back

## What
A spec's `**you:**` box (specs/TEMPLATE.md) asks the owner one question of taste. It never blocks a landing, so a landed spec
keeps its `**you:**` boxes open in its file on main and nothing ever asks them. With this change the board page lists, under
each project, every open `**you:**` box of a landed spec ("Yours to judge"), each with a `yes` and a `no` button:
- **yes** ticks that box in `specs/<spec>.md` on main (`- [ ] **you:**` becomes `- [x] **you:**`) and writes the owner's
  word, when given, on an indented line under it (`  yes: <word>`, `  yes` alone without one). The answer is on the remote,
  so no box's page asks it again: the list is read from origin/main.
- **no** is `rudnik reject <spec> <words>` (spec 245): the very `reject.main`, whose note (the words and the box) goes into the
  spec file for the next build, and whose line goes back to ready. A no needs words: its note is the next build's reason.
No second path to the order: a yes is one `order.commit` of the spec file as the planner's answer is (spec 240), a no the
verb's own function. Both go through the token POST shape of specs 228 and 240.

A new module plugins/board/rudnik_board/looks.py holds both, its docstring first:
```
"""The owner's looks (spec 269): each open `**you:**` box of a landed spec, judged from the board page.

A yes ticks the box in the spec file on main, with its word under it, so every box's page stops asking; a no is
`rudnik reject <spec> <words>` (spec 245), the box named in the note the next build reads.
"""
```
- Constants `OPEN = "- [ ] **you:**"` and `YOURS = "**you:**"`; imports `cli, order, project, spec` from rudnik and
  `reject` from rudnik.verbs.
- `looks(name: str, specs: dict[str, list[str]]) -> list[dict[str, str]]`: one `project.git(name, "grep", "-l", "-F",
  "-e", OPEN, "origin/main", "--", "specs/")` names the spec files that hold an open `**you:**` line (`origin/main:specs/<spec>.md`
  each; a grep that finds none or fails names none), then for each spec of `specs` in order whose line's first word is
  `landed` and whose file was named, `project.git(name, "show", f"origin/main:specs/{each}.md")` and every `spec.boxes(text)`
  box that is yours and not ticked gives `{"spec": each, "box": <its text as spec.boxes joins it>}`. One grep per read: a
  project of hundreds of landed specs costs one `git show` per spec with an open box, not one per spec.
- `judge(name: str, each: str, box: str, yes: bool, words: str) -> None`. `said = " ".join(words.split())`. `name not in
  project.projects()`: `cli.Refused(f"{name}: no such project")`.
  - No: an empty `said` is `cli.Refused("a no takes the words its next build reads")`; else
    `reject.main([f"{name}/{each}", *f"{said} (no to: {box.removeprefix(YOURS).strip()})".split()])` and return. Its
    refusals (not landed, no spec file) come back as they are.
  - Yes: `order.commit(project.main(name), make, f"{each}: yes to a **you:** box", project.env(name))`, where `make` raises
    `cli.Refused(f"{each} is not landed: only a landed spec's box is yours to judge")` unless the order on main reads `each`'s
    line `landed ...`; then finds, in `specs/{each}.md`, every line that starts with `OPEN` whose box (that line and the
    indented, non-blank lines after it, read by `spec.boxes(f"## Acceptance\n{block}")`, so the text is joined exactly as the
    snapshot joined it) reads `box`. Not exactly one: `cli.Refused(f"{each}: {count} open **you:** boxes read that; judge it
    in {path}")`, nothing pushed. Exactly one: its first line's `- [ ]` becomes `- [x]`, and directly after its last line
    goes `  yes: <said>` (`  yes` when said is empty) with that line's own ending (`\n` when the file's last line had none).
  Two helpers keep it small: `_end(lines, i)` (where the box on line i ends) and `_box(block)` (spec.boxes' text of one box).

In plugins/board/rudnik_board/__init__.py:
- `from .looks import judge, looks`, and below `ANSWER`: `LOOK = "/look"  # a landed spec's **you:** box judged from the page (spec 269)`.
- `entry` returns `head | {"specs": rows, "boxes": boxes, "looks": looks(name, specs)}` (a stale entry's empty table has
  no `looks`; the page reads `p.looks || []`).
- `do_POST` takes `LOOK` beside `ACTIONS` and `ANSWER` (any other path stays 405); after the Host and token checks,
  `if self.path == LOOK: return self._look()`. `_look`: the body's `project`, `spec` and `box` are each a non-empty string
  without NUL (`_said`), `yes` a JSON boolean, `words` (absent is "") a string without NUL; else 400
  `the body is project, spec, box, yes (true or false) and words`. Then `self._done(lambda: judge(project, spec, box, yes,
  words), "judged")`: a `cli.Refused` is 409 with its words; success 200 and the snapshot read afresh.

In plugins/board/rudnik_board/page.html, directly above `function project(p)`:
```
// The owner's looks (spec 269): a landed spec's **you:** box, yes with a word, or no with the words its next build reads.
const judge = (name, look, yes) => Object.assign(el("button", yes ? "yes" : "no"), { onclick: () => (words => words !== null
  && post("/look", { project: name, spec: look.spec, box: look.box, yes, words }))(prompt(yes ? "A word (may be empty)" : "What is wrong?")) });
const lookRow = (name, look) => el("li", look.spec + ": " + look.box, "", [" ", judge(name, look, true), judge(name, look, false)]);
```
and in `project(p)`, directly before `el("h3", "Specs")`, the item
`...((p.looks || []).length ? [el("h3", "Yours to judge"), list(p.looks, look => lookRow(p.project, look))] : []),`.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py) gains constants
  `LOOKED = "012-a-landed-spec-with-two-looks"`, `LOOK_ONE = "**you:** the page at 375 px: does it read as one calm page?"`,
  `LOOK_TWO = "**you:** the board on a phone: can you tell which box is unfit?"` and `LOOKED_TEXT = "# Two looks\n\n##
  Acceptance\n- [x] a machine box\n" + f"- [ ] {LOOK_ONE}\n- [ ] **you:** the board on a phone: can you tell\n  which box is
  unfit?\n\n## Files\n- x\n"` (the second box over two lines). In the walk's spec 256 block, directly after the asserts that
  FREE_READY's row is gone and before the reject POST (whose 200 reads the board afresh), the `asker` clone commits with
  `order.commit` both `specs/{LOOKED}.md` = LOOKED_TEXT and the order with the line `f"{LOOKED} landed {'6b' * 20}"` appended.
- [x] Same walk, after spec 256's reject asserts: the project's `looks` in a fresh GET /board.json equal
  `[{"spec": LOOKED, "box": LOOK_ONE}, {"spec": LOOKED, "box": LOOK_TWO}]`.
- [x] Same walk, refusals, and the remote's main (`_git(remote, "rev-parse", "main")`) does not move for any: POST /look
  with body `{"project": a.name, "spec": LOOKED, "box": LOOK_ONE, "yes": true, "words": "reads well"}` and no token: 403;
  with the token and `"yes": "yes"`: 400; without `box`: 400; `"yes": false, "words": " "`: 409; `"box": "**you:** a box
  the spec does not have"`: 409; `"spec": FREE_READY` (withdrawn by then): 409.
- [x] Same walk, yes: that body with the token is 200; main's `specs/{LOOKED}.md` holds
  `f"- [x] {LOOK_ONE}\n  yes: reads well\n- [ ] **you:** the board"`; `looks` equals the second box alone; the same POST
  again is 409.
- [x] Same walk, no: `"box": LOOK_TWO, "yes": false, "words": "the red  is faint"` is 200; LOOKED's order line reads
  `["ready"]`; main's spec file ends with `## Sent back by hand\n\nthe red is faint (no to: the board on a phone: can you
  tell which box is unfit?)`; `looks` is `[]`.
- [x] Same walk, the page: the GET / that holds `"/answer"` also holds `"/look"` and `Yours to judge`.
- [x] The walk's bound on the board's module and page gains ` + 20` at the end of main's sum, and the loop over the board's
  small modules (`("show.py", 69), ("logs.py", 69)`) gains `("looks.py", 90)`; the comment names spec 269. (The trial
  made looks.py 89 lines after `ruff format`, and the module and page +15.)
- [x] tests/test_board.py passes, and every assert of 228, 240, 256, 257 and 263 in the walk holds unchanged.

## Inputs
- what: a POST body from the page the box serves: `project`, `spec`, `box` (a look as /board.json gave it), `yes` (a
  boolean), `words` (the owner's words from a prompt); at most 4096 bytes, as for every board POST; the spec files and the
  order on the project's origin/main
- from: the owner, through the page and its token; the spec files as their authors pushed them

## Files
- plugins/board/rudnik_board/looks.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
263-the-board-says-which-box-is-unfit
260-a-paused-box-says-so-on-its-board-card
# Neither for its output: the same board files and the walk's bound line.

## Size
looks.py 89 lines, +15 in the board's module and page, about +95 in the walk. A trial build on 263's trial passed the board
walk and `just check` (453 tests). The diff only grows: the owner's taste had no way to be asked.

## Out of scope
- Screenshots or files a `**you:**` box names, shown beside it: the looks group (G9) adds them to this list.
- A `**you:**` box of a spec that is not landed: it is asked once the spec lands.
- Asking again after a yes, or a yes kept per box: the tick on main is the one answer for every box.
- A `**spec:**` or `**post:**` box: not the owner's taste.
