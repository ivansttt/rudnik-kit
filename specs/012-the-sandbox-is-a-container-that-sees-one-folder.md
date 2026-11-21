# The sandbox is a container that sees one folder

## Size: ~240 lines

## What
After this, every command the kit runs for a model or a project runs in a container that sees one
folder and nothing else of the box. Why: a builder runs with its permission prompts off, and a
project's check is code a model wrote. The container is the permission, so no push credential and
no real home ever enter it.

`sandbox.command(cmd, tree, kind, *, env=None, home=None, deps=None)` returns the runtime's command
line, from `conf.load()` (`machine.runtime`, `limits`, `image`). Four kinds:

| kind | network | the tree | cores and memory | used for |
|---|---|---|---|---|
| `build` | on | read-write | `limits.build` | the builder |
| `read` | on | read-only | `limits.build` | the reviewer, the planner, a seat's proof |
| `setup` | on | read-write | `limits.gate` | a project's dependency install; no credential, no home |
| `gate` | **none** | read-write | `limits.gate` | the project's check; no credential, no home |

- Every kind: `--rm`, every capability dropped, no new privileges, a process limit, `--memory`,
  `--cpus`, the tree at `/work` as the working folder, the user's own id inside (podman
  `--userns=keep-id`; docker `--user <uid>:<gid>`), and a name `rudnik-<kind>-<id>`, where `<id>`
  is fresh random hex, so two containers never share a name.
- **One rule for every folder it mounts.** The tree, `home` and `deps` are each resolved (links
  followed) before they are checked, and each is refused (`ValueError`, nothing run) when it is the
  user's home, `/`, or not inside `conf.state_dir()`. A link inside the state folder that points
  at the home is refused like the home itself. A `setup` or `gate` kind given a `home` is refused.
- `env` is the whole environment the container gets. Each of its variables is passed by name only
  (`--env NAME`), its value given to the runtime's client through the client's own environment, so
  no value of `env` is ever on a command line, where any process of the box can read it. The
  client's environment is `env` plus only what the runtime itself needs from the host (`PATH`,
  `HOME`, `XDG_RUNTIME_DIR`); none of those reaches the container unless `env` names it.
- `home`, when given, is mounted read-write as the container's home (spec 014 says whose).
- **`deps`**, when given, is a folder mounted at `/deps`: where what a project installs outlives
  the container that installed it. The container's environment gains the fixed, secret-free
  `RUDNIK_DEPS=/deps`, `VIRTUAL_ENV=/deps/venv`, `PIP_CACHE_DIR=/deps/pip`,
  `npm_config_cache=/deps/npm-cache`, `npm_config_prefix=/deps/npm` (these may be written
  `--env NAME=value`), and a `PATH` of `/deps/venv/bin:/deps/npm/bin:` followed by `env`'s `PATH`,
  or by `/usr/local/bin:/usr/bin:/bin` when `env` has none. So a `pip install` in a `setup`
  container is there for a `gate` container that has no network, and so is an `npm ci`, which
  writes into the tree. A `read` kind mounts `deps` read-only, like its tree: a reviewer never
  changes what the gate runs.
- Nothing else is mounted: not the real home, not an ssh agent, not a git credential.
- **A container is ended by its name.** Killing the runtime's client does not always end its
  container. One that lives on keeps writing to the tree and using its credential, beside the
  next attempt. So the kit ends a container by its name, and never by its client alone:
  `sandbox.end(name)` removes it by force (`rm --force`) and returns only when the runtime no
  longer lists the name, compared whole (a name filter of the runtime matches a part of a name, so
  `rudnik-gate-ab` must not wait on `rudnik-gate-abc`). A name it never knew is no error. One that
  is still listed after ten seconds raises `sandbox.Cannot`.
