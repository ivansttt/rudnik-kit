"""Seats: every model account this box can use, found from its CLIs and keys, and what each one still needs.

A seat is judged by the rules in the spec's Edges, for every vendor and file alike, never by a traceback:
one `env` for PATH, HOME and variables; a secret is a non-blank value; a seat holds no secret.
"""

import functools
import json
import os
import shutil
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from rudnik import cli, conf, detect, local, vendors

UNKNOWN_VERSION = detect.UNKNOWN_VERSION
LOGIN_KEYS = {"token": ("name",), "file": ("path", "holds"), "key": ("name",)}
# A model server's: nothing to carry (spec 249); the literal above types its values too narrowly for ().
LOGIN_KEYS[local.KIND] = ()  # pyright: ignore[reportArgumentType]
REFUSED_AS = "a login the kit cannot carry"
KEYS = "keys.env"
READY, REFUSED, MISSING = "ready", "refused", "missing"


@dataclass(frozen=True)
class Seat:
    family: str
    writes: bool
    metered: bool
    via: str
    version: str
    state: str
    need: str
    pinned: bool


@dataclass(frozen=True)
class KeyFile:
    """keys.env's values; `loose` holds the names alone of a file not read for its mode."""

    values: dict[str, str]
    loose: frozenset[str]


MISTYPED = object()  # a login-file field whose parent is not a JSON object
Keys = Callable[[], KeyFile]  # keys.env, read at the first look into it (spec 143)


def table(found: conf.Table | None = None) -> conf.Table:
    """The shipped vendor table, the user's [vendors.<name>] over it, and the local seat's row (found: init's find)."""
    # found.toml, then init's own find, then config.toml: what the user set wins.
    loaded = conf.merge(conf.merge(conf.found(), {"seats": found or {}}), conf.mine())
    mine, given = loaded.get("vendors", {}), loaded.get("seats", {})
    if not conf.is_table(mine):
        raise cli.Refused(f"{conf.mine_path()}: [vendors] must be a table")
    shipped: conf.Table = dict(vendors.load())
    return local.lay(conf.merge(shipped, mine), given if conf.is_table(given) else {})


def keys_path() -> Path:
    return conf.config_dir() / KEYS


def _keys_file() -> Path:
    """keys.env, its folder not created: reading and naming it writes nothing."""
    return conf.config_path() / KEYS


