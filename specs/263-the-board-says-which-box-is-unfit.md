# The board says which box is unfit: `rudnik doctor` keeps its verdict, and each box's card carries it

## What
`rudnik doctor` proves a box can build and land, check by check, and prints `PASS` or the first `FAIL <code>: <words>`;
nothing keeps that verdict. A user with three boxes has to ssh into each and run doctor to learn which one cannot build
(its image is gone after an upgrade, a kernel upgrade wants a reboot, a seat's login died). With this change doctor keeps
its verdict in this box's state folder, the board's card (spec 100) carries it, and the board page shows on each box
`doctor ok, <age>`, `doctor MISS <code>, <age>` (the box's frame red, as a silent box's is) or `doctor never ran here`. One
page says which box is unfit and since when. The card keeps its rule: codes and numbers only. It carries the miss's check
code, never doctor's words.

In rudnik/verbs/doctor.py:
- `import json` with the other imports, and directly below `PROOF_ROLE = "plan"`:
  `VERDICT = "doctor.json"  # <state>/doctor.json: the last run's first miss code or null, and when (spec 263)`.
- `main` keeps each miss as `(code, text)` and writes the verdict after the last check, before the last line it prints:
```
    misses: list[tuple[str, str]] = []
    for code, ok, text in _checks(calls=NO_CALLS not in args):
        print(f"{'ok' if ok else 'MISS'} {code}: {text}", flush=True)
        misses += [] if ok else [(code, text)]
    # The verdict a board card carries (spec 263): the first miss's code, never its words, and when.
    verdict = {"miss": misses[0][0] if misses else None, "at": int(time.time())}
    try:
        conf.write_atomic(conf.state_dir() / VERDICT, json.dumps(verdict) + "\n")
    except OSError as error:  # a full or read-only state folder: the checks' verdict stands, unkept
        print(f"rudnik doctor: the verdict was not kept: {error}", file=sys.stderr)
    print("FAIL {}: {}".format(*misses[0]) if misses else "PASS")
    return 1 if misses else 0
```
  The failure rule: keeping the verdict never changes doctor's own. What doctor prints on stdout and its exit code are
  unchanged whether or not the write succeeds. A write that fails with an `OSError` (the state folder full, read-only,
  missing, or the rename refused) prints one line on stderr naming it, writes no partial file (`conf.write_atomic`
  removes its temporary file), and the last kept verdict stands with its own age, so the board shows an old verdict
  as old. Only `OSError` is caught; any other error is a bug and stays loud. `--no-calls` writes its verdict too (its
  `seats` line is ok). A run that is interrupted writes nothing, and the last verdict stands.

In plugins/board/rudnik_board/__init__.py:
- The import `from rudnik.verbs import note, reject, retry, stop, withdraw` gains `doctor`.
- `tick`: directly after the `card |= {"machine": ...}` line, `card["doctor"] = _doctor()`.
- A new function directly above `_seconds`:
```
def _doctor() -> conf.Table | None:
    """This box's last `rudnik doctor` verdict (spec 263): its first miss's code (None when it passed) and when; None
    when doctor never ran here or its file cannot be read."""
    try:
        said: object = json.loads((conf.state_dir() / doctor.VERDICT).read_bytes())
    except (OSError, ValueError):
        return None
    miss, at = (said.get("miss"), said.get("at")) if conf.is_table(said) else ("", None)
    ok = (miss is None or isinstance(miss, str)) and isinstance(at, int)
    return {"miss": miss, "at": at} if ok else None
```
- `_box`: the keys tuple becomes `("box", "id", "kit", "machine", "seats", "doctor")` (a key spec 247 adds, `paused`, stays
  where it is when it has landed).

In plugins/board/rudnik_board/page.html:
- The rule `.silent { border-color: var(--needs-you); }` becomes `.silent, .unfit { border-color: var(--needs-you); }`.
- Directly above `function box(b, states)`:
```
// A box's last `rudnik doctor` (spec 263): its first miss marks the box unfit, until doctor passes there again.
const ago = at => (m => m < 120 ? m + " min ago" : Math.round(m / 60) + " h ago")(Math.max(0, Math.round((Date.now() / 1000 - at) / 60)));
const health = d => d ? (d.miss ? "doctor MISS " + d.miss : "doctor ok") + ", " + ago(d.at) : "doctor never ran here";
```
- In `box`, `const m = b.machine || {};` becomes `const m = b.machine || {}, unfit = b.doctor && b.doctor.miss;`, the box's
  class gains `+ (unfit ? " unfit" : "")` after the silent one, and directly after the muted machine line the child
  `el("div", health(b.doctor), unfit ? "" : "muted"),`.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py) imports
  `from rudnik.verbs import doctor`. Directly after `started = time.time()` and before the first `a.tick()`: inside `a.use()`
  and a `monkeypatch.context()` that sets `doctor._checks` to a function of `calls` returning
  `iter([("python", True, "3"), ("image", False, "kit-doctor-words")])`: first, with `conf.write_atomic` (as doctor reads it)
  set in a nested `monkeypatch.context()` to a function that raises `OSError("disk full")`, `cli.main(["doctor", "--no-calls"])`
  returns 1 and `conf.state_dir() / doctor.VERDICT` does not exist; then, with the real `conf.write_atomic`,
  `cli.main(["doctor", "--no-calls"])` returns 1.
