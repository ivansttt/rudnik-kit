"""A plug-in package extends Rudnik with no change to the core (spec 037): its `rudnik.verbs` entry points are verbs
after the core's, and its `rudnik.ticks` entry points run after the core's ticks, once per project per tick.

The packages are real distributions on the path, a module and a `<name>-0.1.dist-info` each, found by
importlib.metadata as an installed one is; nothing in the core names them."""

import ast
import importlib
import json
import pkgutil
import re
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

from rudnik import cli, loop, ticks
from rudnik.verbs import status as core_status

HELLO = "rudnik-hello"
GREETER = "rudnik-greeter"
HELLO_EXIT = 7
PROJECTS = ("alpha", "beta")
BROKEN = "the greeter tick broke"
# The kit's own plug-in packages whose first doc line `rudnik help` prints (spec 155).
KIT_PLUGINS = ("alerts", "board", "lock", "night", "update")

HELLO_MODULE = '''"""Say hello from a plug-in."""

import json
from pathlib import Path

CALLS = Path({calls!r})


def _note(*row):
    with CALLS.open("a", encoding="utf-8") as out:
        out.write(json.dumps(list(row)) + "\\n")


def main(args):
    _note("hello", args)
    return {exit}


class _Verb:
    def __init__(self, name, doc):
        self.name = name
        self.__doc__ = doc

    def main(self, args):
        _note(self.name, args)
        return 5


status = _Verb("status", "A plug-in status that must never run.")
greet = _Verb("greet", "Greet from the first package.")


def tick(project_name):
    _note("tick", project_name)
'''

GREETER_MODULE = '''"""Greet from the second package."""


def main(args):
    return 6


def tick(project_name):
    raise RuntimeError({broken!r})
'''


