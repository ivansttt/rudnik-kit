# A model call ends in one of seven states

## Size: ~200 lines

## What
After this, one function runs one model on one seat and reports exactly how the call ended. There are seven states
rather than two because the difference matters: a rate limit read as "the reviewer found nothing" lets defects land, and a spent plan read
as a crash stops features that only had to wait. There is one function because it is the kit's one door. No
other code starts a model, so a rule checked here (a metered key's yes and its calls a day, spec
030; a login's end, spec 015) holds for the builder, the reviewer, the planner and `doctor` alike.

`call.attempt(seat, row, model, prompt, *, cwd, timeout, box=None, session=None, effort=None,
now=None)` returns a `Result` with `state`, `text` (stdout), `said` (stderr, a newline, and the last
2,000 characters of stdout), `seconds`, `rc` and `until`. `seat` is the seat's name (`"claude"`);
`row` is its vendor table as `seats.table()` gives it (spec 006); `now` is `time.time()` when not
given. Output is read as UTF-8; a byte that cannot be read is replaced, never raised.

The steps, in this order. A step that ends the attempt ends it there.
1. **The prompt's size.** A row with `prompt = "arg"` gets the prompt as the last argument; for
   such a row a prompt over 100 KiB (UTF-8) raises `ValueError` naming its size and the bound,
   before the door and before any box. Every other row gets the prompt on stdin, of any size.
2. **The door.** Each function of the list `call.before` is called with `(seat, now)`. The first
   that returns a `Result` ends the attempt with it, unchanged: no box is entered and no process
   starts. The list is empty here; later specs add to it and nothing else may skip it.
3. **The command**, built from the row: `command` with `{model}` filled in every word; then, when
   `effort` is given and the row has an `effort` list, that list with `{effort}` filled; then, when
   `session` is given as `(id, first)` and the row has a `session` table, its `start` (when
   `first`) or `resume` list with `{id}` filled; then the prompt, for an `arg` row. A row with no
   `effort` or no `session` ignores the one given.
4. **A short environment.** The process gets `PATH`, `HOME` and `LANG` from the host (each only
   when set there), and the row's `env` entries, and nothing else of the host's environment. A key
   another seat reads never rides along. A row value that holds `{key}` is the box's to fill
   (spec 014): it never reaches a process unfilled, so without a box that entry is left out.
5. **The box.** `box(seat)`, when given, is a context manager entered here. It yields
   `wrap(cmd, env)`; `wrap` gets the command of step 3 and the row's `env` as written (`{key}`
   still in it) and returns the command to run in its place: the sandbox's (spec 012), holding
   the seat's one credential (spec 014). What the box adds to the environment it adds in that
   command. Its exit runs however the call ends: an answer, the clock, a command that cannot
   start, an exception (one `wrap` raises too), an interrupt. `attempt` returns or raises only
   after that exit has run. An exit that raises is raised: a call that could not be ended has no
   state.
6. **The process** starts in `cwd`, in a process group of its own. The prompt is written to its
   stdin, which is then closed; a process that exits without reading it is not an error. A
   command that cannot start (any `OSError` from starting it: no such binary, not executable, no
   such `cwd`) ends `failed` with `rc` None and the `said` set out under "No secret is written".
7. **Its end.** At `timeout` seconds from the start the whole group gets TERM, then KILL five
   seconds later. However the process ends (its own exit, the clock, an exception or an
   interrupt while `attempt` waits), its whole group is ended the same way before `attempt`
   returns or raises, so a child it left running in the background never outlives the call, and
   its open pipe never holds `attempt` past the leader's exit. An exception or interrupt is raised
   again after that. That ends the processes on the host; the box's exit ends the rest (spec 012).
   So a `Result` also says that nothing of the call still runs.

The states, decided in this order:
1. `timeout`: the clock ended it.
2. `ok`: exit 0 and an answer that is not empty (not blank). The vendor's words are **not** read
   in an answer that succeeded: a reviewer's own sentence about a "usage limit" once paused a
   whole vendor.
3. Otherwise `said` is matched (`re.search`) against the row's four expressions (spec 006 names
   them), in this order: `quota` gives `quota`, `throttle` gives `throttled`, `logged_out` gives
   `login`, `refused` gives `refused`. Quota comes first because a spent plan often also says
   "rate limit". A row that lacks an expression never matches it.
4. `failed`: anything else, exit 0 with an empty answer, and a command that cannot start.

The other fields: `rc` is the process's exit code, None when it did not exit by itself (the
clock, a command that cannot start, a door's result). `seconds` is the time from the start to the
end, 0 for a door's result. `until` is set for `quota` and `throttled` alone: `now` plus
`quota.reset_in(said, now)` (spec 008) when the words name a reset, else None. A door's result keeps
its own `until`.

