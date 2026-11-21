# --help answers every verb, --version prints the version, and help names no spec

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd:

- `rudnik --help`, `rudnik -h` and `rudnik --version` print `rudnik: no verb '--help'; `rudnik help` lists them` and exit 2.
  `cli.main` takes `help` and nothing else; every flag goes to `load` as a verb name.
- `rudnik <verb> --help` runs the verb with `--help` as its argument. `rudnik image --help` reads `--help` as a project with no
  settings, prints the Containerfile and goes on to build; `plan --help` says "no project '--help'", `retry --help` and `stop
  --help` "no project here holds --help". There is no way to ask one verb what it does.
- `rudnik help` is each verb's first doc line, and four core lines end on a spec number a stranger cannot look up: `status` "(spec
  028)", `step` "(the loop's child; spec 026)", `stop` "(spec 65)". The plug-in verbs do the same: `alerts` (spec 114), `board`
  (spec 100), `lock` (spec 98), `night` (spec 95), and `update` puts "(spec 115)" on its second line. Two first lines stop
  mid-sentence and help prints half a sentence: `board` ("...each box force-pushes `refs/rudnik/card/<box>-<id>`, a parentless")
  and `update` ("...and record the verdict; the loop's tick also switches the").

The change:
- `rudnik/cli.py`, `main`: `--help` and `-h` are `help`; `--version` is `version`. When a verb's first argument is `--help` or
  `-h`, `main` prints that verb's first doc line, returns 0 and runs nothing. One place; no verb changes for it.
- A core verb's line is `first_doc_line(load(verb))`. A plug-in verb is found the one way dispatch finds it: the lookup half of
  `_plugin_main` (no such verb, or a verb in more than one package, is `Refused` with the line it prints today) moves into
  `_plugin_entry(verb) -> tuple[str, EntryPoint]`, which `_plugin_main` and the help path both call; help prints
  `_plugin_doc(entry)` of the one entry it returns. So `rudnik greet --help`, with `greet` in two packages, prints the same
  "is in more than one package: ...; uninstall one" line `rudnik greet` prints and exits 2: help never picks a package
  dispatch would refuse to pick.
- The first doc line of `status`, `step`, `stop` and of the `alerts`, `board`, `lock`, `night` and `update` packages is one whole
  sentence with no spec number. The spec numbers move to the docstring's later lines, where the why already sits.

## Acceptance
- [x] Test first: extend `test_rudnik_lists_its_verbs_runs_one_and_refuses_an_unknown_one` in `tests/test_cli.py`. `cli.main(["--help"])`
  and `cli.main(["-h"])` print what `cli.main([])` prints and return 0; `cli.main(["--version"])` prints the declared version.
  `cli.main(["hello", "--help"])` returns 0 and prints exactly `Say hello to whoever is named.` (not `hello`, which running it
  prints); `cli.main(["grumpy", "-h"])` returns 0 with nothing on stderr. Every core verb's first doc line has no `spec <number>` and
  ends with `.`. On the kit as it is, `cli.main(["--help"])` returns 2.
- [x] Extend `test_a_plug_in_package_adds_a_verb_and_a_tick_with_no_change_to_the_core` in `tests/test_plugins.py`:
  `cli.main(["hello", "--help"])` returns 0, prints exactly `Say hello from a plug-in.` and adds no row to the calls file;
  `cli.main(["greet", "--help"])` returns `cli.EXIT_REFUSED` and its stderr is the one line `cli.main(["greet"])` prints
  (`rudnik: verb 'greet' is in more than one package: rudnik-greeter, rudnik-hello; uninstall one`), and neither package's
  `greet` runs.
- [x] `for p in alerts board lock night update; do python3 -c "import ast,sys; print(ast.get_docstring(ast.parse(open(sys.argv[1]).read())).splitlines()[0])" plugins/$p/rudnik_$p/__init__.py; done`
  prints five lines, each ending with `.` and none naming a spec.
- [x] `tests/test_cli.py` and `tests/test_plugins.py` pass.
- [x] Bounded growth: `rudnik/cli.py` grows by no more than 12 lines.

## Files
- rudnik/cli.py
- rudnik/verbs/status.py
- rudnik/verbs/step.py
- rudnik/verbs/stop.py
- plugins/alerts/rudnik_alerts/__init__.py
- plugins/board/rudnik_board/__init__.py
- plugins/lock/rudnik_lock/__init__.py
- plugins/night/rudnik_night/__init__.py
- plugins/update/rudnik_update/__init__.py
- tests/test_cli.py
- tests/test_plugins.py

## Size
~12 lines in rudnik/cli.py (the flag aliases, the help branch, `_plugin_entry` split out of `_plugin_main`), ~1-2 reworded in
each of the eight docstrings, ~14 in tests/test_cli.py, ~8 in tests/test_plugins.py

## Out of scope
Per-verb usage text or an argument parser: a verb's first doc line already carries its usage where it has one (`add`, `demo`,
`image`, `service`). Spec numbers in the rest of the code's comments stay: they are the why, for the kit's builders. Choosing
between two packages that register one verb: dispatch refuses it today and help refuses it the same way.
