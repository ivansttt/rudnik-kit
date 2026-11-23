"""The real kit (spec 040): a scratch home whose two models are scripted, and whose image, sandboxes, homes, git and loop
are the shipped ones, on the box's own podman or docker.

`one` (family kit-one) plans and builds, and logs in with a file; `two` (family kit-two) reviews, finds nothing, and logs in
with a token. Each `install` line writes its fixed script into the image as its CLI (spec 013), so every call runs in a
container. The runtime is reached through a door on the kit's PATH that runs it as the user runs it (their home, so their
store) and notes each container the kit starts, so the test asks the runtime about the kit's containers alone; a run of
the demo's check is inspected while it runs.
"""

import base64
import json
import os
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Self, cast

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rudnik import conf, order, vendors

RUNTIMES = ("podman", "docker")
TWO_TOKEN = "TWO_KIT_TOKEN"
MARK = "KIT_REAL_MARK"
# What of the host's environment the scratch home keeps: no login, key or vendor variable of the user's reaches it.
KEPT = ("LANG", "LC_ALL", "TZ", "TMPDIR", "XDG_RUNTIME_DIR")
WATCHED = "unittest"  # a container whose command holds it is inspected while it runs
QUERY_SECONDS = 120
LOGINS = (".one", "login.json")

SPEC = """# words.py --top N

## Size: ~30 lines

## What
`python3 words.py --top N FILE` prints the N most frequent words of FILE with their counts, as the plan asks.

## Acceptance
- [ ] `test_the_most_frequent_words_come_first` passes.

## Files
- words.py
- tests/test_words_top.py
"""
PLAN_ANSWER = json.dumps(
    {"specs": [{"id": "a", "slug": "words-top", "needs": [], "text": SPEC}]}
)

