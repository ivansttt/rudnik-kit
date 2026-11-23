# add with no answer is refused and names --yes

## What
21 Nov 2026, a clean-HOME rehearsal of the README: an agent ran the README's `rudnik add <git url>` with no terminal. add printed
its proposal and `Commit these to main and push? [Y/n]`, read end of input, printed `own: nothing pushed` and exited 0. The
README's "Your first feature" never says `--yes` for `rudnik add` (only for `./install.sh`), so an agent following it sees
success, and its next `rudnik status` fails on the project with no specs/ORDER.md. The README also says only "a Git repository
with a test command", while add finds a check only in a justfile `check` recipe, an npm `test` script or Python test signs; a
justfile with a `test` recipe alone is refused.

In rudnik/verbs/add.py:
- `_asked` tells end of input apart from an answer: when `sys.stdin.readline()` returns `""`, `main` raises `cli.Refused` with
  `<name>: no answer to the question (no terminal?), so nothing pushed; run rudnik add <url> --yes to push it`, `<url>` as
  `_shown(url)` gives it. The exit is `cli.EXIT_REFUSED`.
- An answer read (a line, even an empty one) behaves as today: `""`, `y` or `yes` pushes; anything else prints
  `<name>: nothing pushed` and exits 0.
- `--yes` asks nothing and reads no stdin, as today.

In README.md (it stays at most 152 lines: tests/test_creds.py's `README_MAX_LINES`; change existing lines, add none):
- The fenced line `rudnik add <git url>        # or bring your own repository in` gains `; --yes with no terminal` at the end
  of its comment.
- The paragraph's sentence ending "the kit reads only the lines that begin `- [ ] ` on the remote's `main`." gains, on the same
  line: ` add finds the check in a justfile's `check` recipe, an npm `test` script or pytest; for any other, push
  `.rudnik.toml` holding `check = "<command>"` to main first.`

## Acceptance
- [ ] `test_add_brings_a_project_in_and_proposes_its_check` (tests/test_add.py) is extended, directly after its "Asked, and
  answered `n`" block: a new remote `kit.remote(tmp_path, {"justfile": JUSTFILE})` added with `_add(cli, capsys, monkeypatch,
  str(remote))` (stdin `""`, no `--yes`) gives `code == cli.EXIT_REFUSED`; `said` holds `QUESTION`, `--yes` and
  `nothing pushed`; and `_main(env, remote)` is unchanged.
- [ ] Same walk: the "answered `n`" block still exits 0 (its code is asserted `== 0`).
- [ ] tests/test_readme.py passes unchanged: `test_the_readmes_own_push_reaches_main_after_add_and_after_the_kit_pushes` feeds
  `y\n` and still exits 0.
- [ ] `grep -c '' README.md` prints at most 152; `grep -F 'rudnik add <git url>' README.md` prints a line holding `--yes`;
  `grep -F '.rudnik.toml' README.md` prints a line holding `check = "<command>"`.
- [ ] The budget grant is the lock's, not the build's: the locked tests' commit writes in tests/test_module_budget.py the row
  `# add with no answer is refused and names --yes (231): +8.` in the comment block above the constant, directly above 226's
  `# doctor names the reboot a kernel upgrade needs (226): +12.`, which stays the last line before it (tests/test_doctor.py's
  `BUDGET_LINE` reads that row; test_doctor.py is not changed), and raises the constant to `RUDNIK_LINES_BEFORE_143 = 10963`
  (main's 10955 + 8; main's rudnik/ is 10975 lines, at the 20 the test allows). The build does not edit
  tests/test_module_budget.py; it grows rudnik/ by 1 to 8 lines, so the test's `<= 20` and its "grant is spent" check both hold.
- [ ] tests/test_add.py, tests/test_add_edges.py, tests/test_readme.py, tests/test_creds.py, tests/test_module_budget.py and
  tests/test_doctor.py pass.

## Files
- rudnik/verbs/add.py
- README.md
- tests/test_add.py
- tests/test_module_budget.py

## Depends on
230-status-names-a-project-add-did-not-finish
# 230's and 226's grant lines sit in the comment block above RUDNIK_LINES_BEFORE_143, 226's last; the lock writes this
# one directly above 226's, as 230's dispute (ecad817c) wrote 230's.

## Size
about +5 lines in add.py (at most 8 in rudnik/, the lock's grant), two README lines longer, about +8 in the walk.

## Out of scope
- How `rudnik status` shows a project add did not finish: spec 230.
- Detecting more checks (a justfile `test` recipe, Makefile): add's detection is unchanged.
- `./install.sh --join`: it already passes `--yes`.
- Any edit by the build to tests/test_module_budget.py: its grant row and constant are locked data.
