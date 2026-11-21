# The lock plug-in writes a spec's tests first

## Size: ~280 lines
Bounded growth: the core does not change; the plug-in package is at most 330 lines with spec 99's part.

## What
After this, a project with the lock plug-in has each spec's tests written first, by a session of their own, proved to fail on the
code as it is, and locked on the remote before any box may build the spec; the build then starts from the locked tests. A
builder that writes its own tests can write tests that pass whatever it built. Ported from the private kit's acceptance lock.
Its proven rules: the tests come from a session that is never the builder's; at most two tests a spec, each a walk (owner,
10 Nov 2026: "clean functional tests and few of them"; one test a box had made 160 tests for 60 specs); every locked test must
fail on main with its files laid over it, and code, not a model, decides that; a check that could not run is a wait, never a
refusal (10 Nov 2026: an empty tests commit waited five hours); the third refusal stops the spec as not testable as written;
a lock is valid only while the spec's text is the one it was written for.

- **The package.** `plugins/lock/`, laid out as spec 90 says: distribution `rudnik-lock`, entry points `lock` in the groups
  `rudnik.holds`, `rudnik.starts` (spec 97), `rudnik.ticks` and `rudnik.verbs`. Its own state is
  `<state folder>/<project>/lock/<spec>/`.
- **Which specs.** A spec whose `## Files` names at least one test path (`build._is_test`); any other spec is never held.
- **The lock** is the ref `refs/rudnik/lock/<spec>` on the project's remote: one commit on a main, message `Lock <spec>` with the
  trailers `Spec-Sha256: <sha256 of specs/<spec>.md at that main>` and one `Locked: <path>` a test file. It is valid while its
  `Spec-Sha256` equals the hash of the spec's text at origin/main.
- **Hold and start.** `hold` answers `its tests are not locked yet` for such a spec with no valid lock, and the refusal line
  below after three refusals; `start` answers the lock's ref when it is valid, else None.
