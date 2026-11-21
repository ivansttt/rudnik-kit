# 186 — Main moving under a gated feature costs a turn, and the third gate takes the landing lease

## What
20 Nov 2026: `moved` (loop.py) sends a gated feature back to a fresh gate each time main moves under it. On ten boxes landing all
day, one feature can starve with no bound. After this, a feature runs at most three gates and main cannot starve it. A feature
never lands on a main it did not gate.

Rewritten by the project session after 4 builds without a landing. The work so far is the branch of this spec on GitHub,
head 1d7bad20, and it passes `tests/test_land_edges.py`, `tests/test_waits.py`, `tests/test_module_budget.py` and
`tests/test_loop.py` there: start from it and reuse what holds. No build was turned back for the feature. The first was
turned back because main moved under the line-base lines every landing edits. The second was turned back because the spec told
the builder to raise `RUDNIK_LINES_BEFORE_184` in `tests/test_land_edges.py`, which is this spec's locked file. Spec 191 deletes
that count, so this spec touches no line base in its locked file. The third stopped on two faults in this spec, both mended
here. First, the spec classified a refused push by whether its porcelain named `refs/rudnik/landing`. An atomic push names every
ref it refused, including the ones refused only because the push failed as a whole. Now the refusal is classified by reading the
ref again (see the atomic push below). Second, the first walk had the second feature land right after `f` without a new gate,
on a main `f` had just moved. Now it answers `moved` and is gated again first.

**A move is a turn.** `loop.settle` of `("landing", "moved")` counts one `moved` turn through `stops.turn(f, "moved", why)`
(spec 185, which this spec waits for). `ledger.CAPS["moved"] = 3`. As 185 says for every later kind, only a changed spec
clears it. The turn that reaches 3 stops the feature as `moved`, a `ledger.STOPS` code. No new settings key.

**The landing ref.** `refs/rudnik/landing` on the remote always holds one parentless commit, which land.py writes with
`commit-tree` on main's tree. Its message is `lease <spec>` (a lease, taken by that spec) or `free`. Its committer time is when
it was written. A missing ref reads as free. Each `land.land` reads the ref before it builds a commit (`ls-remote`, then `fetch`
of that one ref) and keeps what it read as `seen`. `seen` is one of four things: absent, free, a lease, or the feature's own
`lease` (the value it holds in its status). A lease is stale once its committer time is `LEASE_HOURS = 3` old (a land.py
constant, not a settings key). Stale reads as free.

**Every landing push is atomic with the landing ref.** Today's push writes `commit:refs/heads/main` with
`--force-with-lease=refs/heads/main:<main>`. It becomes one `git push --atomic` that also writes a fresh `free` commit to
`refs/rudnik/landing`, with `--force-with-lease=refs/rudnik/landing:<seen>` (empty when absent). Git applies both refs or
neither. So a landing that read the ref free cannot change main after another feature took the lease: its whole push is
refused. That closes the window between the read and the push. The porcelain of a refused atomic push names every ref, the ones
refused only because the push failed as a whole included, so the porcelain does not say which lease failed. A refused push
therefore reads the landing ref again, the same way it read `seen`:
- If the ref now holds a live lease that is not `seen` and not the feature's own, the answer is the lease wait below. No turn is
  spent.
- Otherwise the refusal goes through today's handling unchanged: the `MOVED` words answer `moved`, and any other refusal is
  `wait - remote` and then `cannot-land` on its repeat. A pre-receive hook that rejects the push stays `cannot-land`.

The landing commit itself does not change: its first parent is the fetched main, so no landed commit is ever dropped from main.
The same push releases the holder's lease (its `seen` is its own lease) and clears a stale one (its `seen` is the stale value).

**The second move takes the lease, so the third gate is the last.** Say `land.land` is about to answer `moved` and the feature
already holds one `moved` turn. It first pushes a `lease <spec>` commit to `refs/rudnik/landing`, leased on `seen`, and keeps the
value in the status as `lease`. Then it answers `moved`. The settle counts turn 2 and sends the feature to its third gate. That
gate runs on a main no other landing can push to while the lease stands. If the take is refused, the ref is read again by the
same rule: if another feature's live lease now stands there, `land.land` answers the lease wait instead of `moved`, spends no
turn, and tries again on the next landing tick.

**Every other landing waits on the lease.** If `seen` is a lease that is not the feature's own and not stale, the answer is
`wait <until> remote the landing lease is held by <spec>`. Its until is the lease's committer time plus `LEASE_HOURS`, so 185's
`remote` clock (6 h) bounds the wait.

