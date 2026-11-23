"""A call gets one credential, in a home of its own (spec 014).

A builder's home outlives its container, so anything in it may be a link the builder left. Every sweep and write
here walks from the home down by folder descriptors opened with O_NOFOLLOW, and a link is removed as itself.
"""

import base64
import binascii
import contextlib
import errno
import json
import math
import os
import re
import secrets
import shutil
import stat
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from rudnik import appserver, call, cli, conf, detect, reach, sandbox, seats

BUILD = "build"
STUCK = "stuck"
SUFFIX_BYTES = 4
HOME_MODE = 0o700
OPEN_SUFFIX = ".open"
LOGIN_MODE = 0o600
HOME_PREFIX = "~/"
FOLDER_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
NEW_FILE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
NOT_A_FOLDER = (errno.ENOTDIR, errno.ELOOP)
# A login file carried in holds no way to renew itself: the host's own CLI stays the one renewer (spec 015).
REFRESH_FIELD = "refresh_token"
API_KEY_FIELD = "OPENAI_API_KEY"
RENEWED_FIELD = "last_refresh"
ACCESS_FIELD = "access_token"
TOKENS_FIELD = "tokens"
JWT_PARTS = 3
# base64url's own alphabet: the decoder would drop any other character and read what is left.
BASE64URL = re.compile(r"[A-Za-z0-9_-]*")
DAY_SECONDS = 24 * 60 * 60
# Renewed this far ahead of its end, so a box that makes a call every few days never meets an ended login.
RENEW_AHEAD_SECONDS = 3 * DAY_SECONDS

Parts = tuple[str, ...]


def expires(seat: str) -> float | None:
    """The end of seat's `file` login in epoch seconds, from its access token's `exp`, its signature unchecked; None when unknown."""
    path = _login_file(seat)
    if path is None:
        return None
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    tokens = data.get(TOKENS_FIELD) if conf.is_table(data) else None
    access = tokens.get(ACCESS_FIELD) if conf.is_table(tokens) else None
    return _token_end(access) if isinstance(access, str) else None


def _login_file(seat: str) -> Path | None:
    """The host's login file of a `file` seat, as the user's table names it; None for any other seat."""
    try:
        row = seats.table().get(seat)
    except cli.Refused:
        return None
    login = row.get("login") if conf.is_table(row) else None
    off = detect.off(seat, "file")
    if off or not conf.is_table(login) or login.get("kind") != "file":
        return None
    where = login.get("path")
    if not isinstance(where, str):
        return None
    try:
        return Path.home() / Path(*_home_parts(where))
    except ValueError:
        return None


def _token_end(access: str) -> float | None:
    """The `exp` of a three-part token's base64url JSON payload, when it is a finite number."""
    parts = access.split(".")
    if len(parts) != JWT_PARTS:
        return None
    payload = parts[1]
    if not BASE64URL.fullmatch(payload):
        return None
    try:
        claims: object = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
    except (binascii.Error, ValueError):
        return None
    end = claims.get("exp") if conf.is_table(claims) else None
    if isinstance(end, bool) or not isinstance(end, int | float):
        return None
    try:
        seconds = float(end)
    except OverflowError:
        return None
    return seconds if math.isfinite(seconds) else None


def renew(seat: str, now: float) -> float | None:
    """seat's login end, after the host's CLI was asked to renew it when it was under three days away.

    One renewal at a time: a second would spend the refresh token the first has just replaced. The login file
    is the judge of whether it worked; the kit never reads, sends or stores the refresh token itself.
    """
    end = expires(seat)
    if end is None or end - now >= RENEW_AHEAD_SECONDS:
        return end
    waited = time.monotonic()
    with conf.locked(conf.state_dir() / f"renew-{seat}"):
        # The renewal before this one may have held the lock a while: the clock moved on meanwhile.
        now += time.monotonic() - waited
        end = expires(seat)
        if end is None or end - now >= RENEW_AHEAD_SECONDS:
            return end
        _ = appserver.ask("account/read", {"refreshToken": True})
        return expires(seat)


def door(seat: str, now: float) -> call.Result | None:
    """call.before's check: renew a login near its end; a login past it, which the CLI could not renew, ends `login`."""
    if (vendor := seats.typed().get(seat)) is not None and vendor.off:
        return call.Result("refused", "", detect.OFF, 0.0, None)
    started = time.monotonic()
    end = renew(seat, now)
    # A renewal that timed out took its time: the login is judged at the moment the call would start.
    if end is None or end > now + time.monotonic() - started:
        return None
    return call.Result("login", "", seats.relogin(seat), 0.0, None)


