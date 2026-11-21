# Configuration is what was found and what you set

## Size: ~90 lines

## What
After this, every part of the kit reads its settings one way, and the user overrides any detected
value in a file the kit never rewrites. Why two files: detection must be free to run again at every
`init`, and a user's edit must never be lost to it.

`rudnik/conf.py`:
- `config_dir()` is `$RUDNIK_CONFIG`, else `~/.config/rudnik`. `state_dir()` is `$RUDNIK_STATE`,
  else `~/.local/state/rudnik`. Both are made on first use, mode 700.
- `found()` reads `found.toml` and `mine()` reads `config.toml`, each `{}` when absent.
  `load()` is `found()` with `mine()` laid over it: tables merge, any other value is replaced.
- `write_atomic(path, text, mode=0o600)` writes beside the file and renames, so a reader sees the
  old file or the new one. `write_found(d)` writes `found.toml` through it.
- `locked(path)` is the kit's one lock: a context manager that holds an exclusive `flock` on
  `<path>.lock` and frees it on any exit, a killed process included. Whatever two processes may
  change at once (a feature's status, a day's count of calls, a login's renewal) changes inside it.
- `dump(d)` writes TOML for nested tables of strings, numbers, booleans and lists of those. What it
  writes reads back equal through `tomllib`. Any other value raises `TypeError`.
- A file that is not TOML raises `cli.Refused` naming the file and the parser's line.

No function here takes a path inside a project. Configuration lives in the user's home only: a
builder must never be able to redirect its own reviewer.

`rudnik config` prints the two paths, the effective configuration as TOML, and one last line
`yours: <dotted keys>` naming each key `config.toml` sets.

## Acceptance
- [x] `test_what_you_set_wins_over_what_was_found_and_a_broken_file_is_named`, under the kit's home:
  - `write_found({"limits": {"slots": 4, "gate": {"cpus": 8}}, "machine": {"cores": 16}})` then
    `load()` returns it equal, and `found.toml` has mode 600;
  - with `config.toml` holding `[limits]` `slots = 2`, `load()` gives slots 2, keeps
    `limits.gate.cpus` 8 and `machine.cores` 16, and `found.toml` is byte for byte unchanged;
  - `rudnik config` prints both paths and ends with `yours: limits.slots`;
  - `dump({"a": object()})` raises `TypeError`;
  - eight processes that each read a number from one file inside `locked(path)` and write it back
    one higher leave 8 in the file; a process killed inside the lock does not block the next one;
  - a `config.toml` that is not TOML makes `rudnik config` exit 2 with the file's name in its line.
- [x] `just check` is green.

## Files
- rudnik/conf.py
- rudnik/verbs/config.py
- tests/test_conf.py

## Depends on
- 002-the-test-kit-plays-a-remote-and-a-model
