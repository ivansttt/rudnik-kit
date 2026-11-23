# A builder's dispute of a locked test is heard once by another family before it costs a stop

## What
The lock plug-in (spec 98) has a spec's tests written by a session of their own and frozen before the build; its freeze
(spec 121) sends back a branch that changes one, and its `mended` (spec 183) asks the builder once to put it back. A builder
that finds a locked test wrong has one way out: `.rudnik/BLOCKED`, which goes to the planner's mend (spec 229) and then to
the user. Most such claims are a builder that misread the spec, and each costs the user a stop. This spec has the claim heard
once, inside the lock's own round hook (`mended`, which `build.round` calls after the build's take): a family that did not
build reads the claim, the locked test paths and the spec, and answers `keep` or `lift`. `keep` is the builder's ruling
(`stops.rule`) and the BLOCKED is set aside (`build._blocked`, which moves it aside as the round does), so the round goes on
and no planner or user is asked. `lift`, no answer (any state but `ok`), or a hearing call that raises (an `Exception` out of
`role.ask`, read as the state `error` with the exception's text as its why) leaves the BLOCKED where it is, and the round goes
to the mend as today: a hearing never aborts `build.round`.
A feature is heard once (`status["heard"]`, written for every outcome, `error` too): a second BLOCKED goes to the mend unheard.

It needs no opt-in beyond the plug-in: only a spec with a lock on the remote is heard, and only on a BLOCKED.

1. plugins/lock/rudnik_lock/freeze.py.
   - Imports: `from rudnik import build, creds, feature, project, role` and `from rudnik.stops import rule`.
   - Constants directly after `MERGE_ERROR`:
```python
HEARING = """The builder of the spec below may never change the tests locked for it ({paths}), and it says one is wrong:
{claim}
Read the spec, those tests and the repository. Answer {{"verdict": "keep", "why": "<one line>"}} when the test holds the
spec, or {{"verdict": "lift", "why": "<one line>"}} when it asks for what the spec does not.

The spec:
{spec}"""
KEPT = "A hearing of another family kept the locked test you disputed; make it pass: "
```
   - In `mended`, directly before its `return`: `_hear(f, authors)`. Nothing else in `mended` changes.
   - Two functions directly after `mended`:
```python
def _hear(f: feature.Feature, authors: tuple[str, ...]) -> None:
    """A builder's BLOCKED of a locked spec heard once by a family that did not build it (spec 270): `keep` rules its why
    and sets the BLOCKED aside, so the round goes on; `lift`, no answer or a call that raises leaves the BLOCKED to the
    planner's mend."""
    claim = feature.handed(f, build.BLOCKED, build.BLOCKED_CAP_BYTES)
    lock = _fetched_lock(f.project, f.spec, f.repo) if claim else None
    paths = _out(f.project, f.repo, "log", "-1", TRAILERS, lock) if lock else None
    if not paths or "heard" in f.status:
        return
    text = project.show(f.project, f"specs/{f.spec}.md") or ""
    told = claim.decode("utf-8", errors="replace").strip() if claim else ""
    asked = HEARING.format(paths=" ".join(paths.split()), claim=told, spec=text)
    box = creds.box(f.tree, "read", f.homes, "review")
    try:
        got = role.ask("review", asked, cwd=f.tree, authors=authors, check=_two, box=box)
    except Exception as err:  # noqa: BLE001 - a hearing that raises is no answer: the BLOCKED goes to the mend
        got = role.Result("error", why=str(err))
    said = (got.answer or {}) if got.state == "ok" else {}
    verdict = str(said.get("verdict", got.state))
    why = " ".join(str(said.get("why", got.why)).split())
    with f.hold() as status:
        status["heard"] = f"{verdict}: {why}"
        if verdict == "keep":
            rule(status, KEPT + why)
    if verdict == "keep":
        _ = build._blocked(f)  # pyright: ignore[reportPrivateUsage]


def _two(answer: object) -> list[str]:
    """A hearing's answer: exactly a verdict, keep or lift, and its why."""
    fields = answer if isinstance(answer, dict) else {}
    if set(fields) == {"verdict", "why"} and fields["verdict"] in ("keep", "lift"):
        return [] if isinstance(fields["why"], str) else ["why is not a string"]
    return [
        'answer {"verdict": "keep" or "lift", "why": "<one line>"} and nothing else'
    ]
```
2. No rudnik/ file changes (plug-ins are outside the rudnik/ line budget).

An earlier draft, the same but without the `try` around `role.ask`, was checked on a copy of main: tests/test_lock_freeze.py,
tests/test_lock.py and tests/test_build.py passed, and `just check` passed. The `try` changes no path the walk below takes.

## Acceptance
- [x] A new walk `test_a_builders_dispute_of_a_locked_test_is_heard_once` in tests/test_lock_freeze.py, on the file's
  `_setup`, exactly as below (with `from types import ModuleType` and `plan`, `route` added to the file's imports), passes:
  a builder's BLOCKED of the locked spec is heard by a review call routed away from the builder's family (`authors ==
  ("anthropic",)`), whose prompt holds the claim, the locked path and the spec; `keep` makes the round answer `failed the round
  left no new commit` with no mend, its why the last ruling after `KEPT`, and no BLOCKED left; the next BLOCKED goes to
  `plan.mend` unheard; with `heard` taken out, `lift` leaves the BLOCKED to the mend and `heard` reads `lift: no`.
```python
def test_a_builders_dispute_of_a_locked_test_is_heard_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A builder of a locked spec writes BLOCKED: a family that did not build hears it once. `keep` rules its why and the
    round goes on with no mend; a second BLOCKED goes to the planner's mend unheard; with the hearing undone, `lift`
    leaves the BLOCKED to the mend."""
    s = _setup(tmp_path.resolve(), monkeypatch)
    base = _git(s.tree, "rev-parse", "main")
    f = feature.start(NAME, SPEC, base, "claim")
    _ = _git(f.repo, "fetch", "-q", str(s.tree), f"+built:refs/heads/{SPEC}")
    with f.hold() as status:
        status["set_up"] = True
    claim = "test_frozen_answers_forty_two asks for 42 and the spec for 41"
    verdicts = [("keep", "the spec says frozen.answer() answers 42"), ("lift", "no")]
    hearings: list[tuple[str, tuple[str, ...]]] = []
    mends: list[str] = []

    def asked(name: str, prompt: str, **passed: object) -> role.Result:
        if name == "review":
            hearings.append((prompt, cast(tuple[str, ...], passed["authors"])))
            verdict, why = verdicts.pop(0)
            answer: dict[str, object] = {"verdict": verdict, "why": why}
            return role.Result("ok", answer=answer, family="openai")
        assert name == "build", name
        cast(Callable[[route.Choice], None], passed["started"])(
            route.Choice("claude", "kit-model", "anthropic")
        )
        (f.tree / feature.HANDOFF).mkdir(parents=True, exist_ok=True)
        _ = (f.tree / feature.HANDOFF / build.BLOCKED).write_text(claim + "\n")
        return role.Result("ok", seat="claude", model="kit-model", family="anthropic")

    def mended(f: feature.Feature, why: str, *rest: str) -> str:
        mends.append(why)
        return f"blocked {why}"

    monkeypatch.setattr(role, "ask", asked)
    monkeypatch.setattr(build, "give", lambda f: None)
    monkeypatch.setattr(build, "take", lambda f: None)
    monkeypatch.setattr(plan, "mend", mended)
    lock = _found_lock()

    # Kept: the why is the builder's ruling, the BLOCKED set aside, and the round ends as one with no commit.
    assert build.round(f) == "failed the round left no new commit"
    assert len(hearings) == 1 and mends == [], (hearings, mends)
    prompt, authors = hearings[0]
    assert claim in prompt and FROZEN in prompt and SPEC_TEXT.strip() in prompt, prompt
    assert authors == ("anthropic",), authors
    assert f.status["heard"] == "keep: the spec says frozen.answer() answers 42"
    rulings = cast(list[str], f.status["rulings"])
    assert rulings[-1] == lock.KEPT + "the spec says frozen.answer() answers 42", (
        rulings
    )
    assert feature.handed(f, build.BLOCKED, build.BLOCKED_CAP_BYTES) is None

    # Heard once: the next BLOCKED goes to the mend as before, and no one hears it.
    assert build.round(f) == f"blocked {claim}"
    assert len(hearings) == 1 and mends == [claim], (hearings, mends)

    # Lifted: the BLOCKED stays and goes to the mend; the hearing is kept in the status.
    with f.hold() as status:
        _ = status.pop("heard")
    assert build.round(f) == f"blocked {claim}"
    assert len(hearings) == 2 and mends == [claim, claim], (hearings, mends)
    assert f.status["heard"] == "lift: no"


def _found_lock() -> ModuleType:
    """The lock plug-in's freeze module, as its `rudnik.judges` entry point loads it."""
    found = [entry for entry in cli.plugins(cli.PLUGIN_JUDGES) if entry.name == "lock"]
    return cast(ModuleType, found[0].load())
```
- [x] The file's three existing walks pass unchanged.
- [x] `just check` passes.

## Files
- plugins/lock/rudnik_lock/freeze.py
- tests/test_lock_freeze.py

## Size
~125 lines: +50 plugins/lock/rudnik_lock/freeze.py, +75 tests/test_lock_freeze.py

## Out of scope
- Amending the locked test from the hearing (the live kit's re-seal): an upheld dispute goes to the planner and the user, who
  cut it again with `rudnik lock <spec> --again`.
- Hearing a BLOCKED of a spec with no lock: it goes to the mend as today.
- A second hearing: one a feature.
- A walk of a hearing call that raises: the `try` is prescribed above, and the lock is at most two walks.
