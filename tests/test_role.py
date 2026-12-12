"""An outage moves a call, and a bad answer never does: the kit asks a role, not a vendor (spec 010).

Each walk runs the kit's scripted models as `claude`, `codex` and `third` (a `[vendors.third]` table of a
family of its own, last in every list), found as seats from the kit's home, so no real CLI or login starts.
"""

import functools
import importlib
import re
import shlex
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import call, quota, role, route

THIRD_MODEL = "third-model-1"
CONFIG = f"""
[limits.build]
minutes = 5

[roles]
build = ["claude", "codex", "kimi", "deepseek", "third"]
review = ["codex", "kimi", "deepseek", "claude", "third"]
plan = ["claude", "codex", "kimi", "deepseek", "third"]

[vendors.third]
family = "third"
writes = true
metered = false
command = ["third", "--model", "{{model}}"]
models = {{ build = "{THIRD_MODEL}", review = "{THIRD_MODEL}", plan = "{THIRD_MODEL}" }}
session = {{ start = ["--session-id", "{{id}}"], resume = ["--resume", "{{id}}"] }}
throttle = '(?i)rate.?limit|\\b429\\b'
quota = '(?i)usage limit'
logged_out = '(?i)not logged in'
refused = '(?i)refused to'

[vendors.third.login]
kind = "token"
name = "THIRD_TOKEN"
make = "third login"
"""

CODEX_QUOTA = "echo 'ERROR: You have hit your usage limit. quota exceeded.' >&2; exit 1"
CODEX_BROKE = "echo 'codex: internal error, the reviewer crashed' >&2; exit 1"
CODEX_REFUSED = "echo 'codex refused to answer: content policy' >&2; exit 1"
CLAUDE_THROTTLED = "echo 'API Error: 429 rate limit, please slow down' >&2; exit 1"
CLAUDE_QUOTA = "echo 'Claude usage limit reached' >&2; exit 1"
CLAUDE_REFUSED = "echo 'Claude refused to work on this request' >&2; exit 1"
BUILT = "echo 'built the feature'"
THIRD_SAYS = "third: no defects found"
THIRD_OK = f"echo '{THIRD_SAYS}'"
PROMPT = "Review the branch and answer one JSON object."
GOOD = '{"findings": []}'
EXTRA_KEY = '{"findings": [], "verdict": "clean"}'
EXTRA_FAULT = "the key 'verdict' is not one a review answers"
NO_OBJECT = "the answer holds 0 JSON objects; it must hold exactly one"
NOT_ACCEPTED = "Your answer was not accepted:"
CODEX_SESSION = "0199a-x"
CODEX_QUOTED = "0199b-y"
# The shape of an id the kit makes (a uuid): never on a Codex command.
KIT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
CUT_OFF = '{"wrapper": {"findings": []}, "unfinished":'
ASKED_ONCE_MORE = 2
EVERY_FAMILY = frozenset({"anthropic", "openai", "third"})


def _role() -> ModuleType:
    return importlib.import_module("rudnik.role")


def _say(text: str) -> str:
    """A scripted answer that prints text exactly on stdout and exits 0."""
    return f"printf '%s\\n' {shlex.quote(text)}"


def _fake(tmp: Path, name: str, *answers: str) -> None:
    """tmp/bin/<name>: answers --version itself (finding a seat spends no answer), else is the kit's model."""
    models = tmp / "models"
    shutil.rmtree(models / "calls" / name, ignore_errors=True)
    real = kit.model(models, name, *answers)
    shim = tmp / "bin" / name
    shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _calls(tmp: Path, name: str) -> int:
    return len(list((tmp / "models" / "calls" / name).glob("*.claim")))


def _prompt(tmp: Path, name: str, n: int) -> str:
    return (tmp / "models" / "calls" / name / f"{n}.prompt").read_text(encoding="utf-8")


def _argv(tmp: Path, name: str, n: int) -> list[str]:
    path = tmp / "models" / "calls" / name / f"{n}.argv"
    return path.read_text(encoding="utf-8").splitlines()