**The lease ends either way.**
- A `landed` releases the lease in the atomic push above.
- Before the holder answers `cannot-land`, `lost` or a third `moved`, it pushes a `free` commit leased on its own value, so it
  never frees another feature's lease. Then it drops `lease` from the status.
- Main can still move under the lease: something that is not a Rudnik landing pushes to it, or the lease went stale during a gate
  longer than `LEASE_HOURS` and was cleared. That move is the third `moved`. The holder frees the ref and the settle stops the
  feature as `moved`. It does not land and no fourth gate runs.
- Sometimes nobody releases a lease: a landing child died and settled as `cannot-check`, a box crashed, or someone stopped the
  feature by hand. The next landing that reads the lease stale clears it in its own atomic push, leased on the stale value. So
  one dead holder blocks landings for at most `LEASE_HOURS`.

## Acceptance
- [ ] Test first: extend `test_a_remote_that_never_answers_is_a_wait` in `tests/test_land_edges.py`. A second clone pushes to
      main twice under feature `f`. Each time `land.land(f)` answers `moved` and `loop.settle` counts it through 185's turns:
      `moved` 1, then 2. After the second, the remote's `refs/rudnik/landing` holds a commit whose message names `f`'s spec.
      A second feature `g`, gated on that same main, calls `land.land` and gets `wait <until> remote` naming `f`'s spec, and
      main stays where it was. The walk re-gates `f` once on the current main, faking the gate as the walk already does. `f`
      lands, and the remote's `refs/rudnik/landing` holds a `free` commit. `g`'s next `land.land` answers `moved`, because
      `f`'s landing moved main under it. That is `g`'s first `moved` turn, and it takes no lease. The walk re-gates `g` once on
      the new main, and `g` lands on its next `land.land`. On the kit as it is, no lease ref exists and `g` lands first.
- [ ] Test first: a new `test_a_move_under_the_lease_stops_and_a_lease_left_behind_goes_stale` in `tests/test_land_edges.py`.
      It covers four cases.
      - First, main is moved anyway under a feature holding the lease (pushed straight to the bare remote). The feature answers
        `moved`, the ref holds `free`, and `loop.settle` stops it as `moved` on its third turn: no fourth gate, no landing.
      - Second, the lease ref's commit is dated `LEASE_HOURS` + 1 h back. The next feature's `land.land` lands, and the ref holds
        `free`.
      - Third, a landing reads the ref free, then a second clone writes a `lease` commit to it before the push. That
        `land.land` answers `wait <until> remote`, main is unchanged, and no `moved` turn is counted.
      - Fourth, a landing reads the ref free, then a second clone pushes a new commit to main before the push (the ref stays
        free). That `land.land` answers `moved`, not a wait, and one `moved` turn is counted.
      On the kit as it is, the third move sends the feature back to `gated`.
- [ ] `ledger.CAPS["moved"] == 3` and `"moved" in ledger.STOPS`. 185's walk in `tests/test_waits.py` asserts that `ledger.CAPS`
      holds its five kinds. If it asserts that as an equality, it changes to a subset check (`<=`), the one line this spec
      changes there. No other assertion changes.
- [ ] Bounded growth: `rudnik/` ends no more than 30 lines above the origin/main it merges onto, counted as
      `tests/test_module_budget.py` counts it. `RUDNIK_LINES_BEFORE_143` there rises by 30 from the value main holds (10426
      on 20 Nov 2026 at Land 191). The comment line `# owner, 20 Nov 2026, main moving under a gated feature costs a turn and
      the third gate takes the landing lease (186): +30.` goes above it, after the ones there. If main has moved the constant,
      add 30 to main's value. The `<= 20` cap stays. The walks in `tests/test_land_edges.py` count no lines of `rudnik/`.
- [ ] `tests/test_land_edges.py`, `tests/test_waits.py`, `tests/test_module_budget.py` and the suites for `rudnik/loop.py` pass.

## Files
- rudnik/land.py
- rudnik/loop.py
- rudnik/ledger.py
- tests/test_land_edges.py
- tests/test_module_budget.py
- tests/test_waits.py

## Size
~29 lines in rudnik:
- land.py, about 25: the read of the landing ref and its stale check, the `free` and `lease` commits, the atomic push, the
  second read that classifies a refusal, the take, the release and the wait.
- loop.py, 2: the `moved` turn.
- ledger.py, 2: the cap and the stop code.

About 65 lines in the two walks, and 2 lines for the line base. The branch at 1d7bad20 measured +25 in rudnik/.

## Depends on
- 185-every-turn-is-counted-in-one-ledger-and-every-wait-has-a-clock
- 191-a-hung-step-is-named-a-ghost-claim-is-freed-and-a-dead-git-lock-is-cleared