- `sandbox.run(cmd, tree, kind, *, timeout, log, env=None, home=None, deps=None)` runs it with
  output appended to `log`, and returns its exit. However `run` is left (the command ended, its
  `timeout` passed, it raised, or it was interrupted) it first kills the client's process group
  and waits for it, then calls `sandbox.end` of its name, in that order, so the client cannot
  create the container after it was ended. At `timeout` it returns 124. The runtime's own failure
  (exit 125 to 127 of the runtime) raises `sandbox.Cannot` with the log's last line.
- `sandbox.wrapper(tree, kind, home=None, deps=None)` is a context manager. It yields the
  `wrap(cmd, env)` that a call's box yields (spec 007); each command `wrap` gives carries a fresh
  name. Its exit calls `sandbox.end` on every name its `wrap` gave, however the block was left:
  the call answered, its clock ended it, it raised or it was interrupted. So when a model call
  returns, its container is gone. An exit that was raising still raises the same exception after
  the ends.
- `sandbox = "none"` in `config.toml` runs the command in the tree with no container, with the
  same environment rules (`env` only, the deps variables naming the folder itself: `RUDNIK_DEPS`
  is `deps`, `VIRTUAL_ENV` is `deps/venv`, and so on), and the same refusals of a tree, home or
  deps. Its exits are the command's own: 125 to 127 are returned, not raised. A timeout kills the
  command's process group and returns 124. `end` then has nothing to do. `init` never writes it.
  Each use prints one stderr line saying no sandbox is in use. It exists for tests and for a user
  who already runs the kit inside a throwaway machine.
- Not here: a container whose kit process was killed, and so ran no exit of its own, is ended by
  `sandbox.sweep()` and the owner label, in the spec 46-a-container-ends-with-what-started-it.

## Acceptance
- [ ] `test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits`, under the kit's home
  with a fake `podman` that records its arguments and its environment and exits 0, and limits of
  2 cores and 4 GB:
  - `gate` has `--network none`, the gate's memory and cores, and the tree at `/work`;
  - `build` has no `--network none`, has the given home as the container's home, and its only
    volumes are the tree, that home and the deps folder at `/deps`;
  - `read` mounts the tree and the deps folder read-only; `setup` has network; `setup` and `gate`
    given a home are refused;
  - with `deps`, the command carries `VIRTUAL_ENV=/deps/venv` and the npm variables, in `setup`
    and in `gate` alike, and its `PATH` starts `/deps/venv/bin:/deps/npm/bin:`;
  - with `env={"SEAT_TOKEN": "s3cret"}` the command names `SEAT_TOKEN`, `s3cret` is nowhere in
    the command, and the fake's recorded environment has it; a host variable not in `env` is
    nowhere in the command;
  - with `machine.runtime = "docker"` the command starts with `docker` and carries `--user`;
  - a tree, a home and a deps folder that are each `HOME` are refused, and so is each given as a
    link inside the state folder that points at `HOME`; nothing was run for any of them;
  - a fake that exits 125 raises `sandbox.Cannot`;
  - a fake that sleeps past a 1 s timeout returns 124, and an `rm --force` of the container's
    name was run after the fake's client was gone;
  - the command `wrap` gives inside a `wrapper` block carries a name; leaving the block ran
    `rm --force` of that name, after a clean end and after an exception alike (the exception
    still raised), and returned only once the fake no longer listed the name; a fake that lists
    it for ever raises `sandbox.Cannot`;
  - `end("rudnik-gate-ab")` with the fake listing only `rudnik-gate-abc` returns at once.
- [ ] `test_no_sandbox_runs_in_the_tree_and_says_so`: with `sandbox = "none"`, `run(["sh", "-c",
  "pwd > here; echo $RUDNIK_DEPS > deps"], tree, "gate", deps=d, ...)` writes the tree's path and
  the folder `d`, returns 0, and stderr has the one line; `run(["sh", "-c", "exit 126"], ...)`
  returns 126 and raises nothing.
- [ ] `just check` is green.

## Files
- rudnik/sandbox.py
- tests/test_sandbox.py

## Depends on
- 005-the-machine-is-detected-and-sets-the-limits
