"""A metered key waits for a yes and stops at its calls a day (spec 030).

Each walk runs under the kit's home with PATH holding the kit's bin and a folder of the three tools the
scripted model needs (mkdir, cat, sh), so no host CLI, login or key shows through. `claude` is the kit's
scripted model: Claude's seat runs it, and so does DeepSeek's (its row runs the claude CLI against
DeepSeek's endpoint), so a call is told apart by the model it names. Every call goes through
`call.before` as shipped: no test here empties it.
"""

import importlib
import json
import os
import pty
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import call, conf, quota, seats, vendors

kit = importlib.import_module("kit")
walk = importlib.import_module("test_seats")

# Found now, while PATH is still the host's: the walks set PATH to the kit's own folders.
TOOLS = {name: shutil.which(name) for name in ("mkdir", "cat", "sh")}

CLAUDE_TOKEN = "kit-metered-claude-token"
DEEPSEEK_KEY = "kit-metered-deepseek-key"


def _review_model(row: object) -> str:
    """The model a vendor row names for a review."""
    assert conf.is_table(row), row
    models = row.get("models")
    assert conf.is_table(models), row
    return str(models["review"])


DEEPSEEK_MODEL = _review_model(vendors.load()["deepseek"])
CLAUDE_MODEL = _review_model(vendors.load()["claude"])
QUESTION = "Use deepseek (billed by use), up to 50 calls a day? [y/N]"
PROMPT = "Review the branch and answer one JSON object."
ANSWER = "printf '%s\\n' '{\"findings\": []}'"
# No word of DeepSeek's row: the call ends `failed`.
BROKE = "echo 'deepseek: the endpoint closed the stream' >&2; exit 1"
WAIT_SECONDS = 40.0

# One racer: loads the seat's row, says it is ready, waits for the go file, then calls the door at once.
RACER = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from rudnik import call, seats
go, ready, tree = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
row = seats.table()["deepseek"]
model = row["models"]["review"]
ready.touch()
while not go.exists():
    time.sleep(0.002)
print(call.attempt("deepseek", row, model, "racing", cwd=tree, timeout=30).state)
"""


def _box(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The kit's home, Claude ready by its token, a DeepSeek key, the fake `claude` with no answer yet, and the caller's folder."""
    env = walk.enter_home(tmp, monkeypatch)
    tools = tmp / "tools"
    tools.mkdir()
    for name, where in TOOLS.items():
        assert where is not None, f"the host has no {name}"
        (tools / name).symlink_to(where)
    monkeypatch.setenv("PATH", os.pathsep.join((env["PATH"], str(tools))))
    walk.write_private(
        conf.config_dir() / "keys.env",
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
    )
    _fake(tmp)
    tree = tmp / "tree"
    tree.mkdir()
    return tree


def _fake(tmp: Path, *answers: str) -> None:
    """tmp/bin/claude: answers --version itself (finding a seat starts no model), else is the kit's model, its count reset."""
    models = tmp / "models"
    shutil.rmtree(models / "calls" / "claude", ignore_errors=True)
    real = kit.model(models, "claude", *answers)
    shim = tmp / "bin" / "claude"
    shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "2.1.37 (Claude Code)"; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _started(tmp: Path) -> list[list[str]]:
    """The argv of every start of the fake since it was last made, in order."""
    calls = tmp / "models" / "calls" / "claude"
    count = len(list(calls.glob("*.claim")))
    return [
        (calls / f"{n}.argv").read_text(encoding="utf-8").splitlines()
        for n in range(1, count + 1)
    ]


def _models(tmp: Path) -> list[str]:
    """The model each start of the fake named."""
    named: list[str] = []
    for argv in _started(tmp):
        at = argv.index("--model")
        named.append(argv[at + 1])
    return named


def _mine(text: str) -> None:
    walk.write_private(conf.mine_path(), text)


def _fresh_state(tmp: Path, monkeypatch: pytest.MonkeyPatch, label: str) -> Path:
    """A new state folder (no pause, no count) and the DeepSeek count file's path in it."""
    monkeypatch.setenv("RUDNIK_STATE", str(tmp / f"state-{label}"))
    return _count_file("deepseek")


