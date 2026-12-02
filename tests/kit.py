"""The test kit: a scratch home, a bare remote and a scripted model CLI, each under the test's own folder.

A test walks real git and real subprocesses with these, with no network, no container and no account.
"""

import os
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import pytest

NO_ANSWER_EXIT = 97
PLUGINS = Path(__file__).resolve().parent.parent / "plugins"

# The CLI a model() installs: it numbers the call, keeps its prompt and arguments, then runs that call's answer
# in the caller's folder with the prompt on stdin. Placeholders are filled with shell-quoted paths.
_MODEL_SCRIPT = """#!/bin/sh
calls={calls}
answers={answers}
mkdir -p "$calls"
n=1
# mkdir is atomic: two calls at once never claim the same number.
while ! mkdir "$calls/$n.claim" 2>/dev/null; do
    [ -d "$calls/$n.claim" ] || {{ echo "kit: cannot record a call in $calls" >&2; exit 1; }}
    n=$((n + 1))
done
cat > "$calls/$n.prompt"
printf '%s\\n' "$@" > "$calls/$n.argv"
if [ ! -e "$answers/$n.sh" ]; then
    echo 'kit: no answer left' >&2
    exit {no_answer}
fi
exec sh "$answers/$n.sh" < "$calls/$n.prompt"
"""


def home(tmp: Path) -> dict[str, str]:
    """An environment whose home, config, state, git identity and PATH all live under tmp."""
    tmp = Path(tmp).resolve()
    bin_dir = tmp / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    (tmp / "home").mkdir(exist_ok=True)
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("GIT_", "XDG_", "RUDNIK_"))
    }
    identity = {"NAME": "Kit Author", "EMAIL": "kit@example.invalid"}
    for role in ("AUTHOR", "COMMITTER"):
        for field, value in identity.items():
            env[f"GIT_{role}_{field}"] = value
    env.update(
        HOME=str(tmp / "home"),
        RUDNIK_CONFIG=str(tmp / "config"),
        RUDNIK_STATE=str(tmp / "state"),
        RUDNIK_NO_ALERTS="1",
        RUDNIK_NO_CLAUDE_USAGE="1",
        PATH=os.pathsep.join(filter(None, [str(bin_dir), os.environ.get("PATH")])),
        GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
    )
    if "RUDNIK_PLUGINS_SKIP" in os.environ:
        env["RUDNIK_PLUGINS_SKIP"] = os.environ["RUDNIK_PLUGINS_SKIP"]
    return env


def _git(env: dict[str, str], *args: str) -> None:
    subprocess.run(["git", *args], env=env, check=True, capture_output=True)


def remote(tmp: Path, files: dict[str, str]) -> Path:
    """A bare repository under tmp whose main holds files (path to text) in one commit."""
    tmp = Path(tmp).resolve()
    env = home(tmp)
    bare = Path(tempfile.mkdtemp(prefix="remote-", suffix=".git", dir=tmp))
    _git(env, "init", "-q", "--bare", "-b", "main", str(bare))
    with tempfile.TemporaryDirectory(dir=tmp) as work:
        for name, text in files.items():
            path = Path(work) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        tree = ["--git-dir", str(bare), "--work-tree", work]
        _git(env, *tree, "add", "--force", "-A")
        _git(env, *tree, "commit", "-q", "--allow-empty", "-m", "the kit's remote")
    return bare


def clone(origin: Path, to: Path, env: dict[str, str]) -> Path:
    """Clone origin into to under env."""
    to = Path(to).resolve()
    _git(env, "clone", "-q", str(origin), str(to))
    return to


def model(tmp: Path, name: str, *answers: str) -> Path:
    """Install tmp/bin/<name>: call n runs answers[n-1] as a shell script and keeps tmp/calls/<name>/<n>.prompt and .argv."""
    tmp = Path(tmp).resolve()
    answer_dir = tmp / "answers" / name
    if answer_dir.exists():
        shutil.rmtree(answer_dir)
    answer_dir.mkdir(parents=True)
    for number, answer in enumerate(answers, start=1):
        (answer_dir / f"{number}.sh").write_text(answer + "\n", encoding="utf-8")
    cli = tmp / "bin" / name
    cli.parent.mkdir(parents=True, exist_ok=True)
    cli.write_text(
        _MODEL_SCRIPT.format(
            calls=shlex.quote(str(tmp / "calls" / name)),
            answers=shlex.quote(str(answer_dir)),
            no_answer=NO_ANSWER_EXIT,
        ),
        encoding="utf-8",
    )
    cli.chmod(0o755)
    return cli


def package(
    folder: Path,
    name: str,
    module_text: str | None,
    entry_points: dict[str, list[str]],
) -> str:
    """A plug-in distribution in folder, found on the path as an installed one is: one module holding module_text and a
    `<name>-0.1.dist-info` whose entry points are entry_points (group to `<entry> = <value>` lines). The module is the
    one every entry's value names; its name is returned. With module_text None no module is written: it lives elsewhere, and
    the entries may name several modules of one package (rudnik_workers and rudnik_workers.spread), whose name is returned."""
    modules = {
        line.partition("=")[2].partition(":")[0].strip()
        for lines in entry_points.values()
        for line in lines
    }
    packages = {each.partition(".")[0] for each in modules}
    if len(modules) != 1 and (module_text is not None or len(packages) != 1):
        raise ValueError(
            f"the entry points name {len(modules)} modules, not one: {sorted(modules)}"
        )
    (module,) = modules if len(modules) == 1 else packages
    folder = Path(folder)
    if module_text is not None:
        (folder / f"{module}.py").write_text(module_text, encoding="utf-8")
    info = folder / f"{name.replace('-', '_')}-0.1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {name}\nVersion: 0.1\n", encoding="utf-8"
    )
    (info / "entry_points.txt").write_text(
        "".join(
            f"[{group}]\n" + "".join(f"{line}\n" for line in lines) + "\n"
            for group, lines in entry_points.items()
        ),
        encoding="utf-8",
    )
    return module


def plugin(name: str, folder: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """plugins/<name> installed for one test, as `uv tool install --with plugins/<name>` would: a dist-info in folder (made by
    package) whose distribution and entry points are its pyproject.toml's and its pyproject.toml.d's, folder and plugins/<name> on the path, and its
    module imported afresh. The module its entry points name is returned."""
    source = PLUGINS / name
    project = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    entry_points = {
        group: [f"{entry} = {value}" for entry, value in entries.items()]
        for group, entries in project.get("entry-points", {}).items()
    }
    if (source / "pyproject.toml.d").is_dir():
        assemble = runpy.run_path(str(source / "hatch_build.py"))["entry_points"]
        for group, entries in assemble(source).items():
            entry_points.setdefault(group, []).extend(
                f"{entry} = {value}" for entry, value in entries.items()
            )
    module = package(folder, project["name"], None, entry_points)
    top = module.partition(".")[0]
    for loaded in [
        each for each in sys.modules if each == top or each.startswith(f"{top}.")
    ]:
        monkeypatch.delitem(sys.modules, loaded)
    monkeypatch.syspath_prepend(str(source))
    monkeypatch.syspath_prepend(str(folder))
    return module
