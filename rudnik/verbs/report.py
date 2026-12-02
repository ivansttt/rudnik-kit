"""Write rudnik-report.md, what the install and the landings went like, for a tester to send: `rudnik report [project]`.

The file is built from an allow-list (spec 042): numbers, yes or no and words out of the kit's own lists. No
string a tool, a model, a file or the user wrote gets in; a value not of its kind is the word `other`."""

import math
import re
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from rudnik import cli, conf, feature, ledger, project, stops, vendors
from rudnik.verbs import doctor
from rudnik.verbs.version import declared_version

REPORT = "rudnik-report.md"
OTHER = "other"
FIRST_LINE = (
    "# rudnik report: numbers, yes or no, and the kit's own words. It holds no name, path, address, key,"
    " version text or message of a tool, a model, a file or you."
)
DISTRIBUTIONS = (
    "Debian GNU/Linux",
    "Ubuntu",
    "Linux Mint",
    "Pop!_OS",
    "Fedora Linux",
    "Arch Linux",
    "Manjaro Linux",
    "openSUSE Tumbleweed",
    "openSUSE Leap",
    "Rocky Linux",
    "AlmaLinux",
    "CentOS Stream",
    "Red Hat Enterprise Linux",
    "Alpine Linux",
    "NixOS",
    "Gentoo",
)
SHIPPED = vendors.load()
VENDORS = tuple(sorted(SHIPPED))
FAMILIES = tuple(sorted({str(entry.get("family")) for entry in SHIPPED.values()}))
RUNTIMES = ("podman", "docker", "none")
LIMITS = (
    *(
        f"{job}.{key}"
        for job in ("gate", "build")
        for key in ("mem_gb", "cpus", "minutes")
    ),
    "slots",
)
CHECKS = (
    "python",
    "git",
    "hosts",
    "kernel",
    "found",
    "linger",
    "subids",
    "cgroup",
    "image",
    "sandbox",
    "disk",
    "seats",
    "families",
    "push",
)
RESULTS = ("ok", "MISS")
VERSION = re.compile(r"\d+(?:\.\d+)*", re.ASCII)
MAJOR = re.compile(r"(\d+)(?:\.\d+)*", re.ASCII)
HEADINGS = (
    "## box",
    "## seats",
    "### seat",
    "## limits",
    "## specs",
    "### spec",
    "## stops",
    "## doctor --no-calls",
)
LABELS = (
    "kit",
    "distribution",
    "distribution major",
    "cores",
    "memory gb",
    "free disk gb",
    "gpu",
    "runtime",
    "wsl",
    "vendor",
    "family",
    "login",
    "cli version",
    "state",
    "overridden",
    "seconds from take to landing",
    "rounds",
    "writer",
    "reviewer",
    "at round",
)
ALLOWED = (
    *DISTRIBUTIONS,
    *VENDORS,
    *FAMILIES,
    *RUNTIMES,
    *LIMITS,
    *CHECKS,
    *RESULTS,
    *ledger.WAITS,
    *ledger.PAST_WAITS,
    *ledger.STOPS,
    "cli",
    "key",
    "ready",
    "needs",
    "yes",
    "no",
    OTHER,
)
# Every word a report may hold but numbers: the test of spec 042 reads the file against this list.
WORDS = (FIRST_LINE, *HEADINGS, *LABELS, *ALLOWED)
LABEL_WORDS = frozenset(word for entry in (*LABELS, *ALLOWED) for word in entry.split())


def _among(*allowed: str) -> Callable[[object], str | None]:
    return lambda value: value if isinstance(value, str) and value in allowed else None


