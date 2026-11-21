"""A project is a clone of its remote under the state folder; its `.rudnik.toml` at origin/main says how a branch is proved."""

import base64
import os
import re
import stat
import subprocess
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from rudnik import cli, conf

SETTINGS = ".rudnik.toml"
GIT_TIMEOUT_SECONDS = 120
# Printable and without a space: nothing in a token can end the header it rides in.
TOKEN = re.compile(r"[\x21-\x7e]+")
# A token file with any of these bits set is readable by someone else.
OWNER_ONLY = 0o077
HEADER_PORTS = {"http": 80, "https": 443}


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


def git(project: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Git in the project's clone with git's environment for its remote."""
    return subprocess.run(
        ["git", "-C", str(main(project)), *args],
        env=env(project),
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )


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
    done = subprocess.run(
        ["git", "-C", str(main(project)), "config", "--get", "remote.origin.url"],
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )
    return done.stdout.strip()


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
