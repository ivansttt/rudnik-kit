"""A build round records every family it lets write: `rudnik.build.round` walked over a project added from the kit's remote.

No sandbox: the kit's scripted models stand in as `claude`, `codex` and `third` (a `[vendors.third]` table of a family
of its own), found as seats from the kit's home, and each one works in the builder's tree as a real CLI would.
"""

import importlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import call, cli, conf, feature, project, role, route, sandbox, seats

# Imported at the top, so the gate's load records name rudnik/build.py.
try:
    from rudnik import build as _build_module
except ImportError:
    _build_module = None

CLAIM = "0a1b2c3d"
JUSTFILE = "check:\n    echo ok\n"
ORDER = "next 1\n"
SPEC = "900-a-feature-of-the-kit"
SMALL = "901-a-small-feature-of-the-kit"
LINKED = "902-a-feature-whose-git-is-a-link"
RULING = "Ruling of the owner: keep every name in Serbian."
BRIEF = "The gate was red: test_feature failed on line 3."
CLOCK = "This round is cut at 30 minutes: commit what stands before then."
BLOCKED_TEXT = "test_feature needs the network, which the sandbox has none of"
IDENTITY = "-c user.name='Kit Builder' -c user.email=builder@example.invalid"
KIT_IDENTITY = "rudnik <rudnik@localhost>"
# A builder's commit with no identity but the tree's: every GIT_* variable unset, no -c, as in an image that holds none.
BARE_COMMIT = (
    "for name in $(env | sed -n 's/^\\(GIT_[A-Za-z0-9_]*\\)=.*/\\1/p'); do unset \"$name\"; done; "
    "printf 'the feature\\n' > feature.txt && git add feature.txt && git commit -qam x && echo 'committed feature.txt'"
)
THIRD_MODEL = "third-model-1"
# A session saved before session_ids: for Codex, an id the kit made up and Codex never saw.
MADE_UP = "made-up"
TWO_SEATS_CONFIG = 'sandbox = "none"\n'
THREE_SEATS_CONFIG = f"""
sandbox = "none"

[limits.build]
minutes = {{minutes}}

[roles]
build = ["claude", "codex", "third"]
review = ["codex", "third", "claude"]
plan = ["claude", "codex", "third"]

[vendors.third]
family = "third"
writes = true
metered = false
command = ["third", "--model", "{{{{model}}}}"]
models = {{{{ build = "{THIRD_MODEL}", review = "{THIRD_MODEL}", plan = "{THIRD_MODEL}" }}}}
session = {{{{ start = ["--session-id", "{{{{id}}}}"], resume = ["--resume", "{{{{id}}}}"] }}}}
throttle = '(?i)rate.?limit|\\b429\\b'
quota = '(?i)usage limit'
logged_out = '(?i)not logged in'
refused = '(?i)refused to'

[vendors.third.login]
kind = "token"
name = "THIRD_TOKEN"
make = "third login"
"""


def _build() -> ModuleType:
    assert _build_module is not None, "rudnik/build.py does not exist"
    return importlib.import_module("rudnik.build")


def _spec(title: str, size: int) -> str:
    return (
        f"# {title}\n\n## Size: ~{size} lines\n\n## What\nfeature.txt says what the feature is.\n\n"
        "## Acceptance\n- [ ] `test_feature` passes.\n\n## Files\n- feature.txt\n- tests/test_feature.py\n"
    )