def _holds(argv: list[str], *run: str) -> bool:
    return any(argv[i : i + len(run)] == list(run) for i in range(len(argv)))


def _fresh_state(tmp: Path, monkeypatch: pytest.MonkeyPatch, label: str) -> None:
    """A new state folder: no pause and no reading from an earlier step."""
    monkeypatch.setenv("RUDNIK_STATE", str(tmp / f"state-{label}"))


def _box(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The kit's home as the host's, the three seats ready, and the caller's folder."""
    env = kit.home(tmp)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in ("KIMI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
    monkeypatch.setenv("THIRD_TOKEN", "kit-third-token")
    monkeypatch.setattr(call, "before", [])
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True)
    codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )
    config = Path(env["RUDNIK_CONFIG"])
    config.mkdir(parents=True, exist_ok=True)
    (config / "config.toml").write_text(CONFIG, encoding="utf-8")
    tree = tmp / "tree"
    tree.mkdir()
    return tree


def _codex_reviews(tree: Path, sessions: dict[str, str]) -> None:
    """One review of a branch Claude wrote, over sessions: Codex answers it."""
    got = role.ask(
        "review", PROMPT, cwd=tree, authors=("anthropic",), sessions=sessions
    )
    assert (got.state, got.seat) == ("ok", "codex"), got


def _third_times_out(seat: str, at: float) -> call.Result | None:
    """A door that holds the third seat's attempt as a call that ran out its clock."""
    del at
    return call.Result("timeout", "", "", 600.0, None) if seat == "third" else None


