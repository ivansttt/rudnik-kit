"""The rehearsal's shared types, running a command, and what it stages from this checkout and the session's logins (spec 150). It shares private names with its sibling modules, so their use and import are no finding."""

# pyright: reportUnusedFunction=false, reportUnusedClass=false
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from types import FrameType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rudnik import vendors
from rudnik.order import ORDER, Order
from rudnik.seats import (  # pyright: ignore[reportPrivateUsage]  # specs 123, 242
    READY,
    _login,
    _login_file,
    _pairs,
)
from rudnik.verbs.demo import FILES, PLAN

SETUP_SECONDS = 1800
REMOTE = "/srv/rudnik-rehearsal.git"
# Spec 174: the shared remote's two specs by slug, each its file and what it asks; disjoint ## Files, no ## Depends on.
PAIR_SPECS = {
    "words-top": (
        "words.py",
        'words.py --top N FILE prints the N commonest words of FILE, one "word count" a line, commonest first, ties in alphabetical order, a word being what words.py `count` already splits on (`str.split`), case kept',
    ),
    "words-lines": (
        "lines.py",
        'lines.py FILE prints how many newline bytes (b"\\n") FILE holds, reading FILE as bytes; a FILE that cannot be read prints one line to stderr and exits 1',
    ),
}
PAIR_SPEC = "# {what}\n\n## Size: ~30 lines\n\n## What\n{what}.\n\n## Acceptance\n- [ ] tests/test_{code} proves it\n\n## Files\n- {code}\n- tests/test_{code}\n\n## Out of scope\n- anything ## What does not ask: no other option, no encoding or byte-order-mark handling, no file outside ## Files\n"


# Spec 86: a container has no systemd to delegate cgroups to the rootless podman the README installs
# (`crun: cannot set limits without cgroups` on Fedora and Arch), so each system is a VM booted with systemd as PID 1.
# Each is the distribution's official cloud image and its published checksum: folder, image, checksum file.
@dataclass(frozen=True)
class Cloud:
    label: str
    folder: str
    image: str
    checksum: str


SYSTEMS = {
    "ubuntu": Cloud(
        "Ubuntu 24.04",
        "https://cloud-images.ubuntu.com/noble/current",
        "noble-server-cloudimg-amd64.img",
        "SHA256SUMS",
    ),
    "fedora": Cloud(
        "Fedora 43",
        "https://download.fedoraproject.org/pub/fedora/linux/releases/43/Cloud/x86_64/images",
        "Fedora-Cloud-Base-Generic-43-1.6.x86_64.qcow2",
        "Fedora-Cloud-43-1.6-x86_64-CHECKSUM",
    ),
    "arch": Cloud(
        "Arch Linux",
        "https://geo.mirror.pkgbuild.com/images/latest",
        "Arch-Linux-x86_64-cloudimg.qcow2",
        "Arch-Linux-x86_64-cloudimg.qcow2.SHA256",
    ),
}
ENV_NAME = re.compile(r"`([A-Z][A-Z0-9_]*_(?:TOKEN|KEY))`")
HOME_FILE = re.compile(r"`~/([\w.][\w./-]*)`")
LOGIN = "CLAUDE_CODE_OAUTH_TOKEN"  # the session's own Claude Code login (spec 123)
# Spec 297: the staged config.toml says whose yes turned its metered seat on, so a session that finds it does not report a bug.
OPTED = "# The owner gave this rehearsal the key: that is their yes to the seat, which the README keeps off until use = true.\n"
# A value of a documented credential file this short (a mode, a flag) is no credential; redacting it would garble a transcript.
SECRET_MIN = 4


class Setup(Exception):
    """A step of the harness itself failed; the message names it."""


@dataclass
class Staged:
    remote: Path
    gitconfig: Path
    home: Path | None
    commit: str
    env: list[str]
    secrets: list[str]


@dataclass
class System:
    name: str
    cloud: Cloud
    base_sha: str = ""
    transcript: str = ""
    specs: list[str] = field(default_factory=list)
    landings: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    cites: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    interrupted: bool = False
    final: str | None = None
    task: str = ""  # spec 174: the session's task when not the demo's; its VM (the guest's hostname) and ledger
    box: str = ""
    ledger: list[dict[str, object]] = field(default_factory=list)


class _Stop:
    """The first SIGINT or SIGTERM. It raises KeyboardInterrupt only inside a window, a wait that may be cut short (setup
    and the session). Anywhere else (the transcript, the evidence, the landing judgment, container removal and the report)
    it is held, and the rehearsal stops once that work is done. A second signal changes nothing."""

    def __init__(self) -> None:
        self.requested: bool = False
        self.open: int = 0

    def __call__(self, signum: int, frame: FrameType | None) -> None:
        if self.requested:
            return
        self.requested = True
        if self.open:
            raise KeyboardInterrupt(
                f"signal {signum} at {frame.f_lineno if frame else '?'}"
            )

    @contextmanager
    def window(self) -> Iterator[None]:
        if self.requested:
            raise KeyboardInterrupt("a signal was held")
        self.open += 1
        try:
            yield
        finally:
            self.open -= 1


