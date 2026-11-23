"""Bring a repository in as a project: `rudnik add <git url or path> [--yes] [--all]`."""

import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from rudnik import cli, conf, order, project

QUESTION = "Commit these to main and push? [Y/n]"
NO_ANSWER = "{name}: no answer to the question (no terminal?), so nothing pushed; run rudnik add {url} {yes} to push it"
YES = "--yes"
ALL = "--all"
ANNOUNCED = "refs/rudnik/project/"
REMOVED = "removed"  # <state>/<project>/removed: `rudnik remove` took it off this box; announcements pass it by
# A url that names its transport, `scheme://...` or scp-like `host:path`: it means one repository on every box.
TRANSPORT = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*://|[^/:]+:)")
PASSWORD = re.compile(r"(://[^/@:]*:)[^/]*@")
# A name is a folder under the state folder and a token file's name: these cannot be one.
NOT_NAMES = ("", ".", "..")
JUSTFILES = ("justfile", "Justfile", ".justfile")
CHECK_RECIPE = re.compile(r"^@?check(\s[^:\n]*)?:(?!=)", re.MULTILINE)
NPM_LOCKS = ("package-lock.json", "npm-shrinkwrap.json")
PYPROJECT = "pyproject.toml"
PYTHON_SIGNS = (PYPROJECT, "pytest.ini")
REQUIREMENTS = "requirements.txt"
TOOLCHAINS = {"Cargo.toml": "cargo test", "go.mod": "go test ./..."}
FIRST_ORDER = "next 1\n"
SKILL = ".claude/skills/rudnik-spec/SKILL.md"
SKILL_SOURCE = Path(__file__).resolve().parent.parent / "spec-skill.md"
# Every skill `rudnik add` proposes: its path in the project, its text in the kit.
SKILLS = {
    SKILL: SKILL_SOURCE,
    ".claude/skills/rudnik-plan/SKILL.md": SKILL_SOURCE.with_name("plan-skill.md"),
}
CREDENTIAL_WORDS = (
    "could not read username",
    "could not read password",
    "authentication failed",
    "permission denied (publickey",
    "terminal prompts disabled",
    "access denied",
    "returned error: 401",
    "returned error: 403",
)


def _arguments(args: list[str]) -> tuple[str, bool, bool]:
    places = [arg for arg in args if arg not in (YES, ALL)]
    if len(places) != 1 or places[0].startswith("-"):
        raise cli.Refused(f"usage: rudnik add <git url or path> [{YES}] [{ALL}]")
    place, every = places[0], ALL in args
    # A path is resolved on this box alone; `--all` takes the url as written, for every box.
    resolved = not every and Path(place).is_dir()
    return str(Path(place).resolve()) if resolved else place, YES in args, every


def _shared(url: str) -> str:
    """The project's name, when the url means one repository on every box and carries no password."""
    if not TRANSPORT.match(url):
        raise cli.Refused(
            f"{url!r} is a path on this box's disk; for every box, name the transport, or write file:///<path> if every box shares the folder"
        )
    try:
        parts = urlsplit(url)
        password = parts.password
    except ValueError as err:
        raise cli.Refused(f"a url for every box: {err}") from err
    if password is None:
        return _name(url)
    token = conf.config_dir() / "tokens" / _name(parts.path)
    raise cli.Refused(
        f"a url for every box carries no password: every box reads it; put the token in {token} with mode 600"
    )


def _name(url: str) -> str:
    path = url.rstrip("/")
    tail = path.rpartition("/")[2] if "/" in path else path.rpartition(":")[2]
    name = tail.removesuffix(".git")
    if name in NOT_NAMES or "\0" in name:
        raise cli.Refused(f"{_shown(url)!r} ends in no project name")
    return name


def _shown(url: str) -> str:
    """The url as a refusal may say it: a password in it written as ***."""
    return PASSWORD.sub(r"\1***@", url)


def _refusal(name: str, said: str) -> cli.Refused:
    if not any(word in said.lower() for word in CREDENTIAL_WORDS):
        return cli.Refused(said)
    token = conf.config_dir() / "tokens" / name
    return cli.Refused(
        f"{said}. The remote wants a credential: give git an ssh key that needs no passphrase,"
        f" or put a token in {token} with mode 600"
    )


def _held(name: str, url: str) -> bool:
    """Whether this home holds the project from this url; refused when it holds the name from another."""
    if not (project.main(name) / ".git").exists():
        return False
    origin = project.git(name, "config", "--get", "remote.origin.url").stdout.strip()
    if origin != url:
        raise cli.Refused(
            f"{_shown(url)}: {name} is already added from {_shown(origin)}"
        )
    return True


def receive(url: str, via: str) -> None:
    """A project another box announced on via's remote (spec 168): checked as `--all` checks it, cloned, nothing
    pushed. This home's token for the name goes only where via's remote's would, never to one an announcement names."""
    name = _shared(url)
    if _held(name, url):
        return
    token = conf.config_path() / "tokens" / name
    origin = project.git(via, "config", "--get", "remote.origin.url").stdout.strip()
    target = project.header_target(url)
    if token.is_file() and target not in (None, project.header_target(origin)):
        raise cli.Refused(
            f"{url} is not on {via}'s remote's host and port, so {token} is not sent to it; add it by hand if it is meant"
        )
    # Under the clone's lock, as remove takes it: its mark is written before the clone goes (spec 248).
    project.main(name).parent.mkdir(parents=True, exist_ok=True)
    with conf.locked(project.main(name)):
        if _held(name, url) or (conf.state_dir() / name / REMOVED).exists():
            return
        _bring(name, url)