def _count_file(seat: str) -> Path:
    return conf.state_dir() / "quota" / f"{seat}.day.json"


def _count(path: Path) -> tuple[object, object]:
    record = json.loads(path.read_text(encoding="utf-8"))
    return record["day"], record["count"]


def _date(at: float, days: int = 0) -> tuple[int, int, int]:
    """The local date days after at's, normalised by the C library."""
    year, month, day = time.localtime(at)[:3]
    moved = time.localtime(time.mktime((year, month, day + days, 12, 0, 0, 0, 0, -1)))
    return moved.tm_year, moved.tm_mon, moved.tm_mday


def _day(at: float, days: int = 0) -> str:
    year, month, day = _date(at, days)
    return f"{year:04d}-{month:02d}-{day:02d}"


def _midnight(at: float) -> float:
    """The next local midnight after at."""
    year, month, day = _date(at, 1)
    return time.mktime((year, month, day, 0, 0, 0, 0, 0, -1))


def _attempt(tree: Path, seat: str, now: float | None = None) -> call.Result:
    """call.attempt on seat as a caller that never asked the router: its shipped row and review model."""
    row = seats.table()[seat]
    assert conf.is_table(row), row
    return call.attempt(
        seat, row, _review_model(row), PROMPT, cwd=tree, timeout=30.0, now=now
    )


def _words(got: object) -> str:
    return f"{getattr(got, 'said', '')}\n{getattr(got, 'text', '')}"


