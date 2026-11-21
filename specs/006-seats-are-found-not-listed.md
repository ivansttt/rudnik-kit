# Seats are found, not listed

## Size: ~120 lines of code, and the vendor table

## What
Re-cut by 43-split-vendors-toml (chain split): whatever this spec adds to rudnik/vendors.toml goes into rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml, a new file; that is the file the text below means.
After this, `rudnik seats` shows every model account this box can use, and what each one still
needs. Nobody lists accounts by hand. Why a table and not code: a vendor changes its flags and its
words every month, and a fix must be one line of data. Why one login a vendor: a login the kit
finds must also be one it can hand to a sandbox and see end (specs 014, 015). A login it cannot
carry that far is refused here, on the first screen, with the command that makes the supported one.

The shipped tables are `rudnik.vendors.load()` (one `[<vendor>]` table a vendor, from the
fragments). `seats.table()` is that with the user's `[vendors.<name>]` tables from `conf.load()`
laid over it with `conf.merge` (a user table that names an existing vendor changes only the keys
it sets); a new name adds a vendor.

| vendor | family | the one login the kit supports | found as | refused, with its remedy |
|---|---|---|---|---|
| `claude` | anthropic | a setup token (`claude setup-token`) | `CLAUDE_CODE_OAUTH_TOKEN` | an interactive login (`~/.claude/.credentials.json`) with no token |
| `codex` | openai | the ChatGPT sign-in (`codex login`) | `~/.codex/auth.json` with an access and a refresh token | an API-key login (that file with a key and no tokens) |
| `kimi` | moonshot | an API key | `KIMI_API_KEY`, and `claude` on PATH | - |
| `deepseek` | deepseek | an API key, `metered` | `DEEPSEEK_API_KEY`, and `claude` on PATH | - |

The commands (`{model}` filled): Claude runs `claude -p --dangerously-skip-permissions --model
{model}`. Codex runs `codex exec --sandbox danger-full-access --skip-git-repo-check --model {model}`
(`read-only` for a role that does not build). Kimi and DeepSeek run Claude's command with
`ANTHROPIC_BASE_URL` set to the vendor's Anthropic-compatible address and the key as
`ANTHROPIC_AUTH_TOKEN`. A vendor's binary is the first word of its command.

Each table also holds: `writes` (true for all four: the CLI edits files, so it may build);
`models`, one id a role (`build`, `review`, `plan`): the most exact id the vendor publishes, never
a floating alias such as `latest` or `opus` where a fixed id exists, because an alias changes the
model under a recorded verdict. Where a vendor publishes no fixed id (DeepSeek names only
`deepseek-chat` and `deepseek-reasoner`, which it moves), its table says `pinned = false`, the
seat carries `pinned` false, and `rudnik seats` marks that line `unpinned`; every other shipped
table is `pinned` (the default). Which fixed id is newest is one line of data that a probe and the
owner keep current; this build is judged on the form of the ids (fixed, no alias), not on their
age. `login`, with its `kind` (`token`, `file` or `key`),
its variable or path, and `make`, the command that makes it; `effort`, its flag where it has one;
`session`, the arguments that start and resume a session (Claude's `--session-id {id}` and
`--resume {id}`); and four regular expressions, `throttle`, `quota`, `logged_out`, `refused`, typed
from the words each vendor is known to use. `logged_out` holds the words for an ended token too.

Gemini and Muse have no table in v1. A vendor ships only when this design can write down its
command and the whole life of its login in a sandbox. Each follows as one table and one spec, with
a probe on a box that has the CLI.

`seats.found(env=os.environ)` returns `{name: seat}` for every vendor whose binary or key is here:
- `family`, `writes`, `metered`, `pinned`; `via`, `cli` or `key`; `version`, the first version in
  `<binary> --version` (5 s).
- `state`, `ready` or `needs`, and `need`, one line. For a missing login: `make`, and where its
  token goes. For a refused login: what was found, that the kit does not use it, and the same
  command. For a key: `the claude CLI (this key runs through it)`, or `chmod 600 keys.env`.
- A key or token is read from the environment, else from `keys.env` in `conf.config_dir()`
  (`NAME=value` lines). A `keys.env` that group or others can read is not read.
- A vendor whose key is absent is not listed: the kit does not nag about accounts nobody has.

`rudnik seats` prints one line a seat: name, family, via, version, and `ready` or its `need`.

## Edges
Each rule below holds for every vendor, every login kind and every file the kit reads, not only
the case named; a seat is judged by these rules and never by a traceback.
- **One environment.** `found(env)` takes `PATH`, `HOME` and every variable from `env` alone, never
  from `os.environ` or the process's own home: the binary is `shutil.which(binary, path=env PATH)`,
  and `~` in a login path is `env["HOME"]`. A missing `PATH` or `HOME` finds no binary or file.