def _secret(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _pairs(text: str) -> dict[str, str]:
    """NAME=value lines; blank, `#` and pairless lines skipped, `export ` and quotes stripped, a later line wins."""
    pairs: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        name = name.removeprefix("export ").strip()
        quoted = len(value) > 1 and value[0] == value[-1] and value[0] in "'\""
        pairs[name] = value[1:-1] if quoted else value
    return pairs


def _read_keys() -> KeyFile:
    """keys.env; nothing when it is absent, not a regular file or unreadable, the names alone when its mode is loose."""
    path = _keys_file()
    try:
        mode = path.stat().st_mode
        if not stat.S_ISREG(mode):
            return KeyFile({}, frozenset())
        pairs = _pairs(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return KeyFile({}, frozenset())
    loose = mode & (stat.S_IRWXG | stat.S_IRWXO)
    return KeyFile({}, frozenset(pairs)) if loose else KeyFile(pairs, frozenset())


def _lookup(name: str, env: Mapping[str, str], keys: Keys) -> str:
    """The environment's non-blank value, else keys.env's; "", neither read, when an off seat logs in with name (spec 145)."""
    if name in {row.login.name for row in typed().values() if row.off}:
        return ""
    return _secret(env.get(name)) or _secret(keys().values.get(name))


def secret(name: str) -> str:
    """name's login value: the environment's non-blank one, else keys.env's; "" when neither has it or an off seat logs in with name, then unlooked (spec 143)."""
    shut = {row.login.name for row in typed().values() if row.off}
    return "" if name in shut else _lookup(name, os.environ, _read_keys)


def _chmod() -> str:
    return f"chmod 600 {_keys_file()}: group or others can read it, so it is not read"


def _expand(where: str, env: Mapping[str, str]) -> Path | None:
    """where with `~` as env's HOME; None when it needs a HOME that env lacks."""
    if not where.startswith("~/"):
        return Path(where)
    home = env.get("HOME")
    return Path(home) / where[2:] if home else None


def _field(data: object, dotted: str) -> object:
    """The value at dotted in data: None when absent, MISTYPED when a parent is not an object."""
    item = data
    for part in dotted.split("."):
        if item is None:
            return None
        if not isinstance(item, dict):
            return MISTYPED
        item = item.get(part)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return item  # pyright: ignore[reportUnknownVariableType]


def _login_file(path: Path | None, holds: tuple[str, ...]) -> str:
    """READY when every held field is a non-blank string; MISSING when the file cannot be used; REFUSED else."""
    if path is None:
        return MISSING
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return MISSING
    if not isinstance(data, dict):
        return MISSING
    values = [_field(data, dotted) for dotted in holds]
    if any(not (value is None or isinstance(value, str)) for value in values):
        return MISSING
    return READY if all(_secret(value) for value in values) else REFUSED


@dataclass(frozen=True)
class Login:
    """A vendor's login table, typed: a key that is missing or mistyped holds "" or ()."""

    kind: str
    name: str
    path: str
    make: str
    holds: tuple[str, ...]
    refused: str
    refused_as: str


@dataclass(frozen=True)
class Vendor:
    """A vendor table parsed once at the boundary; `problems` names every key it lacks or mistypes."""

    family: str
    binary: str
    writes: bool
    metered: bool
    pinned: bool
    login: Login
    problems: tuple[str, ...]
    off: bool = False  # config.toml switches it off, or it logs in with an off token seat's token
    endpoint: tuple[str, str] = ("", "")  # a `url` seat's url and model (spec 249)


def _string(
    table: Mapping[str, object],
    key: str,
    label: str,
    problems: list[str],
    *,
    required: bool,
) -> str:
    """table[key] as a non-blank str; "" with label in problems when it is mistyped, or missing and required."""
    value = table.get(key)
    if isinstance(value, str) and value.strip():
        return value
    if required or value is not None:
        problems.append(label)
    return ""


def _flag(
    table: Mapping[str, object], key: str, problems: list[str], *, default: bool
) -> bool:
    value = table.get(key, default)
    if isinstance(value, bool):
        return value
    problems.append(key)
    return default


def _words(
    table: Mapping[str, object],
    key: str,
    label: str,
    problems: list[str],
    *,
    required: bool,
) -> tuple[str, ...]:
    """table[key] as a list of non-blank strs (non-empty when required); () with label in problems else."""
    value = table.get(key)
    if value is None and not required:
        return ()
    if isinstance(value, list):
        words = tuple(word for word in value if _secret(word))  # pyright: ignore[reportUnknownVariableType]
        if len(words) == len(value) and (words or not required):  # pyright: ignore[reportUnknownArgumentType]
            return words  # pyright: ignore[reportUnknownVariableType]
    problems.append(label)
    return ()


def _login(raw: object, problems: list[str]) -> Login:
    if not conf.is_table(raw):
        problems.append("login")
        return Login("", "", "", "", (), "", REFUSED_AS)
    kind = raw.get("kind")
    if not (isinstance(kind, str) and kind in LOGIN_KEYS):
        problems.append("login.kind")
        kind = ""
    needs = LOGIN_KEYS.get(kind, ())
    return Login(
        kind=kind,
        name=_string(raw, "name", "login.name", problems, required="name" in needs),
        path=_string(raw, "path", "login.path", problems, required="path" in needs),
        make=_string(raw, "make", "login.make", problems, required=True),
        holds=_words(raw, "holds", "login.holds", problems, required="holds" in needs),
        refused=_string(raw, "refused", "login.refused", problems, required=False),
        refused_as=_string(
            raw, "refused_as", "login.refused_as", problems, required=False
        )
        or REFUSED_AS,
    )


def _vendor(entry: object) -> Vendor:
    """The vendor table typed; a value that is not a table is a vendor with no binary, so never listed."""
    table: Mapping[str, object] = entry if conf.is_table(entry) else {}
    problems: list[str] = []
    family = _string(table, "family", "family", problems, required=True)
    login = _login(table.get("login"), problems)
    asked = login.kind == local.KIND  # the kit asks it itself: it has no CLI
    command = _words(table, "command", "command", problems, required=not asked)
    # A command mistyped past its first word still names the binary, so the seat is listed and says so.
    raw = table.get("command")
    first: object = raw[0] if isinstance(raw, list) and raw else None
    binary = command[0] if command else first if _secret(first) else ""
    return Vendor(
        family=family,
        binary=str(binary),
        writes=_flag(table, "writes", problems, default=False),
        metered=_flag(table, "metered", problems, default=False),
        pinned=_flag(table, "pinned", problems, default=True),
        login=login,
        problems=tuple(problems),
        endpoint=local.endpoint(table),
    )


def typed(found: conf.Table | None = None) -> dict[str, Vendor]:
    rows = {seat: _vendor(row) for seat, row in table(found).items()}
    off = {seat for seat, row in rows.items() if detect.off(seat, row.login.kind)}
    tokens = {rows[seat].login.name for seat in off if rows[seat].login.kind == "token"}
    shared = {seat for seat, row in rows.items() if row.login.name in tokens - {""}}
    return {seat: replace(row, off=seat in off | shared) for seat, row in rows.items()}


def _key_need(
    vendor: Vendor, path: str | None, env: Mapping[str, str], keys: Keys
) -> str:
    if not _lookup(vendor.login.name, env, keys):
        return _chmod()
    return "" if path else f"the {vendor.binary} CLI (this key runs through it)"


def _relogin(login: Login) -> str:
    """The vendor's one line on how to log in again; "" for a login kind the kit does not know."""
    if login.kind == "token":
        return f"run `{login.make}` and put its token in {_keys_file()} as {login.name}=<token>"
    if login.kind == "file":
        return f"run `{login.make}` (it writes {login.path})"
    if login.kind == "key":
        return f"put {login.make} in {_keys_file()} as {login.name}=<key>"
    return f"set {login.make}" if login.kind == local.KIND else ""


def relogin(name: str) -> str:
    """How to log in to seat name again, whatever its state; "" for a seat with no table or one with problems (spec 015)."""
    vendor = _vendor(table().get(name))
    return "" if vendor.problems else _relogin(vendor.login)


def _token_need(login: Login, env: Mapping[str, str], keys: Keys) -> str:
    if _lookup(login.name, env, keys):
        return ""
    if login.name in keys().loose:
        return _chmod()
    put = _relogin(login)
    refused_path = _expand(login.refused, env) if login.refused else None
    if refused_path is not None and refused_path.exists():
        return f"{login.refused_as} ({login.refused}) is not used: {put}"
    return f"no token: {put}"


def _file_need(login: Login, env: Mapping[str, str]) -> str:
    state = _login_file(_expand(login.path, env), login.holds)
    if state == READY:
        return ""
    if state == MISSING:
        return f"no login it can use: {_relogin(login)}"
    return f"{login.path} holds {login.refused_as} which the kit does not use: {_relogin(login)}"


def _need(
    name: str, vendor: Vendor, path: str | None, env: Mapping[str, str], keys: Keys
) -> str:
    """One line: what the seat still needs, or "" when it is ready."""
    if vendor.problems:
        lacks = ", ".join(vendor.problems)
        return f"the [vendors.{name}] table lacks or mistypes {lacks}"
    if vendor.login.kind == "key":
        return _key_need(vendor, path, env, keys)
    if vendor.login.kind == "token":
        return _token_need(vendor.login, env, keys)
    if vendor.login.kind == local.KIND:
        return "" if vendor.endpoint[1] else f"no model: {_relogin(vendor.login)}"
    return _file_need(vendor.login, env)


def _listed(login: Login, path: str | None, env: Mapping[str, str], keys: Keys) -> bool:
    """A key seat when its key is here (or its name is in a loose keys.env); any other when its binary is."""
    if login.kind != "key":
        return path is not None
    return bool(login.name) and (
        bool(_lookup(login.name, env, keys)) or login.name in keys().loose
    )


def _seat(
    name: str, vendor: Vendor, env: Mapping[str, str], keys: Keys, versions: bool
) -> Seat | None:
    # An env with no PATH finds no binary: shutil.which(path=None) would read the process's own.
    search = env.get("PATH", "")
    path = (
        shutil.which(vendor.binary, path=search) if vendor.binary and search else None
    )
    # An off seat is listed by its binary: listing a key seat by its key would look the key up.
    if vendor.login.kind == local.KIND:
        listed: object = vendor.endpoint[0]
    else:
        listed = path if vendor.off else _listed(vendor.login, path, env, keys)
    if not listed:
        return None
    need = detect.OFF if vendor.off else _need(name, vendor, path, env, keys)
    return Seat(
        family=vendor.family or UNKNOWN_VERSION,
        writes=vendor.writes,
        metered=vendor.metered,
        via=vendor.login.kind if vendor.login.kind in ("key", local.KIND) else "cli",
        version=detect.version(path, env) if path and versions else UNKNOWN_VERSION,
        state="needs" if need else "ready",
        need=need,
        pinned=vendor.pinned,
    )


def found(
    env: Mapping[str, str] = os.environ,
    *,
    versions: bool = True,
    endpoints: conf.Table | None = None,
) -> dict[str, Seat]:
    """{name: seat} for every vendor whose binary or key is here; env alone gives PATH, HOME and every variable."""
    keys = functools.cache(_read_keys)
    rows = typed(endpoints)
    # No seat runs an off seat's CLI, even one that runs through it (DeepSeek's key through `claude`; spec 143).
    shut = {row.binary for row in rows.values() if row.off}
    return {
        name: seat
        for name, row in rows.items()
        if (seat := _seat(name, row, env, keys, versions and row.binary not in shut))
    }
