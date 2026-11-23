# A word to the loop: `rudnik note <spec> <words...>` tells a feature that builds, `rudnik reject <spec> [note...]` sends a landed one back

## What
A user who sees a feature go the wrong way while it builds has two hands today: `rudnik stop` (its child ends, the work so far
waits) and, once stopped, `rudnik retry <spec> <note>`, whose note becomes a ruling: `stops.lift` -> `stops.rule` adds it to the
status's `rulings`, and `build._build_prompt` opens every later round's prompt with the rulings. A word that needs no stop has no
verb. And a feature that landed but is wrong has no way back but a hand edit of `specs/ORDER.md`; the night plug-in already
sends a landed spec back through `Order.reopen` (spec 94) and writes its evidence into the spec file. This spec adds both verbs
as one more use of those mechanisms, not a new one.

**note** reuses retry's ruling and spec 164's hand. On the box that holds the feature, the note is `stops.rule` on its status
and nothing else: the child runs on, and the next round's prompt opens with it. Held by another box, it travels on the line
as spec 164's hands do (`rudnik.verbs.retry.travel`), under the holder's claim, in a state of its own: `noted`
(`<box> noted <claim> <words...>`). The line says what it carries, so the holder never guesses a note from a retry by its own
status: a remote stop then a retry still reaches the holder as `retry` (its child ended and started again, as today), and a
note that arrives after a stop made on the holder adds its ruling and leaves that stop standing.

In rudnik/order.py:
- `HELD = ("building", "stopped", "retry", "noted")` (so `held`, `_spec_words`, `release` and the board's `_kind` know the
  line), and `moving` counts `["noted"]` with building and retry (the beat frees a noted line whose holder went silent).
- In class `Order`, a new method directly after `retry` (which is unchanged: `rudnik retry` still travels only a `stopped` line):
```python
    def note(self, spec: str, claim: str, words: str) -> None:
        """A note to a building line under claim (spec 245): it reads noted, with the words, until its holder reads it."""
        box = self._hold(spec, claim, "building")
        self._set(spec, [box, "noted", claim, *words.split()])
```
- `resume` holds `"stopped", "retry", "noted"`.
- `land`'s default held states become `("building", "noted")`, with the comment line
  `# A noted line under the claim is a note on its way (spec 245): the landing takes it.` directly above
  `_ = self._hold(spec, claim, *(held or ("building", "noted")))`. So a landing that lands while a note is on its way lands,
  rather than raising ValueError.

In rudnik/stops.py, `resume`'s docstring reads `stopped, retry or noted` for `stopped or retry`, and `given` gains, directly
after the `if state == "stopped" and stopped is None:` block and before the existing `if state == "retry":` block (which is
unchanged):
```python
    if state == "noted":
        # A note to a feature that builds (spec 245): a ruling its builder reads at its next round; no child is ended,
        # and a stop made here before it came stands (the line reads building again, so _unfinished pushes the stop).
        with f.hold() as status:
            rule(status, said)
        noted = f"{f.spec} noted on {BOX}"
        _ = order.change(project.main(f.project), resume(f.spec, claim), noted)
        return False
```
Returning False lets `loop._one` go on with the feature this same tick: its live child adopted as before, or, when a stop
stands here, `_unfinished` as before.

A new file rudnik/verbs/note.py, its module docstring first (so `rudnik help` lists it):
`"""A word to a feature that builds: `note <spec> <words...>`; its builder reads it at its next round, and nothing stops."""`
- `main(args: list[str]) -> int`. Fewer than two args: `raise cli.Refused("note takes a spec and the words its builder reads")`.
- `words = " ".join(args[1:])`; `name, spec = named(args[0])` (rudnik/verbs/retry.py); `f = Feature(name, spec)`;
  `held = order.read(project.main(name)).held(spec)`; `here = (f.work / feature.STATUS).is_file()` (as rudnik/verbs/stop.py).
- When not `here and held is not None and held[2] == f.status.get("claim")`: `travel(name, spec, held, "building", lambda
  lines, c: lines.note(spec, c, words))`, with the comment `# Held elsewhere: the note travels on the line, noted, under the
  holder's claim (spec 164).` (travel refuses a line that does not read building: `<spec> is not building: its line
  reads ...`; so a second note before the holder reads the first is refused).
- Else, when `held[1] not in ("building", "noted")` or `f.status.get("stopped") is not None`: `raise cli.Refused(f"{spec} is
  stopped: rudnik retry {spec} <note> builds it again with the note")`.