- **A secret is a non-empty value.** A variable, a `keys.env` value or a login-file field that is
  missing, empty or only whitespace counts as absent. The environment wins over `keys.env`.
- **keys.env.** Blank lines, `#` lines and lines without `=` are skipped; an optional `export `
  prefix, the spaces round name and value, and one pair of matching quotes round the value are
  stripped; a later line wins. It is not read when any group or other bit is set
  (`mode & 0o077`), when it is not a regular file, or when it cannot be opened. Of a keys.env it
  will not read for its mode, the kit takes the names alone and drops every value, so the seat a
  name belongs to says `chmod 600 <its path>` and no other seat is listed because of it.
- **A login file that cannot be used** (missing, unreadable, a folder, not JSON, not a JSON object,
  or a field of the wrong type) is a missing login: `needs`, with `make`. A file that holds the
  refused kind is refused as the table says. Either way the file is opened read-only and never
  copied, changed or quoted.
- **Version.** `<binary> --version` runs with a 5 s timeout, no shell and no stdin, in `env`; the
  version is the first `\d+(\.\d+)+` in its stdout, else its stderr. A timeout, a failure to start,
  a non-zero exit or no match gives version `?`, and the seat is still judged on its login.
- **No secret leaves.** A seat holds no secret value (specs 014 and 015 read the credential when
  they hand it on). No `need`, version, line of `rudnik seats` or error message carries a token,
  a key or a login file's content; a path and a variable's name may be shown.
- **A user table.** A `[vendors.<name>]` table that lacks `family` or `command` is listed (when its
  binary or key is here, as for any vendor) as `needs`, its `need` naming the missing keys; a value
  of the wrong type is named the same way. Nothing in a user table raises.

## Acceptance
- [x] `test_seats_are_found_from_the_clis_and_keys_a_box_has`, under the kit's home with fake
  `claude` and `codex` binaries that print a version:
  - with no token and no login file, both are `needs`, each `need` naming its `make` command;
  - with the token in a mode-600 `keys.env` and an `auth.json` holding both tokens, both are
    `ready`, with families `anthropic` and `openai` and the versions the fakes print;
  - with `DEEPSEEK_API_KEY` in the environment, `deepseek` is `ready`, `via` `key`, `metered`;
    with the `claude` binary removed its `need` names the claude CLI; `kimi` is never listed;
  - `deepseek` has `pinned` false and its `rudnik seats` line says `unpinned`; `claude` and `codex`
    have `pinned` true, and no shipped `models` value is `latest` or ends in `-latest`;
  - a `keys.env` of mode 644 holding the claude token is not read: `claude` is `needs` and its
    `need` says `chmod 600`; `kimi` and `deepseek` are not listed because of it;
  - a `[vendors.mine]` table in `config.toml` with a binary on PATH is listed as a seat; a
    `[vendors.bare]` table with no `family` and its binary on PATH is `needs`, naming `family`;
  - `rudnik seats` prints one line a seat, and no key or token appears in its output.
- [ ] `test_a_seat_is_judged_by_the_edges_not_by_a_traceback`, under the kit's home:
  - `found(env)` with an `env` whose `PATH` and `HOME` differ from the process's finds the fakes
    and files of `env` alone;
  - an empty `CLAUDE_CODE_OAUTH_TOKEN` in the environment and a whitespace `DEEPSEEK_API_KEY`
    count as absent; an environment token wins over a different one in `keys.env`;
  - a `keys.env` with comments, an `export ` line and a quoted value gives the bare value;
  - an `auth.json` that is not JSON, one that is a JSON list, and one that is a folder each leave
    `codex` `needs` with `codex login`;
  - a fake that sleeps past 5 s, one that exits 1 and one that prints no version each give version
    `?` and a seat judged on its login, and the walk takes under 20 s;
  - every planted token and key is absent from each seat's values and from `rudnik seats`.
- [ ] `test_a_login_the_kit_cannot_carry_is_refused_with_the_command_that_makes_the_one_it_can`:
  - a `~/.claude/.credentials.json` and no token: `claude` is `needs`, and its `need` says an
    interactive login is not used and names `claude setup-token` and `keys.env`;
  - an `auth.json` holding only an API key: `codex` is `needs`, and its `need` names `codex login`;
  - an `auth.json` with an access token and an empty refresh token is `needs` the same way: a
    copy made for a sandbox is no login to build on;
  - neither refused file was copied, changed or printed.
- [x] `just check` is green.

## Files
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- rudnik/seats.py
- rudnik/verbs/seats.py
- tests/test_seats.py

## Depends on
- 004-configuration-is-what-was-found-and-what-you-set
