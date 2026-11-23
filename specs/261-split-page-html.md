# Split plugins/board/rudnik_board/page.html into its parts

## What
The board page is one HTML document. Its CSS and its one script's definitions depend on each other, so it is not a list of entries a feature can append to. Every board spec edits one part of it: the head and style (257), the row buttons (256), the box card (260). With this change the page lives as its parts in plugins/board/rudnik_board/page.html.d/, and the board serves their concatenation in file-name order. The served page is byte for byte the page as it was. A later spec edits the one part file it changes, or adds a new part at the place its two-digit prefix sorts to. page.html itself goes.

Cut the page at line starts, never inside a line, into six files. Each file runs from the line named here up to the line before the next file's first line:
- `10-head.html`: from `<!doctype html>` (the lines before `<style>`)
- `20-style.html`: from `<style>` (through the last rule before `</style></head>`)
- `30-script.html`: from `</style></head>` (body, `<script>`, `"use strict"`, `el`, `list`, `left`, `stateTag`)
- `40-rows.html`: from `const post` (`post`, any table above `act`, `act`, `ask`, `planLine`, `specRow`)
- `50-boxes.html`: from `const seat` (`seat`, `feature`, `box`)
- `60-refresh.html`: from `function project` to the end of the file

In plugins/board/rudnik_board/__init__.py: a module function `_page(folder)` returns the bytes of every `*.html` file directly in `folder`, joined in the sorted order of their names. `folder` is an importlib.resources Traversable or a Path. In `_Board.__init__`, `files(__package__).joinpath("page.html").read_bytes()` becomes `_page(files(__package__).joinpath("page.html.d"))`. The `RUDNIK_TOKEN` replacement after it is unchanged. Nothing else in the module reads the page.

In tests/test_board.py: the walk's bound counts the lines of `__init__.py` plus every `*.html` file in page.html.d/, where it counted `__init__.py` plus page.html. The split adds no page line, so only the module's new lines raise it.

## Acceptance
- [ ] `_page` over plugins/board/rudnik_board/page.html.d/ equals, byte for byte, plugins/board/rudnik_board/page.html as `git show` gives it at the main commit the branch last merged. plugins/board/rudnik_board/page.html exists no more.
- [ ] plugins/board/rudnik_board/page.html.d/ holds exactly the six files of ## What, each starting at the line ## What names for it.
- [ ] tests/test_split_page_html.py, one walk: (1) a `_Board()` built under the test's own state dir, as tests/test_board.py builds the board's state, has `page` equal to `_page` of the package's page.html.d/ with `RUDNIK_TOKEN` replaced by its token, and that page starts `<!doctype html>` and holds no `RUDNIK_TOKEN`; (2) the walk copies the package's page.html.d/ to `tmp_path`, adds `55-walk.html` holding `<!-- spec 261 walk -->` and a newline, and finds that line in `_page(tmp_path)` after the last line of `50-boxes.html` and before the first line of `60-refresh.html`. The package's own folder is never written.
- [ ] tests/test_board.py `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats`: its bound's sum gains ` + N` at its end, where N is the lines `__init__.py` gains (at most 6), and its comment gains `, and by N more for the page's parts (spec 261)` with N written out. Its GET / asserts are unchanged and pass. No other bound changes.
- [ ] tests/test_board.py, tests/test_plugins.py and tests/test_split_page_html.py pass.

## Inputs
- what: the page's part files the plug-in ships in plugins/board/rudnik_board/page.html.d/; in the walk, a copy of them in `tmp_path` plus one added part
- from: this repo's plug-in package (hatch's wheel takes the folder whole with `packages = ["rudnik_board"]`)

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- plugins/board/rudnik_board/page.html.d/
- tests/test_board.py
- tests/test_split_page_html.py

## Depends on
256-the-board-page-notes-withdraws-and-rejects
257-the-board-page-is-a-web-app-a-phone-keeps
# Not for their output: both edit page.html and are building or queued. The split cuts the page after they land, so neither of them meets a deleted page.html.

## Size
About +5 lines in the module, the page's lines moved into six files (none added), +1 line in the walk's bound and comment, about 35 lines of new test.

## Out of scope
- A hook or registry that lets a new file change code in another part, such as an item in `box`'s machine line: a spec that changes a part edits that part's file.
- Any change to what the page shows or does, or to the served bytes: none.
- Re-cutting the board specs that follow (260 and later): each names the part file it edits in its own text.