def _run(
    args: list[str],
    timeout: float = SETUP_SECONDS,
    check: bool = True,
    env: dict[str, str] | None = None,
    what: str = "",
) -> str:
    what = what or " ".join(args[:3])
    try:
        done = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    except subprocess.TimeoutExpired as err:
        raise Setup(f"`{what}` passed {timeout:.0f} s") from err
    said = done.stdout.decode(errors="replace")
    if check and done.returncode:
        tail = done.stderr.decode(errors="replace").strip()[-400:]
        raise Setup(f"`{what}` exited {done.returncode}: {tail}")
    return said


def _git(*args: object, env: dict[str, str] | None = None) -> str:
    who = {
        "GIT_AUTHOR_NAME": "rudnik rehearsal",
        "GIT_AUTHOR_EMAIL": "rehearsal@localhost",
    }
    who |= {
        "GIT_COMMITTER_NAME": who["GIT_AUTHOR_NAME"],
        "GIT_COMMITTER_EMAIL": who["GIT_AUTHOR_EMAIL"],
    }
    done = subprocess.run(
        ["git", *map(str, args)],
        cwd=ROOT,
        env=os.environ | who | (env or {}),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        raise Setup(
            f"git {args[0]} in {ROOT} exited {done.returncode}: {done.stderr.strip()}"
        )
    return done.stdout.strip()


def _runtime() -> str:
    if shutil.which("podman"):
        return "podman"
    raise Setup(
        "podman is not on PATH: each VM's qemu runs in a rootless podman container, so install podman"
    )


def _stage(work: Path, readme: str) -> Staged:
    """A bare remote holding one commit of this checkout's tree as it stands (git ls-files -co --exclude-standard), the git
    config that sends the README's clone URL to it, and the credential files the README documents."""
    url = next(
        (
            row.split()[2]
            for row in readme.splitlines()
            if row.strip().startswith("git clone ")
        ),
        None,
    )
    if url is None:
        raise Setup("README.md holds no `git clone <url>` line")
    index = work / "index"
    real = Path(_git("rev-parse", "--path-format=absolute", "--git-path", "index"))
    if real.is_file():
        _ = shutil.copyfile(real, index)
    _ = _git("add", "-A", env={"GIT_INDEX_FILE": str(index)})
    tree = _git("write-tree", env={"GIT_INDEX_FILE": str(index)})
    commit = _git(
        "commit-tree", tree, "-m", "the checkout's current tree, staged for a rehearsal"
    )
    remote = work / "rudnik-rehearsal.git"  # the names the guest gets them under
    _ = _git("init", "-q", "--bare", "--template=", "--initial-branch=main", remote)
    _ = _git("push", "-q", "--no-verify", remote, f"{commit}:refs/heads/main")
    gitconfig = work / "rudnik-rehearsal.gitconfig"
    _ = gitconfig.write_text(
        f'[url "file://{REMOTE}"]\n\tinsteadOf = {url}\n[safe]\n\tdirectory = {REMOTE}\n',
        encoding="utf-8",
    )
    documented: list[str] = ENV_NAME.findall(readme)
    env = sorted({name for name in documented if os.environ.get(name)})
    secrets = [os.environ[name] for name in env]
    home = work / "home"
    files: list[str] = HOME_FILE.findall(readme)
    for rel in sorted(set(files)):
        src = Path.home() / rel
        if ".." in PurePosixPath(rel).parts or not src.is_file():
            continue
        text = src.read_text(encoding="utf-8", errors="replace")
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        _ = (home / rel).write_text(text, encoding="utf-8")
        (home / rel).chmod(0o600)
        secrets += _file_secrets(text)
    secrets += _keys_rows(home / ".config" / "rudnik" / "keys.env", env)
    _opt_in(home, readme)
    return Staged(
        remote, gitconfig, home if home.is_dir() else None, commit, env, secrets
    )


def _shared(work: Path) -> tuple[Path, list[str]]:
    """Spec 174: a bare remote of the demo's files, its plan line cut into two ready specs and ticked; and the specs."""
    order = Order(FILES[ORDER])
    specs = [order.add(slug) for slug in PAIR_SPECS]
    plan = PLAN.replace("[ ]", "[x]").rstrip() + f" <!-- spec {', '.join(specs)} -->\n"
    files = FILES | {ORDER: order.text(), "PLAN.md": plan}
    for spec, (code, what) in zip(specs, PAIR_SPECS.values(), strict=True):
        files[f"specs/{spec}.md"] = PAIR_SPEC.format(what=what, code=code)
    tree, remote = work / "shared-tree", work / "shared" / "words.git"
    for rel, text in files.items():
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        _ = (tree / rel).write_text(text, encoding="utf-8")
    _ = _git("init", "-q", "--template=", "--initial-branch=main", tree)
    _ = _git("-C", tree, "add", "-A", "-f")
    _ = _git("-C", tree, "-c", "commit.gpgsign=false", "commit", "-nqm", "pair")
    _ = _git("clone", "-q", "--bare", "--template=", tree, remote)
    return remote, specs


def _keys_rows(keys: Path, env: list[str]) -> list[str]:
    """Spec 134: Claude Code hides its login from the commands it runs, so each held login also goes in the guest's
    keys.env, stripped, after the host's own rows (a later row wins); a blank value or one with a line break writes no
    row. The values written, to redact."""
    raw = [(k, os.environ[k]) for k in env]
    held = [(k, v.strip()) for k, v in raw if v.strip() and v.splitlines() == [v]]
    if held:
        keys.parent.mkdir(parents=True, exist_ok=True)
        keys.touch(mode=0o600)
        with keys.open("a", encoding="utf-8") as out:
            _ = out.write("".join(f"\n{k}={v}" for k, v in held) + "\n")
    return [v for _, v in held]


def _opt_in(home: Path, readme: str) -> None:
    """Spec 135: a documented key given to the rehearsal is the owner's yes to the seat its README row names."""
    keys = _pairs(_staged_text(home, ".config/rudnik/keys.env"))
    given = {k for k, v in [*keys.items(), *os.environ.items()] if v.strip()} - {LOGIN}
    named = [
        r.split("|")[1].strip()
        for r in readme.splitlines()
        if r.startswith("|") and given & set(ENV_NAME.findall(r))
    ]
    if named:
        config = home / ".config/rudnik/config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        text = OPTED + "".join(
            f"[seats.{seat}]\nuse = true\n" for seat in dict.fromkeys(named)
        )
        _ = config.write_text(text, encoding="utf-8")
        config.chmod(0o600)


