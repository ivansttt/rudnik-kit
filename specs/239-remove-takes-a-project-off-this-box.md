# `rudnik remove <project>` takes a project off this box: its clone goes, its remote and its ledger stay

## What
`rudnik demo` is the README's first step, and nothing takes the demo off again. `rudnik add` has no inverse either. A project
is in `project.projects()` (rudnik/project.py) for as long as its clone `<state>/<project>/main` holds `.git`. So the loop
ticks a project the user is done with, and `rudnik status` shows it, until they find and delete that folder by hand. This spec
adds the verb.

A take and a remove must not interleave: if remove checked "no feature held" and then deleted the clone while a tick's take was
creating a feature folder and pushing its claim, the feature would be stranded (no later tick lists the project). So both run
under one lock, the project's taking lock: `conf.locked(conf.state_dir() / name / "features")`, the file
`<state>/<project>/features.lock`.

In rudnik/take.py, `_take_one(name, ready, base, box)` runs its whole body (from the `rev-parse` of base through `f.log("take", ...)`)
inside `with conf.locked(conf.state_dir() / name / "features"):`, and its first line inside the lock is
`if not (project.main(name) / ".git").exists(): return` (a remove got there first: nothing is taken, nothing is said). Nothing
inside that block takes the clone's lock `conf.locked(project.main(name))` (order.commit does not), so the two locks never wait
on each other in the opposite order. Every other line of take.py stays.

A new file rudnik/verbs/remove.py, with this module docstring as its first line (so `rudnik help` lists it):
`"""Take a project off this box: `remove <project>` deletes its clone here; its remote and its ledger stay."""`
- `main(args: list[str]) -> int`. Anything but exactly one argument: `raise cli.Refused("remove takes one project")`.
- `name = args[0]`. When `name not in project.projects()`: `raise cli.Refused(f"no project {name!r} here; rudnik status lists them")`.
- Then, inside `with conf.locked(conf.state_dir() / name / "features"):` (the taking lock above, held from the check to the
  delete so no take lands between them):
  - `held = [f.spec for f in feature.features(name)]`. When held is not empty: `raise cli.Refused(f"{name}: this box holds
    {', '.join(held)}; let them land, or stop and withdraw them, first")`. Nothing is deleted.
  - Otherwise, inside `with conf.locked(project.main(name)):`, `shutil.rmtree(project.main(name))`. Only the clone goes. The
    rest of `<state>/<project>/` stays (its `ledger.jsonl` among it), so a later `rudnik add` of the same url clones anew and
    finds its ledger again. The url is never printed: it may hold a password.
- Print `f"{name}: removed from this box; its remote is untouched, and rudnik add brings it back"` to stdout, return 0.

In README.md, the fenced line `rudnik demo                 # a project whose PLAN.md already holds one open line` becomes
`rudnik demo                 # a project whose PLAN.md already holds one open line; rudnik remove <project> takes it off again`.
The README grows by no line (tests/test_creds.py holds it at 152).

## Acceptance
- [x] A new walk `test_remove_takes_a_project_off_this_box_and_add_brings_it_back` in tests/test_remove.py, built on `_Walk`
  and `_spec` from tests/test_stops.py and `JUSTFILE`, `_alive`, `_end_ours`, `_until` from tests/test_loop.py (imported as
  tests/test_stop_by_hand.py imports them), with the sleeping build `SLEEPS` of tests/test_stop_by_hand.py. Its `_hand(box, *args)`
  runs `cli.main(list(args))` in this process and returns (code, stdout, stderr). The remote holds `.rudnik.toml`
  `check = "true"`, one spec `001-a-feature` made by `_spec`, and the order `next 2\n001-a-feature ready\n`. The spec builds
  the sleeping script; two `box.tick()` calls take it and start its builder (wait with `_until` until `control/001-a-feature.pid`
  exists and names a live pid).
- [x] Same walk: `_hand(box, "remove", box.name)` exits `cli.EXIT_REFUSED`, its stderr holds `001-a-feature` and `withdraw`, and
  `box.name` is still in `project.projects()`. `remove` with no argument, with two arguments, and with a name no project has
  (`not-here`) each exit `cli.EXIT_REFUSED` from rudnik/verbs/remove.py.
- [x] Same walk: after `box.set_line({"001-a-feature": ["withdrawn"]})` and one `box.step()`, `feature.features(box.name) == []`
  and `<state>/<box.name>/ledger.jsonl` (`conf.state_dir() / box.name / feature.LEDGER`) is a file. Then
  `_hand(box, "remove", box.name)` exits 0, its stdout starts `f"{box.name}: removed from this box"`, `box.name` is not in
  `project.projects()`, `project.main(box.name)` does not exist and the ledger file still is a file.
- [x] Same walk: one more `box.tick()` exits 0 and the remote's main does not move (`box.main()` before equals after);
  `_hand(box, "status")` exits 0 and prints no line starting with `box.name`; a second `remove` of it exits
  `cli.EXIT_REFUSED` with `no project` in stderr; `_hand(box, "add", str(box.remote), "--yes")` exits 0 and `box.name` is in
  `project.projects()` again.
- [x] rudnik/take.py: `_take_one`'s body runs inside `conf.locked(conf.state_dir() / name / "features")` and returns at once,
  taking nothing, when `project.main(name) / ".git"` does not exist; rudnik/verbs/remove.py holds that same lock from its
  `feature.features(name)` check through its `shutil.rmtree`. tests/test_take*.py, tests/test_loop.py and tests/test_stops.py pass
  (the suites the take touches).
- [x] README.md: `grep -c '' README.md` prints 152, and its fenced line that starts `rudnik demo` holds `rudnik remove <project>`.
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (at most 36),
  and the line `# remove takes a project off this box (239): +<n>.` is added directly below the last grant comment that follows
  the constant (spec 238 has landed and added its own line; this one goes directly below the last grant line on main). No other
  line of that file changes.
- [x] tests/test_remove.py, tests/test_demo.py, tests/test_readme.py, tests/test_creds.py, tests/test_cli.py,
  tests/test_privacy_notes.py and tests/test_module_budget.py pass.

## Inputs
- what: the user's `rudnik remove` argument, one project name as `rudnik status` prints it
- from: the user's shell; the projects are the folders of the state folder (`project.projects()`)

## Files
- rudnik/verbs/remove.py
- rudnik/take.py
- README.md
- tests/test_remove.py
- tests/test_module_budget.py

## Depends on
-

## Size
about +30 lines under rudnik/ (a trial build of the verb alone grew it by 24 and `just check` passed: 448 tests; the taking lock in
take.py adds about 3 more and re-indents the body), about +90 in the walk.

## Out of scope
- A project announced with `rudnik add --all`: another project's spread tick on this box may bring it in again. Taking an
  announcement back is a later spec.
- A plan cut or a night run that is running for the project as it is removed: it fails on its own, and a dead cut's claim
  lapses as any dead cut's does. A tick already past its take when the clone goes may say one fetch failure on stderr; it
  holds no feature, so nothing is stranded.
- Deleting the remote, the project's token file under the config folder, or its ledger: none of them are touched.
- Withdrawing the features first: spec 238 (`rudnik withdraw`).
