# The image holds the seats' CLIs

## Size: ~95 lines

## What
After this, the sandbox can run the model CLIs a box has, each at the host's version, and the
checks of the projects the kit proposes a check for. Why install the CLIs in the image and not
mount the host's: a host binary depends on the host's libraries and paths, and strangers' hosts
differ. Why say what the image can check: a default that proposes `cargo test` in an image with no
Rust fails a stranger's first gate.

**Where the install line lives.** A vendor table gains `install`, the shell line that installs its
CLI at `{version}` on a Debian base. The shipped lines go into the existing tables of
`rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml`: `[claude]` gets
`npm install -g @anthropic-ai/claude-code@{version}` and `[codex]` gets
`npm install -g @openai/codex@{version}`. 013 adds no fragment: `vendors.load()` refuses a vendor
named in two fragments (spec 43), so a second `[claude]` table cannot carry the line. A user's own
vendor sets `install` in its `[vendors.<name>]` table in `config.toml` (spec 040 does this);
`seats.table()` already lays those over the shipped ones, and `image` reads the tables from it.

**Which CLIs go in.** The image installs one CLI per binary. The binary is `command[0]` of a
ready seat's table, whether the seat is `via = "cli"` or `via = "key"`. A key seat that runs
another vendor's binary (Kimi and DeepSeek run `claude`) brings that binary in even when the
vendor of that name needs a login: with only a DeepSeek key, the image holds `claude`. The line
for a binary is the seat's own `install`, else the `install` of the vendor table named as the
binary. A seat that `needs` anything adds no line of its own. A binary is installed once, at the
version its ready seat reported (seats of one binary read the same `--version`).

**When a line cannot be written.** A ready seat whose version is `?` (spec 006 lists it when
`--version` gives none), or whose binary has no `install` line by the rule above, makes
`containerfile` raise `cli.Refused`. The message names the seat, the binary and the fix. For `?`
it is "`<binary> --version` printed no version, and the image installs the host's version: fix
that CLI or log the seat out". For a missing line it is "set `install` in `[vendors.<seat>]`".
The image never installs a floating version and never writes `?`.

- `image.containerfile(seats, base=None)` returns the text: `FROM <base>` (default
  `debian:stable-slim`; a project names its own with `from` in `.rudnik.toml`); from the
  distribution git, curl, certificates, python3 with `venv` and `pip`, just, node and npm; then
  one `RUN` per binary with its `install` line, `{version}` replaced. Sorted by binary name, so
  the same seats give the same text.
- **What the default image can check**: a `just` recipe, an npm script, and Python with the
  standard library or with what the project's `setup` installs into `/deps` (spec 012). It holds
  no pytest, no Rust and no Go. `add` proposes only checks this image runs (spec 018), the demo's
  check needs the standard library alone (spec 038), and a project that needs more names its own
  `from`.
- `image.tag(text)` is `rudnik:` and twelve hex characters of the text's SHA-256.
- `image.ensure(base=None)` builds from `seats.found()` when the runtime has no image with that
  tag, writes the tag to `found.toml` as `image`, and returns it. A failed build raises
  `cli.Refused` with the log's path. `rudnik image` prints the Containerfile and runs `ensure`; a
  refusal prints its message and exits 2.

The image holds no credential, no key and no file of the user's home. A login reaches a container
only for one call (spec 014).

## Acceptance
- [x] `test_the_image_text_follows_the_seats_and_is_built_once` (tests/test_image.py), with a
  fake `podman`:
  - with `claude` at version 2.1.0 and `codex` at 0.9.0 ready, the Containerfile starts with
    `FROM debian:stable-slim`, names python3's `venv`, just and npm, and holds
    `@anthropic-ai/claude-code@2.1.0` and `@openai/codex@0.9.0`;
  - a seat that `needs` a login adds no line; a base given as `node:22-bookworm` is the `FROM`;
  - the tag is the same for the same seats in another order and differs when a version moves;
  - `ensure()` runs one `build` with that tag and writes `image` to `found.toml`; with the fake
    answering that the image exists, a second `ensure()` runs no build;
  - no token or key of `keys.env` is in the text or in the build's arguments.
- [x] `test_a_key_seat_brings_its_binary` (tests/test_image.py): with `deepseek` ready at 2.1.0
  and `claude` needing a login, the text holds `@anthropic-ai/claude-code@2.1.0` exactly once;
  with `kimi` and `deepseek` both ready it still holds it once.
- [x] `test_a_seat_with_no_version_or_no_line_is_refused` (tests/test_image.py): a ready `codex`
  at version `?` makes `containerfile` raise `cli.Refused` whose message names `codex` and
  `--version`, and no text holding `@?` is returned; a ready user vendor whose binary has no
  `install` line raises `cli.Refused` naming the vendor and `install`; `rudnik image` exits 2
  in both cases.
- [x] `tests/test_split_vendors_toml.py` passes with the shipped fragments, and
  `rudnik/vendors.toml.d/` holds no fragment named for 013.
- [x] `just check` is green.

## Files
- rudnik/image.py
- rudnik/verbs/image.py
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- tests/test_image.py

## Depends on
- 006-seats-are-found-not-listed
- 012-the-sandbox-is-a-container-that-sees-one-folder
- 43-split-vendors-toml