def _number(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    # Exact, never rounded: a limit of 0.5 cpus reads 0.5; a float's shortest digits, with no exponent.
    shown = format(Decimal(repr(value)), "f")
    return shown.rstrip("0").rstrip(".") if "." in shown else shown


def _yes_no(value: object) -> str | None:
    return ("yes" if value else "no") if isinstance(value, bool) else None


def _version(value: object) -> str | None:
    return value if isinstance(value, str) and VERSION.fullmatch(value) else None


KINDS: dict[str, Callable[[object], str | None]] = {
    "number": _number,
    "yes-no": _yes_no,
    "version": _version,
    "distribution": _among(*DISTRIBUTIONS),
    "vendor": _among(*VENDORS),
    "family": _among(*FAMILIES),
    "runtime": _among(*RUNTIMES),
    "login": _among("cli", "key"),
    "state": _among("ready", "needs"),
    "limit": _among(*LIMITS),
    "wait": _among(*ledger.WAITS, *ledger.PAST_WAITS),
    "stop": _among(*ledger.STOPS),
    "check": _among(*CHECKS),
    "result": _among(*RESULTS),
}


def _shown(value: object, kind: str) -> str:
    """value as the report writes it; ValueError when it is not of kind, LookupError for no such kind."""
    shown = OTHER if value == OTHER else KINDS[kind](value)
    if shown is None:
        raise ValueError(f"a report's {kind} cannot be {value!r}")
    return shown


def pick(value: object, kind: str) -> object:
    """value when it is of kind, else `other`."""
    return value if KINDS[kind](value) is not None else OTHER


def word(value: object, kind: str) -> str:
    """value as a label: itself when it is a word of kind, else `other`."""
    return value if isinstance(value, str) and KINDS[kind](value) is not None else OTHER


def line(label: str, value: object, kind: str) -> str:
    """The one way a value gets in: `- label: value`, raising on a label or a value off the kit's lists."""
    if not label or any(word not in LABEL_WORDS for word in label.split()):
        raise ValueError(f"a report's label cannot be {label!r}")
    return f"- {label}: {_shown(value, kind)}"


def _table(table: conf.Table, key: str) -> conf.Table:
    found = table.get(key)
    return found if conf.is_table(found) else {}


def _flat(table: conf.Table, prefix: str = "") -> dict[str, object]:
    flat: dict[str, object] = {}
    for key, value in table.items():
        name = f"{prefix}{key}"
        flat |= _flat(value, f"{name}.") if conf.is_table(value) else {name: value}
    return flat


def _box(found: conf.Table) -> list[str]:
    machine = _table(found, "machine")
    major = MAJOR.fullmatch(str(machine.get("version")))
    gpu = machine.get("gpu")
    return [
        "## box",
        line("kit", declared_version(), "version"),
        line("distribution", pick(machine.get("os"), "distribution"), "distribution"),
        line("distribution major", int(major.group(1)) if major else OTHER, "number"),
        line("cores", pick(machine.get("cores"), "number"), "number"),
        line("memory gb", pick(machine.get("ram_gb"), "number"), "number"),
        line("free disk gb", pick(machine.get("disk_free_gb"), "number"), "number"),
        line("gpu", gpu != "none" if isinstance(gpu, str) else OTHER, "yes-no"),
        line("runtime", pick(machine.get("runtime"), "runtime"), "runtime"),
        line("wsl", pick(machine.get("wsl"), "yes-no"), "yes-no"),
    ]


def _seats(found: conf.Table) -> list[str]:
    lines = ["## seats"]
    for name, row in sorted(_table(found, "seats").items()):
        seat = row if conf.is_table(row) else {}
        lines += [
            "### seat",
            line("vendor", pick(name, "vendor"), "vendor"),
            line("family", pick(seat.get("family"), "family"), "family"),
            line("login", pick(seat.get("via"), "login"), "login"),
            line("cli version", pick(seat.get("version"), "version"), "version"),
            line("state", pick(seat.get("state"), "state"), "state"),
        ]
    return lines


def _limits() -> list[str]:
    used = _flat(_table(conf.load(), "limits"))
    overridden = _flat(_table(conf.mine(), "limits"))
    lines = [
        "## limits",
        *(line(key, pick(used.get(key), "number"), "number") for key in LIMITS),
    ]
    return lines + [
        line("overridden", pick(key, "limit"), "limit") for key in sorted(overridden)
    ]


def _moment(at: object) -> datetime | None:
    if not isinstance(at, str) or stops.ISO_Z_SHAPE.fullmatch(at) is None:
        return None
    try:
        return datetime.strptime(at, stops.ISO_Z).replace(tzinfo=UTC)
    except ValueError:
        return None


def _taken(records: list[dict[str, object]], at: int) -> object:
    """Seconds from the last take of the landing's spec and claim before it to the landing; `other` with none."""
    landed = records[at]
    takes = [
        r
        for r in records[:at]
        if r.get("kind") == "take"
        and (r.get("spec"), r.get("claim")) == (landed.get("spec"), landed.get("claim"))
    ]
    start = _moment(takes[-1].get("at")) if takes else None
    end = _moment(landed.get("at"))
    return (end - start).total_seconds() if start and end else OTHER


def _spec(number: int, landed: dict[str, object], seconds: object) -> list[str]:
    authors = landed.get("authors")
    writers: list[object] = list(authors) if isinstance(authors, list) else []  # pyright: ignore[reportUnknownArgumentType]
    waited = landed.get("waited")
    return [
        f"### spec {number}",
        line("seconds from take to landing", pick(seconds, "number"), "number"),
        line("rounds", pick(landed.get("rounds"), "number"), "number"),
        *(line("writer", pick(family, "family"), "family") for family in writers),
        line("reviewer", pick(landed.get("reviewer"), "family"), "family"),
        *(
            line(word(code, "wait"), pick(spent, "number"), "number")
            for code, spent in sorted(waited.items() if conf.is_table(waited) else [])
        ),
    ]


def _ledger(names: list[str]) -> list[str]:
    """The landings, numbered together in the order of their times, then the stops: from the ledgers alone."""
    landings: list[tuple[str, dict[str, object], object]] = []
    stops: list[tuple[str, dict[str, object]]] = []
    for name in names:
        records = feature.records(name)
        for at, record in enumerate(records):
            if record.get("kind") == "landed":
                landings.append((str(record.get("at")), record, _taken(records, at)))
            elif record.get("kind") == "stop":
                stops.append((str(record.get("at")), record))
    lines = ["## specs"]
    for number, (_, record, seconds) in enumerate(
        sorted(landings, key=lambda each: each[0]), start=1
    ):
        lines += _spec(number, record, seconds)
    lines.append("## stops")
    for _, record in sorted(stops, key=lambda each: each[0]):
        lines.append(
            line(
                f"{word(record.get('code'), 'stop')} at round",
                pick(record.get("round"), "number"),
                "number",
            )
        )
    return lines


def _doctor() -> list[str]:
    checks = doctor.checks(calls=False)
    return ["## doctor --no-calls"] + [
        line(word(code, "check"), "ok" if ok else "MISS", "result")
        for code, ok, _ in checks
    ]


def _projects(args: list[str]) -> list[str]:
    """The rule of `status` (spec 028): the one named, else every one; any other name, or two, refused."""
    every = project.projects() if conf.state_path().is_dir() else []
    if len(args) > 1 or any(name not in every for name in args):
        raise cli.Refused(
            f"report takes one project of {every} at most, got {' '.join(args)!r}"
        )
    return args or every


def main(args: list[str]) -> int:
    names = _projects(args)
    found = conf.found()
    lines = [
        FIRST_LINE,
        *_box(found),
        *_seats(found),
        *_limits(),
        *_ledger(names),
        *_doctor(),
    ]
    path = Path.cwd() / REPORT
    conf.write_atomic(path, "\n".join(lines) + "\n", mode=0o644)
    print(path)
    return 0
