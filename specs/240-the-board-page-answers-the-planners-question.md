# The board page answers the planner's question: a plan line it asked about shows the question and takes an answer by POST

## What
When the planner cannot cut a plan line it asks one question. rudnik/plan.py writes it as a comment directly under the line
(`plan._comment`: `<!-- rudnik asks: <question> (a) <option> (b) <option> Change the line above and delete this comment to answer. -->`).
The only way to answer is to edit PLAN.md on main by hand. The board page (spec 228) can retry and stop a feature, but it does
not show the question and cannot answer it. With this change a plan row on the page shows the question and an `answer` button.
The answer is written into the line the way the comment asks, and the comment goes.

All changes are in the board plug-in.

In plugins/board/rudnik_board/__init__.py:
- Constants under `ACTIONS`: `ANSWER = "/answer"` and `HINT = " Change the line above"`, each with a comment naming this spec.
- Two module helpers, used by both the snapshot and the answer so the two read a plan line the same way:
  - `_text(line: str) -> str`: the box line's text as `_line` gives it today, `SPEC_MARK.sub("", line[len(BOXES[0]):]).strip()`.
    `_line` uses it for its `text`.
  - `_asks(line: str, under: str) -> str | None`: when `line` starts with `BOXES[0]` (open) and `under` starts with `plan.ASKS`,
    `under[len(plan.ASKS):].split(HINT)[0].strip()` (the question and its lettered options); otherwise None.
- `_line(line, specs, under: str = "")` gains the parameter `under`, the plan line directly below `line` ("" for the last).
  Its table gains the key `asks`: `_asks(line, under)`. In `entry`, `the_plan` passes each box line's next line of PLAN.md as `under`.
- A new module function `answer(name: str, text: str, asks: str, said: str) -> None`. `said` is first collapsed to single spaces
  (`" ".join(said.split())`). It raises `cli.Refused` when `name not in project.projects()`, when `said` is then empty, or when
  it holds `<!--` or `-->` (a spec mark in an answer would read as a cut). Otherwise it commits with
  `order.commit(project.main(name), make, f"plan: the answer to {text}", project.env(name))`: the project's own git environment,
  so a project whose remote takes a token from tokens/<project> pushes the answer as it fetches the snapshot.
  `make` reads PLAN.md and picks every index `i` whose line starts with `BOXES[0]`, has `_text(line) == text`, and whose next
  line gives `_asks(line, next) == asks`: the row the page showed, by its text and by the question it showed under it.
  - No such line: `cli.Refused(f"{name}: no open plan line {text!r} has that question under it")` (it was answered, edited, or
    its question changed since the page read it).
  - More than one: `cli.Refused(f"{name}: {count} open plan lines read {text!r} with that question; answer in PLAN.md")`.
  - Exactly one: those two lines become one line, `f"{BOXES[0]}{text} (answer: {said})"` plus the first line's own ending
    (its `\n` or `\r\n`, none when it had none), every other line and ending unchanged, and `make` returns `{plan.PLAN: <the new text>}`.
  A refusal pushes nothing.
- In the handler: `do_POST` takes `ANSWER` beside the `ACTIONS` paths (any other path stays 405). The Host and token checks run
  first, unchanged. For `ANSWER`, the JSON body must be an object whose `spec` (the project's name), `line` (the plan line's
  `text` as the snapshot gives it), `asks` (that line's `asks` as the snapshot gives it) and `answer` are each a non-empty string
  without NUL; anything else is 400. A `cli.Refused` from `answer` is 409 with its words. Success sets `board.read_at = -math.inf`
  and answers 200 `answered`. The body reading `_spec` uses today moves into a helper `_sent() -> dict[str, object]` ({} for a bad
  length, text or shape). `_spec` reads `spec` from it, so `/retry` and `/stop` answer exactly as before.

In plugins/board/rudnik_board/page.html:
- The fetch inside `act` becomes `const post = (path, body) => ...`, the same headers, alert and refresh, and `act` calls it.
- `planLine` takes the project's name too (`list(p.plan, line => planLine(p.project, line))`). When `line.asks` is set it adds
  a button `answer`. Its click runs `prompt(line.asks)`, and a non-empty reply is POSTed by
  `post("/answer", { spec: name, line: line.text, asks: line.asks, answer: <reply> })`.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py) is extended directly
  after its `act("stop", token)` block. Constants `ASKED_LINE = "A line the planner asked about"`,
  `ASKED_QUESTION = "Which store keeps the data?"` and `ASKED_OPTIONS = ("sqlite", "plain files")`. A clone of the remote
  (`kit.clone(remote, tmp / "asker", dict(os.environ))`) commits with `order.commit` a PLAN.md that ends with
  `f"- [ ] {ASKED_LINE}  \n{plan._comment(ASKED_QUESTION, list(ASKED_OPTIONS))}\n"` (two trailing spaces on the box line: the
  snapshot strips them, and the answer must still find the line).
- [x] Same walk: GET /board.json holds exactly one plan line whose `text` is ASKED_LINE, `done` False. Its `asks` holds
  ASKED_QUESTION and `"(a) sqlite"` and holds neither `Change the line above` nor `-->`. Every other plan line of that
  /board.json has `asks` None. The walk keeps that `asks` as `shown`.
- [x] Same walk: POST /answer with body `{"spec": a.name, "line": ASKED_LINE, "asks": shown, "answer": "plain files"}` gets
  these codes, and the remote's main does not move for any of them (`_git(remote, "rev-parse", "main")`). With no
  X-Rudnik-Token header: 403. With the token and `"answer": ""`: 400. With the token and no `asks` key: 400. With
  `"answer": f"<!-- spec {LANDED} -->"`: 409. With `"line": OPEN_LINE` (a line with no question under it): 409. With
  `"asks": "Which store? (a) redis"` (a question the line does not have under it): 409.
- [x] Same walk: POST /answer with the token and that body is 200. Then main's PLAN.md (`_git(remote, "show", "main:PLAN.md")`)
  has the line `- [ ] A line the planner asked about (answer: plain files)`, holds no `plan.ASKS` and still holds OPEN_LINE.
  A second identical POST is 409. GET / holds `"/answer"`, `asks: line.asks` and `prompt(line.asks)`.
- [x] The walk's bound on the board's module and page grows by 70: `assert sum(sizes) <= 319 + 69 + 12 + 55 + 70, sizes`
  (main today: 382 + 73 = 455; a trial build of the earlier text made it 512, and the two helpers, `asks` and the count add a few).
- [x] tests/test_board.py passes, and the walk's earlier retry and stop asserts hold unchanged.

## Inputs
- what: a POST body from the page the box serves: `spec` (a project name), `line` and `asks` (a plan line's text and question
  from /board.json), `answer` (the owner's words); at most 4096 bytes, as for retry and stop
- from: the owner, through the page and its token; PLAN.md from the project's origin/main, pushed with `project.env(name)`

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
-

## Size
about +65 lines in the plug-in and page, about +65 in the walk. A trial build of the earlier text (without `asks` in the body,
the two helpers and the env) passed `just check` (447 tests); this text adds about 8 lines to it.

## Out of scope
- A question the planner asks on a builder's stop (`blocked ... (the planner asks: ...)`): `rudnik retry <spec> <note>`
  answers it, and the page's retry button already starts it again.
- Choosing an option by its letter, a note button, and alerts that link to the page: later specs.
- Telling two identical rows with the identical question apart: the answer refuses them (409) and the owner edits PLAN.md.
- The board's address: it stays on 127.0.0.1, reached through a tunnel as its docstring says.
