# An outage moves a call, and a bad answer never does

## Size: ~120 lines

## What
After this, the rest of the kit asks a role, not a vendor: `role.ask("review", prompt, ...)` picks
the seat, survives an outage and records who really answered. Why a bad answer stays: a fallback
that shops for a kinder reviewer is not a review. Why an answer is checked whole: an answer the kit
half understands, with the rest dropped, is how a named defect turns into a clean review.

`role.ask(role, prompt, *, cwd, authors=(), check=None, box=None, sessions=None, started=None,
record=None) -> role.Result`. A role that is not `build`, `review` or `plan` is a `ValueError`
before anything runs.

1. **Choose.** It reads the seats (`seats.table()`, spec 006), `quota.paused(now)` and
   `quota.readings(now)` (008, `left` as each reading's share) and the user's `[roles]`
   (`route.load_ranks()`), and asks `route.choices` (009). **Before every attempt but the
   first** it asks `route.choices` again with the pauses as they are now, and takes the first
   choice not yet tried in this ask (a re-ask of the same seat, rule 4, is not a move).
2. **Authors.** The ask keeps its own list, starting from `authors`; the caller's is never
   changed. For `build`, the family of every attempt that `started` was called for joins the
   list at once, whatever the attempt became, so the next builder must still leave the branch a
   reviewer of a family that wrote none of it. Other roles keep `authors` as given.
3. **Each attempt.** `started(choice)`, when given, is called first, before `call.attempt` and so
   before any door or process; an exception from it propagates and nothing runs. Then
   `call.attempt` (007) with `cwd`, `box`, the session (rule 9) and the role's clock: `build` and
   `plan` get the configuration's `limits.build.minutes` (spec 005), `review` gets ten minutes.
   Every attempt, a re-ask and one a door held included, is handed to `record` as one dictionary:
   `role`, `seat`, `model`, `family`, `state` (the call's own state), `seconds`.
4. **A checked answer.** `ok` with no `check` returns. With a `check`, the answer is found by
   scanning `text` left to right: at each `{` or `[` outside a value already read,
   `json.JSONDecoder().raw_decode` is tried with duplicate keys at any depth refused; a value it
   reads is skipped whole, and a `{` or `[` it cannot read is passed by one character. The
   objects read at `{` are the top-level objects (an object inside an array or inside another
   object is not one). None, two or more, or a duplicate key is a miss, with the fault `the answer
   holds <n> JSON objects; it must hold exactly one` (or names the duplicate key). One object goes
   to `check(object)`, which returns a list of faults, one string a line; an empty list passes and
   an exception from it propagates. The object is never repaired, trimmed or read in part.
   A miss or a fault is asked once more of the same seat (same session) with the prompt followed
   by a blank line, `Your answer was not accepted:` and the faults, one a line. **Misses count for
   the whole ask, not a seat**: if that re-ask ends in an outage and the ask moves (rule 5), the
   next seat gets the prompt with the faults, and the next miss anywhere in the ask is `failed`
   with its faults, one a line, as `why`. No seat is ever asked after a second miss.
5. **Outages move.** `quota`, `throttled` and `login` pause the seat with `quota.pause`: the
   result's `until` when it has one; for `login` the `said` given is the seat's `need` when it is
   not empty, else the result's `said`. `refused` and `timeout` move on without a pause.
6. **`failed` returns at once.** It never moves on, for any role.
7. **`build` moves on `quota`, `login` and `refused` only.** A throttled builder is paused like
   any throttle and returns `throttled`, its `until` the pause's end; a timed-out builder returns
   `timeout`. A branch half written by two models is worse than one that waits.
8. **None left.** When rule 1 finds no untried choice, `route.why_none` is asked with the ask's
   authors and the pauses as they are now. A code gives the state `wait`, with that `code`, its
   line as `why`, and `until` the earliest end among the pauses of the role's listed seats (None
   when none of them is paused). `why_none` returning None means every choice was tried and none
   is paused out of the way: the last attempt's result returns (`refused` or `timeout`), its
   `why` one line a tried seat, `<seat>: <state>`.
9. **Sessions.** `sessions`, when given, is a dictionary of seat to session id that the caller
   keeps. The chosen seat's id resumes its session (`(id, False)`); a seat with none gets a new
   `uuid4` id, stored in the dictionary before the attempt, and starts it (`(id, True)`).

`role.Result` is a frozen dataclass in `rudnik/role.py` (call.py is not changed): `call.Result`'s
fields (`state`, `text`, `said`, `seconds`, `rc`, `until`) of the attempt that ended the ask, and
`seat`, `model`, `family` of that attempt, `answer` (the checked object, else None), `code` and
`why` (empty strings unless set above). A `wait` with no attempt has empty `text`, `said`, `seat`,
`model` and `family`, `seconds` 0 and `rc` None.

## Acceptance
- [x] `test_an_outage_moves_the_call_to_the_next_seat_and_a_bad_answer_stays`, with the kit's
  models playing `claude`, `codex` and `third` (a `[vendors.third]` table of a family of its own,
  last in every list), all three seats ready:
  - `review` with authors `anthropic`: Codex answers quota words, so the result is the third
    seat's answer, Codex is paused, and `record` got two attempts, `quota` then `ok`; Claude was
    never called;
  - asked again at once, Codex is not called (its fake has no answer left and is not used);
  - Codex exits 1 with other words: the state is `failed` and the third seat is not called;
  - Codex refuses and the third seat times out: the state is `timeout`, its `why` names both
    seats, no seat is paused, and the caller's `authors` is unchanged;
  - with the third seat removed and Codex paused, `review` is `wait` with the code `paused` and
    Codex's pause end as `until`; with authors `anthropic` and `openai` it is `wait` with the
    code `no-reviewer`;
  - `build`: Claude throttled returns `throttled` with an `until`, Claude is paused and Codex is
    not called; Claude out of quota makes Codex build, `started` was called for both, Claude's
    before its process started, and Codex's prompt reached it although `anthropic` is now an
    author (the third seat still reviews); Claude refused with the third seat removed returns
    `refused` and Codex is not called, for Codex would leave no reviewer once Claude had written;
  - two `build` calls with one `sessions` dictionary: the second resumes the first's session;
  - every seat paused: `wait`, with an `until`, a `why` and the code `paused`.
- [x] `test_an_answer_is_checked_whole_asked_once_more_and_then_fails`, with a `check` that wants
  the key `findings` and names a fault for any other:
  - prose then `{"findings": []}` is `ok` after two calls, the second prompt holds the fault, and
    `answer` is the object; `record` got both calls and `started` was called twice;
  - each of these is a miss or a fault: two objects; an object with a second key; an object
    inside an array (`[{"findings": []}]`); a duplicate `findings` key; no object at all;
  - these pass: a `}` or `{` inside a JSON string, a nested object, a prose `{` that is not JSON
    before the object, and `see [1]` after it;
  - a miss twice is `failed` after exactly two calls, its `why` holds the fault, and no other
    seat was called;
  - a miss, then quota words on the re-ask: the next seat's prompt holds the fault, and its miss
    is `failed` with no third seat asked.
- [ ] `just check` is green.

## Files
- rudnik/role.py
- tests/test_role.py

## Depends on
- 007-a-model-call-ends-in-one-of-seven-states
- 008-a-spent-seat-is-paused-until-the-time-it-named
- 009-a-role-goes-to-the-best-usable-seat-of-another-family
