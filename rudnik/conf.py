"""Configuration: what was found (found.toml, rewritten by detection) under what you set (config.toml, never rewritten).

Both live in the user's home only; nothing here takes a path inside a project, so a builder cannot redirect its reviewer.
"""

import fcntl
import json
import math
import os
import re
import tempfile
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time
from pathlib import Path
from typing import TypeGuard

from rudnik import cli

Table = dict[str, object]

PRIVATE_DIR_MODE = 0o700
BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
PARSER_LINE = re.compile(r"at line (\d+)")


def _home_path(variable: str, default: Path) -> Path:
    return Path(os.environ.get(variable) or default)


def _home_dir(variable: str, default: Path) -> Path:
    folder = _home_path(variable, default)
    folder.mkdir(mode=PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    return folder


FOUND = "found.toml"
MINE = "config.toml"
FOUND_HEADER = "# Rewritten by detection; config.toml's values win over these.\n"


def config_path() -> Path:
    """Where the config folder is, without creating it: for a reader that must write nothing."""
    return _home_path("RUDNIK_CONFIG", Path.home() / ".config" / "rudnik")


def config_dir() -> Path:
    return _home_dir("RUDNIK_CONFIG", Path.home() / ".config" / "rudnik")


def state_path() -> Path:
    """Where the state folder is, without creating it: for a reader that must write nothing."""
    return _home_path("RUDNIK_STATE", Path.home() / ".local" / "state" / "rudnik")


def state_dir() -> Path:
    folder = state_path()
    folder.mkdir(mode=PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    return folder


def found_path() -> Path:
    return config_dir() / FOUND


def mine_path() -> Path:
    return config_dir() / MINE


def _read(path: Path) -> Table:
    """The file's tables, {} when absent; a file that is not TOML is refused by name and line."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return {}
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as err:
        line = data.count(b"\n", 0, err.start) + 1
        raise cli.Refused(f"{path}: line {line}: not TOML: not UTF-8") from err
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise cli.Refused(
            f"{path}: line {_error_line(err, text)}: not TOML: {err}"
        ) from err


def _error_line(err: tomllib.TOMLDecodeError, text: str) -> int:
    """The parser's line, numbered as tomllib numbers it: by "\\n" alone, never by str.splitlines().

    Python 3.14 gives it as err.lineno; before that only the message carries it, and the message
    says "at end of document" instead, where the parser's line is the count of "\\n" plus one.
    """
    lineno: object = getattr(err, "lineno", None)
    if isinstance(lineno, int):
        return lineno
    found_line = PARSER_LINE.search(str(err))
    if found_line:
        return int(found_line.group(1))
    return text.count("\n") + 1


def found() -> Table:
    return _read(config_path() / FOUND)


def mine() -> Table:
    return _read(config_path() / MINE)


def is_table(item: object) -> TypeGuard[Table]:
    return isinstance(item, dict)


def merge(base: Table, over: Table) -> Table:
    """base with over laid on it: tables merge, any other value is replaced."""
    merged = dict(base)
    for key, value in over.items():
        below = merged.get(key)
        if is_table(below) and is_table(value):
            merged[key] = merge(below, value)
        else:
            merged[key] = value
    return merged


def load() -> Table:
    return merge(found(), mine())


def limit(*path: str, default: float | None = None) -> float:
    """The number above 0 at limits.<path>, default when unset; a value or a table that is not one refuses (spec 358)."""
    value: object = load()
    for key in ("limits", *path):
        if value is not None:  # a value where a table belongs becomes "", refused below
            value = value.get(key) if is_table(value) else ""
    if value is None and default is not None:
        return default
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not 0 < value < math.inf  # nan and inf are not numbers above 0
    ):
        raise cli.Refused(
            f"{mine_path()}: limits.{'.'.join(path)} is not a positive number"
        )
    return value


def write_atomic(path: Path, text: str, mode: int = 0o600) -> None:
    """Write beside path and rename over it, so a reader sees the old file or the new one."""
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), mode)
            _ = handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def write_found(table: Table) -> None:
    write_atomic(found_path(), FOUND_HEADER + dump(table))


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """Hold an exclusive flock on <path>.lock; the kernel frees it on any exit, a killed process included."""
    lock = path.with_name(f"{path.name}.lock")
    descriptor = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def key(name: object) -> str:
    if not isinstance(name, str):
        raise TypeError(f"a TOML key must be a str, got {name!r}")
    return name if BARE_KEY.fullmatch(name) else _string(name)


def _string(text: str) -> str:
    # JSON escapes are TOML escapes; DEL is the one control JSON leaves raw and TOML refuses.
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def _float(number: float) -> str:
    if math.isnan(number):
        return "nan"
    if math.isinf(number):
        return "inf" if number > 0 else "-inf"
    return repr(number)


def value(item: object) -> str:
    """One TOML value: a string, a number, a boolean, a date or time, a list or an inline table of those."""
    if isinstance(item, bool):
        return "true" if item else "false"
    if isinstance(item, int):
        return str(item)
    if isinstance(item, float):
        return _float(item)
    if isinstance(item, str):
        return _string(item)
    if isinstance(item, date | time):
        return item.isoformat()
    if is_table(item):
        return (
            "{"
            + ", ".join(f"{key(name)} = {value(inner)}" for name, inner in item.items())
            + "}"
        )
    if isinstance(item, list):
        elements: list[object] = item  # pyright: ignore[reportUnknownVariableType]
        return "[" + ", ".join(value(element) for element in elements) + "]"
    raise TypeError(f"TOML has no value for {type(item).__name__}: {item!r}")


def _tables(table: Table, header: list[str]) -> Iterator[str]:
    """Lines for table under [header]: its values first, then each table in it under its own header."""
    if header:
        yield f"[{'.'.join(header)}]"
    nested = {name: item for name, item in table.items() if is_table(item)}
    for name, item in table.items():
        if name not in nested:
            yield f"{key(name)} = {value(item)}"
    for name, item in nested.items():
        yield ""
        yield from _tables(item, [*header, key(name)])


def dump(table: Table) -> str:
    """TOML for every value tomllib reads (tables, strings, numbers, booleans, dates, times, lists); anything else is a TypeError."""
    return "\n".join(_tables(table, [])).lstrip("\n") + "\n"


def dotted_keys(table: Table, prefix: str = "") -> list[str]:
    """Every leaf of table as a dotted key, in file order."""
    keys: list[str] = []
    for name, item in table.items():
        dotted = f"{prefix}{key(name)}"
        if is_table(item):
            keys.extend(dotted_keys(item, f"{dotted}."))
        else:
            keys.append(dotted)
    return keys