def _settings(setup: str | None) -> str:
    return 'check = "true"\n' + (f"setup = {json.dumps(setup)}\n" if setup else "")


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _project(
    tmp: Path,
    files: dict[str, str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[dict[str, str], Path, str]:
    """The kit's home as this process's, Claude and Codex logged in, and a project added from the kit's remote."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for name in ("KIMI_API_KEY", "DEEPSEEK_API_KEY", "THIRD_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
    monkeypatch.setattr(call, "before", [])
    # The image holds the seats' CLIs on its default PATH (spec 013); with no sandbox the kit's bin stands in for it.
    bin_dir = env["PATH"].split(os.pathsep)[0]
    monkeypatch.setattr(
        sandbox, "DEFAULT_PATH", os.pathsep.join((bin_dir, sandbox.DEFAULT_PATH))
    )
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True, exist_ok=True)
    _ = codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )
    remote = Path(kit.remote(tmp, files))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    return env, remote, remote.name.removesuffix(".git")


def _push(env: dict[str, str], remote: Path, work: Path, path: str, text: str) -> None:
    """Commit path holding text on the remote's main, from a clone of the test's own."""
    if not work.exists():
        _ = kit.clone(remote, work, env)
    _ = _git(env, "-C", str(work), "pull", "-q", "origin", "main")
    _ = (work / path).write_text(text, encoding="utf-8")
    _ = _git(env, "-C", str(work), "add", "--force", path)
    _ = _git(env, "-C", str(work), "commit", "-q", "-m", f"main moves: {path}")
    _ = _git(env, "-C", str(work), "push", "-q", "origin", "HEAD:main")


# seats.found() probes each CLI with `--version` on an empty stdin: an answer leaves such a call at once, saying
# nothing, so only a call that carries a prompt does the work. Each answer stands many times over, so the probes a
# round makes before its call never use up the call's answer.
PROBE = "[ -s /dev/stdin ] || exit 0"
COPIES = 40
NOT_ASKED = "echo 'kit: this model was not to be asked' >&2; exit 1"


def _fake(tmp: Path, name: str, answer: str = NOT_ASKED) -> None:
    """The kit's model as tmp/bin/<name>, every call running answer, its calls counted anew."""
    shutil.rmtree(tmp / "calls" / name, ignore_errors=True)
    _ = kit.model(tmp, name, *[f"{PROBE}\n{answer}"] * COPIES)


def _asked(tmp: Path, name: str) -> list[Path]:
    """The calls of name that carried a prompt, in order, each as calls/<name>/<n> without its suffix."""
    calls = tmp / "calls" / name
    numbers = sorted(int(path.stem) for path in calls.glob("*.prompt"))
    return [calls / str(n) for n in numbers if (calls / f"{n}.prompt").stat().st_size]


def _calls(tmp: Path, name: str) -> int:
    return len(_asked(tmp, name))


def _prompt(tmp: Path, name: str, n: int) -> str:
    return _asked(tmp, name)[n - 1].with_suffix(".prompt").read_text(encoding="utf-8")


def _argv(tmp: Path, name: str, n: int) -> list[str]:
    path = _asked(tmp, name)[n - 1].with_suffix(".argv")
    return path.read_text(encoding="utf-8").splitlines()


def _after(argv: list[str], flag: str) -> str | None:
    """The word after flag in argv, or None."""
    for i, word in enumerate(argv[:-1]):
        if word == flag:
            return argv[i + 1]
    return None


def _commit(path: str, text: str, message: str) -> str:
    """A model's answer: write path holding text, commit it in the tree, and say so."""
    folder = os.path.dirname(path)
    make = f"mkdir -p {shlex.quote(folder)} && " if folder else ""
    return (
        f"{make}printf '%s' {shlex.quote(text)} > {shlex.quote(path)} && git add {shlex.quote(path)}"
        f" && git {IDENTITY} commit -q -m {shlex.quote(message)} && echo 'committed {path}'"
    )


def _quota_words(until: float) -> str:
    """Claude's words when its plan is spent, naming the time it is back."""
    at = datetime.fromtimestamp(until, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"echo 'Claude usage limit reached; your limit resets at {at}' >&2; exit 1"


def _back_at() -> float:
    """A reset three hours on, on a whole minute."""
    return float(int(time.time() + 3 * 3600) // 60 * 60)


def _moment(word: str) -> float | None:
    """A time as the answer gives it: epoch seconds or ISO 8601; None when it is neither."""
    try:
        return float(word)
    except ValueError:
        pass
    try:
        moment = datetime.fromisoformat(word)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.timestamp()


def _waits_until(answer: str, until: float) -> None:
    words = answer.split()
    assert words[:1] == ["wait"] and len(words) >= 3, answer
    moment = _moment(words[1])
    assert moment is not None and abs(moment - until) <= 60, (answer, until)


def _unpause() -> None:
    """Every seat's pause lifted, as a pause's time coming would."""
    for pause in (conf.state_dir() / "quota").glob("*.pause.json"):
        pause.unlink()


def _settle(config: str, *wanted: str) -> dict[str, seats.Seat]:
    """config.toml as config, every found seat but the wanted ones off, so no CLI of the host's takes a call."""
    conf.write_atomic(conf.mine_path(), config)
    found = seats.found()
    assert set(wanted) <= set(found), found
    # No spec read (spec 264): a round's calls are the build's and the review's alone.
    off = "\n[review]\nspec = false\n" + "".join(
        f"\n[seats.{name}]\nuse = false\n" for name in sorted(set(found) - set(wanted))
    )
    conf.write_atomic(conf.mine_path(), config + off)
    return found


def _round(build: ModuleType, name: str, spec: str) -> str:
    """One round, from a fresh Feature object as a new process would make; its answer is one line."""
    answer: object = build.round(feature.Feature(name, spec))  # pyright: ignore[reportAny]
    assert isinstance(answer, str) and answer.strip(), answer
    assert "\n" not in answer.strip(), answer
    return answer.strip()


def _authors(status: feature.Status) -> list[str]:
    authors = status["authors"]
    assert isinstance(authors, list), status
    return [str(author) for author in authors]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _repo_head(env: dict[str, str], f: feature.Feature) -> str:
    return _git(env, "--git-dir", str(f.repo), "rev-parse", f"refs/heads/{f.spec}")


def _files_at(env: dict[str, str], f: feature.Feature) -> list[str]:
    return _git(
        env,
        "--git-dir",
        str(f.repo),
        "ls-tree",
        "-r",
        "--name-only",
        f"refs/heads/{f.spec}",
    ).splitlines()


def _named_nowhere(tmp: Path, word: str) -> None:
    """No call of any model so far carried word on its command."""
    for argv in (tmp / "calls").glob("*/*.argv"):
        assert word not in argv.read_text(encoding="utf-8").splitlines(), argv


def _sessions_left(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """Every sessions dict as role.ask left it, one a call, from here on."""
    left: list[dict[str, str]] = []
    ask = role.ask

    def spy(*args: object, **kwargs: object) -> role.Result:
        got = ask(*args, **kwargs)  # pyright: ignore[reportArgumentType]
        sessions = kwargs.get("sessions")
        assert isinstance(sessions, dict), kwargs
        left.append({str(k): str(v) for k, v in sessions.items()})  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        return got

    monkeypatch.setattr(role, "ask", spy)
    return left


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    set_up = tmp_path / "set-up-ran"
    setup_line = f"echo set-up >> {shlex.quote(str(set_up))}"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": _settings(setup_line),
        "specs/ORDER.md": ORDER,
        f"specs/{SPEC}.md": _spec("A feature of the kit", 40),
        f"specs/{SMALL}.md": _spec("A small feature of the kit", 5),
    }
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    _fake(tmp_path, "codex")
    _fake(
        tmp_path, "claude", _commit("feature.txt", "the feature\n", "add feature.txt")
    )
    found = _settle(TWO_SEATS_CONFIG, "claude", "codex")
    assert {"claude", "codex"} <= set(found), found
    assert found["claude"].state == found["codex"].state == "ready", found
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    with f.hold() as status:
        status["rulings"] = [RULING]
        status["sessions"] = {"codex": MADE_UP}
    left = _sessions_left(monkeypatch)

    # Claude is spent: the round waits for Claude's return, as no other builder leaves a reviewer.
    back = _back_at()
    _fake(tmp_path, "claude", _quota_words(back))
    _waits_until(_round(build, name, SPEC), back)
    first = _prompt(tmp_path, "claude", 1)
    assert f"specs/{SPEC}.md" in first, first
    assert RULING in first, first
    assert first.index(RULING) < first.index(f"specs/{SPEC}.md"), first
    # The round is told its clock, the limit its timeout is made of, after the spec's path (spec 398).
    assert first.count(CLOCK) == 1, first
    assert first.index(f"specs/{SPEC}.md") < first.index(CLOCK), first
    session = _after(_argv(tmp_path, "claude", 1), "--session-id")
    assert session, _argv(tmp_path, "claude", 1)
    assert f.status["authors"] == ["anthropic"], f.status
    # The old key is never read and goes at the first write; session_ids is the dict role.ask left, whole.
    _named_nowhere(tmp_path, MADE_UP)
    assert "sessions" not in f.status, f.status
    assert len(left) == 1, left
    assert f.status.get("session_ids") == left[-1] == {"claude": session}, f.status
    assert _lines(set_up) == ["set-up"]
    assert f.status.get("set_up") is True, f.status
    _unpause()

    # A round with a brief sends it, on the first round's session; the commit made in the tree reaches f.repo.
    # The builder commits as the image would let it, with no identity of its own: the tree's config holds the kit's.
    # A git killed mid-write left its index.lock in the tree: it has no holder, so the round clears it (spec 191).
    with f.hold() as status:
        status["brief"] = BRIEF
    dead_lock = f.tree / ".git" / "index.lock"
    assert dead_lock.parent.is_dir(), f.tree
    dead_lock.touch()
    _fake(tmp_path, "claude", BARE_COMMIT)
    assert _round(build, name, SPEC) == "built"
    assert not dead_lock.exists()
    later = _prompt(tmp_path, "claude", 1)
    assert BRIEF in later, later
    assert RULING in later and later.index(RULING) < later.index(BRIEF), later
    assert later.count(CLOCK) == 1 and later.index(BRIEF) < later.index(CLOCK), later
    assert _after(_argv(tmp_path, "claude", 1), "--resume") == session, _argv(
        tmp_path, "claude", 1
    )
    _named_nowhere(tmp_path, MADE_UP)
    assert "sessions" not in f.status, f.status
    assert len(left) == 2, left
    assert f.status.get("session_ids") == left[-1] == {"claude": session}, f.status
    head = _repo_head(env, f)
    assert head != sha
    assert (
        "feature.txt"
        in _git(
            env, "--git-dir", str(f.repo), "show", "--name-only", "--format=%s", head
        ).splitlines()
    )
    assert f.status["head"] == head, f.status
    assert f.status["authors"] == ["anthropic"], f.status
    assert (
        _git(
            env,
            "--git-dir",
            str(f.repo),
            "log",
            "-1",
            "--format=%an <%ae>|%cn <%ce>",
            head,
        )
        == f"{KIT_IDENTITY}|{KIT_IDENTITY}"
    )

    # An answer that commits nothing fails.
    _fake(tmp_path, "claude", "echo 'I looked and changed nothing'")
    assert _round(build, name, SPEC).startswith("failed"), f.status
    assert _repo_head(env, f) == head

    # An answer that writes .rudnik/BLOCKED is blocked, with its text.
    _fake(
        tmp_path,
        "claude",
        f"mkdir -p .rudnik && printf '%s\\n' {shlex.quote(BLOCKED_TEXT)} > .rudnik/BLOCKED",
    )
    blocked = _round(build, name, SPEC)
    assert blocked.startswith("blocked") and BLOCKED_TEXT in blocked, blocked

    # The setup ran once for the feature: not again after the wait, nor in any round after it.
    assert _lines(set_up) == ["set-up"]
    assert f.status.get("set_up") is True, f.status
    assert _calls(tmp_path, "codex") == 0, "codex reviews; it was let build"

    # A setup that fails answers its last line, asks no model, and is run again on the next round.
    small = feature.start(name, SMALL, sha, CLAIM)
    editor = tmp_path / "editor"
    _push(env, remote, editor, ".rudnik.toml", _settings("echo nope; exit 1"))
    thirty = "".join(f"line {n} of the feature\n" for n in range(1, 31))
    _fake(tmp_path, "claude", _commit("feature.txt", thirty, "thirty lines"))
    assert _round(build, name, SMALL) == "cannot setup failed: nope"
    assert _calls(tmp_path, "claude") == 0, "a model was asked after a failed setup"
    assert small.status.get("set_up") is not True, small.status
    _push(env, remote, editor, ".rudnik.toml", _settings(setup_line))

    # 30 lines outside tests are over twice a spec of ~5.
    big = _round(build, name, SMALL)
    assert big.startswith("again too big"), big
    assert re.search(r"\b30\b", big) and re.search(r"\b5\b", big), big
    assert _lines(set_up) == ["set-up", "set-up"]
    assert small.status.get("set_up") is True, small.status
    assert "feature.txt" in _files_at(env, small)

    # The same 30 lines moved to a test file count for nothing.
    _fake(
        tmp_path,
        "claude",
        f"mkdir -p tests && git mv feature.txt tests/test_feature.py && git {IDENTITY} commit -q -m 'a test' && echo moved",
    )
    assert _round(build, name, SMALL) == "built"
    assert "tests/test_feature.py" in _files_at(env, small)
    assert small.status["head"] == _repo_head(env, small), small.status

    # The set_up bookkeeping is the round's: build.setup keeps spec 020's behaviour and, called itself, sets up whole.
    again: object = build.setup(small, small.tree, small.deps / "build")  # pyright: ignore[reportAny]
    assert again is None, again
    assert _lines(set_up) == ["set-up", "set-up", "set-up"]
    assert small.status.get("set_up") is True, small.status

    # A builder may make the tree's .git a link out of it: the round clears no lock but the tree's own (spec 191).
    elsewhere = tmp_path / "elsewhere"
    _ = _git(env, "init", "-q", str(elsewhere))
    foreign_lock = elsewhere / ".git" / "index.lock"
    foreign_lock.touch()
    linked = feature.start(name, LINKED, sha, CLAIM)
    linked.tree.mkdir(parents=True)
    (linked.tree / ".git").symlink_to(elsewhere / ".git")
    _fake(tmp_path, "claude", "echo 'I looked and changed nothing'")
    # The round goes on as one whose model commits nothing, and the lock the link points at stays.
    assert _round(build, name, LINKED).startswith("failed")
    assert foreign_lock.is_file(), "a round removed a lock outside its tree"

    # The project allows only OpenAI's models (spec 399): Claude, the box's one builder, is outside the list, and
    # Codex alone leaves no reviewer of another family, so the round holds as one family and names the list.
    _fake(tmp_path, "claude", _commit("feature.txt", "listed\n", "outside the list"))
    _push(
        env,
        remote,
        editor,
        ".rudnik.toml",
        _settings(setup_line) + 'families = ["openai"]\n',
    )
    held = _round(build, name, SMALL)
    assert held.startswith("wait"), held
    assert "one-family" in held, held
    assert ".rudnik.toml allows only openai: " in held, held
    assert _calls(tmp_path, "claude") == 0, (
        "a seat outside the project's list was called"
    )

    # A list that is no list refuses in the settings' own words, and still no model is asked.
    _push(
        env,
        remote,
        editor,
        ".rudnik.toml",
        _settings(setup_line) + 'families = "openai"\n',
    )
    with pytest.raises(cli.Refused, match="families is not a list of family names"):
        _ = _round(build, name, SMALL)
    assert _calls(tmp_path, "claude") == 0, (
        "a seat was called under a list that is no list"
    )


def test_any_limit_the_config_accepts_is_named_rounded_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A huge finite limit times 60 overflows to inf; the prompt still names it (spec 398, review 7a758ca130db).
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    build = _build()
    for minutes, span in (
        ("1e307", f"{int(1e307)} minutes"),
        ("90.9", "90 minutes"),
        ("0.75", "45 seconds"),
    ):
        conf.write_atomic(conf.mine_path(), f"[limits.build]\nminutes = {minutes}\n")
        prompt: str = build._build_prompt(SPEC, {})  # pyright: ignore[reportAny]
        clock = f"This round is cut at {span}: commit what stands before then."
        assert prompt.endswith(f"\n\n{clock}"), prompt


def test_every_family_let_write_is_an_author_whatever_became_of_its_attempt(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    half, clock, two = (
        "910-claude-starts-and-codex-finishes",
        "911-claude-runs-out-its-clock",
        "912-claude-is-spent-with-one-reviewer",
    )
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": _settings(None),
        "specs/ORDER.md": ORDER,
        **{f"specs/{spec}.md": _spec(spec, 40) for spec in (half, clock, two)},
    }
    env, _, name = _project(tmp_path, files, capsys, monkeypatch)
    monkeypatch.setenv("THIRD_TOKEN", "kit-third-token")
    _fake(tmp_path, "third")
    _fake(tmp_path, "codex")
    _fake(tmp_path, "claude")
    found = _settle(THREE_SEATS_CONFIG.format(minutes=5), "claude", "codex", "third")
    assert {"claude", "codex", "third"} <= set(found), found
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()

    # Claude commits half the work and is spent; Codex finishes it.
    f = feature.start(name, half, sha, CLAIM)
    seen = tmp_path / "status-while-claude-ran.json"
    _fake(
        tmp_path,
        "claude",
        f"cp {shlex.quote(str(f.work / 'status.json'))} {shlex.quote(str(seen))} && "
        + _commit("half.txt", "the first half\n", "the first half")
        + f" && {_quota_words(_back_at())}",
    )
    _fake(tmp_path, "codex", _commit("rest.txt", "the rest\n", "the rest"))
    assert _round(build, name, half) == "built"
    assert _calls(tmp_path, "claude") == 1 and _calls(tmp_path, "codex") == 1
    assert sorted(_authors(f.status)) == ["anthropic", "openai"], f.status
    assert {"half.txt", "rest.txt"} <= set(_files_at(env, f))
    assert f.status["head"] == _repo_head(env, f), f.status
    loaded: object = json.loads(seen.read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
    while_running = feature._object(loaded)  # pyright: ignore[reportPrivateUsage]
    assert "anthropic" in _authors(while_running), while_running
    rows = seats.table()
    mine = conf.mine().get("seats", {})
    mine = mine if conf.is_table(mine) else {}
    here: dict[str, dict[str, object]] = {}
    for seat, found_seat in seats.found().items():
        row, over = rows.get(seat), mine.get(seat)
        here[seat] = {
            **(row if conf.is_table(row) else {}),
            **asdict(found_seat),
            **(over if conf.is_table(over) else {}),
        }
    reviewers = route.choices(
        "review",
        here,
        route.load_ranks(),
        authors=_authors(f.status),
    )
    assert [choice.family for choice in reviewers] == ["third"], reviewers

    # Claude runs out its clock with no commit: the round fails and Claude stays an author.
    _unpause()
    _ = _settle(THREE_SEATS_CONFIG.format(minutes=0.1), "claude", "codex", "third")
    timed = feature.start(name, clock, sha, CLAIM)
    _fake(tmp_path, "claude", "sleep 60")
    _fake(tmp_path, "codex")
    assert _round(build, name, clock).startswith("failed")
    assert "anthropic" in _authors(timed.status), timed.status
    assert _repo_head(env, timed) == sha

    # With Claude and Codex alone, Claude spent in the middle waits for Claude: Codex would leave no reviewer.
    _unpause()
    _ = _settle(THREE_SEATS_CONFIG.format(minutes=5), "claude", "codex")
    waiting = feature.start(name, two, sha, CLAIM)
    back = _back_at()
    _fake(
        tmp_path,
        "claude",
        _commit("half.txt", "the first half\n", "the first half")
        + f" && {_quota_words(back)}",
    )
    _fake(tmp_path, "codex", _commit("rest.txt", "the rest\n", "the rest"))
    _waits_until(_round(build, name, two), back)
    assert _calls(tmp_path, "claude") == 1
    assert _calls(tmp_path, "codex") == 0, "codex built and left no reviewer"
    assert _authors(waiting.status) == ["anthropic"], waiting.status
