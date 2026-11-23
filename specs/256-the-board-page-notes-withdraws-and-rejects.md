# The board page notes, withdraws and rejects: each spec row offers the verbs its line takes, each through the token POST

## What
The board page (spec 228) offers one button per spec row, retry or stop, and each runs the verb's own `main` through a token
POST. Spec 245 added `rudnik note` and `rudnik reject`, and spec 238 `rudnik withdraw`, but the page has no way to give them:
a user away from a shell cannot tell a building feature a word, drop a spec nobody wants, or send a wrong landing back. With
this change every spec row lists the verbs its line takes, and each button POSTs to the same handler shape as retry and stop,
which calls the verb's `main` with the spec and the words the user typed. No second path to the order: the page's buttons
are the shell's verbs, their refusals answered as 409 with the verb's own words, as for retry and stop today.

All changes are in the board plug-in. The first build of this text landed on main (b533ba82): the ACTIONS, `_args`, the page's
`WORDS` and `acts` buttons are there, and their boxes below are ticked. This round is the mend the review asked for (the
last part, "A hand in flight offers nothing").

In plugins/board/rudnik_board/__init__.py (on main):
- The import `from rudnik.verbs import retry, stop` becomes `from rudnik.verbs import note, reject, retry, stop, withdraw`.
- Below `ACTIONS = {"/retry": (retry.main, "retried"), "/stop": (stop.main, "stopped")}`, the word verbs `/note` (noted),
  `/withdraw` (withdrawn) and `/reject` (sent back), the same functions as the shell's verbs.
- `_act(row)` returns a list under the key `acts` in place of one word under `act`: stop and note what runs (working,
  waiting), reject a landed one (done), retry and withdraw what needs you or was stopped by hand, withdraw anything else
  (ready, held).
- In `_handler`'s `do_POST`, the `ACTIONS` paths read the verb's args from `_args` (which replaced `_spec`): the body's
  `spec`, then its `words`, when given, split at white space; `words` present but not a string, or holding NUL, is 400.
  `/retry` and `/stop` with a body of `spec` alone answer exactly as before.

In plugins/board/rudnik_board/page.html (on main): a `WORDS` table of the prompts each verb asks (note needs words;
retry's ruling, withdraw's and reject's why may be empty; stop asks nothing), `act` prompts before it posts
`{ spec, words }` (a cancelled prompt posts nothing), and `specRow` shows one button per verb of `row.acts`.

### A hand in flight offers nothing (this round)
A line that reads `<box> noted <claim> ...` or `<box> retry <claim> ...` carries a hand to its holder (spec 164, 245). `_state`
shows such a line as working or waiting, so `_act` on main offers `stop` and `note`. But on any box but the holder both verbs
refuse every time: `rudnik.verbs.retry.travel` takes only a `building` line, and spec 245 refuses a second remote note, or a
remote stop, while a note is on its way. A button that can only be refused is no verb the line takes. So:
- `_row` ends `return row | _act(row, words)`, and `_act` takes the line's words as well:
```
def _act(row: conf.Table, words: list[str]) -> conf.Table:
    """A row's actions (specs 228, 256): stop or note what runs, whatever its card says; retry what needs you or was
    stopped; withdraw a line that reads ready or stopped; reject a landed one. A line carrying a hand to its holder
    (retry, noted: specs 164, 245) offers nothing until the holder reads it, at its next tick."""
    if words[1:2] in (["retry"], ["noted"]):
        return {"acts": []}
```
  followed by the body on main, unchanged. The row's `state` is unchanged (working or waiting); only its `acts` empty.
- The page needs no change: `(row.acts || []).map(...)` shows no button for `[]`.
- The holder's own box could still stop such a line; offering nothing for the few seconds until its tick reads the hand is
  the deterministic rule, and the shell's `rudnik stop` stays for the holder.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py): its local `act`
  helper gains a keyword `words: object = None`, sent as the body's `words` key when not None (the body is built as a
  `dict[str, object]`). Its two row asserts read `acts`: the stopped row is `("needs you", ["retry", "withdraw"])` and,
  after the retry, `("working", ["stop", "note"])`. Its retry, stop, 403 and 400 asserts are otherwise unchanged and pass.
