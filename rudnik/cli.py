"""The `rudnik` command: `rudnik <verb> [args]` runs `rudnik.verbs.<verb>.main(args)`, else a plug-in's (spec 037)."""

import importlib
import os
import pkgutil
import sys
from collections.abc import Callable
from importlib.metadata import EntryPoint, entry_points
from types import ModuleType

from rudnik import verbs

EXIT_REFUSED = 2
# The entry-point groups a plug-in package registers in: verbs after the core's, ticks after the core's, judges
# before the model review (spec 89), holds and starts as a ready spec is taken (spec 97), and the one runner
# that runs the gate's check its own way (spec 103).
PLUGIN_VERBS = "rudnik.verbs"
PLUGIN_TICKS = "rudnik.ticks"
PLUGIN_JUDGES = "rudnik.judges"
PLUGIN_RUNNERS = "rudnik.runners"
PLUGIN_HOLDS = "rudnik.holds"
PLUGIN_STARTS = "rudnik.starts"

HELP_FLAGS = ("--help", "-h")
VerbMain = Callable[[list[str]], int]
# What plug-in code may raise as it loads or ticks: a `sys.exit` in it is its fault, one line, never the end of
# `rudnik`; a KeyboardInterrupt still stops it.
PLUGIN_FAULTS = (Exception, SystemExit)


class Refused(Exception):
    """A verb declines to go on; `rudnik` prints the reason on one line and exits 2."""


def verb_names() -> list[str]:
    """Every module on `rudnik.verbs.__path__`, by name: the one definition of a verb."""
    return sorted(info.name for info in pkgutil.iter_modules(verbs.__path__))


def is_core(verb: str) -> bool:
    return verb.replace("-", "_") in verb_names()


def load(verb: str) -> ModuleType:
    if not is_core(verb):
        raise Refused(f"no verb {verb!r}; `rudnik help` lists them")
    return importlib.import_module(f"{verbs.__name__}.{verb.replace('-', '_')}")


def package(entry: EntryPoint) -> str:
    """The plug-in package an entry point comes from: its distribution, or its module path when it has none."""
    return entry.dist.name if entry.dist is not None else entry.module


def _folder(entry: EntryPoint) -> str | None:
    return os.path.realpath(str(entry.dist.locate_file(""))) if entry.dist else None


def plugins(group: str) -> list[EntryPoint]:
    """The group's entry points in the order asked, (package, name), but those in a resolved folder RUDNIK_PLUGINS_SKIP names."""
    named = os.environ.get("RUDNIK_PLUGINS_SKIP", "").split(os.pathsep)
    skip = {os.path.realpath(folder) for folder in named if folder}
    asked = [entry for entry in entry_points(group=group) if _folder(entry) not in skip]
    return sorted(asked, key=lambda entry: (package(entry), entry.name))


def plugin_verbs() -> list[tuple[str, str, EntryPoint]]:
    """(verb, package, entry) of every plug-in verb no core verb shadows, sorted by verb then package."""
    found = (e for e in plugins(PLUGIN_VERBS) if not is_core(e.name))
    return sorted(((e.name, package(e), e) for e in found), key=lambda row: row[:2])


def _plugin_entry(verb: str) -> tuple[str, EntryPoint]:
    found = [(owner, entry) for name, owner, entry in plugin_verbs() if name == verb]
    if not found:
        raise Refused(f"no verb {verb!r}; `rudnik help` lists them")
    if len(found) > 1:
        owners = ", ".join(owner for owner, _ in found)
        raise Refused(
            f"verb {verb!r} is in more than one package: {owners}; uninstall one"
        )
    return found[0]


def _plugin_main(verb: str) -> VerbMain:
    owner, entry = _plugin_entry(verb)
    try:
        return entry.load().main
    except PLUGIN_FAULTS as err:
        raise Refused(f"verb {verb!r} from {owner}: {fault(err)}") from err


def _plugin_doc(entry: EntryPoint) -> str:
    try:  # help lists a broken plug-in with its error, never fails on it
        return first_doc_line(entry.load())
    except PLUGIN_FAULTS as err:
        return f"cannot load: {fault(err)}"


def fault(err: BaseException) -> str:
    """What plug-in code did wrong, on one line: a `sys.exit` in it says so, as its message is only a code."""
    if isinstance(err, SystemExit):
        return f"it exited ({err.code})"
    return str(err)


def first_doc_line(module: object) -> str:
    return ((module.__doc__ or "").strip().splitlines() or [""])[0]


def one_line(text: str) -> str:
    """Fold every run of whitespace, newlines included, to one space."""
    return " ".join(text.split())


def list_verbs() -> int:
    names = verb_names()
    plugins = plugin_verbs()
    width = max((len(name) for name in names + [row[0] for row in plugins]), default=0)
    for name in names:
        print(f"{name:<{width}}  {first_doc_line(load(name))}")
    for name, owner, entry in plugins:
        print(f"{name:<{width}}  {one_line(_plugin_doc(entry))}  ({owner})")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    args = ["version", *args[1:]] if args[:1] == ["--version"] else args
    if not args or args[0] in ("help", *HELP_FLAGS):
        return list_verbs()
    try:
        if args[1:2] and args[1] in HELP_FLAGS:  # a verb's help runs nothing of it
            entry = None if is_core(args[0]) else _plugin_entry(args[0])[1]
            print(_plugin_doc(entry) if entry else first_doc_line(load(args[0])))
            return 0
        run = load(args[0]).main if is_core(args[0]) else _plugin_main(args[0])
        return run(args[1:])
    except Refused as refused:
        print(f"rudnik: {one_line(str(refused))}", file=sys.stderr)
        return EXIT_REFUSED