- Else `with f.hold() as status: stops.rule(status, words)`.
- Then print `f"{spec}: noted; its builder reads it at its next round"` and return 0.

**reject** reuses `Order.reopen` and the night plug-in's way of handing a sent-back spec its reason: the reason is appended to
the spec file in the same commit, so whichever box takes it next reads it (its prompt says `Read specs/<spec>.md`). A reason
with no spec file on main to carry it is refused, and nothing is sent back: the reason is never dropped. The landed code stays
on main; the next build starts from main as every take does.

A new file rudnik/verbs/reject.py, its module docstring first:
`"""Send a landed spec back: `reject <spec> [note...]` sets its line to ready; its next build reads the note in its spec."""`
```python
def main(args: list[str]) -> int:
    if not args:
        raise cli.Refused("reject takes a spec and, when you like, a note")
    note = " ".join(args[1:])
    name, spec = named(args[0])
    path = f"specs/{spec}.md"

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        lines = order.Order(read(order.ORDER) or "")
        # Order.reopen judges the line: anything but one `landed <sha>` line raises Lost (spec 94).
        lines.reopen(spec, (lines.specs().get(spec) or [""])[-1])
        files = {order.ORDER: lines.text()}
        if note:
            text = read(path)
            if text is None:
                # The note's only carrier is the spec file: without one, nothing is sent back, so no reason is lost.
                raise cli.Refused(f"{spec} has no {path} on main to carry the note; reject {spec} alone sends it back")
            files[path] = f"{text.rstrip()}\n\n## Sent back by hand\n\n{note}\n"
        return files

    said = f"{spec} sent back on {loop.BOX}" + (f": {note}" if note else "")
    try:
        _ = order.commit(project.main(name), make, said)
    except order.Lost:
        raise cli.Refused(
            f"{spec} is not landed; rudnik note {spec} <words> tells one that builds"
        ) from None
    print(f"{spec}: sent back to ready; its next build reads {path}")
    return 0
```
(imports: `from collections.abc import Callable`, `from rudnik import cli, loop, order, project`,
`from rudnik.verbs.retry import named`). `Order.reopen` moves the line to just above the first ready line, as for the night.
The cli.Refused raised in `make` leaves `order.commit` before any commit is made, so main does not move.

In README.md, the fenced line `rudnik retry <spec> [note...]   # build a stopped feature again; the note is the ruling` becomes
`rudnik retry <spec> [note...]   # build a stopped feature again; the note is the ruling; rudnik note <spec> <words...> tells one that builds, rudnik reject <spec> [note...] sends a landed one back`.
The README grows by no line (tests/test_creds.py holds it at 152).

## Acceptance
- [x] A new walk `test_a_note_reaches_the_builder_and_a_reject_sends_a_landing_back` in tests/test_note.py, built on `_Hand`
  from tests/test_hand.py (`box.hand`, `box.until`, `box.prompt`, `box.line`, `box.set_line`), `BOX`, `JUSTFILE`, `_alive`,
  `_claim`, `_end_ours`, `_git`, `_until` from tests/test_loop.py and `_commit`, `_spec` from tests/test_stops.py, imported as
  tests/test_withdraw.py imports them. The remote holds `.rudnik.toml` `check = "true"`, `001-the-parser` and
  `002-built-elsewhere` made by `_spec` (files `001.txt`, `002.txt`) and the order
  `next 3\n001-the-parser ready\n002-built-elsewhere withdrawn\n`. 001's builds are: call 1 waits for the file `<control>/go`
  (`until [ -e "<control>/go" ]; do sleep 0.1; done`) and then commits nothing; call 2 is `_commit("001.txt", "the parser")`;
  call 3 is `_commit("001.txt", "the parser, sent back")`. A tick takes 001 (`claim = _claim(box, "001-the-parser")`), a second
  starts its builder; the walk waits with `_until` until `box.called("claude", "001-the-parser") == 1` and keeps the child's pid
  (`status["child"]["pid"]`).
- [x] Same walk, note here: `box.hand("note", "001-the-parser", "keep", "the", "old", "parser")` exits 0; the status's
  `rulings` equal `["keep the old parser"]`; `box.line` still reads `[BOX, "building", claim]`; the child's pid is alive.