- [x] Same walk, directly after the answer block's second, refused `answer(token)`: two local helpers, `rows_now()` (the
  spec rows of the one project in a fresh GET /board.json, by spec) and `line_of(spec)` (the spec's words on the remote's
  main ORDER, as `line_now` reads SPEC's). `{spec: row.get("acts") for each row}` equals `{LANDED: ["reject"],
  BUILDING: ["stop", "note"], SPEC: ["retry", "withdraw"], HELD_READY: ["withdraw"], HELD_FREED: ["withdraw"],
  FREE_READY: ["withdraw"]}`.
- [x] Same walk, refusals, and the remote's main (`_git(remote, "rev-parse", "main")`) does not move for any: `/note` for
  `f"{a.name}/{BUILDING}"` with `words` 5: 400 and the body holds `words`; `/note` with `words` "": 409 and `note takes a spec`;
  `/withdraw` LANDED with "late": 409 and `neither ready nor stopped`; `/reject` LANDED with "it drops a line": 409 and
  `to carry the note` (the walk's remote has no specs/ files); `/reject` FREE_READY with "": 409 and `is not landed`.
- [x] Same walk, note: `/note` for BUILDING with `words` "keep the  old parser" (two spaces) is 200, and BUILDING's line on
  main reads `[loop.BOX, "noted", B_CLAIM, "keep", "the", "old", "parser"]` (it is held under b's claim, so the note
  travels as `rudnik note` sends it, spec 245).
- [ ] Same walk, directly after that note's asserts: BUILDING's row in `rows_now()` is `("working", [])` by state and acts;
  and, main not moving for either (`_git(remote, "rev-parse", "main")` as before them), `/stop` for BUILDING with "" is 409
  with `is not building`, and a second `/note` for BUILDING with "again" is 409 with `is not building` (the buttons the row
  no longer offers are the ones the verbs refuse).
- [x] Same walk, withdraw: `/withdraw` for FREE_READY with "not wanted" is 200; its line reads `["withdrawn"]`; main's
  subject (`_git(remote, "log", "-1", "--format=%s", "main")`) is `f"{FREE_READY} withdrawn on {loop.BOX}: not wanted"`; and
  FREE_READY is no key of `rows_now()`.
- [x] Same walk, reject: `/reject` for LANDED with no `words` key is 200; its line reads `["ready"]`; its row in
  `rows_now()` is `("not started", ["withdraw"])` by state and acts.
- [x] Same walk, the page: the GET / that holds `"/answer"`, `asks: line.asks` and `prompt(line.asks)` also holds `row.acts`
  and `{ spec, words }`.
- [ ] The walk's bound on the board's module and page: main's `assert sum(sizes) <= 319 + 69 + 12 + 55 + 70 + 20, sizes`
  becomes `... + 70 + 25, sizes`, its comment naming spec 256 and its mend (main today: 460 + 80 = 540 of 545; the mend adds
  about 4 lines).
- [ ] tests/test_board.py passes, and the walk's later race section (a's paused seat, b's tick) holds unchanged.

## Inputs
- what: a POST body from the page the box serves: `spec` (`<project>/<spec>` as the page builds it from /board.json),
  `words` (the user's words from a prompt, may be empty or absent); at most 4096 bytes, as for retry and stop
- from: the owner, through the page and its token; the order line from the project's origin/main, read by the verbs and by
  `_row` (its second word: `noted` or `retry` is a hand in flight)

## Files
- plugins/board/rudnik_board/__init__.py
- tests/test_board.py

## Depends on
-

## Size
The first build is on main (b533ba82). This mend adds about 4 lines to the plug-in's module (`_act` takes `words`, one
branch, one docstring line) and about 12 to the walk (one row assert, two refusals). The page does not change.

## Out of scope
- Hold and unhold of a project, a box's pause, from the page: a later board spec, after spec 247 (hold, pause) lands.
- A note to a ready spec or a reject that reverts the landed code: the verbs refuse or do not do it (spec 245's scope).
- A confirm step before withdraw or reject beyond the prompt: cancel on the prompt posts nothing.
- Telling the holder's own box from another to offer it stop on a line in flight: the holder's tick reads the hand within
  seconds, and `rudnik stop` stays in the shell.
- The page on a phone (a manifest, a narrow layout) and reaching it from outside the box: a later board spec.
