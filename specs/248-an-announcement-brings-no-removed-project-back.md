# An announcement brings no removed project back: `rudnik remove` leaves a mark that `add --all`'s spread passes by

## What
Spec 239's `rudnik remove <project>` deletes the project's clone on this box, and names its own gap in its Out of scope: a
project announced with `rudnik add --all` (spec 168) comes straight back. The tick `rudnik/ticks/spread.py` reads every
announcement on each held project's remote and calls `add.receive(url, via)`, which brings in any url whose clone this home
lacks, and after a remove the clone is exactly what it lacks. So the next tick clones the project again, and the user's
remove holds for one tick.

The fix is one mark in the folder remove already keeps (`<state>/<project>/`, which keeps the ledger): remove writes the empty
file `<state>/<project>/removed`; `add.receive` passes a name with that mark by, saying nothing; and `rudnik add` by hand (with
or without `--all`) deletes the mark first, so the README's "rudnik add brings it back" stays true. Nothing new runs on a
tick: the spread's own call is the one place that reads the mark.

The mark and the clone change under one lock, the clone's own (`conf.locked(project.main(name))`, which remove already holds
while it deletes and spread.py and `project.fetch` already take). Remove writes the mark before it deletes the clone, and
`receive` takes that same lock before its last check and holds it through its clone. So a spread tick that runs beside a
remove either finishes first (the remove then deletes what it brought in and leaves the mark) or waits and then sees the mark.
No moment exists when the clone is gone and the mark is not there yet, and no clone is ever started from an unlocked check.

A refused announcement makes no folder. `receive`'s held test and token test stay where they are, before the lock, because
the lock file lives in `<state>/<name>/`: making that folder for an announcement the token test refuses would leave a
`<state>/<name>/` behind, and tests/test_add.py `test_an_announcement_never_takes_this_homes_token_to_another_host` asserts
that none exists. The early held test is the unlocked read that is already there. Inside the lock, held is tested again
along with the mark, and that locked test alone decides whether `_bring` runs.

In rudnik/verbs/add.py:
- directly below `ANNOUNCED = "refs/rudnik/project/"`, the constant
  `REMOVED = "removed"  # <state>/<project>/removed: `rudnik remove` took it off this box; announcements pass it by`.
- in `receive`, the lines from `name = _shared(url)` through the token test's `raise` stay as they are. Between that
  `raise` block and `_bring(name, url)` go: the comment
  `# Under the clone's lock, as remove takes it: its mark is written before the clone goes (spec 248).`, then
  `project.main(name).parent.mkdir(parents=True, exist_ok=True)` (the lock file lives in that folder; it is made only once
  the token test has passed), then `with conf.locked(project.main(name)):` and, inside it,
  `if _held(name, url) or (conf.state_dir() / name / REMOVED).exists():` / `return`, followed by `_bring(name, url)`, which
  moves into the block. Nothing is printed for a removed project: the spread tick runs every tick, and one line each tick
  would be noise. Nothing inside the block takes that lock again: `_bring` fetches (which locks) only for a held clone, and
  the block has already returned for a held one.
- in `main`, directly after `name = _shared(url) if every else _name(url)` and before `_bring(name, url)`, the two lines
  `# An add by hand brings back a project `rudnik remove` took off this box (spec 248).` and
  `(conf.state_dir() / name / REMOVED).unlink(missing_ok=True)`.

In rudnik/verbs/remove.py: `from rudnik.verbs import add` joins the imports, and inside the
`with conf.locked(project.main(name)):` block, directly before `shutil.rmtree(project.main(name))`, the line
`conf.write_atomic(conf.state_dir() / name / add.REMOVED, "")`. The mark goes first, so a remove whose rmtree fails part way
still leaves the mark (a hand `rudnik add` clears it). Every other line of remove.py stays.

## Acceptance
- [x] tests/test_add.py `test_add_brings_a_project_in_and_proposes_its_check` is extended at its end, in the second home
  (`two`) after its tick brought the announced npm project in. With `removed = tmp_path / "two" / "state" / _name(npm) /
  "removed"`: `cli.main(["remove", _name(npm)])` returns 0 and `removed` is a file; then `cli.main(["run", "--once"])`
  returns 0 and `project.projects()` equals `[name]` (the `just` project alone: the announcement on the `just` remote still
  stands, and the npm project is not cloned again); then `_add(cli, capsys, monkeypatch, npm_url, "--yes")` exits 0, the npm
  project is in `project.projects()` again, and `removed` does not exist. On the code as it is, the `run --once` brings the npm
  project back and the walk fails there.
- [x] In rudnik/verbs/remove.py the mark is written inside `with conf.locked(project.main(name)):` and before
  `shutil.rmtree`. In rudnik/verbs/add.py `receive`'s token test comes before the `mkdir` and the lock, and the locked held
  and mark test and `_bring` run inside one `with conf.locked(project.main(name)):` block. The walk above still passes with
  that order (the spread tick it runs takes the lock and does not hang), and
  `test_an_announcement_never_takes_this_homes_token_to_another_host` still passes unchanged (a refused announcement leaves
  no `<state>/widget`).
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (after
  `just fmt`; about 10: 8 in add.py, 2 in remove.py; at most 12), and the line
  `# an announcement brings no removed project back (248): +<n>.` is added directly below the last grant comment that follows
  the constant on main. No other line of that file changes.
- [x] tests/test_add.py, tests/test_add_edges.py, tests/test_remove.py, tests/test_demo.py, tests/test_beat.py,
  tests/test_cli.py and tests/test_module_budget.py pass.

## Inputs
- what: the urls announced under `refs/rudnik/project/*` on a held project's remote (spec 168), and the user's
  `rudnik remove <project>` and `rudnik add <url>` arguments
- from: the remotes this home holds, fetched by rudnik/ticks/spread.py; the user's shell

## Files
- rudnik/verbs/add.py
- rudnik/verbs/remove.py
- tests/test_add.py
- tests/test_module_budget.py

## Depends on
244-rudnik-add-installs-a-plan-skill
# 244 changes rudnik/verbs/add.py and tests/test_add.py too; this one is built on top of it.

## Size
+5 lines under rudnik/ in the trial build before the lock (`just check` passed: 450 tests). The lock adds 5 more in
`receive`: one comment, one mkdir, one `with`, and the locked `if`/`return`. The early held and token tests stay and
`_bring` only indents, so the total is about +10. +14 in the walk. The diff only grows: one mark written, read and cleared,
under a lock that is already there.

## Out of scope
- Taking the announcement itself back (deleting `refs/rudnik/project/<key>` on the remotes): other boxes still want it.
- A removed project's ledger and token file: untouched, as spec 239 says.
- A hand `rudnik add` racing a `rudnik remove` of the same project on one box: the user runs both and sees the result.
- The early, unlocked held test reading a clone that a remove is deleting at that moment: at worst one stray spread line for
  one tick, and it never leads to a clone (the locked test decides that).
- Removing a project from every box at once: a later spec.
