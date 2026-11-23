# add with no answer is refused and names --yes

## What
Split from 231-add-with-no-answer-is-refused-and-names-yes, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/231-add-with-no-answer-is-refused-and-names-yes on GitHub: reuse what holds.

Split from 231-add-with-no-answer-is-refused-and-names-yes, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/231-add-with-no-answer-is-refused-and-names-yes: reuse what holds, but not its tests/test_module_budget.py edits, because this spec never touches that file. A clean-HOME rehearsal ran the README's `rudnik add <git url>` with no terminal. add printed its proposal and `Commit these to main and push? [Y/n]`, read end of input, printed `own: nothing pushed` and exited 0, so an agent following the README sees success. In rudnik/verbs/add.py, `_asked` tells end of input apart from an answer. When `sys.stdin.readline()` returns `""`, add raises `cli.Refused` with `<name>: no answer to the question (no terminal?), so nothing pushed; run rudnik add <url> --yes to push it`, with `<url>` as `_shown(url)` gives it, so the exit is `cli.EXIT_REFUSED`. An answer that was read (a line, even an empty one) behaves as today: `""`, `y` or `yes` pushes; anything else prints `<name>: nothing pushed` and exits 0. `--yes` asks nothing and reads no stdin, as today. rudnik/ is at the 20 lines tests/test_module_budget.py allows (10975 lines, constant 10955), and this spec adds no grant, so the build makes room in add.py and rudnik/ grows by no line. One way that works: `_asked(name, url)` with a module constant `NO_ANSWER` formatted in a one-line `raise`, and receive's five-line `if (token.is_file() and target is not None and target != project.header_target(origin)):` folded to `if token.is_file() and target not in (None, project.header_target(origin)):`, which comes to one line fewer than today. Do not edit tests/test_module_budget.py or README.md.

## Acceptance
- [x] `test_add_brings_a_project_in_and_proposes_its_check` (tests/test_add.py) is extended, directly after its "Asked, and answered `n`" block: a new remote `kit.remote(tmp_path, {"justfile": JUSTFILE})` added with `_add(cli, capsys, monkeypatch, str(remote))` (stdin `""`, no `--yes`) gives `code == cli.EXIT_REFUSED`; `said` holds `QUESTION`, `--yes` and `nothing pushed`; and `_main(env, remote)` is unchanged.
- [x] Same walk: the "answered `n`" block still exits 0 (its code is asserted `== 0`).
- [x] tests/test_readme.py passes unchanged: `test_the_readmes_own_push_reaches_main_after_add_and_after_the_kit_pushes` feeds `y\n` and still exits 0.
- [x] rudnik/ grows by no line: tests/test_module_budget.py is not edited and passes as it is on main (constant 10955, rudnik/ at most 10975 lines).
- [x] tests/test_add.py, tests/test_add_edges.py, tests/test_readme.py, tests/test_module_budget.py and tests/test_doctor.py pass.

## Files
- rudnik/verbs/add.py
- tests/test_add.py
