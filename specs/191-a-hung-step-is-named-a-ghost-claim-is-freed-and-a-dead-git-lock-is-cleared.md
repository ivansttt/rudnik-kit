# 191 — A hung sandbox step is named and killed, and a dead git lock is cleared

## What
20 Nov 2026: a sandboxed step (the gate's check, a feature's setup) that hangs is ended only by its hard timeout, which is 30 or 60 minutes (`sandbox._spawn`, `process.wait(timeout=...)`). A git that is killed mid-write leaves `.git/index.lock` in the feature's tree, and every later round fails on that lock.

Rewritten by the project session after its builds stopped. The work so far is the branch of this spec on GitHub, head 87d767ac. Start from it and reuse what holds: sandbox.py's poll loop, `HUNG_LINE`, `SILENT_SECONDS`, `PYTHONUNBUFFERED` and the two walks. The last stop named three defects, and each one is answered below:
1. `HUNG = 137` is in `gate.SIGNAL_CODES`, so the gate read it as a kill and never as a red. HUNG is now 256.
2. The `git grep` box also matched the specs that name the constant. It now greps `rudnik` and `tests` only.
3. With `sandbox = "none"`, `_spawn` killed the group only when its leader was still running, so a background git could outlive its step. `_spawn` now always ends the group.

After this:
- **Hung.** `sandbox._spawn` already appends the step's output to its log as it is printed. It stops using one long `process.wait` and polls instead. When the log's size has not changed for `SILENT_SECONDS = 600`, it does three things: it appends the line `rudnik: no output for 10 minutes, killed as hung` to the log, returns the new `sandbox.HUNG = 256`, and ends the process group (below). 256 can never be a real exit status (those are 0 to 255). It is not negative, not `TIMED_OUT`, not in `RUNTIME_FAILED` and not in `gate.SIGNAL_CODES` (129 to 159). Callers therefore stay as they are. `gate.check` reaches `gate.red`, and setup reaches `_appended_last_line`. Both read the log's tail, so the gate's red and the setup failure name `hung`. A hung gate is a red like any other, so the round cap (181) bounds it. So that a Python check's output reaches the log as it is printed, `run` sets `PYTHONUNBUFFERED=1` in the step's environment, over any value the caller passed.
- **The whole group ends with its step, on every path.** `_spawn` no longer reaps the leader before it kills the group. It polls the leader with `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)`, which reports an exit without reaping. Its `finally` then always runs `os.killpg(pid, SIGKILL)`, with ProcessLookupError suppressed. That covers a normal exit, a timeout and a hung step alike. While the leader is unreaped, its pid, and so the group id, cannot belong to anyone else. Only then does `process.wait()` reap the leader and give the exit code. After that, `_spawn` waits, at most `call.GRACE_SECONDS`, while `os.killpg(pid, 0)` still finds a member. This covers the `sandbox = "none"` path the stop named: a shell that starts `git ... &` and exits no longer leaves that git running. A container step is also ended by its name, as before.
- **Scope of hung.** The rule covers `sandbox.run` steps only. A model call (`call._run`) keeps its output in pipes until the call ends, and `call.py` keeps its own clock. Its `_end_group` already ends a group whose leader has exited.
- **Dead git lock, removed without following a link.** `build.round`, before `give(f)`, opens `f.tree / ".git"` with build.py's `OPEN_FOLDER` (`O_NOFOLLOW | O_DIRECTORY`) and runs `os.unlink("index.lock", dir_fd=...)`, closing the descriptor afterwards. In these cases nothing is removed and the round goes on: `.git` is missing, `.git` is a symlink or a plain file (the open fails), or there is no lock. `index.lock` itself is unlinked as a name, so a lock that is a symlink loses only the link. Ownership is the evidence that the lock is dead. Only this feature's steps write `f.tree`, and loop starts at most one step per feature. A step is a `sandbox.run`, or a model call through `call._run`. When a step ends, its whole process group has been killed, on the sandboxed path and on `sandbox = "none"` alike (above, and `call._end_group`). So a lock that is present when a round starts has no holder, and no step of the feature runs between the open and the unlink.
- **One line bar for rudnik/.** `tests/test_land_edges.py::test_a_remote_that_never_answers_is_a_wait` ends with a count of all of `rudnik/` against `RUDNIK_LINES_BEFORE_184`. `tests/test_module_budget.py` counts the same tree against `RUDNIK_LINES_BEFORE_143`, and every spec since 184 has raised both by the same number, so the 184 count holds nothing the 143 count does not. This spec deletes it: the constant, the comment lines above it, and the `grown` sum and its assertion at the walk's end. Nothing else in that file changes. Older specs that name the constant stay as they are, because they are history.
- **Ghost claims** are not part of this spec, although the slug names them. 173 (on main) already frees a claim that no beat names after five minutes, and 187 counts those frees.

## Acceptance
- [ ] Test first: add `test_a_step_whose_log_stops_growing_is_killed_as_hung` to `tests/test_sandbox_edges.py`, run with `sandbox = "none"` as the file's other walks are. Monkeypatch `sandbox.SILENT_SECONDS` to 1.
  - `sandbox.run` with `timeout=30` on a command that prints one line and then sleeps 30 s returns `sandbox.HUNG` within 10 s. That code is not in `gate.SIGNAL_CODES`, `gate.red(log, 0, code)` names `hung`, and no process of the command is left.
  - A command that prints a line every 0.3 s for 3 s returns 0.
  - A command `sh -c 'sleep 30 & echo $! > PIDFILE; echo started'` returns 0 within 10 s, and within 5 s after that the pid in PIDFILE no longer runs.
  - On the kit as it is, the first command runs to its timeout and returns 124.
- [ ] Test first: extend `test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository` in `tests/test_build.py`.
  - Once the tree has a `.git`, plant an empty `.git/index.lock` in it before a round. That round's commit still reaches the host's repository, and the lock is gone.
  - Then make a second tree in the walk whose `.git` is a symlink to a repository in `tmp_path` that holds an `index.lock`. A round there leaves that `index.lock` in place.
  - On the kit as it is, the first round fails on the lock.
- [ ] `git grep -n RUDNIK_LINES_BEFORE_184 -- rudnik tests` prints nothing, and `tests/test_land_edges.py` changes in no other line.
- [ ] Bounded growth: `rudnik/` ends no more than 28 lines above the origin/main it merges onto, counted as `tests/test_module_budget.py` counts it. `RUDNIK_LINES_BEFORE_143` there rises by 28 from the value main holds (10398 on 20 Nov 2026 at Land 206). Add the comment line `# owner, 20 Nov 2026, a hung step is named and a dead git lock is cleared (191): +28.` above it, after the ones already there. If main has moved the constant, add 28 to main's value. The `<= 20` cap stays.
- [ ] `tests/test_sandbox_edges.py`, `tests/test_build.py`, `tests/test_gate.py`, `tests/test_module_budget.py` and `tests/test_land_edges.py` pass.

## Files
- rudnik/sandbox.py
- rudnik/build.py
- tests/test_sandbox_edges.py
- tests/test_build.py
- tests/test_module_budget.py
- tests/test_land_edges.py

## Size
~23 lines in rudnik (sandbox ~18, build ~5), ~45 in the two walks, 2 in the budget test, -12 in test_land_edges.py

## Out of scope
Ghost claims (173, 187). A clock on model calls (call.py). gate.py's code classes, which stay as they are.

## Depends on
Nothing that is not on main.