# call loads this module at its end, so every path to a model passes the door, whoever imported what.
call.before.append(door)


def box(
    tree: Path, kind: str, homes: Path, role: str, *, deps: Path | None = None
) -> call.Box:
    """The box(seat) call.attempt takes: the seat's one login, in a home of the call's own that keeps none of it."""

    @contextlib.contextmanager
    def boxed(seat: str) -> Iterator[call.Wrap]:
        table = seats.table()
        login = _login_table(table, seat)
        paths = _login_paths(table)
        home = _home(homes, role, seat)
        try:
            key, extra = _carry(home, login, paths)
        except BaseException:
            _close(home, role, paths)
            raise
        hosts = reach.hosts(table, seat)
        # Any exception out of this block may leave a container still reading the home: it is set aside, never reused.
        try:
            with sandbox.wrapper(tree, kind, home, deps, hosts) as inner:
                yield lambda cmd, env: inner(cmd, _filled(env, key, extra))
        except BaseException as err:
            _set_aside(homes, home, paths, err)
            raise
        _close(home, role, paths)

    return boxed


def _login_table(table: conf.Table, seat: str) -> conf.Table:
    row = table.get(seat)
    login = row.get("login") if conf.is_table(row) else None
    if not conf.is_table(login):
        raise ValueError(f"seat {seat!r}: its vendor row has no login table")
    return login


def _home_parts(where: str) -> Parts:
    """A `~/` login path as the parts below a home; one that leaves the home is refused."""
    parts = Path(where.removeprefix(HOME_PREFIX)).parts
    if not where.startswith(HOME_PREFIX) or not parts or ".." in parts:
        raise ValueError(f"{where}: a login path is a file under `~/`")
    return parts


def _login_paths(table: conf.Table) -> list[Parts]:
    """Every login file any vendor table names, as parts below a home."""
    found: set[Parts] = set()
    for row in table.values():
        login = row.get("login") if conf.is_table(row) else None
        if not conf.is_table(login):
            continue
        for field in ("path", "refused"):
            where = login.get(field)
            if isinstance(where, str):
                found.add(_home_parts(where))
    return sorted(found)


def _home(homes: Path, role: str, seat: str) -> Path:
    """The call's home, mode 700: a builder's kept as build-<seat>, any other role's new."""
    if role == BUILD:
        home = homes / f"{BUILD}-{seat}"
        _claim(homes, home)
        with contextlib.suppress(FileNotFoundError):
            if not stat.S_ISDIR(home.lstat().st_mode):
                home.unlink()  # a link or a file, removed as itself
        home.mkdir(mode=HOME_MODE, exist_ok=True)
    else:
        home = homes / f"{role}-{seat}-{secrets.token_hex(SUFFIX_BYTES)}"
        home.mkdir(mode=HOME_MODE)
    with _opened(home) as top:
        os.fchmod(top, HOME_MODE)
    return home


def _carry(
    home: Path, login: conf.Table, paths: list[Parts]
) -> tuple[str, dict[str, str]]:
    """Sweep the home, then carry in the seat's one login: (what fills `{key}`, variables to add)."""
    _sweep(home, paths)
    kind = login.get("kind")
    if kind == "file":
        where = str(login.get("path"))
        data = _renewal_free(Path.home() / Path(*_home_parts(where)))
        if data is not None:
            _write(home, _home_parts(where), data)
        return "", {}
    name = str(login.get("name"))
    value = seats.secret(name)
    if kind == "token":
        return "", ({name: value} if value else {})
    if kind == "key":
        return value, {}
    raise ValueError(f"no login kind {kind!r}: one of token, key, file")


def _renewal_free(path: Path) -> bytes | None:
    """The host's login file as a call's home takes it; None when unread, and the seat's CLI says it is logged out.

    Codex's loses its refresh token and API key and is marked renewed now (the host renews it); any other goes as it is.
    """
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not conf.is_table(data):
        return None
    tokens = data.get("tokens")
    if conf.is_table(tokens):  # Codex's alone: a Google login renews itself (spec 253)
        tokens[REFRESH_FIELD] = ""
        data[API_KEY_FIELD] = None
        data[RENEWED_FIELD] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return json.dumps(data).encode()


def _filled(env: dict[str, str], key: str, extra: dict[str, str]) -> dict[str, str]:
    """env, in place, with `{key}` filled and the login's variables added."""
    if key:
        for name in list(env):
            env[name] = env[name].replace(call.KEY_FIELD, key)
    env.update(extra)
    return env


