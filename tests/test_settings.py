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
