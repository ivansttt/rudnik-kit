"""A call gets one credential, in a home of its own (spec 014).

The walk runs the kit's scripted `claude` and `codex` through `call.attempt` with `creds.box`, with no sandbox and
the kit's home as the host's. Each fake keeps, under the tree, its environment, its home's real path and files,
the login file it found and every `auth.json` under the homes, so the test reads what the call saw.
"""

import contextlib
import errno
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit
from test_sandbox import PROXY_PORT, REGISTRIES, Runtime, _egress, _proxies

from rudnik import call, children, cli, conf, feature, sandbox, seats, vendors

# Imported at the top, so the gate's load records name rudnik/creds.py.
try:
    from rudnik import creds
except ImportError:
    # Before the module exists the walk fails, not the file's collection.
    creds = None

LONG = 30
LATE = 2
CLAUDE_TOKEN = "sekrit-claude-token"
DEEPSEEK_KEY = "sekrit-deepseek-key"
ACCESS = "sekrit-codex-access"
REFRESH = "sekrit-codex-refresh"
DEEPSEEK_URL = "https://api.deepseek.com/anthropic"
LOGIN = ".codex/auth.json"
# A builder killed inside its box: it says it is in, then waits on its stdin, so its box never closes.
KILLED_CHILD = """import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from rudnik import creds

with creds.box(Path(sys.argv[2]), "build", Path(sys.argv[3]), "build")("codex"):
    print("inside", flush=True)
    sys.stdin.read()
"""
REFUSED = ".claude/.credentials.json"
# The host's variables that could carry a seat's login past keys.env.
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "DEEPSEEK",
    "KIMI",
    "MOONSHOT",
)


def _answer(out: Path, label: str, homes: Path, then: str = "") -> str:
    """A fake's call: keep what it saw under out/label, then run `then` in its home and say fine."""
    return "\n".join(
        [
            f'o={shlex.quote(str(out / label))}; mkdir -p "$o"',
            'env > "$o/env"',
            'cd "$HOME" || exit 3',
            'pwd -P > "$o/home"',
            'find . -mindepth 1 ! -type d | LC_ALL=C sort > "$o/files"',
            f'find {shlex.quote(str(homes))} -name auth.json > "$o/logins"',
            f'if [ -L .codex ] || [ -L {LOGIN} ]; then echo link > "$o/login-link"; fi',
            f'if [ -f {LOGIN} ]; then stat -c %a {LOGIN} > "$o/login-mode"; cp {LOGIN} "$o/login"; fi',
            then,
            "printf fine",
        ]
    )


def _session(label: str) -> str:
    return f"mkdir -p .codex/sessions && echo {label} > .codex/sessions/{label}.jsonl"


def _kept(out: Path, label: str, name: str) -> str:
    return (out / label / name).read_text(encoding="utf-8").strip()


def _lines(out: Path, label: str, name: str) -> list[str]:
    return _kept(out, label, name).splitlines()


def _env(out: Path, label: str) -> dict[str, str]:
    pairs = (line.partition("=") for line in _lines(out, label, "env"))
    return {name: value for name, _, value in pairs}


def _tree(folder: Path) -> dict[str, bytes | str]:
    """Every entry under folder by its path there: a file's bytes, a link's target, a folder as "/"; no link followed."""
    found: dict[str, bytes | str] = {}
    for root, dirs, files in os.walk(folder):
        for name in [*dirs, *files]:
            entry = Path(root) / name
            where = entry.relative_to(folder).as_posix()
            if entry.is_symlink():
                found[where] = f"-> {os.readlink(entry)}"
            elif entry.is_dir():
                found[where] = "/"
            else:
                found[where] = entry.read_bytes()
    return found


def _logins(folder: Path) -> list[str]:
    return [where for where in _tree(folder) if Path(where).name == "auth.json"]


