"""The settings plug-in (spec 281), opt-in: a user's ~/.claude kept the same on each of their boxes from a git repository
they name, `[settings] repo = "<git url>"` in config.toml. Without that line it does nothing.

Once every ten minutes, whatever project ticks it, the loop's tick commits what changed here, merges origin's main (the
newer commit wins where both changed one file) and pushes. Only CLAUDE.md, settings.json and the skills, agents and
commands folders travel: ~/.claude/.gitignore ignores everything else, so a login (.credentials.json), a history or a
project's notes never does. A staged line that looks like a token stops the sync before any commit; doctor then names
the file. On the first sync of a box, a file the repository holds replaces this box's, kept beside it as `<name>.local`.
It runs git in ~/.claude on the host only; a sandbox's home is made by the core, never by this plug-in."""

import re
import shutil
import subprocess
import time
from pathlib import Path

from rudnik import conf, stops

EVERY_SECONDS = 600
GIT_SECONDS = 120
IGNORED = "/*\n!/.gitignore\n!/CLAUDE.md\n!/settings.json\n!/skills/\n!/agents/\n!/commands/\n*.local\n"
# A token's shape, as the fleet kit's settings sync scans for it: Anthropic, GitHub, AWS keys, a private key, a login's token.
SECRET = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY|\"(accessToken|refreshToken)\"\s*:\s*\"[^\"]{20,}"
)
IDENTITY = ("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost")


class Stop(Exception):
    """A git step failed: the sync stops with its words."""


def _repo() -> str | None:
    table = conf.mine().get("settings")
    url = table.get("repo") if conf.is_table(table) else None
    return url if isinstance(url, str) and url else None


def _folder() -> Path:
    return conf.state_dir() / "settings"


def tick(_project: str) -> None:
    """One sync every EVERY_SECONDS at most; why it stopped, or nothing, kept for doctor."""
    url, stamp = _repo(), _folder() / "stamp"
    if url is None or (
        stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < EVERY_SECONDS
    ):
        return
    _folder().mkdir(parents=True, exist_ok=True)
    stamp.touch()
    try:
        said = sync(Path.home() / ".claude", url)
    except Stop as why:
        said = f"settings: {why}"
    conf.write_atomic(_folder() / "stopped", said + "\n")


def unset() -> str | None:
    """Doctor's line: why the last sync stopped; None when it did not, or no repo is named (spec 219's hook)."""
    path = _folder() / "stopped"
    said = (
        path.read_text(encoding="utf-8").strip() if _repo() and path.is_file() else ""
    )
    return said or None


def sync(home: Path, url: str) -> str:
    """One sync of home with url's main; why it stopped short, or ""."""
    fresh = not (home / ".git").exists()
    if fresh:
        home.mkdir(parents=True, exist_ok=True)
        _ = _out(home, "init", "-q", "-b", "main")
        _ = _out(home, "remote", "add", "origin", url)
    elif _git(home, "remote", "get-url", "origin").stdout.strip() != url:
        return f"settings: {home}'s origin is not {url}; nothing synced"
    if (
        not (home / ".gitignore").is_file()
        or (home / ".gitignore").read_text(encoding="utf-8") != IGNORED
    ):
        _ = (home / ".gitignore").write_text(IGNORED, encoding="utf-8")
    there = bool(
        _out(home, "ls-remote", "origin", "refs/heads/main").strip()
    )  # an empty repository: this box makes main
    if there:
        _ = _out(
            home, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"
        )
    if fresh and there:
        _join(home)
    stopped = _commit(home)
    if stopped:
        return stopped
    if there:
        _merge(home)
    if _git(home, "rev-parse", "-q", "--verify", "HEAD").returncode == 0:
        _ = _git(
            home, "push", "-q", "origin", "HEAD:refs/heads/main"
        )  # refused as moved: the next sync merges
    return ""


def _join(home: Path) -> None:
    """A box's first sync: what origin's main holds replaces this box's own, kept beside it as `<name>.local`."""
    for name in _out(home, "ls-tree", "-r", "--name-only", "origin/main").splitlines():
        if (home / name).is_file():
            _ = shutil.copyfile(home / name, home / f"{name}.local")
    _ = _out(home, "reset", "-q", "origin/main")
    _ = _out(home, "checkout", "-q", "--", ".")


def _commit(home: Path) -> str:
    """Stage what changed and commit it; a staged line that looks like a token unstages all and says which file, or ""."""
    _ = _out(home, "add", "-A")
    staged = _out(home, "-c", "core.quotePath=false", "diff", "--cached", "-U0")
    where = "a file"
    for line in staged.splitlines():
        if line.startswith("+++ "):
            where = _named(line[4:]) or where
        elif line.startswith("+") and SECRET.search(line):
            _ = _out(home, "reset", "-q")
            return f"settings: {where} holds a line that looks like a token; nothing committed or pushed"
    if staged:
        _ = _out(home, *IDENTITY, "commit", "-q", "-m", f"{stops.BOX} {time.strftime('%Y-%m-%d %H:%M', time.gmtime())}")  # fmt: skip
    return ""


def _named(header: str) -> str:
    """The path of a diff's `+++` header, `b/<path>` or, for a name git C-quotes, `"b/<path>"` (its escapes kept); "" for /dev/null."""
    if header.startswith('"b/') and header.endswith('"'):
        return header[3:-1]
    return header[2:] if header.startswith("b/") else ""


def _merge(home: Path) -> None:
    """Merge origin's main unless HEAD holds it already; where both changed one file, the newer commit wins."""
    if _git(home, "merge-base", "--is-ancestor", "origin/main", "HEAD").returncode == 0:
        return
    ours, theirs = (
        int(_out(home, "log", "-1", "--format=%ct", ref))
        for ref in ("HEAD", "origin/main")
    )
    _ = _out(home, *IDENTITY, "merge", "-q", "--allow-unrelated-histories", "-X", "ours" if ours >= theirs else "theirs", "origin/main", "-m", "settings: merged, the newer wins")  # fmt: skip


def _git(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["git", "-C", str(home), *args], capture_output=True, text=True, timeout=GIT_SECONDS, check=False)  # fmt: skip
    except (OSError, subprocess.SubprocessError) as err:
        raise Stop(f"git {args[0]} cannot run: {err}") from err


def _out(home: Path, *args: str) -> str:
    """git's stdout; a failure stops the sync with its last line."""
    done = _git(home, *args)
    if done.returncode != 0:
        raise Stop(
            f"git {args[0]} failed: {(done.stderr.strip().splitlines() or ['exit ' + str(done.returncode)])[-1]}"
        )
    return done.stdout