- [x] Same walk, note travels: after `box.set_line({"002-built-elsewhere": ["elsewhere", "building", "feedbeef"]})`,
  `box.hand("note", "002-built-elsewhere", "and", "name", "it", "plainly")` exits 0, its line reads
  `["elsewhere", "noted", "feedbeef", "and", "name", "it", "plainly"]`, and main's subject
  (`_git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")`) equals `f"002-built-elsewhere: a hand from {BOX}"`.
  A second note to it exits `cli.EXIT_REFUSED` with `is not building` in stderr.
- [x] Same walk, note reaches the holder: after `box.set_line({"001-the-parser": [BOX, "noted", claim, "and", "name", "it",
  "plainly"]})` and one `box.tick()`, the status's `rulings` equal `["keep the old parser", "and name it plainly"]`, its
  `stopped` is None, the line reads `[BOX, "building", claim]`, main's subject is `f"001-the-parser noted on {BOX}"`, and the
  status's child pid is the same live pid as before (no child was ended).
- [x] Same walk, the next round reads both: after `<control>/go` is touched, `box.until` the line's first word is `landed`;
  `box.prompt("001-the-parser", 2)` starts with `"keep the old parser\n\nand name it plainly"`.
- [x] Same walk, refusals: `note 001-the-parser` (no words), `note 001-the-parser late` (a landed line), `reject
  002-built-elsewhere` (a line that is not landed) and a bare `reject`: all four exit `cli.EXIT_REFUSED`, and `box.main()` does not
  move across the four.
- [x] Same walk, reject: `box.hand("reject", "001-the-parser", "the", "parser", "drops", "the", "last", "line")` exits 0; the
  line reads `["ready"]`; main's subject is `f"001-the-parser sent back on {BOX}: the parser drops the last line"`;
  `git show main:specs/001-the-parser.md` on the remote ends with `## Sent back by hand\n\nthe parser drops the last line`.
  Then `box.until` the line reads `landed` with a sha other than the first landing's, and `box.called("claude",
  "001-the-parser") == 3`.
- [x] The code reads as ## What says: `stops.given`'s `retry` branch is unchanged (a remote stop then retry still ends the child
  and lifts the stop), the `noted` branch never pops `stopped` nor ends a child, and rudnik/verbs/reject.py raises cli.Refused
  inside `make`, before anything is committed, when a note is given and `read(path)` is None.
- [x] README.md: `grep -c '' README.md` prints 152, and its fenced line that starts `rudnik retry <spec>` holds
  `rudnik note <spec>` and `rudnik reject <spec>`.
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (after
  `just fmt`; about 80: order.py about +5, stops.py about +8, verbs/note.py about 29, verbs/reject.py about 37; at most 85),
  and the line `# a word to the next build: note and reject (245): +<n>.` is added directly below the last grant comment that
  follows the constant on main. No other line of that file changes.
- [x] tests/test_note.py, tests/test_hand.py, tests/test_stop_by_hand.py, tests/test_withdraw.py, tests/test_remove.py,
  tests/test_order.py, tests/test_stops.py, tests/test_loop.py, tests/test_land.py, tests/test_readme.py, tests/test_creds.py,
  tests/test_cli.py and tests/test_module_budget.py pass.

## Inputs
- what: the user's `rudnik note` and `rudnik reject` arguments: a spec name or `<project>/<spec>`, then words
- from: the user's shell; the order line from the project's `origin/main` as fetched, and the feature's status on this box

## Files
- rudnik/order.py
- rudnik/stops.py
- rudnik/verbs/note.py
- rudnik/verbs/reject.py
- README.md
- tests/test_note.py
- tests/test_module_budget.py

## Depends on
-

## Size
+71 lines under rudnik/ in the trial build (`just check` passed: 451 tests); the `noted` state and reject's refusal add about
10 more, so about +80 under rudnik/ and about +140 in the walk. The diff only grows: two verbs where none were.

## Out of scope
- A note to a `ready` or `stopped` feature: refused; `rudnik retry <spec> <note>` is the stopped one's verb. A note to a ready
  spec waits for a later spec (it has no builder yet to read it).
- A stop or a retry given elsewhere while a note is on its way (the line reads noted): refused by `travel` as not building or
  not stopped; given again once the holder has read the note.
- A note on its way when its feature lands: the landing takes the line, and the note has no round left to read it.
- The board and take.py's ## Files check do not count a `noted` line as building: it lasts one tick of the holder, as `retry` does today.
- Reverting the landed code on reject: it stays on main; the night plug-in's revert is its own.
- Buttons for note and reject on the board page: the board group's spec.
- A ledger record for a note or a reject.
