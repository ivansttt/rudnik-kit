"""The reviewer's cases for conf: every value tomllib reads prints back, and every broken file names its line."""

import importlib
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

EVERY_TOML_VALUE = """\
born = 1979-05-27
at = 1979-05-27T07:32:00.5-07:00
local = 1979-05-27T07:32:00
wake = 07:32:00
point = {x = 1, "y z" = [2, {w = 3}]}

[[workers]]
name = "one"
when = 2026-11-13

[[workers]]
name = "two"
tags = []
"""


@pytest.fixture
def conf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    env = importlib.import_module("kit").home(tmp_path)
    for name in ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    return importlib.import_module("rudnik.conf")


def test_config_prints_dates_and_arrays_of_tables_it_read(
    conf: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = importlib.import_module("rudnik.cli")
    (conf.config_dir() / "config.toml").write_text(EVERY_TOML_VALUE, encoding="utf-8")
    expected = tomllib.loads(EVERY_TOML_VALUE)
    assert tomllib.loads(conf.dump(expected)) == expected

    capsys.readouterr()
    assert cli.main(["config"]) == 0
    printed = capsys.readouterr().out.splitlines()
    effective = "\n".join(printed[2:-1])
    assert tomllib.loads(effective) == expected
    assert printed[-1] == 'yours: born, at, local, wake, point.x, point."y z", workers'


@pytest.mark.parametrize(
    ("content", "line"),
    [
        (b"a =", 1),
        (b"a = 1\nb =\n", 2),
        (b"[limits\nslots = \n", 1),
        (b'a = 1\nb = "\xff"\n', 2),
        ('a = """x\u2028y\u2029z\x85w\x0bv\x0cu'.encode(), 1),
        ('a = 1\nb = "x\u2028y'.encode(), 2),
        (b'a = """x\n', 2),
    ],
)
def test_a_broken_config_names_the_file_and_the_line(
    conf: ModuleType, capsys: pytest.CaptureFixture[str], content: bytes, line: int
) -> None:
    cli = importlib.import_module("rudnik.cli")
    config_toml = conf.config_dir() / "config.toml"
    config_toml.write_bytes(content)
    capsys.readouterr()
    assert cli.main(["config"]) == cli.EXIT_REFUSED
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1, err
    assert f"{config_toml}: line {line}:" in err[0], err
