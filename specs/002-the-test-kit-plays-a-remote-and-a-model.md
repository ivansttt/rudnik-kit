# The test kit plays a remote and a model

## Size: ~70 lines

## What
After this, a test gets a scratch home, a bare remote and a scripted model CLI in one line each. So
every later test walks real git and a real subprocess, with no network, no container and no account.
Why now: every spec after this one names at most two tests, and each must be a whole walk.

`tests/kit.py` gives three helpers:
- `home(tmp)` returns an environment: `HOME`, `RUDNIK_CONFIG` and `RUDNIK_STATE` under `tmp`; `PATH`
  with `tmp/bin` first; a git author and committer; `GIT_CONFIG_GLOBAL=/dev/null`;
  `GIT_TERMINAL_PROMPT=0`. No test reads or writes the real home.
- `remote(tmp, files)` makes a bare repository whose `main` holds `files` (a dict of path to text)
  in one commit, and returns its path. `clone(remote, to, env)` clones it.
- `model(tmp, name, *answers)` installs an executable `tmp/bin/<name>`. Each call takes the next
  answer: a shell script that runs in the call's working folder with the prompt on stdin, and whose
  output and exit are the CLI's. So an answer can print findings, edit and commit files, or exit 1
  with a vendor's words. The call's prompt and arguments are kept as `tmp/calls/<name>/<n>.prompt`
  and `<n>.argv`. A call past the last answer exits 97 and says `kit: no answer left`.

## Acceptance
- [x] `test_the_kit_gives_a_home_a_remote_and_a_model_that_answers_in_order`:
  - under `home(tmp)`, a clone of `remote(tmp, {"a.txt": "one\n"})` holds `a.txt`, and a commit
    pushed from it is on the remote's `main`;
  - `model(tmp, "claude", "cat; echo first", "echo words >&2; exit 1")` called twice with a prompt
    on stdin prints the prompt and `first` with exit 0, then `words` on stderr with exit 1;
  - both prompts and argument lists are in `tmp/calls/claude/`;
  - a third call exits 97;
  - nothing under the real `HOME` changed (the helper's paths are all under `tmp`).
- [x] `just check` is green.

## Files
- tests/kit.py
- tests/test_kit.py

## Depends on
- 001-a-package-that-installs-and-names-its-verbs