WORDS = '''"""Count the words of a text: `python3 words.py FILE` prints how many; `--top N FILE` the N most frequent."""

import collections
import sys

USAGE_EXIT = 2


def count(text: str) -> int:
    """The number of words in text, a word being a run of non-space characters."""
    return len(text.split())


def top(text: str, n: int) -> list[tuple[str, int]]:
    """The n most frequent words of text with their counts, most frequent first."""
    return collections.Counter(text.split()).most_common(n)


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "--top" and argv[1].isdigit():
        with open(argv[2], encoding="utf-8") as file:
            for word, times in top(file.read(), int(argv[1])):
                print(word, times)
        return 0
    if len(argv) != 1:
        print("usage: python3 words.py [--top N] FILE", file=sys.stderr)
        return USAGE_EXIT
    with open(argv[0], encoding="utf-8") as file:
        print(count(file.read()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''

# The builder's test, named as the spec names it; the kit's own files define no test, so its name is filled in.
TOP_TEST = "test_" + "the_most_frequent_words_come_first"
TEST_TOP = """import time
import unittest

import words


class TopTest(unittest.TestCase):
    def @NAME@(self) -> None:
        # Held three seconds, so the kit can ask the runtime about the container the check runs in.
        time.sleep(3)
        self.assertEqual(words.top("a b a c a b", 2), [("a", 3), ("b", 2)])


if __name__ == "__main__":
    unittest.main()
"""

# `one`: no readable login in its container's home, no answer. A prompt (or the spec a build prompt names) that holds the
# word stall appends the login's word to /work/alive every second, for ever; a plan prompt gets the one spec; a build
# prompt the fixed change and its test, which carries the word; anything else (the doctor's call) gets `ok`.
ONE = """#!/bin/sh
[ "$1" = --version ] && { echo "one 1.0.0"; exit 0; }
login="$HOME/.one/login.json"
word=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["seen"])' "$login") \\
    || { echo "one: not logged in: no $login" >&2; exit 3; }
prompt=$(cat)
spec=$(printf '%s\\n' "$prompt" | sed -n 's|.*Read specs/\\([^ ]*\\)\\.md.*|\\1|p' | head -n 1)
if printf '%s\\n' "$prompt" | grep -qw stall || { [ -n "$spec" ] && grep -qsw stall "specs/$spec.md"; }; then
    while :; do echo "$word" >> /work/alive; sleep 1; done
fi
case $prompt in
*"Cut this line"*)
    cat <<'KIT_PLAN'
@PLAN@
KIT_PLAN
    exit 0 ;;
esac
[ -n "$spec" ] || { echo ok; exit 0; }
cat > words.py <<'KIT_WORDS'
@WORDS@KIT_WORDS
printf '# seen %s\\n' "$word" > tests/test_words_top.py
cat >> tests/test_words_top.py <<'KIT_TEST'
@TEST@KIT_TEST
git add words.py tests/test_words_top.py && git commit -q -m "words.py --top N" && echo "committed words.py --top N"
"""
TWO = f"""#!/bin/sh
[ "$1" = --version ] && {{ echo "two 1.0.0"; exit 0; }}
[ -n "${TWO_TOKEN}" ] || {{ echo "two: not logged in" >&2; exit 3; }}
cat > /dev/null
echo '{{"findings": []}}'
"""

# The door to the real runtime: the user's home and runtime folder, each container's name noted, and the watched check
# inspected while it runs (in the background, its output nowhere a caller reads).
DOOR = """#!/bin/sh
HOME={home}; export HOME
{runtime_dir}
if [ "$1" = run ]; then
    name= prev= watch=
    for arg in "$@"; do
        [ "$prev" = --name ] && name=$arg
        case $arg in *{watched}*) watch=1 ;; esac
        prev=$arg
    done
    [ -z "$name" ] || echo "$name" >> {names}
    if [ -n "$name" ] && [ -n "$watch" ]; then
        (
            n=0
            while [ $n -lt 600 ]; do
                if {real} container inspect "$name" > {inspected}/"$name".part 2>/dev/null; then
                    mv {inspected}/"$name".part {inspected}/"$name".json; exit 0
                fi
                sleep 0.05; n=$((n + 1))
            done
        ) < /dev/null > /dev/null 2>&1 &
    fi
fi
exec {real} "$@"
"""
RUDNIK = """#!/bin/sh
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""
# `python3 -m pytest` caught before it runs: the bound it would have and every argument it would get, one a line.
PYTHON_DOOR = """#!/bin/sh
if [ "$1" = -m ] && [ "$2" = pytest ]; then
    {{ echo "FLEET_UNIT_SECONDS=${{FLEET_UNIT_SECONDS-}}"; shift 2; printf '%s\\n' "$@"; echo; }} >> {caught}
    exit 0
fi
exec {real} "$@"
"""


def _script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def _install(name: str, text: str) -> str:
    packed = base64.b64encode(text.encode()).decode()
    where = f"/usr/local/bin/{name}"
    return f"printf %s {packed} | base64 -d > {where} && chmod 755 {where}"


def _vendor(
    name: str, family: str, writes: bool, script: str, login: conf.Table
) -> conf.Table:
    model = f"{name}-model"
    return {
        "family": family,
        "writes": writes,
        "metered": False,
        "command": [name, "--model", "{model}"],
        "install": _install(name, script),
        "models": {"build": model, "review": model, "plan": model},
        "login": login,
        "hosts": [f"{name}.example.com"],
    }


def first(text: str) -> conf.Table:
    """The first object of an `inspect`'s JSON list."""
    listed: object = json.loads(text)  # pyright: ignore[reportAny]
    items = cast("list[object]", listed) if isinstance(listed, list) else []
    item = items[0] if items else None
    assert conf.is_table(item), text
    return item


class Kit:
    """A scratch home on the box's disk, with `one`, `two`, the runtime's door and `rudnik` on its PATH."""

    def __init__(self) -> None:
        self.host: dict[str, str] = dict(os.environ)
        found = {name: shutil.which(name) for name in RUNTIMES}
        self.runtimes: dict[str, str] = {
            name: path for name, path in found.items() if path
        }
        assert self.runtimes, (
            "no podman or docker on PATH: the real suite fails on a box with no runtime"
        )
        cache = Path(self.host.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        cache.mkdir(parents=True, exist_ok=True)
        # On the disk, not a tmpfs: doctor asks for 20 GB free under the state.
        self.root: Path = Path(
            tempfile.mkdtemp(prefix="rudnik-real-", dir=cache)
        ).resolve()
        self.home: Path = self.root / "home"
        self.state: Path = self.root / "state"
        self.config: Path = self.root / "config"
        self.bin: Path = self.root / "bin"
        # One name a line, each container the kit ran; the watched check's container as the runtime reported it.
        self.names: Path = self.root / "containers"
        self.inspected: Path = self.root / "inspected"
        for folder in (self.home, self.inspected):
            folder.mkdir(parents=True)
        self.names.touch()
        self.word: str = secrets.token_hex(6)
        self.login: Path = self.home.joinpath(*LOGINS)
        self.login.parent.mkdir()
        refresh = f"kit-refresh-{secrets.token_hex(6)}"
        _ = self.login.write_text(
            json.dumps({"tokens": {"refresh_token": refresh}, "seen": self.word}),
            encoding="utf-8",
        )
        self.login_bytes: bytes = self.login.read_bytes()

        runtime_dir = self.host.get("XDG_RUNTIME_DIR")
        for name, real in self.runtimes.items():
            _script(
                self.bin / name,
                DOOR.format(
                    home=shlex.quote(str(Path.home())),
                    runtime_dir=f"XDG_RUNTIME_DIR={shlex.quote(runtime_dir)}; export XDG_RUNTIME_DIR"
                    if runtime_dir
                    else "",
                    watched=WATCHED,
                    names=shlex.quote(str(self.names)),
                    inspected=shlex.quote(str(self.inspected)),
                    real=shlex.quote(real),
                ),
            )
        one = (
            ONE.replace("@PLAN@", PLAN_ANSWER)
            .replace("@WORDS@", WORDS)
            .replace("@TEST@", TEST_TOP.replace("@NAME@", TOP_TEST))
        )
        _script(self.bin / "one", one)
        _script(self.bin / "two", TWO)
        _script(self.bin / "rudnik", RUDNIK.format(python=shlex.quote(sys.executable)))

        # Every shipped vendor hidden, whatever CLI the box has: the seats are `one` and `two` alone.
        hidden: conf.Table = {
            name: {"command": [f"/nonexistent/rudnik-real-hides-{name}"]}
            for name in vendors.load()
        }
        one_login: conf.Table = {
            "kind": "file",
            "path": "~/" + "/".join(LOGINS),
            "holds": ["tokens.refresh_token", "seen"],
            "make": "one login",
        }
        two_login: conf.Table = {
            "kind": "token",
            "name": TWO_TOKEN,
            "make": "two setup-token",
        }
        mine: conf.Table = {
            "vendors": {
                **hidden,
                "one": _vendor("one", "kit-one", True, one, one_login),
                "two": _vendor("two", "kit-two", False, TWO, two_login),
            },
            "roles": {"plan": ["one"], "build": ["one"], "review": ["two"]},
        }
        self.config.mkdir(mode=0o700)
        _ = (self.config / conf.MINE).write_text(conf.dump(mine), encoding="utf-8")

        self.env: dict[str, str] = {
            name: value for name, value in self.host.items() if name in KEPT
        }
        self.env.update(
            HOME=str(self.home),
            RUDNIK_CONFIG=str(self.config),
            RUDNIK_STATE=str(self.state),
            RUDNIK_NO_ALERTS="1",
            PATH=os.pathsep.join([str(self.bin), self.host.get("PATH", "")]),
            PYTHONPATH=str(ROOT),
            GIT_CONFIG_GLOBAL="/dev/null",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GIT_AUTHOR_NAME="Kit Author",
            GIT_AUTHOR_EMAIL="kit@example.invalid",
            GIT_COMMITTER_NAME="Kit Author",
            GIT_COMMITTER_EMAIL="kit@example.invalid",
            **{TWO_TOKEN: f"kit-two-{secrets.token_hex(6)}", MARK: str(self.root)},
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def use(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """This process's environment becomes the scratch home's, whole."""
        for name in list(os.environ):
            if name not in self.env:
                monkeypatch.delenv(name)
        for name, value in self.env.items():
            monkeypatch.setenv(name, value)

    def rudnik(
        self, *args: str, timeout: float = 600
    ) -> subprocess.CompletedProcess[str]:
        """The installed `rudnik <args>` under the scratch home, with nothing on stdin."""
        return subprocess.run(
            [str(self.bin / "rudnik"), *args],
            env=self.env,
            cwd=self.root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def tick(self) -> None:
        done = self.rudnik("run", "--once", timeout=300)
        assert done.returncode == 0, (done.stdout, done.stderr)

    def runtime(self, *args: str) -> subprocess.CompletedProcess[str]:
        """The runtime init found, asked as the user asks it."""
        machine = tomllib.loads((self.config / conf.FOUND).read_text("utf-8")).get(
            "machine"
        )
        runtime = machine.get("runtime") if conf.is_table(machine) else None
        assert isinstance(runtime, str) and runtime in self.runtimes, machine
        return subprocess.run(
            [self.runtimes[runtime], *args],
            env=self.host,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=QUERY_SECONDS,
            check=False,
        )

    def containers(self, *, running: bool = False) -> list[str]:
        """Every container of the kit the runtime lists (running ones alone when asked)."""
        listed = self.runtime(
            "ps", *([] if running else ["--all"]), "--format", "{{.Names}}"
        )
        assert listed.returncode == 0, listed.stderr
        ours = set(self.names.read_text(encoding="utf-8").split())
        return sorted(set(listed.stdout.split()) & ours)

    def inspect(self, name: str) -> conf.Table:
        done = self.runtime("container", "inspect", name)
        assert done.returncode == 0, done.stderr
        return first(done.stdout)

    def running_on(self, tree: Path) -> list[str]:
        """The kit's running containers whose /work is tree."""
        found: list[str] = []
        for name in self.containers(running=True):
            mounts = self.inspect(name).get("Mounts")
            for mount in (
                cast("list[object]", mounts) if isinstance(mounts, list) else []
            ):
                if (
                    conf.is_table(mount)
                    and mount.get("Destination") == "/work"
                    and Path(os.path.realpath(str(mount.get("Source"))))
                    == tree.resolve()
                ):
                    found.append(name)
        return found

    def image_id(self, tag: str) -> str:
        done = self.runtime("image", "inspect", "--format", "{{.Id}}", tag)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip().removeprefix("sha256:")

    def logins_under_state(self, paths: list[str]) -> list[Path]:
        """Every file under the state at a path a vendor names as a login (`~/<path>`)."""
        found: list[Path] = []
        for where in paths:
            tail = where.removeprefix("~/")
            found += [
                p
                for p in self.state.rglob(Path(tail).name)
                if p.as_posix().endswith("/" + tail)
            ]
        return found

    def remote(self, files: dict[str, str]) -> Path:
        """A bare repository whose main holds files in one commit."""
        bare = Path(tempfile.mkdtemp(prefix="remote-", suffix=".git", dir=self.root))
        work = Path(tempfile.mkdtemp(prefix="work-", dir=self.root))
        _ = self.git("init", "-q", "--bare", "-b", "main", str(bare))
        _ = self.git("init", "-q", "-b", "main", str(work))
        for name, text in files.items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text(text, encoding="utf-8")
        _ = self.git("-C", str(work), "add", "-A")
        _ = self.git("-C", str(work), "commit", "-q", "-m", "the kit's project")
        _ = self.git("-C", str(work), "push", "-q", str(bare), "main")
        return bare

    def push(
        self,
        bare: Path,
        make: Callable[[Callable[[str], str | None]], dict[str, str]],
        message: str,
    ) -> None:
        """Another clone of bare commits make's files on its main."""
        clone = Path(tempfile.mkdtemp(prefix="clone-", dir=self.root)) / "c"
        _ = self.git("clone", "-q", str(bare), str(clone))
        assert order.commit(clone, make, message) is not None

    def show(self, bare: Path, what: str) -> str:
        return self.git("--git-dir", str(bare), "show", what)

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", *args], env=self.env, capture_output=True, text=True, check=False
        )
        assert done.returncode == 0, (args, done.stderr)
        return done.stdout

    def story(self) -> str:
        """The last lines of every log under the state, for a failure's message."""
        parts: list[str] = []
        for log in sorted(self.state.rglob("*.log")):
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            parts.append(f"== {log.relative_to(self.state)}\n" + "\n".join(lines[-8:]))
        return "\n".join(parts)

    def python_door(self) -> tuple[Path, Path]:
        """A folder whose `python3` catches `-m pytest`, and the file it notes each catch in."""
        caught = self.root / "pytest-caught"
        real = shutil.which("python3", path=self.host.get("PATH")) or sys.executable
        door = self.root / "python-door"
        _script(
            door / "python3",
            PYTHON_DOOR.format(caught=shlex.quote(str(caught)), real=shlex.quote(real)),
        )
        return door, caught

    def close(self) -> None:
        """No process, container or file of the kit is left."""
        mark = f"{MARK}={self.root}\0".encode()
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit() or int(entry.name) == os.getpid():
                continue
            try:
                if mark in (entry / "environ").read_bytes():
                    os.kill(int(entry.name), signal.SIGKILL)
            except OSError:
                continue
        names = (
            self.names.read_text(encoding="utf-8").split()
            if self.names.exists()
            else []
        )
        for path in self.runtimes.values():
            for name in set(names):
                _ = subprocess.run(
                    [path, "rm", "--force", name],
                    env=self.host,
                    capture_output=True,
                    timeout=QUERY_SECONDS,
                    check=False,
                )
        _ = subprocess.run(
            ["chmod", "-R", "u+rwX", str(self.root)], capture_output=True, check=False
        )
        shutil.rmtree(self.root, ignore_errors=True)