@contextlib.contextmanager
def _opened(folder: Path) -> Iterator[int]:
    fd = os.open(folder, FOLDER_FLAGS)
    try:
        yield fd
    finally:
        os.close(fd)


def _remove(folder: int, name: str) -> None:
    """name in folder removed as itself: a link as a link, a folder by a walk that follows none."""
    try:
        os.unlink(name, dir_fd=folder)
    except FileNotFoundError:
        return
    except IsADirectoryError:
        shutil.rmtree(name, dir_fd=folder)


def _step(folder: int, name: str, *, make: bool) -> int | None:
    """The folder name in folder, opened; one that is a link or not a folder is removed as itself first."""
    try:
        return os.open(name, FOLDER_FLAGS, dir_fd=folder)
    except OSError as err:
        if err.errno in NOT_A_FOLDER:
            os.unlink(name, dir_fd=folder)
        elif err.errno != errno.ENOENT:
            raise
    if not make:
        return None
    os.mkdir(name, HOME_MODE, dir_fd=folder)
    return os.open(name, FOLDER_FLAGS, dir_fd=folder)


def _walk(top: int, folders: Parts, *, make: bool) -> int | None:
    """A descriptor the caller closes for top/folders, None when one is missing and make is False."""
    at = os.dup(top)
    for name in folders:
        try:
            below = _step(at, name, make=make)
        finally:
            os.close(at)
        if below is None:
            return None
        at = below
    return at


def _sweep(home: Path, paths: list[Parts]) -> None:
    """Every login file removed from home."""
    with _opened(home) as top:
        for parts in paths:
            folder = _walk(top, parts[:-1], make=False)
            if folder is None:
                continue
            try:
                _remove(folder, parts[-1])
            finally:
                os.close(folder)


def _write(home: Path, parts: Parts, data: bytes) -> None:
    """data as a new file, mode 600, at parts below a swept home."""
    with _opened(home) as top:
        folder = _walk(top, parts[:-1], make=True)
    if folder is None:
        raise FileNotFoundError(f"{home}: {'/'.join(parts[:-1])} could not be made")
    try:
        fd = os.open(parts[-1], NEW_FILE_FLAGS, LOGIN_MODE, dir_fd=folder)
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), LOGIN_MODE)
            _ = out.write(data)
    finally:
        os.close(folder)


def sweep_homes(homes: Path) -> None:
    """Every login file removed from each home under homes, as a killed call leaves them; a link or a file is skipped."""
    try:
        entries = sorted(homes.iterdir())
    except FileNotFoundError:
        return
    paths = _login_paths(seats.table())
    for home in entries:
        if stat.S_ISDIR(home.lstat().st_mode):
            _sweep(home, paths)


def _close(home: Path, role: str, paths: list[Parts]) -> None:
    """The login swept from a builder's home and its open mark removed; any other home deleted whole."""
    if role == BUILD:
        _sweep(home, paths)
        _open_mark(home).unlink()
    else:
        shutil.rmtree(home)


def _set_aside(homes: Path, home: Path, paths: list[Parts], err: BaseException) -> None:
    """A home a container may still read: its login swept, then renamed stuck-<name>-<random>, never used again.

    A builder's open mark stays, so when the rename fails the next call of its seat sets the home aside first.
    """
    try:
        _sweep(home, paths)
    except OSError as failed:
        err.add_note(f"and the login could not be swept from {home}: {failed}")
    stuck = _stuck_name(homes, home)
    try:
        _ = home.rename(stuck)
    except OSError as failed:
        err.add_note(f"and {home} could not be set aside as {stuck.name}: {failed}")


def _stuck_name(homes: Path, home: Path) -> Path:
    return homes / f"{STUCK}-{home.name}-{secrets.token_hex(SUFFIX_BYTES)}"


def _open_mark(home: Path) -> Path:
    """Beside the home, in the homes folder no container mounts: a container cannot clear it."""
    return home.with_name(f"{home.name}{OPEN_SUFFIX}")


def _claim(homes: Path, home: Path) -> None:
    """The builder's home marked open for this call; a mark left by a call that never closed sets the home aside.

    A home that cannot be set aside refuses the call: its old container may still read it.
    """
    try:
        os.close(os.open(_open_mark(home), NEW_FILE_FLAGS, LOGIN_MODE))
    except FileExistsError:
        with contextlib.suppress(FileNotFoundError):
            _ = home.rename(_stuck_name(homes, home))