def test_an_outage_moves_the_call_to_the_next_seat_and_a_bad_answer_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _box(tmp_path, monkeypatch)
    # Every walk's ask names all three families (spec 399): a list that leaves out no seat changes no answer.
    ask = functools.partial(_role().ask, only=EVERY_FAMILY)
    _fake(tmp_path, "claude", BUILT)
    _fake(tmp_path, "codex", CODEX_QUOTA)
    _fake(tmp_path, "third", THIRD_OK, THIRD_OK)

    # Claude wrote the branch; Codex is spent, so the third seat reviews and Codex is paused.
    attempts: list[dict[str, object]] = []
    got = ask(
        "review", PROMPT, cwd=tree, authors=("anthropic",), record=attempts.append
    )
    assert got.state == "ok", got
    assert (got.seat, got.model, got.family) == ("third", THIRD_MODEL, "third"), got
    assert THIRD_SAYS in got.text, got
    assert "codex" in quota.paused(time.time())
    assert [(a["seat"], a["state"]) for a in attempts] == [
        ("codex", "quota"),
        ("third", "ok"),
    ], attempts
    for one in attempts:
        assert {"role", "seat", "model", "family", "state", "seconds"} <= set(one), one
        assert one["role"] == "review", one
    assert attempts[0]["model"] == "gpt-6.1-sol", attempts
    assert attempts[0]["family"] == "openai", attempts
    assert attempts[1]["model"] == THIRD_MODEL, attempts
    assert _calls(tmp_path, "claude") == 0, "a review went to the branch's own family"

    # At once again: Codex is paused, so it is not called (its fake has no answer left).
    again = ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    assert again.state == "ok", again
    assert again.seat == "third", again
    assert _calls(tmp_path, "codex") == 1, "a paused seat was called"
    assert _calls(tmp_path, "third") == 2

    # A bad answer stays: Codex fails with other words, and no kinder reviewer is shopped for.
    _fresh_state(tmp_path, monkeypatch, "failed")
    _fake(tmp_path, "codex", CODEX_BROKE)
    _fake(tmp_path, "third", THIRD_OK)
    broke = ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    assert broke.state == "failed", broke
    assert broke.seat == "codex", broke
    assert _calls(tmp_path, "codex") == 1
    assert _calls(tmp_path, "third") == 0, "a failed review moved to another seat"
    assert "codex" not in quota.paused(time.time()), "a failure paused the seat"

    # Codex refuses and the third seat runs out its clock: both are tried, neither paused, and it says so.
    _fresh_state(tmp_path, monkeypatch, "timeout")
    _fake(tmp_path, "codex", CODEX_REFUSED)
    _fake(tmp_path, "third", THIRD_OK)
    monkeypatch.setattr(call, "before", [_third_times_out])
    authors = ["anthropic"]
    out = ask("review", PROMPT, cwd=tree, authors=authors)
    monkeypatch.setattr(call, "before", [])
    assert out.state == "timeout", out
    assert out.seat == "third", out
    lines = out.why.splitlines()
    assert "codex: refused" in lines, out
    assert "third: timeout" in lines, out
    assert quota.paused(time.time()) == {}, "a refusal or a timeout paused a seat"
    assert authors == ["anthropic"], "the caller's authors were changed"
    assert _calls(tmp_path, "codex") == 1
    assert _calls(tmp_path, "claude") == 0

    # No third seat and Codex paused: the review waits for Codex; with both families authors, for nobody.
    (tmp_path / "bin" / "third").unlink()
    _fake(tmp_path, "codex", BUILT)
    now = time.time()
    back = now + 3600.0
    quota.pause("codex", "quota", "usage limit", now, back)
    waits = ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    assert waits.state == "wait", waits
    assert waits.code == "paused", waits
    assert waits.until == pytest.approx(back), waits
    assert "codex" in waits.why, waits
    nobody = ask("review", PROMPT, cwd=tree, authors=("anthropic", "openai"))
    assert nobody.state == "wait", nobody
    assert nobody.code == "no-reviewer", nobody
    assert nobody.why, nobody
    assert _calls(tmp_path, "codex") == 0
    assert _calls(tmp_path, "claude") == 0

    # A throttled builder is paused and waits: a branch is never half written by two models.
    _fresh_state(tmp_path, monkeypatch, "throttled")
    _fake(tmp_path, "third", THIRD_OK)
    _fake(tmp_path, "claude", CLAUDE_THROTTLED)
    _fake(tmp_path, "codex", BUILT)
    held = ask("build", PROMPT, cwd=tree)
    assert held.state == "throttled", held
    assert held.until is not None, held
    pauses = quota.paused(time.time())
    assert "claude" in pauses, "a throttled builder was not paused"
    assert held.until == pytest.approx(pauses["claude"][0]), (held, pauses)
    assert _calls(tmp_path, "claude") == 1
    assert _calls(tmp_path, "codex") == 0, "a throttled build moved to another builder"

    # Claude out of quota: Codex builds, as the third seat still reviews a branch both have written.
    _fresh_state(tmp_path, monkeypatch, "quota")
    _fake(tmp_path, "claude", CLAUDE_QUOTA)
    _fake(tmp_path, "codex", BUILT)
    seen: list[tuple[str, int]] = []

    def started(choice: route.Choice) -> None:
        seat = choice.seat
        seen.append((seat, _calls(tmp_path, seat)))

    built = ask("build", PROMPT, cwd=tree, started=started)
    assert built.state == "ok", built
    assert (built.seat, built.family) == ("codex", "openai"), built
    assert seen == [("claude", 0), ("codex", 0)], seen
    assert _calls(tmp_path, "claude") == 1
    assert _calls(tmp_path, "codex") == 1
    assert _prompt(tmp_path, "codex", 1) == PROMPT
    assert _calls(tmp_path, "third") == 0

    # Claude refuses with no third seat: Codex would leave no reviewer once Claude had written, so none builds.
    _fresh_state(tmp_path, monkeypatch, "refused")
    (tmp_path / "bin" / "third").unlink()
    _fake(tmp_path, "claude", CLAUDE_REFUSED)
    _fake(tmp_path, "codex", BUILT)
    refused = ask("build", PROMPT, cwd=tree)
    assert refused.state == "refused", refused
    assert refused.seat == "claude", refused
    assert _calls(tmp_path, "claude") == 1
    assert _calls(tmp_path, "codex") == 0, "a builder left the branch no reviewer"
    _fake(tmp_path, "third", THIRD_OK)

    # One sessions dictionary over two builds: the first starts a session, the second resumes it.
    _fresh_state(tmp_path, monkeypatch, "sessions")
    _fake(tmp_path, "claude", BUILT, BUILT)
    sessions: dict[str, str] = {}
    first = ask("build", PROMPT, cwd=tree, sessions=sessions)
    assert (first.state, first.seat) == ("ok", "claude"), first
    assert set(sessions) == {"claude"}, sessions
    session = sessions["claude"]
    assert session
    assert _holds(_argv(tmp_path, "claude", 1), "--session-id", session)
    second = ask("build", PROMPT, cwd=tree, sessions=sessions)
    assert (second.state, second.seat) == ("ok", "claude"), second
    assert sessions == {"claude": session}, sessions
    assert _holds(_argv(tmp_path, "claude", 2), "--resume", session)
    assert not _holds(_argv(tmp_path, "claude", 2), "--session-id", session)

    # Codex makes its own id and prints it on stderr: the kit keeps that one, makes none, and resumes it.
    _fresh_state(tmp_path, monkeypatch, "codex-session")
    _fake(
        tmp_path,
        "codex",
        f"echo 'session id: {CODEX_SESSION}' >&2; {_say(GOOD)}",
        _say(GOOD),
    )
    codex_sessions: dict[str, str] = {}
    _codex_reviews(tree, codex_sessions)
    assert codex_sessions == {"codex": CODEX_SESSION}, codex_sessions
    _codex_reviews(tree, codex_sessions)
    started_argv, resumed_argv = (
        _argv(tmp_path, "codex", 1),
        _argv(tmp_path, "codex", 2),
    )
    assert "resume" not in started_argv, started_argv
    assert _holds(resumed_argv, "resume", CODEX_SESSION), resumed_argv
    for argv in (started_argv, resumed_argv):
        assert not any(KIT_ID.search(word) for word in argv), argv
    assert codex_sessions == {"codex": CODEX_SESSION}, codex_sessions

    # An id the answer only quotes on stdout is no session: the entry goes, and the next call starts again.
    _fresh_state(tmp_path, monkeypatch, "codex-quoted")
    _fake(tmp_path, "codex", _say(f"session id: {CODEX_QUOTED}"), _say(GOOD))
    quoted: dict[str, str] = {}
    _codex_reviews(tree, quoted)
    assert "codex" not in quoted, quoted
    _codex_reviews(tree, quoted)
    for n in (1, 2):
        argv = _argv(tmp_path, "codex", n)
        assert "resume" not in argv, argv
        assert CODEX_QUOTED not in argv, argv
        assert not any(KIT_ID.search(word) for word in argv), argv
    assert "codex" not in quoted, quoted

    # Every seat paused: the build waits, and says until when and why.
    _fresh_state(tmp_path, monkeypatch, "all-paused")
    _fake(tmp_path, "claude", BUILT)
    _fake(tmp_path, "codex", BUILT)
    _fake(tmp_path, "third", BUILT)
    now = time.time()
    for n, seat in enumerate(("claude", "codex", "third"), start=1):
        quota.pause(seat, "quota", "usage limit", now, now + n * 3600.0)
    idle = ask("build", PROMPT, cwd=tree)
    assert idle.state == "wait", idle
    assert idle.code == "paused", idle
    assert idle.why, idle
    assert idle.until == pytest.approx(now + 3600.0), idle
    for seat in ("claude", "codex", "third"):
        assert _calls(tmp_path, seat) == 0, seat

    # The first review again, the project allowing only Anthropic and OpenAI: Codex is spent and the call never
    # moves to the third seat, outside the list; it waits for Codex. Without the list it moves to the third seat.
    _fresh_state(tmp_path, monkeypatch, "only")
    _fake(tmp_path, "claude", BUILT)
    _fake(tmp_path, "codex", CODEX_QUOTA)
    _fake(tmp_path, "third", THIRD_OK)
    listed = _role().ask(
        "review",
        PROMPT,
        cwd=tree,
        authors=("anthropic",),
        only=frozenset({"anthropic", "openai"}),
    )
    assert listed.state == "wait", listed
    assert listed.code == "paused", listed
    assert "codex" in listed.why, listed
    assert _calls(tmp_path, "codex") == 1
    assert _calls(tmp_path, "third") == 0, "a call moved to a seat outside the list"
    assert _calls(tmp_path, "claude") == 0, "a review went to the branch's own family"
    _fresh_state(tmp_path, monkeypatch, "unlisted")
    _fake(tmp_path, "codex", CODEX_QUOTA)
    _fake(tmp_path, "third", THIRD_OK)
    moved = _role().ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    assert (moved.state, moved.seat) == ("ok", "third"), moved
    assert _calls(tmp_path, "codex") == 1
    assert _calls(tmp_path, "third") == 1


