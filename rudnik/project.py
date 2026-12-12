"""A project is a clone of its remote under the state folder; its `.rudnik.toml` at origin/main says how a branch is proved."""

import base64
import os
import re
import stat
import subprocess
import tomllib
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from rudnik import cli, conf

SETTINGS = ".rudnik.toml"
GIT_TIMEOUT_SECONDS = 120
# Who the kit's own commits are by, whatever git's config or environment say (spec 355).
IDENTITY = {
    "GIT_AUTHOR_NAME": "rudnik",
    "GIT_AUTHOR_EMAIL": "rudnik@localhost",
    "GIT_COMMITTER_NAME": "rudnik",
    "GIT_COMMITTER_EMAIL": "rudnik@localhost",
}
# Printable and without a space: nothing in a token can end the header it rides in.
TOKEN = re.compile(r"[\x21-\x7e]+")
# A token file with any of these bits set is readable by someone else.
OWNER_ONLY = 0o077
HEADER_PORTS = {"http": 80, "https": 443}
# Every git the kit runs syncs its loose objects and refs, so a power loss empties no file (spec 380).
DURABLE = ("-c", "core.fsync=loose-object,reference", "-c", "core.fsyncMethod=batch")


def main(project: str) -> Path:
    """The kit's own clone of the project's remote."""
    return conf.state_dir() / project / "main"


def projects() -> list[str]:
    """Every project with a clone under the state folder, by name."""
    return sorted(
        folder.name
        for folder in conf.state_dir().iterdir()
        if (folder / "main" / ".git").exists()
    )


def _argv(where: Path | None, args: tuple[str, ...]) -> list[str]:
    """Git's words, durable, in where (anywhere when None)."""
    return ["git", *DURABLE, *([] if where is None else ["-C", str(where)]), *args]


def run(
    where: Path | None,
    *args: str,
    env: Mapping[str, str] | None = None,
    stdin: str | None = None,
    cwd: Path | None = None,
    errors: str = "strict",
) -> subprocess.CompletedProcess[str]:
    """Git in where, a work tree or a repository (anywhere when None), as text; env over this process's (spec 355)."""
    return subprocess.run(
        _argv(where, args),
        input=stdin,
        env=None if env is None else {**os.environ, **env},
        cwd=cwd,
        capture_output=True,
        text=True,
        errors=errors,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )


def raw(
    where: Path | None,
    *args: str,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Git in where (anywhere when None) in bytes both ways: text would turn a file's CRLF into LF (spec 355)."""
    return subprocess.run(
        _argv(where, args),
        input=stdin,
        env=None if env is None else {**os.environ, **env},
        capture_output=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )


def decode(raw: bytes) -> str:
    """Git's bytes as text that encodes back to the very same bytes, non-UTF-8 and carriage returns included."""
    return raw.decode("utf-8", errors="surrogateescape")


def encode(text: str) -> bytes:
    return text.encode("utf-8", errors="surrogateescape")


def out(
    where: Path,
    *args: str,
    env: Mapping[str, str] | None = None,
    stdin: str | None = None,
) -> str:
    """Git's stripped stdout in where, or Refused with its stderr (spec 382)."""
    done = raw(where, *args, env=env, stdin=None if stdin is None else encode(stdin))
    if done.returncode != 0:
        raise cli.Refused(
            f"git {args[0]} in {where}: {cli.one_line(decode(done.stderr))}"
        )
    return decode(done.stdout).strip()


def git(
    project: str, *args: str, identity: bool = False
) -> subprocess.CompletedProcess[str]:
    """Git in the project's clone with git's environment for its remote; identity commits as the kit."""
    return run(main(project), *args, env=env(project) | (IDENTITY if identity else {}))


def show(project: str, path: str) -> str | None:
    """The file at origin/main as last fetched, or None when main has no such file."""
    done = git(project, "show", f"origin/main:{path}")
    return done.stdout if done.returncode == 0 else None


def fetch(project: str) -> None:
    """Fetch origin into the clone under the clone's lock: two git fetch in one repository at once can fail on a
    ref lock, so fetches from any thread or process run one after the other."""
    with conf.locked(main(project)):
        done = git(project, "fetch", "-q", "origin")
    if done.returncode != 0:
        raise cli.Refused(f"git fetch in {main(project)}: {done.stderr.strip()}")


def settings(project: str) -> dict[str, object]:
    """The `.rudnik.toml` at origin/main, never a branch's: a builder cannot change the check that judges it."""
    text = show(project, SETTINGS)
    if text is None:
        raise cli.Refused(f"{project}: origin/main has no {SETTINGS}")
    try:
        table = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise cli.Refused(f"{project}: {SETTINGS} at origin/main: {err}") from err
    if not isinstance(table.get("check"), str):
        raise cli.Refused(f'{project}: {SETTINGS} at origin/main has no check = "..."')
    return table


NOT_FAMILIES = "families is not a list of family names"


def families(project: str) -> frozenset[str] | None:
    """The families `.rudnik.toml` at origin/main lets the project's code reach (spec 399); None when it names none."""
    names = settings(project).get("families") if show(project, SETTINGS) else None
    if names is None:
        return None
    listed: list[object] = names if isinstance(names, list) else []  # pyright: ignore[reportUnknownVariableType]
    words = frozenset(n for n in listed if isinstance(n, str) and n)
    if not listed or any(not isinstance(n, str) or not n for n in listed):
        raise cli.Refused(f"{project}: {SETTINGS} at origin/main: {NOT_FAMILIES}")
    return words


def held(project: str, only: frozenset[str] | None, code: str, why: str) -> str:
    """A `one-family` wait's words, led by the project's list when the list is what holds it (spec 399)."""
    if only is None or code != "one-family":
        return why
    return f"{project}: {SETTINGS} allows only {', '.join(sorted(only))}: {why}"


def _token(project: str) -> str | None:
    path = conf.config_path() / "tokens" / project
    if not path.is_file():
        return None
    if stat.S_IMODE(path.stat().st_mode) & OWNER_ONLY:
        raise cli.Refused(f"{path} is readable by others; chmod 600 {path}")
    token = path.read_text(encoding="utf-8").strip()
    if not TOKEN.fullmatch(token):
        raise cli.Refused(f"{path} holds no token on one line")
    return token


def _origin(project: str) -> str:
    return run(main(project), "config", "--get", "remote.origin.url").stdout.strip()


def header_target(url: str) -> str | None:
    """Where a token for this url goes, as git's URL match normalises it; None if none."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if parts.scheme not in HEADER_PORTS or host is None or host == "":
        return None
    end = "" if port in (None, HEADER_PORTS[parts.scheme]) else f":{port}"
    return f"{parts.scheme}://{f'[{host}]' if ':' in host else host}{end}"


def env(project: str, url: str | None = None) -> dict[str, str]:
    """Git's environment for the project's remote (url, else the clone's origin): no prompt, and with a token
    file the token as a header for that host alone, in configuration variables, never on a command line."""
    variables = dict(os.environ)
    variables["GIT_TERMINAL_PROMPT"] = "0"
    _ = variables.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    token = _token(project)
    if token is None:
        return variables
    target = header_target(_origin(project) if url is None else url)
    if target is None:
        return variables
    credential = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    count = int(variables.get("GIT_CONFIG_COUNT", "0"))
    variables[f"GIT_CONFIG_KEY_{count}"] = f"http.{target}/.extraheader"
    variables[f"GIT_CONFIG_VALUE_{count}"] = f"Authorization: Basic {credential}"
    variables["GIT_CONFIG_COUNT"] = str(count + 1)
    return variables
