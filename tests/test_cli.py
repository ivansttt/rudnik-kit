"""The `rudnik` command: one file a verb under `rudnik.verbs`, found by name, listed by docstring."""

import importlib
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# rudnik/cli.py's length on main before spec 155, which lets it grow by twelve lines at most.
CLI_LINES_BEFORE_155 = 134
# A spec number a stranger reading `rudnik help` cannot look up.
SPEC_NUMBER = re.compile(r"\bspecs?\s+\d+", re.IGNORECASE)

HELLO = '''"""Say hello to whoever is named."""


def main(args: list[str]) -> int:
    print("hello", *args)
    return 0
'''

GRUMPY = '''"""Refuse whatever is asked."""

from rudnik import cli


def main(args: list[str]) -> int:
    raise cli.Refused("why")
'''


def test_rudnik_lists_its_verbs_runs_one_and_refuses_an_unknown_one(
    tmp_path, capsys, monkeypatch
):
    cli = importlib.import_module("rudnik.cli")
    verbs = importlib.import_module("rudnik.verbs")
    version_verb = importlib.import_module("rudnik.verbs.version")

    # `rudnik version` prints what pyproject.toml declares.
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"][
        "version"
    ]
    assert cli.main(["version"]) == 0
    assert declared in capsys.readouterr().out.split()

    # The licence names the owner's personal account.
    assert "Copyright (c) 2026 ivansttt" in (ROOT / "LICENSE").read_text().splitlines()

    # A verb is one new file: drop it on the package's path, with no other edit.
    (tmp_path / "hello.py").write_text(HELLO)
    (tmp_path / "grumpy.py").write_text(GRUMPY)
    monkeypatch.setattr(verbs, "__path__", [*verbs.__path__, str(tmp_path)])
    for name in ("rudnik.verbs.hello", "rudnik.verbs.grumpy"):
        monkeypatch.delitem(sys.modules, name, raising=False)

    # `rudnik` alone lists every verb with the first line of its docstring.
    assert cli.main([]) == 0
    listed = capsys.readouterr().out.splitlines()
    first_line = version_verb.__doc__.strip().splitlines()[0]
    assert any(line.startswith("version") and first_line in line for line in listed), (
        listed
    )
    assert any(
        line.startswith("hello") and "Say hello to whoever is named." in line
        for line in listed
    ), listed

    # `--help` and `-h` are `help`; `--version` is `version` (spec 155).
    for flag in ("--help", "-h"):
        assert cli.main([flag]) == 0, flag
        assert capsys.readouterr().out.splitlines() == listed, flag
    assert cli.main(["--version"]) == 0
    assert declared in capsys.readouterr().out.split()

    # `rudnik <verb> --help` prints the verb's first doc line and runs nothing: not `hello`, which running it prints.
    assert cli.main(["hello", "--help"]) == 0
    shown = capsys.readouterr()
    assert shown.out.splitlines() == ["Say hello to whoever is named."], shown
    assert shown.err == "", shown
    assert cli.main(["grumpy", "-h"]) == 0
    assert capsys.readouterr().err == ""

    # Every core verb's first doc line is one whole sentence that names no spec.
    for name in cli.verb_names():
        line = cli.first_doc_line(cli.load(name))
        assert line.endswith(".") and not SPEC_NUMBER.search(line), (name, line)
    cli_lines = len((ROOT / "rudnik" / "cli.py").read_text().splitlines())
    assert cli_lines <= CLI_LINES_BEFORE_155 + 12, (
        f"rudnik/cli.py is {cli_lines} lines; spec 155 lets it grow from {CLI_LINES_BEFORE_155} by twelve at most"
    )

    # The new file runs as a verb.
    assert cli.main(["hello"]) == 0
    assert capsys.readouterr().out.strip() == "hello"

    # An unknown verb exits 2 with one line on stderr.
    assert cli.main(["nope"]) == 2
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith("rudnik: "), err

    # A verb that refuses exits 2 with its reason, and nothing else on stderr.
    assert cli.main(["grumpy"]) == 2
    assert capsys.readouterr().err.splitlines() == ["rudnik: why"]