- [x] Same walk, the cards, directly after the loop over both cards' `machine` fields: a's card's `doctor` is a table whose
  `miss` is `"image"` and whose `at` lies between `started - 5` and now + 5; b's card's `doctor` is None (doctor never ran
  on b); and a's card body (`bodies[a_ref]`) does not hold `kit-doctor-words`.
- [x] Same walk, the board: in the `board --json` snapshot, the box whose machine os is `Arch Linux` has `doctor.miss`
  `"image"`, and the `Fedora Linux` box has `doctor` None.
- [x] Same walk, the page: the GET / that holds `"/answer"` also holds `health(b.doctor)` and ` unfit`.
- [x] The walk's bound on the board's module and page gains ` + 20` at the end of main's sum, its comment naming spec 263
  (the trial build on 257's trial made 490 + 88 = 578 from 559, +19).
- [x] The line grant is spec 262's file: a new `tests/grants/263-the-board-says-which-box-is-unfit.txt` reads exactly
  `rudnik +<n> a box's last doctor verdict on its board card` and a newline, `<n>` the lines this spec adds under rudnik/
  after `just fmt` (the trial grew rudnik/verbs/doctor.py by 5 before the failure rule's 3 lines; at most 10).
  tests/test_module_budget.py does not change.
- [x] tests/test_board.py, tests/test_doctor.py, tests/test_doctor_misses.py and tests/test_module_budget.py pass.
- [ ] **you:** the board page with one box whose doctor missed and one that passed: can you tell at a glance which box
  is unfit?

## Inputs
- what: doctor's own checks (`_checks`), as today; `<state>/doctor.json`, written only by doctor and read by the board's tick
- from: this box; the card carries the check code (`python`, `image`, `seat-<name>`, `plugin-<name>`: the kit's own words
  and the seat and plug-in names the card already carries) and a time

## Files
- rudnik/verbs/doctor.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py
- tests/grants/263-the-board-says-which-box-is-unfit.txt

## Depends on
257-the-board-page-is-a-web-app-a-phone-keeps
262-a-specs-line-grant-is-a-file-of-its-own
# 257 for no output of its own: the same board files and the walk's bound line. 262 for tests/grants/.

## Size
+8 under rudnik/ (the trial's 5 and the failure rule's 3), +14 in the board's module, +5 in the page, about +25 in the
walk. A trial build on 257's trial passed `just check` (453 tests; it raised the budget constant, the way before 262),
without the failure rule. The diff only grows: a verdict nobody kept.

## Out of scope
- Running doctor by itself on a schedule: a run proves the image and the seats with real starts and calls (minutes, and
  a call's cost); the user runs it, `./install.sh` and the update plug-in's trial run it, and the card shows its age.
- doctor's words on the card or the page: they stay on the box (`rudnik doctor` there).
- `rudnik status` naming the verdict: the board is the fleet-wide page.
- Marking a verdict that could not be kept on the board: the old verdict's age already says it is old.
