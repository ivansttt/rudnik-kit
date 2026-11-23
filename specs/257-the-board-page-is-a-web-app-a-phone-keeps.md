# The board page is a web app a phone keeps: a manifest, and a layout whose buttons take a thumb at 375 px

## What
The board page (specs 101, 228) is reached through a tunnel (`ssh -L 8787:127.0.0.1:8787 <box>`, README's board row). A
phone with an SSH client reaches it the same way, but the page is a desktop page: its buttons are the browser's smallest,
a box keeps a 16rem minimum beside its neighbour, and a browser has no manifest to keep it on the home screen as an app.
With this change the board serves a web app manifest, the page links it, and its style gives a narrow screen stacked boxes,
wrapped long spec names and buttons a thumb can press. Reaching the box stays the user's choice: the page still listens on
127.0.0.1 only and refuses a Host that is not local, so no address, proxy or network is added.

All changes are in the board plug-in.

In plugins/board/rudnik_board/__init__.py:
- Directly below `HINT`, the web app's constants (`ruff format` wraps the first `APP` line over several):
```
MANIFEST = "/manifest.webmanifest"  # the page as a web app a phone keeps on its home screen (spec 257)
ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'%3E%3Crect width='8' height='8' fill='%231565c0'/%3E%3C/svg%3E"
APP = {"name": "rudnik board", "short_name": "rudnik", "start_url": "/", "display": "standalone"}
APP |= {"background_color": "#fafafa", "theme_color": "#1565c0"}
APP |= {"icons": [{"src": ICON, "sizes": "any", "type": "image/svg+xml"}]}
```
  The icon is a data URL, so the manifest names no other path the server must answer.
- In `_handler`'s `do_GET`, directly after the `if self.path == "/":` return and before the `/board.json` check:
```
            if self.path == MANIFEST:
                return self._send(
                    200, json.dumps(APP).encode(), "application/manifest+json"
                )
```
  The Host check before it is unchanged: a Host that is not local gets 403 for the manifest as for the page.
- `_handler`'s docstring starts `GET / is the page, GET /manifest.webmanifest its web app (spec 257), GET /board.json the
  snapshot`, wrapped at the file's width.

In plugins/board/rudnik_board/page.html:
- Directly after the `<title>` line of `<head>`, the line
  `<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#1565c0">`.
- At the end of `<style>`, after the `.s-held` rule, three lines:
```
  /* A phone (spec 257): long names wrap, buttons take a thumb, at 375 px the boxes stack and nothing scrolls sideways. */
  li { overflow-wrap: anywhere; margin: .2rem 0; } button { font: inherit; min-height: 2.25rem; margin: .1rem .25rem; }
  @media (max-width: 600px) { body { margin: .5rem; } section, .box { padding: .5rem; } .box { min-width: 0; flex: 1 1 100%; } }
```

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py): directly after the
  GET / asserts on `s-held` and the spec row's `held by`, and before its first GET /board.json, the body of that GET / holds
  `rel="manifest" href="/manifest.webmanifest"`, `@media (max-width: 600px)` and `overflow-wrap: anywhere`.
- [x] Same walk: GET /manifest.webmanifest is 200 with `content-type` exactly `application/manifest+json`, and its JSON
  has `start_url` "/", `display` "standalone" and `name` "rudnik board".
- [x] The walk's bound on the board's module and page grows by 20, its comment naming spec 257:
  the bound's sum on main gains ` + 20` at its end, after 256's ` + 20` (`... + 70 + 20 + 20, sizes`, with spec 247's
  `+ 3` before them if it landed first). The trial build on 256's trial made 475 + 84 = 559 from 541, +18.
- [x] tests/test_board.py passes, and every assert of 228, 240 and 256 in the walk holds unchanged.
- [ ] **you:** a screenshot of the page at 375 px wide with a row of each state, a planner's question and two boxes: does it read on a
  phone without zooming or scrolling sideways?

## Inputs
- what: GET requests from the user's browser through their own tunnel to 127.0.0.1
- from: the owner's phone or desktop browser; no new input: the manifest is a constant

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
256-the-board-page-notes-withdraws-and-rejects
# Not for its output: the same three files, and the walk's bound line 256 sets.

## Size
+14 lines in the module (the formatter wraps `APP` and the manifest's return), +4 in the page, +20 in the walk. A
trial build on 256's trial build passed `just check` (453 tests); a 375 px headless Chromium screenshot of the page with a
fixed snapshot showed no sideways scroll and every row's buttons. The diff only grows: a manifest where none was.

## Out of scope
- A service worker, offline copies, push notifications: the page holds no truth of its own and reads the box every 5 s.
- Reaching the box from outside it: the user's own tunnel or private network. A reverse proxy that keeps the outside Host
  (a tailnet's serve, a hosted proxy) gets 403 from the Host check by design, so README names no such recipe.
- A PNG icon set for stores that want one: the SVG icon serves the home screen.
