# `init` shows what it found and asks once

## Size: ~90 lines

## What
After this, `rudnik init` on a fresh box prints the machine, the limits, the seats and who will do
each job, asks one question and writes `found.toml`. Why show the routing here: nothing lands
without a reviewer of another family, so a user with one family must learn it on the first screen,
with the cheapest way out, before any quota is spent.

`rudnik init [--yes]`:
1. It builds the found table: `box`, `[machine]` and `[limits]` (spec 005, with `build_seats` the
   count of ready seats that write), and one `[seats.<name>]` table a seat (spec 006).
2. It prints them, then one line a role from `route.choices` (spec 009): `build -> <seat>
   (<model>)`, `review -> <seat> (<model>)`, `plan -> ...`. The review line is computed with the
   build seat's family as the author.
3. With fewer than two families it prints, in place of the build and review lines, `build ->
   held` and `review -> held`, and under them the line `route.why_none` gives for `build` (spec
   45): nothing is built and nothing lands until a second family is here, and the cheapest second
   account (`route.second`, spec 45). `init` prints that line as it comes and does not work the
   reason out on its own. It still writes the file: the box is set up, and waits for the seat.
4. For a seat that `needs` something, it prints the `need` under the table. A login the kit does
   not use (spec 006) reads there as refused, with the command that makes the supported one.
5. When a `found.toml` exists, it prints each value that changed: `machine.ram_gb: 32 -> 64`.
6. It asks `Use this configuration? [Y/n]`. `--yes` answers yes. Without `--yes`, a stdin that is
   not a terminal is refused, naming the flag.
7. On yes it writes `found.toml` and prints both file paths and `next: rudnik doctor`. On no it
   writes nothing and says how to override a line in `config.toml`.

It never writes `config.toml`, never asks for a key or a token, and never runs sudo.

## Acceptance
- [x] `test_init_shows_what_it_found_asks_once_and_writes_only_on_yes`, under the kit's home with a
  fake `claude` that is ready and nothing else:
  - `init` with `n` on stdin prints the machine, the limits, the `claude` seat, `build -> held`,
    `review -> held` and a line that names a second family and a DeepSeek key; no `found.toml`
    exists after it;
  - `init --yes` writes a `found.toml` that `conf.load()` reads with `machine`, `limits` and
    `seats.claude`, and prints `next: rudnik doctor`; no `config.toml` exists;
  - with a fake `codex` made ready, a second `init --yes` prints `build -> claude` and
    `review -> codex`, no held line, and a changed line for the new seat;
  - with a Claude interactive login file and no token, the screen names `claude setup-token`;
  - with `config.toml` setting `limits.slots = 1`, the file is unchanged after `init --yes` and
    `conf.load()` still gives slots 1;
  - `init` with stdin closed and no `--yes` exits 2 and names `--yes`.
- [ ] **you:** the screen `init` prints on your own box: does it read as one calm page?
- [x] `just check` is green.

## Files
- rudnik/verbs/init.py
- tests/test_init.py

## Depends on
- 005-the-machine-is-detected-and-sets-the-limits
- 009-a-role-goes-to-the-best-usable-seat-of-another-family
- 45-an-empty-route-says-why