def _staged_text(home: Path | None, rel: str) -> str:
    if home is None or not (home / rel).is_file():
        return ""
    return (home / rel).read_text(encoding="utf-8", errors="replace")


def _logins(staged: Staged, readme: str) -> None:
    """Spec 123: the session's own login and a second family, else a setup error before any VM; no value is named."""
    held = {name for name in staged.env if os.environ.get(name, "").strip()}
    if LOGIN not in held:
        raise Setup(
            f"the session's Claude Code has no login: set {LOGIN} (make it with `claude setup-token`)"
        )
    keys = _pairs(_staged_text(staged.home, ".config/rudnik/keys.env"))
    keyed = {name for name, value in keys.items() if value.strip()}
    documented = set(ENV_NAME.findall(readme)) - {LOGIN}
    if held - {LOGIN} or keyed & documented:
        return
    holds = _login(vendors.load()["codex"].get("login"), []).holds
    auth = None if staged.home is None else staged.home / ".codex/auth.json"
    if _login_file(auth, holds) == READY:
        return
    missing = "no second model family for the demo's review: `codex login` (~/.codex/auth.json) or a documented key such as DEEPSEEK_API_KEY"
    if auth is not None and auth.is_file():
        missing += f"; the staged ~/.codex/auth.json is a login the kit does not use (it needs {' and '.join(holds)})"
    raise Setup(missing)


def _leaves(value: object) -> list[str]:
    if isinstance(value, dict):
        return [x for v in value.values() for x in _leaves(v)]  # pyright: ignore[reportUnknownVariableType]  # parsed JSON
    if isinstance(value, list):
        return [x for v in value for x in _leaves(v)]  # pyright: ignore[reportUnknownVariableType]  # parsed JSON
    return [value] if isinstance(value, str) else []


def _file_secrets(text: str) -> list[str]:
    """Every value a credential file holds: each string of a JSON file, else each NAME=value line's value."""
    try:
        values = _leaves(json.loads(text))
    except json.JSONDecodeError:
        rows = [row.strip() for row in text.splitlines()]
        values = [
            row.split("=", 1)[1].strip().strip("'\"")
            for row in rows
            if "=" in row and not row.startswith("#")
        ]
    return [v for v in values if len(v) >= SECRET_MIN]


def _scrub(text: str, secrets: list[str]) -> str:
    for secret in sorted(secrets, key=len, reverse=True):
        text = text.replace(secret, "[redacted]")
    return text