def _wants_findings(answer: dict[str, object]) -> list[str]:
    """A review's check: the key `findings`, and a fault named for any other key."""
    faults = [] if "findings" in answer else ["the key 'findings' is missing"]
    faults += [
        f"the key {key!r} is not one a review answers"
        for key in answer
        if key != "findings"
    ]
    return faults


def test_an_answer_is_checked_whole_asked_once_more_and_then_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _box(tmp_path, monkeypatch)
    ask = _role().ask
    _fake(tmp_path, "claude", BUILT)
    _fake(tmp_path, "third", _say(GOOD))

    review = functools.partial(
        ask, "review", PROMPT, cwd=tree, authors=("anthropic",), check=_wants_findings
    )

    # Prose is a miss: asked once more of the same seat with the fault, and the object that follows is the answer.
    _fake(tmp_path, "codex", _say("I read the diff and it looks fine."), _say(GOOD))
    attempts: list[dict[str, object]] = []
    seen: list[str] = []
    prose = review(
        record=attempts.append,
        started=lambda choice: seen.append(choice.seat),
    )
    assert prose.state == "ok", prose
    assert prose.seat == "codex", prose
    assert prose.answer == {"findings": []}, prose
    assert _calls(tmp_path, "codex") == 2
    assert _prompt(tmp_path, "codex", 1) == PROMPT
    retry = _prompt(tmp_path, "codex", 2)
    assert retry.startswith(PROMPT + "\n\n" + NOT_ACCEPTED), retry
    assert NO_OBJECT in retry, retry
    assert [(a["seat"], a["state"]) for a in attempts] == [
        ("codex", "ok"),
        ("codex", "ok"),
    ], attempts
    assert seen == ["codex", "codex"], seen

    # Each of these is a miss or a fault, so the seat is asked once more.
    rejected = {
        "two objects": f"{GOOD}\n{GOOD}",
        "a second key": EXTRA_KEY,
        "an object inside an array": '[{"findings": []}]',
        "a duplicate key": '{"findings": [], "findings": []}',
        "no object at all": "Nothing to report.",
    }
    for name, bad in rejected.items():
        _fake(tmp_path, "codex", _say(bad), _say(GOOD))
        got = review()
        assert got.state == "ok", (name, got)
        assert got.answer == {"findings": []}, (name, got)
        assert _calls(tmp_path, "codex") == 2, f"{name} was taken as an answer"
        assert NOT_ACCEPTED in _prompt(tmp_path, "codex", 2), name
    _fake(tmp_path, "codex", _say(EXTRA_KEY), _say(GOOD))
    _ = review()
    assert EXTRA_FAULT in _prompt(tmp_path, "codex", 2)
    assert EXTRA_FAULT not in _prompt(tmp_path, "codex", 1)

    # These pass at once, each read whole.
    accepted: dict[str, tuple[str, object]] = {
        "braces in a string": (
            '{"findings": ["a } and a { in a string"]}',
            {"findings": ["a } and a { in a string"]},
        ),
        "a nested object": (
            '{"findings": {"rudnik/role.py": {"line": 3}}}',
            {"findings": {"rudnik/role.py": {"line": 3}}},
        ),
        "a prose brace before": (
            'I read it {roughly} once.\n{"findings": []}',
            {"findings": []},
        ),
        "see [1] after": ('{"findings": []}\nsee [1]', {"findings": []}),
        "prose around": (
            'Here is the review:\n{"findings": []}\nThat is all.',
            {"findings": []},
        ),
    }
    for name, (good, whole) in accepted.items():
        _fake(tmp_path, "codex", _say(good))
        got = review()
        assert got.state == "ok", (name, got)
        assert got.answer == whole, (name, got)
        assert _calls(tmp_path, "codex") == 1, f"{name} was not taken as an answer"

    # Two misses fail the ask after exactly two calls, with no other seat asked.
    _fake(tmp_path, "codex", _say(f"{GOOD}\n{GOOD}"), _say(EXTRA_KEY), _say(GOOD))
    failed = review()
    assert failed.state == "failed", failed
    assert failed.seat == "codex", failed
    assert EXTRA_FAULT in failed.why, failed
    assert _calls(tmp_path, "codex") == 2, "a bad answer was asked more than once more"
    assert _calls(tmp_path, "third") == 0, "a bad answer moved to another seat"
    assert _calls(tmp_path, "claude") == 0

    # A cut-off answer is a miss, never the object nested inside it: asked once more, then the ask fails,
    # its fault naming no object read (spec 53).
    _fake(tmp_path, "codex", _say(CUT_OFF), _say(CUT_OFF), _say(GOOD))
    cut = review()
    assert cut.state == "failed", cut
    assert cut.seat == "codex", cut
    assert cut.answer is None, cut
    assert _calls(tmp_path, "codex") == 2, (
        "a cut-off answer was not asked exactly once more"
    )
    assert NOT_ACCEPTED in _prompt(tmp_path, "codex", 2)
    assert cut.why, cut
    assert "1 JSON object" not in cut.why, cut
    assert "a review answers" not in cut.why and "is missing" not in cut.why, cut
    assert _calls(tmp_path, "third") == 0, "a cut-off answer moved to another seat"

    # So is an outer array broken after a comma at its own level, closed or not, whatever its words look
    # like, or broken inside a string element; one broken at its own level before any comma, outside a
    # string, is prose, read on from the break (spec 59).
    for broken in (
        f"[0, undefined, {GOOD}",
        f'[{{"a": 1}}, oops {GOOD}]',
        f"[0, }} {GOOD}",
        f"See [1, for context: {GOOD}]",
        f'["oops\\q {GOOD}]',
        f'["oops\\u12x {GOOD}',
        f'["oops\n{GOOD}]',
    ):
        _fake(tmp_path, "codex", _say(broken), _say(broken), _say(GOOD))
        word = review()
        assert word.state == "failed", (broken, word)
        assert word.answer is None, word
        assert "holds 0 JSON objects" in word.why, word
        assert _calls(tmp_path, "codex") == ASKED_ONCE_MORE, broken

    # Misses count for the whole ask: a miss, then quota on the re-ask, moves the fault to the next seat,
    # whose miss fails the ask with a third seat still unasked (no authors, so Claude reviews too).
    _fake(tmp_path, "codex", _say("Looks fine."), CODEX_QUOTA, _say(GOOD))
    _fake(tmp_path, "claude", _say(EXTRA_KEY), _say(GOOD))
    _fake(tmp_path, "third", _say(GOOD))
    moved = ask("review", PROMPT, cwd=tree, check=_wants_findings)
    assert moved.state == "failed", moved
    assert moved.seat == "claude", moved
    assert EXTRA_FAULT in moved.why, moved
    assert _calls(tmp_path, "codex") == 2
    assert "codex" in quota.paused(time.time())
    assert _calls(tmp_path, "claude") == 1, "a seat was asked after a second miss"
    to_claude = _prompt(tmp_path, "claude", 1)
    assert to_claude.startswith(PROMPT + "\n\n" + NOT_ACCEPTED), to_claude
    assert NO_OBJECT in to_claude, to_claude
    assert _calls(tmp_path, "third") == 0, "a third seat was asked"
