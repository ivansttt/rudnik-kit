# `add` brings a project in

## Size: ~120 lines

## What
After this, `rudnik add <git url>` makes a repository a project the loop builds. Why a clone of the
kit's own: the user's checkout is theirs and the kit never touches it; the kit works only in its
state folder and speaks to the remote.

`rudnik add <url or path> [--yes]`:
1. The project's name is the URL's last part without `.git`. A name already added from another URL
   is refused.
2. It clones the remote to `conf.state_dir()/<project>/main`.
3. It reads `.rudnik.toml` at `origin/main`: `check` (the command that proves a branch; it runs
   with no network), `setup` (optional; it runs first, with the network, and installs what the
   check needs) and `from` (optional base image).
4. With no `.rudnik.toml`, it proposes one from the tree, and only what the default image can run
   (spec 013):
   - a `justfile` with a `check` recipe gives `just check`;
   - a `package.json` with a test script gives `npm test`, with the setup `npm ci` when a lock
     file is there and `npm install` when not;
   - a `pyproject.toml`, `pytest.ini` or `tests/` folder gives `python3 -m pytest -q`, with the
     setup `python3 -m pip install -e . pytest` when a `pyproject.toml` is there (the project
     itself, with the dependencies it declares; spec 57) and `python3 -m pip install pytest`
     otherwise, each with `-r requirements.txt` added when that file is there;
   - a `justfile` beside one of the two others keeps `just check` and takes that one's setup.

   A `Cargo.toml` or `go.mod` is refused with the two lines to write: `from`, naming an image that
   holds the toolchain, and `check`. With no sign at all, it is refused with the one line to write.
5. With no `specs/ORDER.md`, it proposes one holding `next 1`.
6. It prints the files it would add and asks `Commit these to main and push? [Y/n]`. On yes it
   writes them with `order.commit` (spec 016). With nothing to add it asks nothing.
7. A remote that refuses the push for a missing credential is refused with the two fixes: an ssh
   key that needs no passphrase, or a token in `tokens/<project>` under `conf.config_dir()`.

`rudnik/project.py` gives the rest of the kit: `projects()`; `main(project)`, the clone's path;
`settings(project)`, the `.rudnik.toml` at `origin/main` (never a branch's: a builder cannot change
the check that judges it); `fetch(project)`; and `env(project)`, git's environment. With a token
file of mode 600, `env` sends the token as a header for the remote's host only. The token is never
on a command line and never in a sandbox.

## Acceptance
- [x] `test_add_brings_a_project_in_and_proposes_its_check`, with the kit's remote holding a
  `justfile` with a `check` recipe:
  - `add <remote> --yes` makes the clone under the state folder; the remote's `main` gains
    `.rudnik.toml` with `check = "just check"` and `specs/ORDER.md` with `next 1`, in one commit;
  - `projects()` lists it and `settings` gives the check;
  - a second `add --yes` adds nothing and makes no commit;
  - a remote with a `package.json` test script and a lock file gets `npm test` with `npm ci`;
  - a remote with a `pyproject.toml` and a `requirements.txt` gets the pytest check and a setup
    that installs pytest and the requirements;
  - a remote with only a `Cargo.toml` is refused, and the lines name `from` and `check`; a remote
    with no sign is refused, and the line names `.rudnik.toml` and `check`;
  - with `n` on stdin nothing is pushed;
  - with a token file, `env` holds the header in git's configuration variables for that host, and
    the token is in no argument.
- [x] `just check` is green.

## Files
- rudnik/project.py
- rudnik/verbs/add.py
- tests/test_add.py

## Depends on
- 004-configuration-is-what-was-found-and-what-you-set
- 016-the-order-file-is-the-state-and-a-push-is-the-claim