def _announce(url: str) -> None:
    """Force-push the url as a commit's subject to its own ref on each project's remote this home holds."""
    ref = ANNOUNCED + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    for name in project.projects():
        made = project.git(
            name,
            *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
            *("commit-tree", "origin/main^{tree}", "-m", url),
        )
        if made.returncode != 0:
            raise cli.Refused(f"{name}: announcing {url}: {made.stderr.strip()}")
        sha = made.stdout.strip()
        pushed = project.git(name, "push", "-q", "--force", "origin", f"{sha}:{ref}")
        if pushed.returncode != 0:
            raise _refusal(name, f"announcing {url}: {pushed.stderr.strip()}")
        print(f"{name}: announced {url} to every box")


def _bring(name: str, url: str) -> None:
    """Clone the remote under the state folder, or fetch the clone that is there from the same url."""
    if _held(name, url):
        project.fetch(name)
        return
    clone = project.main(name)
    clone.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        ["git", "clone", "-q", url, str(clone)],
        env=project.env(name, url),
        capture_output=True,
        text=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        raise _refusal(name, f"git clone {_shown(url)}: {done.stderr.strip()}")


def _top(name: str) -> dict[str, str]:
    """The top of origin/main's tree: each name and its type, blob or tree."""
    listed = project.git(name, "ls-tree", "origin/main")
    if listed.returncode != 0:
        raise cli.Refused(f"{name}: origin/main: {listed.stderr.strip()}")
    entries = (line.split("\t", 1) for line in listed.stdout.splitlines())
    return {path: head.split()[1] for head, path in entries}


def _npm(name: str, top: dict[str, str]) -> tuple[str, str] | None:
    text = project.show(name, "package.json") if "package.json" in top else None
    if text is None:
        return None
    try:
        package: object = json.loads(text)
    except json.JSONDecodeError as err:
        raise cli.Refused(f"{name}: package.json at origin/main: {err}") from err
    scripts = package.get("scripts") if conf.is_table(package) else None
    if not conf.is_table(scripts) or "test" not in scripts:
        return None
    locked = any(lock in top for lock in NPM_LOCKS)
    return "npm test", "npm ci" if locked else "npm install"


def _python(top: dict[str, str]) -> tuple[str, str] | None:
    if not any(sign in top for sign in PYTHON_SIGNS) and top.get("tests") != "tree":
        return None
    # Installing the project itself brings the dependencies its pyproject.toml declares.
    project = " -e ." if PYPROJECT in top else ""
    requirements = f" -r {REQUIREMENTS}" if REQUIREMENTS in top else ""
    return (
        "python3 -m pytest -q",
        f"python3 -m pip install{project} pytest{requirements}",
    )


def _just(name: str, top: dict[str, str]) -> bool:
    texts = (project.show(name, path) for path in JUSTFILES if path in top)
    return any(CHECK_RECIPE.search(text or "") for text in texts)


def _proposed_settings(name: str) -> str:
    """A `.rudnik.toml` from the tree, holding only what the default image can run."""
    top = _top(name)
    for sign, check in TOOLCHAINS.items():
        if sign in top:
            raise cli.Refused(
                f"{name} has a {sign}, a toolchain the default image lacks; write {project.SETTINGS} on main with"
                f' from = "<an image holding the toolchain>" and check = "{check}"'
            )
    found = _npm(name, top) or _python(top)
    if _just(name, top):
        check, setup = "just check", found[1] if found else None
    elif found:
        check, setup = found
    else:
        raise cli.Refused(
            f'nothing in {name} says how to check it; write {project.SETTINGS} on main with check = "<the command that proves a branch>"'
        )
    lines = [f"check = {conf.value(check)}"]
    if setup:
        lines.append(f"setup = {conf.value(setup)}")
    return "\n".join(lines) + "\n"


def _proposal(name: str) -> dict[str, str]:
    files: dict[str, str] = {}
    if project.show(name, project.SETTINGS) is None:
        files[project.SETTINGS] = _proposed_settings(name)
    else:
        _ = project.settings(name)
    if project.show(name, order.ORDER) is None:
        files[order.ORDER] = FIRST_ORDER
    for path, source in SKILLS.items():
        if project.show(name, path) is None:
            files[path] = source.read_text(encoding="utf-8")
    return files


def _asked(name: str, url: str) -> bool:
    print(QUESTION, end=" ", flush=True)
    answer = sys.stdin.readline()
    print()
    if answer == "":
        raise cli.Refused(NO_ANSWER.format(name=name, url=_shown(url), yes=YES))
    return answer.strip().lower() in ("", "y", "yes")


def _push(name: str, files: dict[str, str]) -> None:
    def make(read: Callable[[str], str | None]) -> dict[str, str] | None:
        missing = {path: text for path, text in files.items() if read(path) is None}
        return missing or None

    message = f"rudnik add: {', '.join(files)}"
    try:
        _ = order.commit(project.main(name), make, message, project.env(name))
    except cli.Refused as refused:
        raise _refusal(name, str(refused)) from refused


def main(args: list[str]) -> int:
    url, yes, every = _arguments(args)
    name = _shared(url) if every else _name(url)
    # An add by hand brings back a project `rudnik remove` took off this box (spec 248).
    (conf.state_dir() / name / REMOVED).unlink(missing_ok=True)
    _bring(name, url)
    files = _proposal(name)
    if not files:
        check = project.settings(name)["check"]
        print(f"{name}: nothing to add; check = {conf.value(check)}")
        if every:
            _announce(url)
        return 0
    print(f"{name}: would add to main")
    for path, text in files.items():
        print(f"--- {path}\n{text}", end="")
    if not yes and not _asked(name, url):
        print(f"{name}: nothing pushed")
        return 0
    _push(name, files)
    print(f"{name}: pushed {', '.join(files)} to main")
    if every:
        _announce(url)
    return 0