def _calls(path: Path) -> list[list[object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_a_plug_in_package_adds_a_verb_and_a_tick_with_no_change_to_the_core(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = tmp_path / "calls.jsonl"
    site = tmp_path / "site"
    site.mkdir()
    kit.package(
        site,
        HELLO,
        HELLO_MODULE.format(calls=str(calls), exit=HELLO_EXIT),
        {
            "rudnik.verbs": [
                "hello = rudnik_hello_plugin",
                "status = rudnik_hello_plugin:status",
                "greet = rudnik_hello_plugin:greet",
            ],
            "rudnik.ticks": ["count = rudnik_hello_plugin"],
        },
    )
    kit.package(
        site,
        GREETER,
        GREETER_MODULE.format(broken=BROKEN),
        {
            "rudnik.verbs": ["greet = rudnik_greeter_plugin"],
            "rudnik.ticks": ["fail = rudnik_greeter_plugin"],
        },
    )
    for module in ("rudnik_hello_plugin", "rudnik_greeter_plugin"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))

    # `rudnik hello` runs the plug-in's main with the words after the verb; its return value is the exit code.
    assert cli.main(["hello", "a", "b c"]) == HELLO_EXIT, capsys.readouterr().err
    assert _calls(calls) == [["hello", ["a", "b c"]]]

    # `rudnik help`: every core verb, then the plug-in verbs with their package; the plug-in's `status` is not listed.
    _ = capsys.readouterr()
    assert cli.main(["help"]) == 0
    listed = capsys.readouterr().out.splitlines()
    core = cli.verb_names()
    core_rows = [
        index
        for index, line in enumerate(listed)
        if line.split() and line.split()[0] in core
    ]
    hello_rows = [
        index for index, line in enumerate(listed) if line.split()[:1] == ["hello"]
    ]
    assert len(hello_rows) == 1, listed
    hello_line = listed[hello_rows[0]]
    assert "Say hello from a plug-in." in hello_line, hello_line
    assert hello_line.rstrip().endswith(f"({HELLO})"), hello_line
    assert core_rows and hello_rows[0] > max(core_rows), listed
    assert [line for line in listed if line.split()[:1] == ["status"]] == [
        listed[core_rows[core.index("status")]]
    ], listed
    assert not any(
        line.split()[:1] == ["status"] and f"({HELLO})" in line for line in listed
    ), listed

    # A plug-in verb named `status` never replaces the core's.
    core_ran: list[list[str]] = []

    def core_main(args: list[str]) -> int:
        core_ran.append(args)
        return 0

    monkeypatch.setattr(core_status, "main", core_main)
    assert cli.main(["status", "x"]) == 0, capsys.readouterr().err
    assert core_ran == [["x"]]
    assert _calls(calls) == [["hello", ["a", "b c"]]]

    # Two packages register `greet`: neither runs, one stderr line names both, exit 2.
    _ = capsys.readouterr()
    assert cli.main(["greet"]) == cli.EXIT_REFUSED
    err = capsys.readouterr().err.splitlines()
    assert err == [
        f"rudnik: verb 'greet' is in more than one package: {GREETER}, {HELLO}; uninstall one"
    ], err
    assert _calls(calls) == [["hello", ["a", "b c"]]]

    # `rudnik <verb> --help` prints a plug-in verb's first doc line and runs nothing (spec 155) ...
    assert cli.main(["hello", "--help"]) == 0
    shown = capsys.readouterr()
    assert shown.out.splitlines() == ["Say hello from a plug-in."], shown
    assert _calls(calls) == [["hello", ["a", "b c"]]]
    # ... and refuses `greet`, in two packages, with the line dispatch prints: neither package's `greet` runs.
    assert cli.main(["greet", "--help"]) == cli.EXIT_REFUSED
    shown = capsys.readouterr()
    assert shown.err.splitlines() == err, shown
    assert shown.out == "", shown
    assert _calls(calls) == [["hello", ["a", "b c"]]]

    # The kit's own plug-ins: each first doc line is one whole sentence that names no spec.
    for name in KIT_PLUGINS:
        source = HERE.parent / "plugins" / name / f"rudnik_{name}" / "__init__.py"
        doc = ast.get_docstring(ast.parse(source.read_text(encoding="utf-8")))
        line = doc.splitlines()[0] if doc else ""
        assert line.endswith(".") and not re.search(
            r"\bspecs?\s+\d+", line, re.IGNORECASE
        ), (
            name,
            line,
        )

    # One `run --once` over two projects: the core's ticks run, then each plug-in tick once per project; a tick
    # that raises is one stderr line naming its package and entry, and the tick goes on.
    for name in PROJECTS:
        (tmp_path / "state" / name / "main" / ".git").mkdir(parents=True)
    ran: list[tuple[str, str]] = []
    monkeypatch.setattr(loop, "_move", lambda name: ran.append(("move", name)))

    def core_tick(core: str) -> Callable[[str], None]:
        def tick(name: str) -> None:
            # The core's ticks come first: no plug-in has ticked this project yet.
            assert ["tick", name] not in _calls(calls), (core, name)
            ran.append((core, name))

        return tick

    for info in pkgutil.iter_modules(ticks.__path__):
        module = importlib.import_module(f"{ticks.__name__}.{info.name}")
        monkeypatch.setattr(module, "tick", core_tick(info.name))
    core_ticks = sorted(info.name for info in pkgutil.iter_modules(ticks.__path__))
    assert core_ticks, "the core has ticks"

    assert cli.main(["run", "--once"]) == 0
    err = capsys.readouterr().err.splitlines()
    assert [row for row in _calls(calls) if row[0] == "tick"] == [
        ["tick", name] for name in PROJECTS
    ]
    assert err == [
        f"rudnik: {name}: tick {GREETER} fail: {BROKEN}" for name in PROJECTS
    ], err
    for name in PROJECTS:
        assert ("move", name) in ran, ran
        assert sorted(
            core for core, each in ran if each == name and core != "move"
        ) == (core_ticks), ran
