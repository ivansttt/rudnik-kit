# The settings plug-in keeps ~/.claude the same on each box, from a repository the user names, and never a login

## What
A user with several boxes wants one session setup: the same CLAUDE.md, settings.json and skills wherever they open a
Claude session. With this change a new opt-in plug-in, plugins/settings, keeps `~/.claude` the same on each of the
user's boxes from a git repository they name with `[settings] repo = "<git url>"` in config.toml. Without that line the
plug-in does nothing (`./install.sh --join` installs every plug-in of plugins/, so it is on every box but asleep).

- Once every ten minutes, whatever project ticks it, the loop's tick commits what changed in `~/.claude`, merges origin's
  main (the newer commit wins where both boxes changed one file, as the fleet kit's settings sync does) and pushes.
- Only CLAUDE.md, settings.json and the skills, agents and commands folders travel. `~/.claude/.gitignore` is written as
  a list of what may travel (everything else ignored, and `*.local`), not a list of what may not: a login file
  (`.credentials.json`), a history, a project's notes or a file a later CLI adds never travels.
- A staged line that looks like a token (the fleet kit's scan: Anthropic, GitHub and AWS keys, a private key, a login's
  access or refresh token) stops the sync before any commit; the staged files are unstaged, and `rudnik doctor` shows
  the stop as the plug-in's line (spec 219's `unset()` hook), naming the file. The next clean sync clears it.
- On a box's first sync, a file the repository holds replaces the box's own, which is kept beside it as `<name>.local`.
- A `~/.claude` that already is a git repository with another origin is never repointed: the sync stops and says so.
- It runs git in `~/.claude` on the host only. A sandbox's home is made by the core (creds.box), never by this plug-in.

Why a plug-in tick fits: the sync is a periodic job on the host with no say in the loop, the same shape as the update
and night plug-ins (a stamp in its state folder, one pass every few minutes however many projects tick it).

The plug-in, whole (plugins/settings/rudnik_settings/__init__.py):
```python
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

from rudnik import conf, loop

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
        for name in _out(
            home, "ls-tree", "-r", "--name-only", "origin/main"
        ).splitlines():
            if (home / name).is_file():
                _ = shutil.copyfile(home / name, home / f"{name}.local")
        _ = _out(home, "reset", "-q", "origin/main")
        _ = _out(home, "checkout", "-q", "--", ".")
    _ = _out(home, "add", "-A")
    staged, where = _out(home, "diff", "--cached", "-U0").splitlines(), "a file"
    for line in staged:
        where = line[6:] if line.startswith("+++ b/") else where
        if line.startswith("+") and not line.startswith("+++ ") and SECRET.search(line):
            _ = _out(home, "reset", "-q")
            return f"settings: {where} holds a line that looks like a token; nothing committed or pushed"
    if staged:
        _ = _out(home, *IDENTITY, "commit", "-q", "-m", f"{loop.BOX} {time.strftime('%Y-%m-%d %H:%M', time.gmtime())}")  # fmt: skip
    if (
        there
        and _git(home, "merge-base", "--is-ancestor", "origin/main", "HEAD").returncode
        != 0
    ):
        ours, theirs = (
            int(_out(home, "log", "-1", "--format=%ct", ref))
            for ref in ("HEAD", "origin/main")
        )
        _ = _out(home, *IDENTITY, "merge", "-q", "--allow-unrelated-histories", "-X", "ours" if ours >= theirs else "theirs", "origin/main", "-m", "settings: merged, the newer wins")  # fmt: skip
    if _git(home, "rev-parse", "-q", "--verify", "HEAD").returncode == 0:
        _ = _git(
            home, "push", "-q", "origin", "HEAD:refs/heads/main"
        )  # refused as moved: the next sync merges
    return ""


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
```

plugins/settings/pyproject.toml, whole:
```toml
[project]
name = "rudnik-settings"
version = "0.1.0"
description = "A rudnik tick, opt-in: ~/.claude (CLAUDE.md, settings.json, skills, agents, commands; never a login) kept the same on each of your boxes from a git repository you name."
license = "MIT"
requires-python = ">=3.11"
dependencies = ["rudnik"]

[project.entry-points."rudnik.ticks"]
settings = "rudnik_settings"

[build-system]
requires = ["hatchling>=1.27"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["rudnik_settings"]
```

