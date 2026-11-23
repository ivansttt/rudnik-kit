# A feature's page on the board: its ledger records on this box as one table, linked from its spec row

## What
Everything a feature went through is in the project's ledger (`<state>/<project>/ledger.jsonl`, rudnik/feature.py `log`):
its takes, every model call, every gate, every review, its waits and stops, its landing, each a record whose kind's fields
the contract names (rudnik/ledger.py `KINDS`). Reading it means opening a JSON lines file on the box. `rudnik report` is the
install's report for a tester, built from an allow-list; it is not a feature's story. With this change the board page
links each spec's name to `/feature/<project>/<spec>`, and the board answers that path with one page: the feature's records
on this box, oldest first, one table row each: when, which box, its kind, then its fields, the kind's contract fields first
(`role`, `seat`, `model`, ... for a call; `code`, `why`, `round` for a stop), each `name value`. Every value is
HTML-escaped. The ledger stays on the box that wrote it, as a step log does (spec 165): a feature built on another box has
its page on that box's board, and this box's page says it holds no record of it.

A new module plugins/board/rudnik_board/records.py, its docstring first:
```
"""A feature's page (spec 282): its ledger records on this box, oldest first, as one table linked from its board row.

The ledger stays on the box that wrote it (`<state>/<project>/ledger.jsonl`), as a step log does (spec 165): a feature
built elsewhere has its page on that box's board. Each record shows its kind's contract fields first (rudnik.ledger).
"""
```
- Imports `json`, `html.escape`, `urllib.parse.unquote`, and `feature, ledger, project` from rudnik. Constants
  `PREFIX = "/feature/"`, `COMMON = ("at", "box", "project", "spec", "kind", "v")` (feature.log's common fields) and a
  one-line `STYLE` (system font, a top border and padding on each cell, `overflow-wrap:anywhere`, so it reads at 375 px).
- `page(path: str) -> bytes | None`: `name, _, spec = unquote(path[len(PREFIX):]).partition("/")`; None when `name not in
  project.projects()` or `spec` is empty (the name is checked against the projects before any file is read). Else the rows
  `_row(record)` of every `feature.records(name)` record whose `spec` equals `spec`, in file order, as `<table>`; with none,
  `<p>No record of it on this box: a feature keeps its ledger on the box that builds it.</p>`. The page is one HTML document
  (`<!doctype html>`, `<meta charset="utf-8">`, the viewport meta, `<title>` and `<h1>` both `escape(f"{name}/{spec}")`,
  the style, and a link `<a href="/">the board</a>`), encoded UTF-8.
- `_row(record)`: `kind = str(record.get("kind"))`; the names are `ledger.KINDS.get(kind, ())` then every other key of the
  record not in COMMON, each once (`dict.fromkeys`), each present one shown `f"{key} {_value(record[key])}"`, joined by
  `"; "`; the row is four `<td>` cells, `at`, `box`, kind and those fields, each `escape(str(...))`.
- `_value(value)`: a string as it is, anything else `json.dumps(value)`.

In plugins/board/rudnik_board/__init__.py:
- `from .records import PREFIX, page`; a constant `PAGE = "text/html; charset=utf-8"` below `TEXT`, which `do_GET`'s
  `/` answer uses too in place of its literal.
- `do_GET`, directly after the `/` answer and before the manifest's: `if self.path.startswith(PREFIX):` answers 200 with
  `page(self.path)` as PAGE, or 404 `no such project` when it is None. The Host check before it is unchanged.
- `_handler`'s docstring names `GET /feature/<project>/<spec> a feature's records (spec 282)` after the manifest.

In plugins/board/rudnik_board/page.html, directly above `const specRow`:
```
// A spec's name opens its page: its ledger records on this box (spec 282).
const named = (name, spec) => Object.assign(el("a", spec), { href: "/feature/" + encodeURIComponent(name) + "/" + encodeURIComponent(spec) });
```
and `specRow` shows `named(name, row.spec)` where it showed `row.spec`.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py), inside the page
  server's block after spec 269's looks asserts and spec 278's hold asserts: home a logs (`feature.log`) for SPEC a `call` record (`role="build",
  seat=SEAT, model="kit-model", family="anthropic", state="ok", seconds=12`) and a `stop` record (`code="blocked",
  why="kit <b>words</b>", round=ROUND`).
- [x] Same walk: GET `/feature/{a.name}/{SPEC}` is 200 with `content-type` exactly `text/html; charset=utf-8`; its body holds,
  in this order, `f"claim {OLD_CLAIM}"`, `f"claim {CLAIM}"` (the walk's two take records),
  `"role build; seat claude; model kit-model"` and `"code blocked; why kit &lt;b&gt;words&lt;/b&gt;; round 2"`; it holds no
  `<b>words` and holds `f"<h1>{a.name}/{SPEC}</h1>"`.
- [x] Same walk: GET `/feature/{a.name}/{BUILDING}` (built on b, no record on a) is 200 and holds
  `No record of it on this box`; GET `/feature/not-a-project/{SPEC}` is 404.
- [x] Same walk, the page: the GET / that holds `"/answer"` also holds `"/feature/"` and `named(name, row.spec)`.
- [x] The walk's bound on the board's module and page gains ` + 10` at the end of main's sum, and the loop over the board's
  small modules gains `("records.py", 50)`; the comment names spec 282. (The trial made records.py 46 lines after
  `ruff format`, the module and page +9.)
- [x] tests/test_board.py passes, and every earlier assert of the walk holds unchanged.
- [ ] **you:** the page of a feature that went two rounds, read on a phone: can you follow what happened to it, top to bottom?

## Inputs
- what: GET /feature/<project>/<spec> from the user's browser through their own tunnel; the project's ledger on this box
- from: the board page's link (`encodeURIComponent` of the project and spec), or a typed address; the ledger written only
  by `feature.log`

## Files
- plugins/board/rudnik_board/records.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
269-the-board-asks-yours-to-judge
278-the-board-page-holds-a-project
# Neither for its output: the same board files and the walk's bound line.

## Size
records.py 46 lines, +9 in the board's module and page, about +35 in the walk. A trial build on the looks trial passed
the board walk and `just check` (453 tests). The diff only grows: the ledger had no reader but `rudnik report`'s numbers.

## Out of scope
- Records of a feature built on another box: that box's board (as `rudnik logs`, spec 165). Carrying records on the
  remote is not done: cards carry codes and numbers only.
- The install report (`rudnik report`) and the step log (`rudnik logs`): unchanged.
- Filtering, paging or graphs: a feature's records are tens of lines.
