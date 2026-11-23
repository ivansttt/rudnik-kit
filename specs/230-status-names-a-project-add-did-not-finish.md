# status names a project add did not finish

## What
21 Nov 2026, a clean-HOME rehearsal of the README: `rudnik add <path>` on a repository whose check it could not find was refused
(exit 2, "nothing in own says how to check it"), and a later `rudnik add` without `--yes` and with no terminal pushed nothing. Both
left the project's clone under the state folder, so the project is in `project.projects()` while its origin/main has no
`specs/ORDER.md`. From then on `rudnik status` printed only
`rudnik: origin/main in <state>/own/main has no specs/ORDER.md` and exited 2: every other project (the demo too) vanished from the
board until the user found `rudnik add <url> --yes`. The loop already goes on past such a project; status should too, and say the
one command that finishes it. That command is `rudnik add <url> --yes` in both cases: with a check it can find (or a
`.rudnik.toml` on main) it pushes the missing files; with none, its refusal names the `.rudnik.toml` to write on main first, and
the same command then pushes. The line says both outcomes, so it never promises a push that cannot happen.

In rudnik/verbs/status.py, `main`:
- `orders` holds only the projects of `every` for which `project.show(name, order.ORDER)` is not None; `order.read` is not called
  for the others.
- In the loop over `shown`, a project not in `orders` prints exactly one line instead of `_project`'s lines:
  `<name>: not set up: origin/main has no specs/ORDER.md; rudnik add <its git url> --yes pushes it, or says what main needs first`
  (the literal text `<its git url>`: the url is not printed, it may hold a password). Then the next project is shown.
- Exit 0 as before. The seat lines, `build ->` and `review ->` follow unchanged.
- A constant `UNSET` holds the text after `<name>: `, with a comment naming this spec.

## Acceptance
- [x] `test_status_puts_the_users_stops_first_and_explains_every_wait` (tests/test_status.py) is extended, directly after its
  "A second project holds the stopped spec's name" block: a third project named `unset` is made with `kit.remote(tmp_path /
  "unset", {".rudnik.toml": 'check = "just check"\n', "justfile": "check:\n    echo ok\n"})` and `kit.clone(remote,
  conf.state_dir() / "unset" / "main", env)`, so its origin/main has no specs/ORDER.md. `_status(capsys)` (which asserts exit 0
  and no Traceback) then holds a line starting `unset: not set up:` that holds `specs/ORDER.md`, `--yes` and `says what main needs`,
  and still holds `rudnik retry {MINE}/{HALT}` and a line starting `{OTHER}: `. `_status(capsys, MINE)` exits 0 and holds no line
  starting `unset:`.
- [x] The walk's later steps ("One family left", "No Claude token") pass unchanged with the `unset` project still in place.
- [x] tests/test_module_budget.py raises `RUDNIK_LINES_BEFORE_143` by the lines rudnik/ grows past the 20 the test allows today
  (at most 12), with the line `# status names a project add did not finish (230): +<n>.` directly above the constant.
- [x] tests/test_status.py and tests/test_module_budget.py pass.

## Files
- rudnik/verbs/status.py
- tests/test_status.py
- tests/test_module_budget.py

## Depends on
-

## Size
about +8 lines in status.py, about +15 in the walk.

## Out of scope
- `rudnik add` refusing when nobody answers its question, and the README line for it: spec 231.
- `rudnik add --yes` proposing a check for a repository with none it can find: it stays refused, and its refusal already names
  the `.rudnik.toml` to write on main; the status line points at that refusal, not at a push.
- Removing the clone a refused add leaves: a later `rudnik add <same url> --yes` reuses it (`_bring` fetches a held clone).
- The loop's two stderr lines a tick for such a project, and the board plug-in's page.