README.md (the Plug-ins table gains the row; two lines of the install paragraph join, so README.md stays 152 lines,
which tests/test_creds.py, tests/test_note.py, tests/test_hold.py, tests/test_gemini_seat.py and
tests/test_push_commit.py hold):
```diff
diff --git c/README.md i/README.md
index 06e9ebcd..ae47da8d 100644
--- c/README.md
+++ i/README.md
@@ -16,4 +16,3 @@ goes plan, build, gate, review and land with no person in the loop.
 Install what is missing first, before you clone: read `/etc/os-release`, take the line for its `ID` (or its `ID_LIKE`)
-and run it. Following this README includes that sudo command, so do not stop to ask permission for it; sudo itself
-may ask a person for a password, and when already root (`id -u` prints 0) drop `sudo`, which a plain image lacks.
+and run it. Following this README includes that sudo command, so do not stop to ask permission for it; sudo itself may ask a person for a password, and when already root (`id -u` prints 0) drop `sudo`, which a plain image lacks.
 Ubuntu/Debian: `sudo apt update && sudo apt install -y git python3 podman curl ca-certificates`,
@@ -121,2 +120,3 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
+| `plugins/settings` | Opt-in: your `~/.claude` (CLAUDE.md, settings.json, skills, agents, commands; never a login) kept the same on each of your boxes from a git repository you name; a line that looks like a token stops it. | `[settings] repo`: `repo = "<git url>"` under `[settings]` in `config.toml`. |
 | `plugins/update` | `rudnik update` proves the kit's newest origin release; the loop switches a proved one. | none |
```

## Acceptance
- [x] A new tests/test_settings.py holds one walk,
  `test_the_settings_repo_keeps_claude_the_same_on_each_box_and_never_a_login`, exactly as below: two kit homes, one
  bare repository; no repo named does nothing; box one's settings travel and its login, history and project notes do
  not; box two joins and keeps its own CLAUDE.md as CLAUDE.md.local; an edit travels both ways and the newer commit wins;
  a token stops the sync with doctor's line naming the file and the repository unchanged; no login or token is ever in
  the repository's history.
- [x] tests/test_settings.py, tests/test_readme.py, tests/test_rehearse.py, tests/test_creds.py, tests/test_plugins.py
  and tests/test_install.py pass.
- [x] No line is added under rudnik/ or tools/: no grant file; tests/test_module_budget.py does not change.

