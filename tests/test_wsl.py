"""A WSL box that runs no systemd is told the switch that turns it on, by doctor and by `rudnik service install` (spec 284).

The walk runs under the kit's home (tests/test_seats.py's `enter_home`), with found.toml saying wsl and its kernel,
doctor's SYSTEMD folder moved under the walk's tmp, and a fake systemctl and loginctl on PATH that keep each call."""

import importlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from rudnik import cli, conf
from rudnik.verbs import doctor

walk = importlib.import_module("test_seats")

# The fakes: each call one json line in calls.jsonl; systemctl answers, and loginctl says lingering is off.
FAKE = """#!{python}
import json, sys
with open({calls!r}, "a") as calls:
    calls.write(json.dumps(sys.argv) + "\\n")
print("no")
"""

WSL2 = "6.6.36.6-microsoft-standard-WSL2"
WSL1 = "4.4.0-22621-Microsoft"


def test_a_wsl_box_without_systemd_is_told_the_switch_that_turns_it_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    env = walk.enter_home(tmp, monkeypatch)
    calls = tmp / "calls.jsonl"
    for name in ("systemctl", "loginctl"):
        fake = tmp / "bin" / name
        _ = fake.write_text(
            FAKE.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
        )
        fake.chmod(0o755)
    systemd = tmp / "run-systemd-system"
    monkeypatch.setattr(doctor, "SYSTEMD", systemd)
    conf.config_path().mkdir(parents=True, exist_ok=True)
    unit = Path(env["HOME"]) / ".config" / "systemd" / "user" / "rudnik.service"

    def machine(wsl: bool, kernel: str = WSL2) -> None:
        _ = conf.found_path().write_text(
            f'[machine]\nwsl = {str(wsl).lower()}\nkernel = "{kernel}"\n',
            encoding="utf-8",
        )

    def called() -> list[list[str]]:
        return (
            [
                json.loads(line)[1:]
                for line in calls.read_text(encoding="utf-8").splitlines()
            ]
            if calls.exists()
            else []
        )

    # WSL2 without systemd: doctor's linger check misses with the switch, set under the one [boot], and asks loginctl nothing.
    machine(wsl=True)
    assert doctor.lingering() == (False, doctor.WSL_SYSTEMD)
    for word in (
        "/etc/wsl.conf",
        "[boot]",
        "systemd=true",
        "systemd=false",
        "wsl --shutdown",
    ):
        assert word in doctor.WSL_SYSTEMD, word
    assert called() == []

    # `rudnik service install` refuses with the same line, writes no unit and asks systemctl nothing.
    _ = capsys.readouterr()
    assert cli.main(["service", "install"]) == cli.EXIT_REFUSED
    said = capsys.readouterr()
    assert doctor.WSL_SYSTEMD in said.out + said.err, said
    assert not unit.exists() and called() == []

    # WSL1, which cannot run systemd, is told to move to WSL2 first, then the same switch.
    machine(wsl=True, kernel=WSL1)
    assert doctor.lingering() == (False, doctor.WSL1)
    assert "wsl --set-version" in doctor.WSL1 and doctor.WSL1.endswith(doctor.SWITCH)
    assert called() == []

    # Once systemd runs it, WSL is a Linux box: loginctl is asked, and its answer names loginctl's own fix.
    machine(wsl=True)
    systemd.mkdir()
    assert doctor.lingering() == (False, doctor.LINGER + doctor.user())
    assert called() and called()[-1][:2] == ["show-user", doctor.user()]

    # A box that is not WSL, without systemd, is asked loginctl as before.
    systemd.rmdir()
    machine(wsl=False, kernel="6.12.1-arch1-1")
    before = len(called())
    assert doctor.lingering() == (False, doctor.LINGER + doctor.user())
    assert len(called()) == before + 1