- **Writing the lock (the tick).** On each tick a box locks at most one spec: the first ready spec in the order that is held for
  want of a lock and whose `## Depends on` have all landed. It takes the spec by pushing `refs/rudnik/locking/<spec>` (an
  empty-tree commit, JSON `box`, `started`) with `--force-with-lease=<ref>:`; one older than an hour is taken over by a push
  leased on its old value. The commit it pushed is its claim, and every later push of this tick is leased on the claim (below).
  Then:
  1. A host clone of origin/main into `tree/`, made before the session; the host runs no git in it after.
  2. One `role.ask("build", ...)` in that tree, its box `creds.box(tree, "build", <state>/homes, "lock")`. The prompt holds the
     spec's text and says: write only this spec's tests, at most two, each a top-level `def test_...` function with no
     parametrize and no test class, each a walk through the code path the spec changes, at the test paths its `## Files` names;
     write no other file; each must fail on the code as it is. After a refusal it also holds the refusal's line. A result whose
     `state` is not `ok` (`wait`, `quota`, `throttled`, `login`, `timeout`, `failed` or any other) is a wait: nothing is copied,
     checked or counted.
  3. The regular files in `tree/` at test paths that the spec's `## Files` names (globs as `spec.files` gives them; no symlink;
     at most 256 KiB each) are copied, as bytes, into a second clone at the same main and committed there as the lock.
  4. The proof is per test, by code, in this order; the first refusal or wait ends it:
     - **The tests are read, not run.** Each copied file is parsed with Python's `ast`; its tests are its top-level functions
       (`def` or `async def`) whose name starts with `test`, each the node `<path>::<name>`. No file copied is a refusal,
       `no test was written`; a file that does not parse or holds no such function is a refusal, `<path>: no test function in it`;
       a top-level class whose name starts with `Test` is a refusal, `<path>: a test class; write each test as a top-level
       function`; a test with a decorator whose name ends in `parametrize` is a refusal, `<node>: a parametrized test is many
       tests`; more than two tests in all the files is a refusal, `<n> tests; at most two`.
     - **The check runs the path alone.** For each copied path, a probe commit on main in the second clone (never pushed) that
       adds only that path, holding `def test_rudnik_lock_probe():\n    pass\n`, is checked with
       `gate.check(project, repo, <probe>, <main>, <state>/lock/<spec>/, only=(path,))` (spec 93), so the project's check runs
       that path alone (`RUDNIK_ONLY`, which the core's check honours). It must answer `green`: a check that cannot run that
       path alone, or refuses it as the core's check refuses `tests/real`, reads red on any content, and its red would prove
       nothing. A line starting `red` that is not `red out of time` is a refusal, `<path>: the check does not run this path
       alone`.
     - **Each test is red alone.** For each test, `gate.check(project, repo, <lock commit>, <main>, <state>/lock/<spec>/,
       only=(node,))`, so the check runs that one test and nothing else. Every node must answer a line starting `red` that is
       not `red out of time`. Any node answering `green` is a refusal, `<node>: the test passes on the code as it is`; so a file
       with one passing and one failing test is refused for the passing one.
     - `cannot ...` or `red out of time ...` from any probe or node is a wait. A red of the whole project, or of a whole file,
       is never read as a test's failure: only a check that ran the one node alone, on a path the probe proved it runs alone,
       counts.
  5. Not refused and not waiting: one `git push --atomic` with `--force-with-lease=refs/rudnik/locking/<spec>:<claim>` and
     `--force-with-lease=refs/rudnik/lock/<spec>:<its old value or empty>` both publishes the lock to its ref (so a stale lock is
     replaced) and deletes the locking ref. A wait or a refusal deletes the locking ref with a push leased on the claim alone.
  6. A push whose claim lease is rejected (the claim was taken over) changes nothing on the remote: the tick drops its work,
     counts no refusal, and the box that holds the claim now goes on. A refusal is counted only after its delete went through.
- **Refusals** are counted in the spec's state folder, with the last line. The third makes the hold read
  `lock refused three times: <last line>; rudnik lock <project>/<spec> --again`, and the spec is not locked again until then.
  A wait counts nothing and leaves the count as it was.
- `rudnik lock` prints each project's specs that the lock holds or has locked, one line each: `<project> <spec> locked`,
  `waiting` or `refused <n>: <line>`. `rudnik lock <spec> --again` (or `<project>/<spec>`) names its spec as
  `rudnik.verbs.retry.named` does: a spec two projects hold is refused with both `<project>/<spec>` forms, and one no project
  holds is refused. Otherwise it clears that project's refusals for that spec and exits 0.

## Acceptance
- [x] Test first: `tests/test_lock.py::test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them`, the
  plug-in installed with `kit.plugin("lock", ...)`, the kit's scripted model as the writer and the test kit's remote. The walk
  checks that: a ready spec with a test path in `## Files` is held and not taken; one tick writes the lock, whose ref holds only
  that test file and the spec's hash, whose probe ran the check with `RUDNIK_ONLY` naming that path alone, and whose proof ran
  the check with `RUDNIK_ONLY` naming that file's one test node alone; the next tick takes the spec and its status `base` is the
  lock's commit; a writer whose file holds one test that passes on main and one that fails is refused naming the passing node;
  a writer whose test sits at a path the project's check exits 1 for without running it is refused with
  `<path>: the check does not run this path alone`; a writer of three tests is refused with `3 tests; at most two`; the third
  refusal leaves the hold's refusal line until `rudnik lock <project>/<spec> --again`; a writer whose `role.ask` answers `wait`
  counts no refusal and leaves no locking ref; a tick whose locking ref was taken over before it publishes leaves the lock ref
  and the new claim as they were and counts nothing; a change to the spec's text on main makes the old lock invalid and the spec
  held again; a spec with no test path is never held. On the code as it is the walk fails.
- [x] `just check` is green.

16 Nov 2026: the three builds that reached the ceiling were stopped by main's own red tests (test_loop's walk over 60 s, test_privacy, test_rehearse under the gate's load), fixed on main at c9d6ac4. The spec's work stands as written.

## Files
- plugins/lock/pyproject.toml
- plugins/lock/rudnik_lock/__init__.py
- tests/test_lock.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
- 93-a-plug-in-checks-any-commit-as-the-gate-does
- 97-a-plug-in-holds-a-ready-spec-and-names-its-start
