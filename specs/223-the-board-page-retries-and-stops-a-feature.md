# The board page retries and stops a feature, by a POST that carries the box's board token

## What
21 Nov 2026: an audit of the board against the fleet it was cut from found the page can only look. A feature that needs you
shows red on the page, and the owner must open a shell on the box to run `rudnik retry` or `rudnik stop`. The page should act
too, by the same functions, and stay safe: it listens on 127.0.0.1 only, and any other page open in the same browser must not
be able to make it act.

The change, in plugins/board/rudnik_board/__init__.py and plugins/board/rudnik_board/page.html:

- **The token.** `_card_id(path)` becomes `_made_once(path: Path, size: int) -> str`: the same body, with
  `secrets.token_hex(size)` in place of `secrets.token_hex(4)`. `_card_id`'s two callers (`tick` and `card_name`) call
  `_made_once(<the same path>, 4)`. The board's token is `_made_once(conf.state_dir() / "board" / TOKEN_FILE, 16)`, with
  `TOKEN_FILE = "token"`: 32 hex, made once per state folder and kept.
- **The page carries it.** page.html holds `<meta name="rudnik-token" content="RUDNIK_TOKEN">` in its head. `_Board.__init__`
  reads the token and replaces the bytes `RUDNIK_TOKEN` in the page with it. The page's script reads it from the meta tag.
- **The host.** Every request (GET and POST) whose `Host` header is missing or whose host part (the text before any `:port`)
  is not `127.0.0.1` or `localhost` is answered 403. This keeps a page on another name that resolves to 127.0.0.1 from reading
  the token off GET /.
- **The POST.** `Page` gets `do_POST`. `POST /retry` and `POST /stop` are the two actions; a POST to any other path stays 405,
  as today. The request must carry the header `X-Rudnik-Token` equal to the token (compared with `secrets.compare_digest`), else
  403 and nothing is done. The body is JSON `{"spec": "<project>/<spec>"}` of at most 4096 bytes (by `Content-Length`); a body
  that is not that shape is 400. Then `rudnik.verbs.retry.main([spec])` or `rudnik.verbs.stop.main([spec])` runs: the same
  function the verb runs, no second path. A `cli.Refused` it raises is answered 409 with its text; a return is answered 200
  with `retried <spec>` or `stopped <spec>`. After any 200, `board.read_at = -math.inf`, so the next `/board.json` reads afresh.
  A custom header and a JSON body make a browser ask first (a CORS preflight, `OPTIONS`), which the board answers 405, so a
  page on another origin cannot send it; and it cannot read the token.
- **The buttons.** In page.html, `specRow` takes the project's name too. A row whose state is `needs you`, or whose
  `stopped` is `by-hand`, gets a `retry` button: a stop by hand (from the page or `rudnik stop`) shows `not started` once its
  holder's next card names it (`_state`), and its row still carries `stopped: "by-hand"` from that card, so it can be retried
  from the page too. A row whose state is `working` or `waiting` gets a `stop` button. A click POSTs as above, then calls `refresh()`; an
  answer that is not 200 is shown with `alert(<its text>)`.
- The module docstring's "has no login" sentence says instead: it listens on 127.0.0.1 only, and its two actions need the
  box's token, which only the page served from the box carries.

## Acceptance
- [ ] In `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py), inside the
  `with a.use():` block that serves the page and after its `POST /` 405 check, the walk is extended. `_ask` gains a
  `body: bytes = b""` parameter it sends. The walk reads a's token from `a.state() / "board" / "token"`, asserts it is 32 hex,
  and asserts the page from its `GET /` holds it.
- [ ] Same walk: `POST /retry` with the JSON body `{"spec": "<a.name>/<SPEC>"}` and no token is 403; with the token but the
  header `Host: board.example:<port>` it is 403; after both, the remote's order line for SPEC still reads
  `[loop.BOX, "stopped", CLAIM]` in its first three words.
- [ ] Same walk: the same POST with the token is 200. The remote's order line for SPEC then reads `[loop.BOX, "building",
  CLAIM]` in its first three words, and a's `feature.Feature(a.name, SPEC).status` has no `stopped` and step `building`. A
  `GET /board.json` right after shows SPEC's row with state `working`, not `needs you`.
- [ ] Same walk: a second `POST /retry` for SPEC is 409 and its body holds `is not stopped`. Then `POST /stop` with the token
  for SPEC is 200, and the remote's order line for SPEC reads `[loop.BOX, "stopped", CLAIM]` in its first three words again.
- [ ] The walk's bounded-growth assert on `__init__.py` plus `page.html` becomes `<= 319 + 69 + 12 + 45`, its comment naming
  spec 223's +45, and holds.
- [ ] tests/test_board.py passes.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Size
About +45 lines in the board's module and page; +30 in the walk.

## Out of scope
- Keeping the board running past logout: spec 224, the user unit.
- Any action but retry and stop (a retry note, withdraw, a new spec), and any login beyond the token.
- Listening on any address but 127.0.0.1.
- `rudnik release <project>`: a later spec.
