# A plug-in adds a verb and a tick

## Size: ~90 lines

## What
After this, a separate package can extend Rudnik with no change to the core: a board, alerts, a
night run. This is the seam for v2. A plug-in needs three things only: it adds commands, it does
work once a tick, and it knows what happened. This spec gives the first two and says where the third
is. The ledger's contract, a fixed shape for every record, is the next spec.

- **Verbs.** `rudnik <verb>` looks in `rudnik.verbs` first, as now. If the verb is not there, it
  looks in the entry-point group `rudnik.verbs` of every installed distribution
  (`importlib.metadata.entry_points(group="rudnik.verbs")`). The entry point's name is the verb,
  used exactly as written.
  - **What an entry point is.** It resolves (`ep.load()`) to a module or any object with
    `main(args: list[str]) -> int`, the same as a core verb module. `main` gets the words after the
    verb, and its return value is the exit code. The first line of the object's `__doc__` is its
    line in `help`. A `cli.Refused` raised by a plug-in verb is handled as a core one is: one line,
    exit 2.
  - **A plug-in package's name** is `ep.dist.name`, or the entry point's module path when there
    is no distribution.
  - **No core verb is ever replaced.** A plug-in entry point with the name of a core verb is
    ignored by `rudnik <verb>` and left out of `help`.
  - **Two packages with the same verb.** When two or more packages register one verb that is not
    a core verb, `rudnik <verb>` runs neither. It prints
    `rudnik: verb '<verb>' is in more than one package: <a>, <b>; uninstall one` (packages sorted)
    and exits 2. Discovery order never picks one.
  - **A verb that fails to load** (its import raises, or it has no `main`) gives
    `rudnik: verb '<verb>' from <package>: <error>` and exits 2.
  - **`rudnik help`** lists the core's verbs as now. After them come the plug-in verbs, sorted by
    verb then package, one line each: `<verb>  <first doc line>  (<package>)`. A verb that two
    packages register is listed once for each package.
- **Ticks.** After the core's `rudnik.ticks` modules have run, `loop.tick(project)` runs every
  entry point of the group `rudnik.ticks`, sorted by (package, entry point name).
  - Each entry point resolves to a module or object with `tick(project_name: str) -> None`, called
    once per project per tick. Its return value is ignored.
  - One that fails to load or raises is one stderr line,
    `rudnik: <project>: tick <package> <entry name>: <error>`, and the tick goes on. The core's
    ticks are never skipped because of a plug-in.
- **The ledger and beats are for reading.** A plug-in learns what happened by reading the
  project's ledger (`feature.records(project)`, the file `ledger.jsonl` under the project's state
  folder) and the beats. It never writes the core's files.
- `docs/plugins.md` says this in one page:
  - the two groups and what each entry point resolves to;
  - the duplicate-verb rule;
  - where the ledger and the beats are;
  - that a plug-in reads them and never writes the core's files;
  - that `why` is free text for the box's own user and can hold a tool's words, so a plug-in that
    sends anything off the box decides for itself what text may leave, while `code` is always
    safe to send.

## Acceptance
- [x] `test_a_plug_in_package_adds_a_verb_and_a_tick_with_no_change_to_the_core`: a package made in
  a temporary folder and put on the path with `monkeypatch.syspath_prepend`. It has a module and a
  `<name>-0.1.dist-info` with `METADATA` and an `entry_points.txt` holding one entry point in each
  group, plus a `status` verb. A second package in the same folder also registers `greet`, as the
  first does. The test checks that:
  - `rudnik hello` runs the plug-in's `main` with its arguments and exits with its return value;
  - `rudnik help` lists `hello` after every core verb, with the package's name;
  - a plug-in verb named `status` does not replace the core's;
  - `rudnik greet` exits 2 with one stderr line naming both packages;
  - one `run --once` with two projects calls the plug-in's `tick` once for each project;
  - a `tick` that raises leaves one stderr line naming the package, and the core's ticks still ran.
- [x] `just check` is green.

## Files
- rudnik/cli.py
- rudnik/loop.py
- docs/plugins.md
- tests/test_plugins.py

## Depends on
- 033-a-second-box-joins-and-a-silent-one-loses-its-claims
- 036-the-loop-cuts-the-plan-and-ticks-a-line-whose-specs-landed
