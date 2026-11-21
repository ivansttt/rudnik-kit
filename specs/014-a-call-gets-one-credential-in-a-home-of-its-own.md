# A call gets one credential, in a home of its own

## Size: ~190 lines

## What
After this, a container holds the login of the one seat it runs, for the one call it runs, and
nothing of any other seat. Why this narrow: a builder runs with the network on and its prompts off.
If it leaks, it must be able to leak one seat's login, never the box's. One home shared by a
feature's seats breaks that: a login file written for Codex's build would still lie there when
Claude builds next, or when another vendor reviews.

`creds.box(tree, kind, homes, role, *, deps=None)` returns the `box(seat)` that `call.attempt`
takes (spec 007). `homes` is a folder of the feature (spec 019), or of a scratch run.

**How a credential reaches the process (this replaces spec 007's "it adds in that command").**
A credential value never stands in a command line (spec 012). So:
- `call.attempt` hands `wrap(cmd, env)` a dict holding the row's `env` as written, and after
  `wrap` returns, every entry of that same dict whose value no longer holds `{key}` is added to
  the environment the returned command starts with, over the short environment of spec 007.
  Without a box nothing changes: an entry holding `{key}` is still left out.
- The box's `wrap` fills `{key}` and adds its token variable **in that dict**, then calls the
  sandbox's `wrap` with it. With a runtime, the sandbox passes each name as `--env NAME` and the
  runtime's client, which `attempt` starts with that environment, hands the value over; the
  container's `HOME` stays `/home/rudnik`, by value, as now.
- With `sandbox = "none"`, `sandbox.wrapper`'s command gains `HOME=<home>` in its `env` prefix
  when a home is given (a path, never a secret), so the process's home is the call's home, never
  the user's. The credential values come through the process environment, as above.

**On entry**, for this seat and this call:
1. **A home of its own.** For `build`: `<homes>/build-<seat>`, kept from round to round, because
   the builder's session lives in it. For every other role: a new folder
   `<homes>/<role>-<seat>-<random>`. No two seats ever share a home, and no two roles do. A home
   is made mode 700. A `build-<seat>` that is a link, or not a folder, is removed as itself and
   made again empty.
2. **Swept first.** Every path any vendor table names as a login file (`login.path`, and
   `login.refused`, with `~` read as the home) is removed from the home before anything is
   written. A call that was killed cannot leave its login for the next one.
3. **One credential in**, by the seat's `login.kind` (spec 006):
   - `token` (Claude): the token as the one environment variable its CLI reads (`login.name`).
   - `key` (Kimi, DeepSeek): the key, filled into the table's environment.
   - `file` (Codex): the login file copied into the home, mode 600, with **no refresh token**, no
     API key, and `last_refresh` set to now, so the CLI inside does not try a renewal of its own.
     Two programs that both renew one login lock each other out; the host's own CLI stays the one
     renewer (spec 015).
4. It enters `sandbox.wrapper(tree, kind, home, deps)` (spec 012) and yields a `wrap` that puts
   that environment in the dict, as above, and returns the sandbox wrap's command.

**No link a container made is followed.** A builder's home outlives its container, so anything in
it may be a link the builder left, pointing anywhere. Every sweep, write and delete the host does
in a home walks from the home down by folder descriptors opened with `O_NOFOLLOW` (`dir_fd`), never
by path:
- a folder on the way to a login file that is a link, or not a folder, is removed as itself (the
  link, never what it names); a missing one is made, mode 700, when a file is to be written;
- a login file that is a link is unlinked as itself; the new file is created with
  `O_CREAT | O_EXCL | O_NOFOLLOW`, mode 600, in its folder's descriptor;
- a home deleted whole is deleted by a walk that removes links as links (`shutil.rmtree`'s
  descriptor walk).
Nothing outside the home is ever read, changed or removed by these steps.

**On exit**, however the call ended: first the wrapper's exit ends the container, so nothing
still reads the home. Then the login file is removed from it, and a home that is not the
builder's is deleted whole. What stays in a builder's home is its session and its caches, and
never a credential.

**When the container could not be ended** (the wrapper's exit raises, `sandbox.Cannot` or
anything else): the login files are still swept from the home, then the home, the builder's too,
is renamed to `<homes>/stuck-<its name>-<random>`. A stuck home is never mounted, swept into or
deleted by the kit again; it goes with the feature's folder. The next call of that seat and role
gets a new home (a builder starts with no session). Then the wrapper's exception is raised as it
was, with a note added when the sweep or the rename failed too.

Nothing is read from the user's home but that one seat's token, key or login file, and nothing of
another seat is written anywhere a container can see.

## Acceptance
- [x] `test_a_boxs_environment_reaches_the_process_and_never_its_command` (tests/test_call.py):
  a row `env` of `{A = "1", T = "{key}"}` and a box whose `wrap` sets `env["T"] = "sekrit-T"` and
  `env["Y"] = "2"` and returns the command unchanged: the fake's environment holds `A=1`,
  `T=sekrit-T` and `Y=2`, and no argument of what it ran holds `sekrit-T`; spec 007's tests pass
  unchanged.
- [x] `test_a_wrapped_command_carries_its_home_and_only_the_names_of_its_env`
  (tests/test_sandbox.py): with `sandbox = "none"` and a home, `wrapper(...)`'s command run with
  `env` holding `T=sekrit-T` writes the home as `$HOME` and `sekrit-T` as `$T`, and its words hold
  the home but not `sekrit-T`; with a fake runtime, the line holds `--env T`, `HOME=/home/rudnik`,
  and no word holding `sekrit-T`.
- [x] `test_a_call_gets_its_own_seats_credential_and_no_other`, under the kit's home holding a
  Claude token and a DeepSeek key in `keys.env` and a Codex `auth.json` with a refresh token, with
  no sandbox and fakes that copy their environment and their home's file list to the tree:
  - Claude's call saw the token variable, no file, and nothing of Codex or DeepSeek;
  - Codex's call saw an `auth.json` of mode 600 with the access token, an empty refresh token and
    no API key, and no variable of Claude or DeepSeek;
  - DeepSeek's call saw the base URL and the key, and its home held no file.
- [x] `test_a_seat_switch_leaves_no_login_behind`, one feature's `homes`, calls through
  `call.attempt` with the box:
  - Codex builds, then Claude builds: the two homes are different folders; during Claude's call
    no `auth.json` exists under `homes` at all; after it, Codex's home still holds the session
    file its fake wrote and holds no `auth.json`;
  - Codex then reviews: its home is a third folder, and it is gone when the call returns;
  - a Codex call ended by its timeout, and one whose fake is killed, each leave no `auth.json`;
  - an `auth.json` planted in Claude's build home, as a killed call would leave it, is gone before
    Claude's fake starts.
- [x] `test_a_link_left_in_a_builders_home_is_never_followed`, a folder `outside` beside `homes`
  holding `auth.json` and `keep`:
  - Codex's build home with `.codex` a link to `outside`: Codex's next build call sees a real
    `.codex/auth.json` of mode 600 in its home; after it, `outside` holds the same two files, byte
    for byte, and the home holds no `auth.json`;
  - with `.codex/auth.json` a link to `outside/auth.json`: the same, and `outside/auth.json` is
    unchanged;
  - `build-codex` itself a link to `outside`: the call runs in a new real folder, and `outside` is
    unchanged.
- [x] `test_a_container_that_would_not_end_leaves_a_stuck_home_and_no_login`, with
  `sandbox.wrapper` replaced by one whose exit raises `sandbox.Cannot`: Codex's build call raises
  that `Cannot`; `build-codex` no longer exists, one `stuck-build-codex-*` holds the session file
  and no `auth.json`; the next Codex build runs in a new, empty `build-codex`, and the stuck home
  is unchanged after it.
- [x] `just check` is green.

## Files
- rudnik/creds.py
- rudnik/call.py
- rudnik/sandbox.py
- tests/test_creds.py
- tests/test_call.py
- tests/test_sandbox.py

## Depends on
- 007-a-model-call-ends-in-one-of-seven-states
- 012-the-sandbox-is-a-container-that-sees-one-folder