def _init(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
    typed: str | None = None,
) -> tuple[int, str]:
    """`rudnik init <args>` in this process; typed goes in at a terminal, else stdin is /dev/null."""
    cli = importlib.import_module("rudnik.cli")
    master: int | None = None
    if typed is None:
        stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 -- closed below
    else:
        master, slave = pty.openpty()
        os.write(master, typed.encode())
        stdin = os.fdopen(slave, "r", encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", stdin)
    _ = capsys.readouterr()
    try:
        code = cli.main(["init", *args])
    finally:
        stdin.close()
        if master is not None:
            os.close(master)
    said = capsys.readouterr()
    return code, said.out + said.err


def _deepseek_found() -> dict[str, object]:
    found = conf.found()["seats"]
    assert isinstance(found, dict)
    seat = found["deepseek"]
    assert isinstance(seat, dict)
    return seat


def test_a_metered_key_is_off_until_a_yes_and_pauses_at_its_days_calls(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tree = _box(tmp_path, monkeypatch)
    role = importlib.import_module("rudnik.role")

    # --yes answers only the configuration: the key stays off, so one family is left and build is held.
    code, said = _init(capsys, monkeypatch, "--yes")
    assert code == 0, said
    assert QUESTION not in said and "[y/N]" not in said, said
    assert _deepseek_found()["use"] is False, conf.found()
    assert "build -> held" in said, said
    assert "review -> deepseek" not in said, said

    # A first init (no found.toml, so no answer to carry) at a terminal: `y` to the key, `y` to the configuration.
    conf.found_path().unlink()
    code, said = _init(capsys, monkeypatch, typed="y\ny\n")
    assert code == 0, said
    assert QUESTION in said, said
    seat = _deepseek_found()
    assert seat["use"] is True, seat
    assert seat["calls_day"] == 50 and type(seat["calls_day"]) is int, seat
    assert "review -> deepseek" in said, said

    # A later --yes carries the answer forward and asks nothing.
    code, said = _init(capsys, monkeypatch, "--yes")
    assert code == 0, said
    assert QUESTION not in said and "[y/N]" not in said, said
    seat = _deepseek_found()
    assert seat["use"] is True and seat["calls_day"] == 50, seat
    assert _started(tmp_path) == [], "init started a model"

    # The yes lives only in found.toml; config.toml sets the limit alone. Claude built the branch.
    _mine("[seats.deepseek]\ncalls_day = 2\n")
    _fake(tmp_path, ANSWER, ANSWER, ANSWER)
    first = role.ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    second = role.ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    before = time.time()
    third = role.ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    after = time.time()
    for got in (first, second):
        assert got.state == "ok", got
        assert got.seat == "deepseek", got
    assert third.state == "wait", third
    assert third.seat != "claude", third
    assert _models(tmp_path) == [DEEPSEEK_MODEL, DEEPSEEK_MODEL], _started(tmp_path)
    assert CLAUDE_MODEL not in _models(tmp_path), "Claude reviewed its own branch"
    held = quota.paused(time.time())
    assert "deepseek" in held, held
    until, why = held["deepseek"]
    assert any(until == pytest.approx(_midnight(at)) for at in (before, after)), (
        until,
        why,
    )
    assert "2 calls" in why, why

    # Past that midnight the day's count starts again at 1.
    past = _midnight(after) + 60.0
    got = _attempt(tree, "deepseek", now=past)
    assert got.state == "ok", got
    assert len(_started(tmp_path)) == 3, _started(tmp_path)
    assert _count(_count_file("deepseek")) == (_day(past), 1)

    # `use = false` in config.toml wins over the yes in found.toml: no review reaches DeepSeek, nor a direct call.
    _fresh_state(tmp_path, monkeypatch, "off")
    _mine("[seats.deepseek]\nuse = false\ncalls_day = 2\n")
    _fake(tmp_path, ANSWER, ANSWER)
    off = role.ask("review", PROMPT, cwd=tree, authors=("anthropic",))
    assert off.state == "wait", off
    assert off.seat != "deepseek", off
    assert _started(tmp_path) == [], "a review called a key told no"
    direct = _attempt(tree, "deepseek")
    assert direct.state == "refused", direct
    assert _started(tmp_path) == [], "a direct call spent a key told no"


def test_no_caller_and_no_race_gets_past_the_door(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The door holds for every caller and every process; it also walks box 3: a bad limit or a bad count spends nothing."""
    tree = _box(tmp_path, monkeypatch)

    # A caller that never asked the router: told no, or never answered, the door refuses and starts nothing.
    count_file = _fresh_state(tmp_path, monkeypatch, "no")
    _fake(tmp_path, ANSWER)
    _mine("[seats.deepseek]\nuse = false\n")
    got = _attempt(tree, "deepseek")
    assert got.state == "refused", got
    assert "rudnik init" in _words(got), got
    assert _started(tmp_path) == [], "a key told no was started"
    conf.mine_path().unlink()
    got = _attempt(tree, "deepseek")
    assert got.state == "refused", got
    assert _started(tmp_path) == [], "a key never answered was started"
    assert not count_file.exists()

    # Eight processes at the same moment, three calls a day: three start the fake, five end `quota`.
    count_file = _fresh_state(tmp_path, monkeypatch, "race")
    _mine("[seats.deepseek]\nuse = true\ncalls_day = 3\n")
    _fake(tmp_path, *[ANSWER] * 8)
    go = tmp_path / "go"
    ready = [tmp_path / f"ready-{n}" for n in range(8)]
    racers = [
        subprocess.Popen(
            [sys.executable, "-c", RACER, str(ROOT), str(go), str(mark), str(tree)],
            env=dict(os.environ),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for mark in ready
    ]
    try:
        deadline = time.monotonic() + WAIT_SECONDS
        while not all(mark.exists() for mark in ready):
            assert time.monotonic() < deadline, "the racers never got ready"
            assert all(racer.poll() is None for racer in racers), [
                racer.communicate() for racer in racers if racer.poll() is not None
            ]
            time.sleep(0.01)
        go.touch()
        ends = [racer.communicate(timeout=WAIT_SECONDS) for racer in racers]
    finally:
        for racer in racers:
            if racer.poll() is None:
                racer.kill()
                racer.wait()
    states = sorted(out.strip() for out, _ in ends)
    assert states == ["ok"] * 3 + ["quota"] * 5, ends
    assert _models(tmp_path) == [DEEPSEEK_MODEL] * 3, _started(tmp_path)
    assert _count(count_file) == (_day(time.time()), 3)

    # A call that failed was still billed: with one call a day, the next is `quota`.
    count_file = _fresh_state(tmp_path, monkeypatch, "failed")
    _mine("[seats.deepseek]\nuse = true\ncalls_day = 1\n")
    _fake(tmp_path, BROKE, ANSWER)
    broke = _attempt(tree, "deepseek")
    assert broke.state == "failed", broke
    assert _count(count_file)[1] == 1
    spent = _attempt(tree, "deepseek")
    assert spent.state == "quota", spent
    assert len(_started(tmp_path)) == 1, _started(tmp_path)

    # Claude, not metered, passes the door with DeepSeek spent, and is never counted.
    _fake(tmp_path, ANSWER)
    claude = _attempt(tree, "claude")
    assert claude.state == "ok", claude
    assert _models(tmp_path) == [CLAUDE_MODEL], _started(tmp_path)
    assert sorted(p.name for p in count_file.parent.glob("*.day.json")) == [
        count_file.name
    ]
    assert _count(count_file)[1] == 1

    # A calls_day that is not a whole number of at least 1 is refused before any count is read or written.
    count_file = _fresh_state(tmp_path, monkeypatch, "limit")
    _fake(tmp_path, ANSWER)
    for value in ("0", "-1", "2.5", "nan", "inf", "true", '"50"'):
        _mine(f"[seats.deepseek]\nuse = true\ncalls_day = {value}\n")
        got = _attempt(tree, "deepseek")
        assert got.state == "refused", (value, got)
        assert "calls_day" in _words(got), (value, got)
        assert _started(tmp_path) == [], f"calls_day = {value} started the fake"
        assert not count_file.exists(), f"calls_day = {value} wrote a count"

    # No calls_day anywhere: the limit is 50.
    count_file = _fresh_state(tmp_path, monkeypatch, "fifty")
    _mine("[seats.deepseek]\nuse = true\n")
    _fake(tmp_path, ANSWER, ANSWER)
    now = time.time()
    count_file.parent.mkdir(parents=True, exist_ok=True)
    count_file.write_text(json.dumps({"day": _day(now), "count": 49}), encoding="utf-8")
    last = _attempt(tree, "deepseek", now=now)
    assert last.state == "ok", last
    over = _attempt(tree, "deepseek", now=now + 1.0)
    assert over.state == "quota", over
    assert "50 calls" in _words(over), over
    assert over.until == pytest.approx(_midnight(now + 1.0)), over
    assert len(_started(tmp_path)) == 1, _started(tmp_path)
    assert _count(count_file) == (_day(now), 50)

    # A count the kit cannot trust is refused by name and left byte for byte; it is never read as 0.
    count_file = _fresh_state(tmp_path, monkeypatch, "untrusted")
    _mine("[seats.deepseek]\nuse = true\ncalls_day = 3\n")
    _fake(tmp_path, ANSWER)
    count_file.parent.mkdir(parents=True, exist_ok=True)
    for text in (
        "not json",
        json.dumps({"day": _day(now), "count": "x"}),
        json.dumps({"day": _day(now), "count": True}),
        json.dumps({"day": _day(now, 1), "count": 0}),
    ):
        count_file.write_text(text, encoding="utf-8")
        kept = count_file.read_bytes()
        got = _attempt(tree, "deepseek", now=now)
        assert got.state == "refused", (text, got)
        assert count_file.name in _words(got), (text, got)
        assert _started(tmp_path) == [], f"a count of {text!r} started the fake"
        assert count_file.read_bytes() == kept, f"a count of {text!r} was rewritten"

    # Yesterday's count is spent with yesterday: today starts at 1.
    count_file.write_text(
        json.dumps({"day": _day(now, -1), "count": 3}), encoding="utf-8"
    )
    got = _attempt(tree, "deepseek", now=now)
    assert got.state == "ok", got
    assert len(_started(tmp_path)) == 1, _started(tmp_path)
    assert _count(count_file) == (_day(now), 1)
