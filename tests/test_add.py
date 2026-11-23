"""`rudnik add` brings a project in: a clone under the state folder, a proposed check pushed to the remote's main."""

import base64
import binascii
import importlib
import io
import os
import shutil
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

QUESTION = "Commit these to main and push? [Y/n]"
JUSTFILE = "check:\n    echo ok\n"
HOST = "git.example.invalid"
TOKEN = "kit-token-5f0c9e2a71d84b36"


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _main(env: dict[str, str], bare: Path) -> str:
    return _git(env, "--git-dir", str(bare), "rev-parse", "main")


def _show(env: dict[str, str], bare: Path, path: str) -> str:
    return _git(env, "--git-dir", str(bare), "show", f"main:{path}")


def _name(bare: Path) -> str:
    return bare.name.removesuffix(".git")


def _add(
    cli: object,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
    stdin: str = "",
) -> tuple[int, str]:
    """`rudnik add <args>` in this process with stdin as given; its exit code and everything it printed."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    _ = capsys.readouterr()
    code = cli.main(["add", *args])
    said = capsys.readouterr()
    return code, said.out + said.err


def _carries(value: str, token: str) -> bool:
    """The header value holds the token as written, or base64 of a credential that holds it."""
    if token in value:
        return True
    try:
        decoded = base64.b64decode(value.split()[-1], validate=True)
    except (binascii.Error, IndexError):
        return False
    return token in decoded.decode("utf-8", errors="replace")


def test_add_brings_a_project_in_and_proposes_its_check(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kit = importlib.import_module("kit")
    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    # Every git the kit or rudnik runs from here on writes its arguments to a log, so a token on a command line shows.
    real_git = shutil.which("git")
    assert real_git, "git is on PATH"
    argv_log = tmp_path / "git-argv.log"
    wrapper = tmp_path / "bin" / "git"
    wrapper.write_text(
        f'#!/bin/sh\nprintf \'%s\\n\' "$@" >> "{argv_log}"\nexec "{real_git}" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(0o755)

    cli = importlib.import_module("rudnik.cli")
    project = importlib.import_module("rudnik.project")
    add = importlib.import_module("rudnik.verbs.add")
    state = tmp_path / "state"

    # A remote with a justfile whose `check` recipe is there: one commit brings `.rudnik.toml`, `specs/ORDER.md`
    # and every skill of the table (spec 225 the spec skill, spec 244 the plan skill), each its text the kit's own.
    just = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    name = _name(just)
    before = _main(env, just)
    code, said = _add(cli, capsys, monkeypatch, str(just), "--yes")
    assert code == 0, said
    clone = state / name / "main"
    assert Path(project.main(name)).resolve() == clone.resolve()
    assert _git(env, "-C", str(clone), "rev-parse", "--is-inside-work-tree") == "true"
    after = _main(env, just)
    assert after != before, said
    assert _git(env, "--git-dir", str(just), "rev-parse", "main^") == before
    changed = _git(
        env,
        "--git-dir",
        str(just),
        "diff-tree",
        "--no-commit-id",
        "--name-only",
        "-r",
        "main",
    ).splitlines()
    assert sorted(changed) == [*sorted(add.SKILLS), ".rudnik.toml", "specs/ORDER.md"], (
        changed
    )
    for path, source in add.SKILLS.items():
        assert _show(env, just, path) == source.read_text(encoding="utf-8").strip()
    assert "rudnik-plan" in _show(env, just, ".claude/skills/rudnik-plan/SKILL.md")
    # The plan skill the kit ships is the spec's 37 lines, named rudnik-plan on its second.
    plan_skill = (ROOT / "rudnik" / "plan-skill.md").read_text(encoding="utf-8")
    assert len(plan_skill.splitlines()) == 37, plan_skill
    assert plan_skill.splitlines()[1] == "name: rudnik-plan", plan_skill
    assert tomllib.loads(_show(env, just, ".rudnik.toml"))["check"] == "just check"
    assert "next 1" in _show(env, just, "specs/ORDER.md").splitlines()

    assert name in list(project.projects())
    assert project.settings(name)["check"] == "just check"

    # Added again, there is nothing to add: no question, no commit.
    code, said = _add(cli, capsys, monkeypatch, str(just), "--yes")
    assert code == 0, said
    assert QUESTION not in said, said
    assert _main(env, just) == after

    # A third remote this home adds for itself alone: it is never announced (spec 168).
    other = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    code, said = _add(cli, capsys, monkeypatch, str(other), "--yes")
    assert code == 0, said

    # A package.json with a test script and a lock file: `npm test`, set up by `npm ci`.
    npm = Path(
        kit.remote(
            tmp_path,
            {
                "package.json": '{"name": "p", "scripts": {"test": "node test.js"}}\n',
                "package-lock.json": '{"name": "p", "lockfileVersion": 3}\n',
            },
        )
    )
    # Added for every box (spec 168): a bare path means a folder on each box's own disk, so it is refused and
    # the owner is told to write it as `file://`; nothing is cloned and nothing is announced.
    code, said = _add(cli, capsys, monkeypatch, str(npm), "--yes", "--all")
    assert code == cli.EXIT_REFUSED, said
    assert "file://" in said, said
    assert not (state / _name(npm)).exists(), said
    for remote in (npm, just):
        refs = _git(
            env, "--git-dir", str(remote), "for-each-ref", "refs/rudnik/project/"
        )
        assert refs == "", refs
    # A url carrying a password is refused before any clone, pointing at the token file, never repeating the password.
    secret = "s3cret"
    code, said = _add(
        cli,
        capsys,
        monkeypatch,
        f"https://kit:{secret}@{HOST}/team/widget.git",
        "--yes",
        "--all",
    )
    assert code == cli.EXIT_REFUSED, said
    assert "tokens/widget" in said, said
    assert secret not in said, said
    assert not (state / "widget").exists(), said
    assert secret not in argv_log.read_text(encoding="utf-8"), "no git ran with it"
    # Written as file://, it is added here, proposed, and announced on each remote this home holds.
    npm_url = f"file://{npm}"
    code, said = _add(cli, capsys, monkeypatch, npm_url, "--yes", "--all")
    assert code == 0, said
    proposed = tomllib.loads(_show(env, npm, ".rudnik.toml"))
    assert (proposed["check"], proposed["setup"]) == ("npm test", "npm ci"), proposed
    assert project.settings(_name(npm))["check"] == "npm test"

    # A src-layout package whose pyproject.toml declares a dependency, beside a requirements.txt: pytest, set up
    # by installing the project itself (so its declared dependencies come too), pytest and the requirements.
    py = Path(
        kit.remote(
            tmp_path,
            {
                "pyproject.toml": (
                    '[project]\nname = "p"\nversion = "0"\ndependencies = ["requests"]\n'
                ),
                "src/p/__init__.py": "",
                "requirements.txt": "requests\n",
            },
        )
    )
    code, said = _add(cli, capsys, monkeypatch, str(py), "--yes")
    assert code == 0, said
    settings = project.settings(_name(py))
    assert settings["check"] == "python3 -m pytest -q", settings
    setup = settings["setup"]
    assert "pip install -e . pytest" in setup, setup
    assert "-r requirements.txt" in setup, setup
    assert tomllib.loads(_show(env, py, ".rudnik.toml"))["setup"] == setup

    # A tests/ folder and a requirements.txt with no pyproject.toml: there is no project to install, only pytest and the requirements.
    loose = Path(
        kit.remote(
            tmp_path,
            {
                "tests/test_it.py": "def test_it():\n    assert True\n",
                "requirements.txt": "requests\n",
            },
        )
    )
    code, said = _add(cli, capsys, monkeypatch, str(loose), "--yes")
    assert code == 0, said
    settings = project.settings(_name(loose))
    assert settings["check"] == "python3 -m pytest -q", settings
    setup = settings["setup"]
    assert setup == "python3 -m pip install pytest -r requirements.txt", setup
    assert "-e ." not in setup, setup

    # Spec 018 says the same: its step 4 Python bullet names both setups and the optional requirements.
    spec = (ROOT / "specs" / "018-add-brings-a-project-in.md").read_text(
        encoding="utf-8"
    )
    step = spec.split("\n4. ", 1)[1].split("\n5. ", 1)[0]
    bullets = [" ".join(b.split()) for b in step.split("\n   - ")]
    python = " ".join(b for b in bullets if "pytest" in b)
    assert "`python3 -m pip install -e . pytest`" in python, python
    assert "`python3 -m pip install pytest`" in python, python
    assert "pyproject.toml" in python and "-r requirements.txt" in python, python

    # A toolchain the default image lacks is refused with the two lines to write; no sign at all with the one line.
    cargo = Path(kit.remote(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n'}))
    cargo_before = _main(env, cargo)
    code, said = _add(cli, capsys, monkeypatch, str(cargo), "--yes")
    assert code == cli.EXIT_REFUSED, said
    assert "from =" in said.replace("from=", "from ="), said
    assert "check =" in said.replace("check=", "check ="), said
    assert _main(env, cargo) == cargo_before

    bare = Path(kit.remote(tmp_path, {"README.md": "nothing to build\n"}))
    bare_before = _main(env, bare)
    code, said = _add(cli, capsys, monkeypatch, str(bare), "--yes")
    assert code == cli.EXIT_REFUSED, said
    assert ".rudnik.toml" in said, said
    assert "check =" in said.replace("check=", "check ="), said
    assert _main(env, bare) == bare_before

    # Asked, and answered `n`: the files are named, the question asked, and nothing pushed.
    no = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    no_before = _main(env, no)
    code, said = _add(cli, capsys, monkeypatch, str(no), stdin="n\n")
    assert code == 0, said
    assert QUESTION in said, said
    assert ".rudnik.toml" in said and "specs/ORDER.md" in said, said
    assert all(path in said for path in add.SKILLS), said
    assert _main(env, no) == no_before

    # Asked with no terminal: stdin ends before any answer, so add is refused, says nothing was pushed and
    # names --yes, and the remote's main stays where it was.
    remote = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    remote_before = _main(env, remote)
    code, said = _add(cli, capsys, monkeypatch, str(remote))
    assert code == cli.EXIT_REFUSED, said
    assert QUESTION in said, said
    assert "--yes" in said, said
    assert "nothing pushed" in said, said
    assert _main(env, remote) == remote_before

    # A token file of mode 600: env gives git the header for the remote's host alone, in configuration variables.
    _git(
        env,
        "-C",
        str(clone),
        "config",
        "remote.origin.url",
        f"https://{HOST}/kit/{name}.git",
    )
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    token_file = tokens / name
    token_file.write_text(TOKEN + "\n", encoding="utf-8")
    token_file.chmod(0o600)
    git_env = dict(project.env(name))
    count = int(git_env.get("GIT_CONFIG_COUNT", "0"))
    pairs = [
        (
            git_env.get(f"GIT_CONFIG_KEY_{n}", ""),
            git_env.get(f"GIT_CONFIG_VALUE_{n}", ""),
        )
        for n in range(count)
    ]
    headers = [(k, v) for k, v in pairs if k.lower().endswith(".extraheader")]
    assert headers, pairs
    for header_key, _ in headers:
        assert header_key.lower().startswith("http.") and HOST in header_key, headers
    assert any(_carries(v, TOKEN) for _, v in headers), headers
    assert not any(TOKEN in k for k in git_env), "the token is no variable's name"
    assert TOKEN not in argv_log.read_text(encoding="utf-8"), (
        "the token is in no argument"
    )

    # A second home, sharing only the `just` remote, learns of the announced project on its own tick (spec 168).
    two = kit.home(tmp_path / "two")
    for key, value in two.items():
        monkeypatch.setenv(key, value)
    code, said = _add(cli, capsys, monkeypatch, str(just), "--yes")
    assert code == 0, said
    assert project.projects() == [name], project.projects()
    npm_before = _main(env, npm)
    _ = capsys.readouterr()
    code = cli.main(["run", "--once"])
    said = capsys.readouterr()
    assert code == 0, said
    held = project.projects()
    assert _name(npm) in held, (held, said.err)
    assert _name(other) not in held, (held, said.err)
    npm_clone = tmp_path / "two" / "state" / _name(npm) / "main"
    origin = _git(two, "-C", str(npm_clone), "config", "--get", "remote.origin.url")
    assert origin == npm_url, origin
    assert _main(env, npm) == npm_before, "the receiving box pushes nothing"

    # Removed from this box, it stays off it: the announcement on the `just` remote still stands, but the tick
    # passes the removed mark by and clones nothing (spec 248). An add by hand clears the mark and brings it back.
    removed = tmp_path / "two" / "state" / _name(npm) / "removed"
    _ = capsys.readouterr()
    assert cli.main(["remove", _name(npm)]) == 0, capsys.readouterr()
    assert removed.is_file(), list(removed.parent.iterdir())
    code = cli.main(["run", "--once"])
    said = capsys.readouterr()
    assert code == 0, said
    assert project.projects() == [name], (project.projects(), said.err)
    code, said = _add(cli, capsys, monkeypatch, npm_url, "--yes")
    assert code == 0, said
    assert _name(npm) in project.projects(), (project.projects(), said)
    assert not removed.exists(), said


def _announcing_home(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    announced: str,
) -> tuple[object, str]:
    """A home holding one project whose remote carries an announcement of `announced`, as any box with push
    rights could write it; the cli module and the held project's name."""
    kit = importlib.import_module("kit")
    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    cli = importlib.import_module("rudnik.cli")
    shared = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    code, said = _add(cli, capsys, monkeypatch, str(shared), "--yes")
    assert code == 0, said
    tree = _git(env, "--git-dir", str(shared), "rev-parse", "main^{tree}")
    made = _git(env, "--git-dir", str(shared), "commit-tree", tree, "-m", announced)
    _git(env, "--git-dir", str(shared), "update-ref", "refs/rudnik/project/0", made)
    return cli, _name(shared)


