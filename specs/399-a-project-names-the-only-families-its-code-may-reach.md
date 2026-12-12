# 399 — a project names the only families its code may reach

## What
Some code is held under an agreement that names where it may go: "this vendor and no other outside service". The kit
cannot keep such a promise today. A role's call goes to the first usable seat of its ranked list and, on an outage, down the
list, whichever project's code it carries; nothing a project can write says "only these".

A project says it where it already says how it is proved, in `.rudnik.toml` on its remote's main:
`families = ["anthropic", "local"]`. A family is whose model a seat runs (`family` in the vendor tables; the local seat's
is `local`). Unset, every call goes as today, byte for byte.

- One reader, `project.families(name)`: the list as a frozenset, None when the key is unset. A value that is not a list
  of one or more non-empty strings refuses, in `project.settings`'s own words:
  `<project>: .rudnik.toml at origin/main: families is not a list of family names`. It reads origin/main, never a branch,
  so a builder cannot widen it.
- `role.ask` takes `only: frozenset[str] | None = None`. With a set, the seats it routes over are the box's seats whose
  family is in the set, and nothing else in the ask changes: ranks, pauses, the move on an outage, the reviewer rule and the
  waits all see only those seats. So a call never starts on a seat outside the list, never moves to one, and never waits
  for one. `role.seats_here` takes the same `only` and narrows the same way.
- Every call that carries a project's code passes its project's list: the build round (`rudnik/build.py`), the review and
  its verifier (`rudnik/review.py`), the plan (`rudnik/plan.py`) and the lock's writer and freeze (`plugins/lock`).
- The spec's pre-build read (`review.read`, spec 264) predicts its builder from `role.seats_here(only=<the list>)`, not
  from every seat of the box, and passes the list to its ask. So the predicted builder is the one the round will reach. The
  reader is then of a family other than the build that follows, inside the list: with Claude, Codex and local on the box and
  `families = ["openai", "local"]`, the predicted builder is Codex and Codex never reads the spec of its own build.
- The rule that a branch lands only when another family reviews it stands inside the list. Routing sees only the listed
  seats, so a builder is started only when the list leaves a reviewer of another family. A list that leaves the box one
  family holds the project as a box with one family is held today (`wait`, code `one-family`). The line then starts
  `<project>: .rudnik.toml allows only <families, sorted, comma and space between>: ` before today's words (the caller
  that holds the project and passed the list adds it), so the owner sees it is the list that holds the work and not a
  missing login. A list of one outside family and `local` builds and lands.

The gate, the analysers and the alerts send no code to a model and do not change. What a seat's own vendor does with a
call, and which hosts a sandbox reaches (`hosts`), are as today: a seat outside the list is never started, so its hosts
are never opened for this project.

## Acceptance
- [x] Test first: the existing walk `tests/test_role.py::test_an_outage_moves_the_call_to_the_next_seat_and_a_bad_answer_stays`
  goes on, with its seats claude (anthropic), codex (openai) and third (third). Its first review ask (authors
  `("anthropic",)`, codex answering an outage) is asked again on fresh state with `only=frozenset({"anthropic", "openai"})`:
  it ends as `wait` and makes no call to third, where the same ask without `only` moves to third. And the walk's asks with
  `only=frozenset({"anthropic", "openai", "third"})` give the walk's answers of today. It fails at the base (`ask` takes no
  `only`), then passes.
- [x] Test first: the existing walk `tests/test_build.py::test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository`
  goes on. After its last step the remote's `.rudnik.toml` gains `families = ["openai"]` on main, the box still holding
  claude as its only builder: the next round answers a `wait` whose words hold `one-family` and
  `.rudnik.toml allows only openai: `, and the claude fake records no new call. With `families = "openai"` (no list) the
  round refuses with `families is not a list of family names`. It fails at the base (the round calls claude), then passes.
- [x] tests/test_role.py, tests/test_build.py, tests/test_review.py, tests/test_plan.py and tests/test_route.py pass.

## Inputs
- what: the role's ask and the seats it routes over; the pre-build read's predicted builder; a project's settings on main;
  each caller that carries a project's code
- from: rudnik/role.py, rudnik/route.py, rudnik/project.py, rudnik/build.py, rudnik/review.py, rudnik/plan.py,
  plugins/lock/rudnik_lock/__init__.py, plugins/lock/rudnik_lock/freeze.py, tests/test_role.py, tests/test_build.py

## Files
- rudnik/role.py
- rudnik/project.py
- rudnik/build.py
- rudnik/review.py
- rudnik/plan.py
- plugins/lock/rudnik_lock/__init__.py
- plugins/lock/rudnik_lock/freeze.py
- tests/test_role.py
- tests/test_build.py
- tests/grants/399-a-project-names-the-only-families-its-code-may-reach.txt

## Depends on
- 398-a-builder-is-told-its-clock

## Size
~40 lines of code, ~30 of test.

## Out of scope
A list by seat or by model (families only). A list in config.toml for a box. `rudnik doctor`, `rudnik seats` and the board
saying a project's list. Fault specs written to the project `[faults] project` names. README's lines (the release's
changelog names the key).