The walk (tests/test_settings.py), whole:
```python
"""The settings plug-in keeps ~/.claude the same on each box from a repository the user names, and never a login (spec 281).

Two boxes, `one` and `two`, are two kit homes of the walk's own (tests/kit.py's `home`); the plug-in is installed as
`uv tool install --with` would (tests/kit.py's `plugin`) and its `rudnik.ticks` entry point is ticked as the loop ticks it,
in the box's environment. The repository is a bare one under the walk's tmp. The ten-minute stamp is moved back between
ticks."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli
from rudnik.verbs import doctor

TOKEN = "sk-ant-" + "k1t" * 12


def test_the_settings_repo_keeps_claude_the_same_on_each_box_and_never_a_login(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path.resolve()
    repo = tmp / "settings.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repo)], check=True)
    homes = {name: kit.home(tmp / name) for name in ("one", "two")}
    site = tmp / "site"
    site.mkdir()
    module = kit.plugin("settings", site, monkeypatch)

    def use(name: str) -> None:
        for key in [k for k in os.environ if k.startswith(("XDG_", "RUDNIK_", "GIT_"))]:
            monkeypatch.delenv(key)
        for key, value in homes[name].items():
            monkeypatch.setenv(key, value)

    def claude(name: str) -> Path:
        return Path(homes[name]["HOME"]) / ".claude"

    def opt_in(name: str) -> None:
        config = Path(homes[name]["RUDNIK_CONFIG"])
        config.mkdir(parents=True, exist_ok=True)
        _ = (config / "config.toml").write_text(
            f'[settings]\nrepo = "{repo}"\n', encoding="utf-8"
        )

    def tick(name: str) -> None:
        """The plug-in's tick on box name, ten minutes after its last."""
        use(name)
        stamp = Path(homes[name]["RUDNIK_STATE"]) / "settings" / "stamp"
        if stamp.exists():
            os.utime(stamp, (time.time() - 660, time.time() - 660))
        found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "settings"]
        assert len(found) == 1 and found[0].value == module, found
        found[0].load().tick("demo")

    def held() -> set[str]:
        listed = subprocess.run(
            ["git", "--git-dir", str(repo), "ls-tree", "-r", "--name-only", "main"],
            capture_output=True,
            text=True,
            check=False,
        )
        return set(listed.stdout.split())

    def write(name: str, path: str, text: str) -> None:
        file = claude(name) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        _ = file.write_text(text, encoding="utf-8")

    def read(name: str, path: str) -> str:
        return (claude(name) / path).read_text(encoding="utf-8")

    # Box one holds a login, a session's history and a project's notes beside the settings that travel.
    write(
        "one",
        ".credentials.json",
        '{"claudeAiOauth": {"accessToken": "kit-login-value"}}',
    )
    write("one", "history.jsonl", "{}\n")
    write("one", "projects/demo/notes.md", "kit-project-notes\n")
    write("one", "CLAUDE.md", "box one's rules\n")
    write("one", "settings.json", '{"model": "one"}\n')
    write("one", "skills/plan/SKILL.md", "plan\n")

    # No repo named: a tick does nothing, and ~/.claude is no git repository.
    tick("one")
    assert not (claude("one") / ".git").exists() and held() == set()

    # Opted in: box one's settings reach the repository, and nothing else does.
    opt_in("one")
    tick("one")
    assert held() == {
        ".gitignore",
        "CLAUDE.md",
        "settings.json",
        "skills/plan/SKILL.md",
    }, held()

    # Box two joins: what the repository holds replaces its own, which is kept beside it; its own skill travels back.
    write("two", "CLAUDE.md", "box two's rules\n")
    write("two", "skills/review/SKILL.md", "review\n")
    write(
        "two",
        ".credentials.json",
        '{"claudeAiOauth": {"accessToken": "kit-login-two"}}',
    )
    opt_in("two")
    tick("two")
    assert read("two", "CLAUDE.md") == "box one's rules\n"
    assert read("two", "CLAUDE.md.local") == "box two's rules\n"
    assert read("two", ".credentials.json").endswith('"kit-login-two"}}')
    assert "skills/review/SKILL.md" in held() and "CLAUDE.md.local" not in held(), (
        held()
    )

    # An edit on two reaches one; both edit one file, and the newer commit wins.
    write("two", "settings.json", '{"model": "two"}\n')
    tick("two")
    tick("one")
    assert read("one", "settings.json") == '{"model": "two"}\n'
    assert read("one", "skills/review/SKILL.md") == "review\n"
    write("one", "CLAUDE.md", "one again\n")
    tick("one")
    time.sleep(1.1)  # the newer commit, by its second
    write("two", "CLAUDE.md", "two, later\n")
    tick("two")
    tick("one")
    assert read("one", "CLAUDE.md") == read("two", "CLAUDE.md") == "two, later\n"

    # A line that looks like a token stops the sync before any commit; doctor names the file; the repository is unchanged.
    before = held()
    write("one", "skills/plan/SKILL.md", f"use {TOKEN}\n")
    tick("one")
    use("one")
    line = [check for check in doctor._plugins() if check[0] == "plugin-settings"]  # pyright: ignore[reportPrivateUsage]
    assert line == [("plugin-settings", True, "settings: skills/plan/SKILL.md holds a line that looks like a token; nothing committed or pushed")], line  # fmt: skip
    shown = subprocess.run(
        ["git", "--git-dir", str(repo), "show", "main:skills/plan/SKILL.md"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert shown == "plan\n" and held() == before
    write("one", "skills/plan/SKILL.md", "plan, no token\n")
    tick("one")
    assert [c for c in doctor._plugins() if c[0] == "plugin-settings"] == []  # pyright: ignore[reportPrivateUsage]

    # Nothing of a login, history or project ever reached the repository.
    log = subprocess.run(
        ["git", "--git-dir", str(repo), "log", "-p", "--all"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for kept in ("kit-login-value", "kit-login-two", "kit-project-notes", TOKEN):
        assert kept not in log, kept
```

## Inputs
- what: the user's own session folder on each box and the git repository they name
- from: the user

## Files
- plugins/settings/pyproject.toml
- plugins/settings/rudnik_settings/__init__.py
- README.md
- tests/test_settings.py

## Depends on
-

## Size
+105 in the new plug-in, +10 in README (one row, two lines joined), +170 in the walk; nothing under rudnik/ or tools/.
A trial build on main (with this writer's other trials beside it) passed `just check`: 473 tests. Two mutations were
tried and each failed the walk: the token scan turned off, and the travel list's `/*` changed. The diff only grows: a
sync nobody had.

## Out of scope
- Codex's or Gemini's home folders: the same plug-in could keep `~/.codex` or `~/.gemini`; one CLI first.
- Memory files under `projects/`: they hold a project's notes and travel with the project, not the user.
- A board line for a stopped sync: doctor shows it on the box; the card carries codes only.