**The Claude words.** The shipped `[claude]` table (in
`rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml`, the one fragment that may hold it, since
a vendor named in two fragments is refused) is widened by this spec so it reads the words Claude
Code prints today. Each expression keeps every alternative it holds and gains these:
- `quota`: `session limit`, `weekly limit` and `hit your (usage |session |weekly )?limit` (Claude says
  "You've hit your session limit · resets 7pm (UTC)" when a plan's window is spent);
- `logged_out`: `not logged in` and `please log ?in`;
- `refused`: `unknown model`, `invalid model` and `model .{0,40}not found` (a model id the account
  cannot use is refused, not a crash).
None of the new words matches "rate limit" or another vendor's words, and no other key of any table
changes; spec 006's tests stay as they are and stay green.

**No secret is written.** `attempt` writes no log and no file. Two kinds of words reach a caller, and each has one rule:
- **What the process printed** goes through untouched. `text` is its stdout and `said` its stderr plus the
  stdout tail, exactly as printed (decoded as above). `attempt` does not search them for the
  prompt, a key or the command, and cuts nothing out of them. If a model repeats its prompt, that
  repetition is in `text`. Keeping a key out of what a sandbox prints is the job of specs 012 and 014,
  not this one.
- **What `attempt` composes itself** is only two things. The first is the `said` of a command that cannot start:
  exactly the first word of the command that was run (after the box's `wrap`, when there is one), `: `, and
  `os.strerror` of the error (e.g. `nosuch-binary: No such file or directory`). The second is the
  `ValueError` of step 1, which holds the two sizes. No other word of the command line, no word of
  the prompt and no value of the environment (the host's or the row's) is in either.
- **No exception `attempt` raises carries the command or the prompt.** An error from starting or waiting on the
  process (whose own message names the command, as `OSError` and `subprocess.TimeoutExpired` do) is never
  raised; it becomes the state above. What `attempt` raises again (an interrupt, an exception from
  `wrap` or from the box's exit) is the caller's or the box's own, raised as it was.

## Acceptance
- [x] `test_a_call_ends_in_one_of_seven_states_by_its_exit_and_its_words`, with the kit's model
  playing `claude` under the shipped `claude` table:
  - an answer `fine` with exit 0 is `ok`, its `text` is `fine` and its `rc` 0;
  - exit 0 with an answer that quotes "usage limit reached, resets 7pm" is still `ok`;
  - exit 1 saying "You've hit your session limit · resets 7pm (UTC)" is `quota`, with `until` the
    next 19:00 UTC after a fixed `now`;
  - exit 1 saying "rate limit" is `throttled`; "not logged in" is `login`; "unknown model" is
    `refused`; exit 1 with other words is `failed`; exit 0 with no output is `failed`;
  - an answer that sleeps past a 1 s timeout is `timeout` with `rc` None, and no process of it is
    left running;
  - an answer that starts `sleep 30 &` in the background and prints `fine` is `ok` well within its
    timeout, and that `sleep` is no longer running when `attempt` returns;
  - a row whose binary does not exist is `failed` with `rc` None;
  - the prompt the fake received is the prompt given, and its arguments hold the model id;
  - with `session=("abc", True)` the arguments hold `--session-id abc`, and with `("abc", False)`
    they hold `--resume abc`.
- [x] `test_nothing_starts_past_the_door_and_the_host_environment_stays_outside`:
  - with a function in `call.before` that returns a `quota` result with an `until`, `attempt`
    returns that result and neither the fake nor the box was entered; with the function removed
    the fake is called;
  - with `OTHER_KEY=secret` in the host's environment, the fake's environment does not hold it;
    a row `env` of `{A = "1", T = "{key}"}` gives the fake `A=1` and no `T` when there is no box;
  - a row with `prompt = "arg"` gets the prompt as its last argument, and a prompt over 100 KiB
    raises `ValueError` with the fake and the door not called, its message holding neither the
    prompt nor the command;
  - a `box` whose `wrap` puts `env X=1` in front shows in what the fake ran under; the box's
    exit ran after an `ok`, after a timeout, after a binary that does not exist, and after a
    `wrap` that raises, each time before `attempt` returned or raised; a box whose exit raises
    makes `attempt` raise it.
- [ ] `test_attempt_composes_no_secret_and_scrubs_nothing_the_process_printed`:
  - a `box` whose `wrap` returns `["/nonexistent/sandbox", "--key", "sekrit-K", *cmd]`, with the
    prompt `sekrit-P` and `KEY=sekrit-E` in the host's environment: the result is `failed`, `rc`
    None, its `said` is exactly `/nonexistent/sandbox: ` followed by the system's reason, and no
    field of the result (nor its `repr`) holds `sekrit-K`, `sekrit-P` or `sekrit-E`;
  - a fake that prints its prompt `sekrit-P` back with exit 0 is `ok` with `text` holding
    `sekrit-P` unchanged: nothing the process printed is cut.
- [ ] `just check` is green.

## Files
- rudnik/call.py
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- tests/test_call.py

## Depends on
- 006-seats-are-found-not-listed
- 008-a-spent-seat-is-paused-until-the-time-it-named