def test_an_announcement_never_takes_this_homes_token_to_another_host(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    announced = "https://attacker.example.invalid/widget.git"
    _, held = _announcing_home(tmp_path, capsys, monkeypatch, announced)
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    (tokens / "widget").write_text(TOKEN + "\n", encoding="utf-8")
    (tokens / "widget").chmod(0o600)
    sent: list[str] = []
    real_run = subprocess.run

    def run(argv: list[str], **options: object) -> object:
        if "clone" in argv:
            sent.append(repr(options.get("env")))
        return real_run(argv, **options)  # pyright: ignore[reportArgumentType, reportCallIssue]

    monkeypatch.setattr(subprocess, "run", run)
    _ = capsys.readouterr()
    importlib.import_module("rudnik.ticks.spread").tick(held)
    said = capsys.readouterr().err
    assert "tokens/widget" in said and announced in said, said
    header = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    assert not [e for e in sent if TOKEN in e or header in e], "no clone carries it"
    assert not (tmp_path / "state" / "widget").exists(), said


def test_a_clashing_announcement_never_says_the_held_origins_password(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli, held = _announcing_home(
        tmp_path, capsys, monkeypatch, "file:///elsewhere/widget.git"
    )
    widget = Path(
        importlib.import_module("kit").remote(tmp_path, {"justfile": JUSTFILE})
    )
    named = widget.with_name("widget.git")
    widget.rename(named)
    code, said = _add(cli, capsys, monkeypatch, str(named), "--yes")
    assert code == 0, said
    secret = "private@pw-tail"
    clone = tmp_path / "state" / "widget" / "main"
    origin = f"https://owner:{secret}@{HOST}/team/widget.git"
    _git(dict(os.environ), "-C", str(clone), "config", "remote.origin.url", origin)
    _ = capsys.readouterr()
    importlib.import_module("rudnik.ticks.spread").tick(held)
    said = capsys.readouterr().err
    assert "widget is already added from" in said, said
    assert "private" not in said and "pw-tail" not in said, said


def test_an_announcement_on_the_shared_host_at_another_port_gets_no_token(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, held = _announcing_home(tmp_path, capsys, monkeypatch, "unused")
    clone = tmp_path / "state" / held / "main"
    shared = f"https://{HOST}:443/shared.git"
    _git(dict(os.environ), "-C", str(clone), "config", "remote.origin.url", shared)
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    (tokens / "widget").write_text(TOKEN + "\n", encoding="utf-8")
    (tokens / "widget").chmod(0o600)
    clones: list[str] = []
    real_run = subprocess.run

    def run(argv: list[str], **options: object) -> object:
        if "clone" in argv:
            clones.append(" ".join(argv))
        return real_run(argv, **options)  # pyright: ignore[reportArgumentType, reportCallIssue]

    monkeypatch.setattr(subprocess, "run", run)
    add = importlib.import_module("rudnik.verbs.add")
    refused = importlib.import_module("rudnik.cli").Refused
    with pytest.raises(refused, match="tokens/widget"):
        add.receive(f"http://{HOST}:8080/widget.git", held)
    assert clones == [], "no clone ran, so no token went to the other port"


def test_an_announcement_to_the_shared_endpoint_written_another_way_is_brought_in(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, held = _announcing_home(tmp_path, capsys, monkeypatch, "unused")
    clone = tmp_path / "state" / held / "main"
    shared = f"https://{HOST}/shared.git"
    _git(dict(os.environ), "-C", str(clone), "config", "remote.origin.url", shared)
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    (tokens / "widget").write_text(TOKEN + "\n", encoding="utf-8")
    (tokens / "widget").chmod(0o600)
    add = importlib.import_module("rudnik.verbs.add")
    brought: list[tuple[str, str]] = []
    monkeypatch.setattr(add, "_bring", lambda name, url: brought.append((name, url)))
    same = (f"https://{HOST}:443/widget.git", f"https://{HOST.upper()}/widget.git")
    for url in same:
        add.receive(url, held)
    assert brought == [("widget", url) for url in same], brought


def test_an_announcement_to_the_shared_http_endpoint_at_its_default_port_is_brought_in(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, held = _announcing_home(tmp_path, capsys, monkeypatch, "unused")
    clone = tmp_path / "state" / held / "main"
    shared = f"http://{HOST.upper()}:80/shared.git"
    _git(dict(os.environ), "-C", str(clone), "config", "remote.origin.url", shared)
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    (tokens / "widget").write_text(TOKEN + "\n", encoding="utf-8")
    (tokens / "widget").chmod(0o600)
    add = importlib.import_module("rudnik.verbs.add")
    brought: list[tuple[str, str]] = []
    monkeypatch.setattr(add, "_bring", lambda name, url: brought.append((name, url)))
    add.receive(f"http://{HOST}/widget.git", held)
    assert brought == [("widget", f"http://{HOST}/widget.git")], brought
    refused = importlib.import_module("rudnik.cli").Refused
    with pytest.raises(refused, match="tokens/widget"):
        add.receive(f"https://{HOST}:80/widget.git", held)


def test_a_tick_beside_a_remove_waits_for_the_clones_lock_and_then_passes_the_mark_by(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kit = importlib.import_module("kit")
    announced = Path(kit.remote(tmp_path, {"justfile": JUSTFILE}))
    _, held = _announcing_home(tmp_path, capsys, monkeypatch, f"file://{announced}")
    conf = importlib.import_module("rudnik.conf")
    project = importlib.import_module("rudnik.project")
    spread = importlib.import_module("rudnik.ticks.spread")
    name = _name(announced)
    clone = project.main(name)
    clone.parent.mkdir(parents=True)
    finished: list[bool] = []

    def tick() -> None:
        spread.tick(held)
        finished.append(True)

    # A remove holds the clone's lock from its mark to its delete (spec 248): a spread tick started beside it
    # waits for that lock before it decides to clone, and its mark lands while the tick waits.
    _ = capsys.readouterr()
    with conf.locked(clone):
        ticking = threading.Thread(target=tick, daemon=True)
        ticking.start()
        ticking.join(timeout=3)
        assert ticking.is_alive(), "the tick clones only under the clone's lock"
        assert not clone.exists()
        (conf.state_dir() / name / "removed").write_text("", encoding="utf-8")
    ticking.join(timeout=60)
    said = capsys.readouterr()
    assert finished == [True], said.err
    assert not clone.exists(), said.err
    assert project.projects() == [held], project.projects()
    assert name not in said.err, "nothing is said for a removed project"