def _saw_its_own_login(out: Path, label: str, home: Path) -> None:
    """Codex's call ran in home and found a real login file there, mode 600, holding the access token."""
    assert Path(_kept(out, label, "home")) == home, label
    assert not (out / label / "login-link").exists(), f"{label}: the login was a link"
    assert _kept(out, label, "login-mode") == "600", label
    login = cast("dict[str, dict[str, str]]", json.loads(_kept(out, label, "login")))
    assert login["tokens"]["access_token"] == ACCESS, label


def test_each_call_gets_one_seats_login_in_a_home_that_keeps_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert creds is not None, "rudnik/creds.py does not exist"
    env = kit.home(tmp_path)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in list(os.environ):
        if name.startswith(VENDOR_PREFIXES):
            monkeypatch.delenv(name)
    conf.write_atomic(
        conf.mine_path(), 'sandbox = "none"\n[seats.deepseek]\nuse = true\n'
    )
    conf.write_atomic(
        seats.keys_path(),
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
    )
    host_login = Path(env["HOME"]) / LOGIN
    host_login.parent.mkdir(parents=True)
    conf.write_atomic(
        host_login,
        json.dumps(
            {
                "OPENAI_API_KEY": None,
                "tokens": {
                    "id_token": "sekrit-codex-id",
                    "access_token": ACCESS,
                    "refresh_token": REFRESH,
                    "account_id": "account-1",
                },
                "last_refresh": "2026-11-01T00:00:00Z",
            }
        ),
    )
    host_bytes = host_login.read_bytes()

    state = conf.state_dir().resolve()
    tree = state / "trees" / "f"
    scratch = state / "scratch" / "homes"
    homes = state / "features" / "f" / "homes"
    outside = homes.parent / "outside"
    for folder in (tree, scratch, homes):
        folder.mkdir(parents=True)
    out = tree / "seen"
    build = homes / "build-codex"
    _ = kit.model(
        tmp_path,
        "codex",
        _answer(out, "c-own", scratch),
        _answer(out, "c-build", homes, _session("c-build")),
        _answer(out, "c-review", homes),
        _answer(out, "c-late", homes, f"sleep {LONG}"),
        _answer(out, "c-killed", homes, "kill -9 $$"),
        _answer(out, "c-dir-link", homes, _session("c-dir-link")),
        _answer(out, "c-file-link", homes),
        _answer(out, "c-home-link", homes),
        _answer(out, "c-stuck", homes, _session("c-stuck")),
        _answer(out, "c-after", homes),
    )
    _ = kit.model(
        tmp_path,
        "claude",
        _answer(out, "k-own", scratch),
        _answer(out, "d-own", scratch),
        _answer(out, "k-build", homes),
        _answer(out, "k-swept", homes),
    )

    def attempt(
        seat: str, at: Path, role: str = "build", *, timeout: float = LONG
    ) -> call.Result:
        row = dict(vendors.load()[seat])
        model = cast("dict[str, str]", row["models"])[role]
        box = creds.box(tree, "build" if role == "build" else "read", at, role)  # pyright: ignore[reportOptionalMemberAccess]
        return call.attempt(
            seat, row, model, f"Do the {role}.", cwd=tree, timeout=timeout, box=box
        )

    # Each seat's call sees its own login and nothing of another seat's.
    for seat in ("claude", "codex", "deepseek"):
        assert attempt(seat, scratch).state == "ok", seat
    claude = _env(out, "k-own")
    assert claude.get("CLAUDE_CODE_OAUTH_TOKEN") == CLAUDE_TOKEN
    assert _lines(out, "k-own", "files") == [], "Claude's home held a file"
    seen = _kept(out, "k-own", "env")
    for other in (
        ACCESS,
        REFRESH,
        "sekrit-codex",
        DEEPSEEK_KEY,
        "DEEPSEEK_API_KEY",
        "ANTHROPIC_",
        "OPENAI_",
    ):
        assert other not in seen, f"Claude's call saw {other}"

    codex = _kept(out, "c-own", "env")
    for other in (
        CLAUDE_TOKEN,
        "CLAUDE_CODE_OAUTH_TOKEN",
        DEEPSEEK_KEY,
        "DEEPSEEK_API_KEY",
        "ANTHROPIC_",
    ):
        assert other not in codex, f"Codex's call saw {other}"
    _saw_its_own_login(out, "c-own", scratch / "build-codex")
    login = cast("dict[str, dict[str, str]]", json.loads(_kept(out, "c-own", "login")))
    assert not login["tokens"].get("refresh_token"), (
        "the login carried a refresh token in"
    )
    assert REFRESH not in _kept(out, "c-own", "login")
    assert not login.get("OPENAI_API_KEY"), "the login carried an API key in"

    deepseek = _env(out, "d-own")
    assert deepseek.get("ANTHROPIC_BASE_URL") == DEEPSEEK_URL
    assert deepseek.get("ANTHROPIC_AUTH_TOKEN") == DEEPSEEK_KEY
    assert _lines(out, "d-own", "files") == [], "DeepSeek's home held a file"
    seen = _kept(out, "d-own", "env")
    for other in (CLAUDE_TOKEN, "CLAUDE_CODE_OAUTH_TOKEN", ACCESS, "sekrit-codex"):
        assert other not in seen, f"DeepSeek's call saw {other}"

    # A seat switch: each builder has its own home, and no login outlives the call that carried it.
    assert attempt("codex", homes).state == "ok"
    assert attempt("claude", homes).state == "ok"
    codex_home = Path(_kept(out, "c-build", "home"))
    claude_home = Path(_kept(out, "k-build", "home"))
    assert codex_home == build and claude_home == homes / "build-claude"
    assert stat.S_IMODE(build.stat().st_mode) == 0o700
    assert _lines(out, "k-build", "logins") == [], (
        "a login lay under homes while Claude ran"
    )
    assert _tree(build).get(".codex/sessions/c-build.jsonl") == b"c-build\n"
    assert _logins(homes) == []

    assert attempt("codex", homes, "review").state == "ok"
    review_home = Path(_kept(out, "c-review", "home"))
    assert review_home not in (codex_home, claude_home)
    assert review_home.parent == homes and review_home.name.startswith("review-codex-")
    assert (out / "c-review" / "login").exists(), "the reviewer had no login"
    assert not os.path.lexists(review_home), "a reviewer's home outlived its call"

    late = attempt("codex", homes, timeout=LATE)
    assert late.state == "timeout"
    assert (out / "c-late" / "login").exists() and _logins(homes) == []
    killed = attempt("codex", homes)
    assert killed.state == "failed"
    assert (out / "c-killed" / "login").exists() and _logins(homes) == []

    for left in (LOGIN, REFUSED):
        planted = homes / "build-claude" / left
        planted.parent.mkdir(parents=True, exist_ok=True)
        _ = planted.write_text(
            '{"tokens": {"access_token": "left-behind"}}', encoding="utf-8"
        )
    assert attempt("claude", homes).state == "ok"
    files = _lines(out, "k-swept", "files")
    assert f"./{LOGIN}" not in files and f"./{REFUSED}" not in files, files
    assert _lines(out, "k-swept", "logins") == []

    # A link a builder left in its home is removed as itself, never followed.
    outside.mkdir()
    _ = (outside / "auth.json").write_bytes(
        b'{"tokens": {"access_token": "outside"}}\n'
    )
    _ = (outside / "keep").write_bytes(b"keep me\n")
    before = _tree(outside)

    shutil.rmtree(build / ".codex")
    (build / ".codex").symlink_to(outside, target_is_directory=True)
    assert attempt("codex", homes).state == "ok"
    _saw_its_own_login(out, "c-dir-link", build)
    assert _tree(outside) == before, "a sweep or write followed .codex out of the home"
    assert _logins(homes) == []

    dot = build / ".codex"
    if dot.is_symlink():
        dot.unlink()
    dot.mkdir(exist_ok=True)
    (build / LOGIN).symlink_to(outside / "auth.json")
    assert attempt("codex", homes).state == "ok"
    _saw_its_own_login(out, "c-file-link", build)
    assert _tree(outside) == before, (
        "a sweep or write followed auth.json out of the home"
    )
    assert _logins(homes) == []

    shutil.rmtree(build)
    build.symlink_to(outside, target_is_directory=True)
    assert attempt("codex", homes).state == "ok"
    _saw_its_own_login(out, "c-home-link", build)
    assert "./keep" not in _lines(out, "c-home-link", "files")
    assert not build.is_symlink() and build.is_dir()
    assert _tree(outside) == before, "a home that was a link was followed"
    assert _logins(homes) == []

    # A container that would not end: the login is swept, the home set aside, and the next build starts afresh.
    real = sandbox.wrapper
    raised: list[sandbox.Cannot] = []

    @contextlib.contextmanager
    def would_not_end(
        tree: Path,
        kind: str,
        home: Path | None = None,
        deps: Path | None = None,
        hosts: list[str] | None = None,
    ) -> Iterator[sandbox.Wrap]:
        with real(tree, kind, home, deps, hosts) as wrap:
            try:
                yield wrap
            finally:
                raised.append(sandbox.Cannot("the container would not end"))
                raise raised[-1]

    with monkeypatch.context() as patch:
        patch.setattr(sandbox, "wrapper", would_not_end)
        with pytest.raises(sandbox.Cannot) as stopped:
            _ = attempt("codex", homes)
    assert raised and stopped.value is raised[0]
    assert (out / "c-stuck" / "login").exists(), "the stuck call had no login"
    assert not os.path.lexists(build), (
        "the builder's home was kept after its container would not end"
    )
    stuck = sorted(homes.glob("stuck-build-codex-*"))
    assert len(stuck) == 1, sorted(p.name for p in homes.iterdir())
    held = _tree(stuck[0])
    assert held.get(".codex/sessions/c-stuck.jsonl") == b"c-stuck\n"
    assert _logins(stuck[0]) == []

    assert attempt("codex", homes).state == "ok"
    _saw_its_own_login(out, "c-after", build)
    assert set(_lines(out, "c-after", "files")) <= {f"./{LOGIN}"}, (
        "the next build did not start empty"
    )
    assert _tree(stuck[0]) == held, "a stuck home was touched again"
    assert sorted(homes.glob("stuck-build-codex-*")) == stuck
    assert _logins(homes) == []
    assert host_login.read_bytes() == host_bytes, "the host's own login was changed"

    # A builder killed by children.end inside its box: end removes the login it left, and nothing else of its homes.
    f = feature.Feature("rudnik", "079-killed")
    f.homes.mkdir(parents=True)
    script = tmp_path / "killed.py"
    _ = script.write_text(KILLED_CHILD, encoding="utf-8")
    child = subprocess.Popen(
        [
            sys.executable,
            str(script),
            str(ROOT),
            str(tree),
            str(f.homes),
            "step",
            f.project,
            f.spec,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"inside\n", (
            "the child never got inside its box"
        )
        killed_home = f.homes / "build-codex"
        killed_mark = f.homes / "build-codex.open"
        assert (killed_home / LOGIN).exists(), "the killed builder had no login"
        assert killed_mark.exists(), "the killed builder's home was not marked open"
        _ = (killed_home / "notes.md").write_bytes(b"the builder's own\n")
        left_stuck = f.homes / "stuck-build-codex-0badf00d"
        (left_stuck / ".codex" / "sessions").mkdir(parents=True)
        _ = (left_stuck / ".codex" / "sessions" / "old.jsonl").write_bytes(b"old\n")
        left_held = _tree(left_stuck)

        children.end(f, {"pid": child.pid})
    finally:
        if child.poll() is None:
            child.kill()
        _ = child.wait()
    assert child.returncode == -signal.SIGKILL, child.returncode
    assert _logins(f.homes) == [], "a login the killed call carried in outlived end"
    assert not killed_home.is_symlink() and killed_home.is_dir()
    assert (killed_home / "notes.md").read_bytes() == b"the builder's own\n"
    assert killed_mark.is_file(), "end removed the killed builder's open mark"
    assert _tree(left_stuck) == left_held, "end touched a home set aside"


def test_a_home_that_could_not_be_set_aside_is_never_a_builders_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Codex build whose container would not end, and whose home could not be renamed then: once the homes
    folder takes a rename again, the next build starts in a new, empty build-codex and the old home lies untouched
    as stuck-build-codex-<random> (the review of spec 014, b389e5464b7a)."""
    assert creds is not None, "rudnik/creds.py does not exist"
    env = kit.home(tmp_path)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    for name in list(os.environ):
        if name.startswith(VENDOR_PREFIXES):
            monkeypatch.delenv(name)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    host_login = Path(env["HOME"]) / LOGIN
    host_login.parent.mkdir(parents=True)
    conf.write_atomic(
        host_login,
        json.dumps({"tokens": {"access_token": ACCESS, "refresh_token": REFRESH}}),
    )

    state = conf.state_dir().resolve()
    tree = state / "trees" / "f"
    homes = state / "features" / "f" / "homes"
    for folder in (tree, homes):
        folder.mkdir(parents=True)
    out = tree / "seen"
    build = homes / "build-codex"
    _ = kit.model(
        tmp_path,
        "codex",
        _answer(out, "c-first", homes, _session("c-first")),
        _answer(out, "c-stuck", homes, _session("c-stuck")),
        _answer(out, "c-next", homes),
    )
    row = dict(vendors.load()["codex"])
    model = cast("dict[str, str]", row["models"])["build"]

    def attempt() -> call.Result:
        box = creds.box(tree, "build", homes, "build")  # pyright: ignore[reportOptionalMemberAccess]
        return call.attempt(
            "codex", row, model, "Do the build.", cwd=tree, timeout=LONG, box=box
        )

    assert attempt().state == "ok"
    _saw_its_own_login(out, "c-first", build)

    real = sandbox.wrapper
    raised: list[sandbox.Cannot] = []
    refused: list[str] = []

    @contextlib.contextmanager
    def would_not_end(
        tree: Path,
        kind: str,
        home: Path | None = None,
        deps: Path | None = None,
        hosts: list[str] | None = None,
    ) -> Iterator[sandbox.Wrap]:
        with real(tree, kind, home, deps, hosts) as wrap:
            try:
                yield wrap
            finally:
                raised.append(sandbox.Cannot("the container would not end"))
                raise raised[-1]

    def no_write_to(moved: object) -> object:
        """os.rename or os.replace as they behave while the homes folder lacks write permission."""

        def denied(src: object, *args: object, **kwargs: object) -> object:
            name = os.fsdecode(cast("str", src))
            if "build-codex" in name:
                refused.append(name)
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), name)
            return cast("Callable[..., object]", moved)(src, *args, **kwargs)

        return denied

    with monkeypatch.context() as patch:
        patch.setattr(sandbox, "wrapper", would_not_end)
        patch.setattr(os, "rename", no_write_to(os.rename))
        patch.setattr(os, "replace", no_write_to(os.replace))
        with pytest.raises(sandbox.Cannot) as stopped:
            _ = attempt()
    assert raised and stopped.value is raised[0]
    assert refused, "the home was never set aside"
    assert (out / "c-stuck" / "login").exists(), "the stuck call had no login"
    assert _logins(homes) == [], (
        "the login stayed in a home whose container would not end"
    )
    held = _tree(build)
    assert held.get(".codex/sessions/c-stuck.jsonl") == b"c-stuck\n"

    # The homes folder takes a rename again: the old home is never a builder's again.
    assert attempt().state == "ok"
    _saw_its_own_login(out, "c-next", build)
    assert set(_lines(out, "c-next", "files")) <= {f"./{LOGIN}"}, (
        "the next build ran in the home whose container would not end"
    )
    stuck = sorted(homes.glob("stuck-build-codex-*"))
    assert len(stuck) == 1, sorted(p.name for p in homes.iterdir())
    assert _tree(stuck[0]) == held, "a stuck home was swept into or changed again"
    assert _logins(homes) == []


# Spec 212: what README.md may hold at most, and creds.py.
README_MAX_LINES = 152
CREDS_MAX_LINES = 400
GIT_HOSTS = re.compile(r"(?i)github|gitlab|bitbucket|codeberg|git\.[a-z]")


def test_a_seats_call_reaches_its_vendors_hosts_and_what_config_toml_allows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 212: through the fake runtime, a seat's call goes through sandbox.wrapper with the hosts its vendor
    names, and the proxy the runtime was asked to start passes those and the registries, or [network] allow's
    hosts in their place; an allow that is no list of host names is refused naming config.toml. README.md says
    what a sandbox reaches, and creds.py keeps its bound."""
    assert creds is not None, "rudnik/creds.py does not exist"
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in list(os.environ):
        if name.startswith(VENDOR_PREFIXES):
            monkeypatch.delenv(name)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    runtime = Runtime(tmp_path)
    state = conf.state_dir().resolve()
    tree = state / "trees" / "f"
    homes = state / "features" / "f" / "homes"
    for folder in (tree, homes):
        folder.mkdir(parents=True)

    real = sandbox.wrapper
    given: list[tuple[str, list[str] | None]] = []

    @contextlib.contextmanager
    def seen(
        tree: Path,
        kind: str,
        home: Path | None = None,
        deps: Path | None = None,
        hosts: list[str] | None = None,
    ) -> Iterator[sandbox.Wrap]:
        given.append((kind, hosts))
        with real(tree, kind, home, deps, hosts) as wrap:
            yield wrap

    monkeypatch.setattr(sandbox, "wrapper", seen)

    def named(seat: str) -> list[str]:
        """The hosts the seat's vendor table names."""
        hosts = vendors.load()[seat].get("hosts")
        assert isinstance(hosts, list) and hosts, f"vendor {seat} names no hosts"
        listed = [h for h in cast("list[object]", hosts) if isinstance(h, str) and h]
        assert len(listed) == len(hosts), (seat, hosts)
        return listed

    def reached(seat: str, kind: str, role: str) -> list[str]:
        """The hosts of the one proxy the runtime was asked to start for the seat's call, which joins it."""
        before = len(runtime.calls())
        with creds.box(tree, kind, homes, role)(seat) as wrap:  # pyright: ignore[reportOptionalMemberAccess]
            cmd = wrap([seat, "-p"], {"LANG": "C.UTF-8"})
            _, proxy = _egress(cmd)
        assert given and given[-1][0] == kind, given
        hosts = given[-1][1]
        assert hosts is not None and set(hosts) == set(named(seat)), (seat, given)
        started = _proxies(runtime.calls()[before:])
        assert len(started) == 1 and proxy in started[0], started
        at = started[0].index("python3")
        assert started[0][at + 3] == PROXY_PORT, started[0]
        return started[0][at + 4 :]

    # No [network] allow: the seat's hosts and the registries, a builder's and a reviewer's alike.
    for seat, kind, role in (("claude", "build", "build"), ("codex", "read", "review")):
        passes = reached(seat, kind, role)
        assert set(passes) == {*named(seat), *REGISTRIES}, (seat, passes)

    # A finite allow replaces the registries.
    conf.write_atomic(conf.mine_path(), '[network]\nallow = ["a.example"]\n')
    for seat, kind, role in (("claude", "build", "build"), ("codex", "read", "review")):
        passes = reached(seat, kind, role)
        assert set(passes) == {*named(seat), "a.example"}, (seat, passes)
        assert not set(passes) & set(REGISTRIES), (seat, passes)

    # An allow that is no list of host names: the call is refused naming config.toml, and no proxy starts.
    conf.write_atomic(conf.mine_path(), "[network]\nallow = [1]\n")
    before = len(runtime.calls())
    with (
        pytest.raises(cli.Refused) as refused,
        creds.box(tree, "build", homes, "build")("claude"),
    ):  # pyright: ignore[reportOptionalMemberAccess]
        pass
    assert "config.toml" in str(refused.value), refused.value
    assert _proxies(runtime.calls()[before:]) == [], runtime.calls()[before:]

    # README.md says what a build or review sandbox reaches, through its call's own proxy, and names no git host.
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= README_MAX_LINES, len(text.splitlines())
    chunks = re.split(r"\n\s*\n|\n(?=\s*[-*] )", text)
    told = "\n".join(
        c
        for c in chunks
        if any(word in c.lower() for word in ("[network]", "registr", "proxy"))
    )
    for said in (
        "[network] allow",
        '["*"]',
        "config.toml",
        "proxy",
        "registr",
        "vendor",
    ):
        assert said in told, f"README.md never says {said!r} of a sandbox's reach"
    assert not GIT_HOSTS.search(told), told

    # creds.py keeps its bound.
    lines = (ROOT / "rudnik" / "creds.py").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= CREDS_MAX_LINES, len(lines)


def _proxied_box(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Runtime, Path, Path]:
    """A box on the fake runtime, as the spec 212 walk has it: the runtime, a tree and its homes folder."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    for name in list(os.environ):
        if name.startswith(VENDOR_PREFIXES):
            monkeypatch.delenv(name)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    runtime = Runtime(tmp_path)
    state = conf.state_dir().resolve()
    tree, homes = state / "trees" / "f", state / "features" / "f" / "homes"
    for folder in (tree, homes):
        folder.mkdir(parents=True)
    return runtime, tree, homes


def _passed(runtime: Runtime, tree: Path, homes: Path) -> list[str]:
    """The hosts the one proxy started for a claude build call passes."""
    assert creds is not None
    before = len(runtime.calls())
    with creds.box(tree, "build", homes, "build")("claude") as wrap:
        _, proxy = _egress(wrap(["claude", "-p"], {"LANG": "C.UTF-8"}))
    started = _proxies(runtime.calls()[before:])
    assert len(started) == 1 and proxy in started[0], started
    return started[0][started[0].index("python3") + 4 :]


def test_a_seats_proxy_passes_no_git_host_of_its_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 212: the tree comes in bundles, so its git origin's host is never among the hosts a call's proxy passes."""
    runtime, tree, homes = _proxied_box(tmp_path, monkeypatch)
    for args in (
        ["init", "-q"],
        ["remote", "add", "origin", "https://git.example.org/me/proj.git"],
    ):
        _ = subprocess.run(
            ["git", "-C", str(tree), *args], check=True, capture_output=True
        )
    passes = _passed(runtime, tree, homes)
    assert "git.example.org" not in passes, passes
    assert set(passes) == {"api.anthropic.com", *REGISTRIES}, passes


# Strings that are no host name: blank, an empty or too long label, a hyphen at a label's end, too long, non-ASCII
# (U+212A KELVIN SIGN, which (?i)[a-z] matches), a trailing dot, and an address.
NO_HOST_NAMES = (
    " ",
    "a .example",
    "\t",
    "a..example",
    ".a.example",
    "a.example.",
    "a.-b.example",
    "a-.example",
    "x" * 64 + ".example",
    ".".join(["a" * 63] * 4),
    "\u212a.example",
    "192.0.2.1",
)


def test_a_malformed_host_is_no_host_name_in_allow_or_a_vendors_hosts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 212: an entry of [network] allow that is no host name is refused naming config.toml; one in a vendor's
    hosts is passed to no proxy."""
    runtime, tree, homes = _proxied_box(tmp_path, monkeypatch)
    for malformed in NO_HOST_NAMES:
        conf.write_atomic(
            conf.mine_path(), conf.dump({"network": {"allow": [malformed]}})
        )
        before = len(runtime.calls())
        with pytest.raises(cli.Refused, match=r"config\.toml"):
            _ = _passed(runtime, tree, homes)
        assert _proxies(runtime.calls()[before:]) == [], malformed
    conf.write_atomic(
        conf.mine_path(),
        conf.dump(
            {
                "network": {"allow": ["a.example"]},
                "vendors": {"claude": {"hosts": [*NO_HOST_NAMES, "api.anthropic.com"]}},
            }
        ),
    )
    assert _passed(runtime, tree, homes) == ["api.anthropic.com", "a.example"]
