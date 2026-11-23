# A WSL box that runs no systemd is told the switch that turns it on

## What
WSL2 runs systemd only when `/etc/wsl.conf` says `systemd=true` under `[boot]`. Without it, `./install.sh --yes --join` stops
on a fix that does not apply: doctor's `linger` check asks loginctl (installed, but no logind runs) and says
`sudo loginctl enable-linger`, and `rudnik service install`, which refuses on the same line, never says what is wrong.
With this change, on a box whose found machine says `wsl = true` and where systemd is not running
(`/run/systemd/system` is absent, systemd's own `sd_booted` test), doctor's `linger` check misses with one fix, by WSL version:
- WSL2 (any kernel that does not end `-Microsoft`, e.g. `6.6.36.6-microsoft-standard-WSL2`): in /etc/wsl.conf (sudo) set
  `systemd=true` under its one `[boot]` section, adding `[boot]` if the file has none and changing a `systemd=false` there
  (never a second `[boot]` or a second key), run `wsl --shutdown` in Windows, open WSL again.
- WSL1 (the found machine's `kernel` ends `-Microsoft`, e.g. `4.4.0-22621-Microsoft`; WSL1 runs no systemd at all): in Windows
  run `wsl --set-version <distro> 2` (`wsl -l -v` names the distro), then the same switch.
Install refuses with that line, writes no unit and asks systemctl nothing. Once systemd runs, WSL is a Linux box as today.
The kit names the edit; it never writes /etc/wsl.conf itself (see Out of scope).

The rest of WSL needs nothing new: the machine is read from /proc/version (`wsl`, and `kernel` its third word, rudnik/detect.py),
the gate and builds get `/dev/dxg` and /usr/lib/wsl (rudnik/mounts.py), and the gpu plug-in's `wsl` need is taken by a WSL box.
What only a real WSL proves: that a fresh Ubuntu WSL2 has no /run/systemd/system before the switch and has it after `wsl --shutdown`.

In rudnik/verbs/doctor.py (the trial's diff on main, after `just fmt`):
```diff
diff --git rudnik/verbs/doctor.py rudnik/verbs/doctor.py
index bf047b6..84a87ee 100644
--- rudnik/verbs/doctor.py
+++ rudnik/verbs/doctor.py
@@ -63,6 +63,11 @@ SUBIDS_ROW = re.compile(r"([^:]+):(\d+):(\d+)", re.ASCII)
 NOT_ROOTLESS = "not a rootless podman box"
 MAC_VM = "podman runs in its machine's Linux VM on macOS: the VM holds the ids and cgroups (spec 277)"
 LINGER = "lingering is off, so the loop stops at logout: sudo loginctl enable-linger "
+# There while systemd runs the box (sd_booted's test); a WSL box without it is told its switch, WSL1 its move first (spec 284).
+SYSTEMD = Path("/run/systemd/system")
+SWITCH = "in /etc/wsl.conf (sudo) set systemd=true under its one [boot] section (add [boot] if it has none, change a systemd=false), run `wsl --shutdown` in Windows, then open WSL again"  # fmt: skip
+WSL_SYSTEMD = "this WSL runs no systemd: " + SWITCH
+WSL1 = "WSL1 cannot run systemd: in Windows run `wsl --set-version <distro> 2` (`wsl -l -v` names the distro), then " + SWITCH  # fmt: skip
 DELEGATE = (
     "sudo mkdir -p /etc/systemd/system/user@.service.d && printf '[Service]\\nDelegate=cpu cpuset io memory pids\\n'"
     " | sudo tee /etc/systemd/system/user@.service.d/delegate.conf >/dev/null && sudo systemctl daemon-reload, then log out and back in"
@@ -184,6 +189,11 @@ def user() -> str:
 
 def lingering() -> Proof:
     """Whether the user's loop outlives logout, never raising: `service install` refuses on this miss's line."""
+    machine = conf.found().get("machine")
+    if conf.is_table(machine) and machine.get("wsl") is True and not SYSTEMD.is_dir():
+        # WSL1's kernel ends -Microsoft, WSL2's -microsoft-standard-WSL2: only WSL2 can run systemd
+        kernel = str(machine.get("kernel", "")).lower()
+        return False, WSL1 if kernel.endswith("-microsoft") else WSL_SYSTEMD
     if shutil.which("loginctl") is None:
         return True, "no loginctl on PATH: no logind, nothing ends at logout"
     asked = ["loginctl", "show-user", user(), "--property=Linger", "--value"]
```

## Acceptance
- [x] A new tests/test_wsl.py holds one walk, `test_a_wsl_box_without_systemd_is_told_the_switch_that_turns_it_on`,
  exactly as below: doctor's `SYSTEMD` moved under the walk's tmp, found.toml saying wsl and its kernel, a fake systemctl
  and loginctl that keep each call; WSL2 gets the switch, WSL1 the move to WSL2 then the switch.
- [x] tests/test_wsl.py, tests/test_doctor.py, tests/test_service.py and tests/test_module_budget.py pass.
- [x] The line grant is spec 262's file: a new `tests/grants/284-a-wsl-box-without-systemd-is-told-its-switch.txt` reads exactly
  `rudnik +10 a WSL box without systemd is told its switch` and a newline (the trial grew rudnik/verbs/doctor.py by 10 after
  `just fmt`). tests/test_module_budget.py does not change.

The walk (tests/test_wsl.py), whole:
```python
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
```

## Inputs
- what: found.toml's machine (`wsl`, `kernel`), and whether systemd runs the box
- from: this box

## Files
- rudnik/verbs/doctor.py
- tests/test_wsl.py
- tests/grants/284-a-wsl-box-without-systemd-is-told-its-switch.txt

## Depends on
-

## Size
+10 under rudnik/, +104 in the new walk. Measured 23 Nov 2026 on main (bf41d024) with the diff and walk above, after `just fmt`:
tests/test_wsl.py, tests/test_doctor.py, tests/test_service.py and tests/test_module_budget.py pass (13 tests). The diff only grows: a fix nobody named.

## Out of scope
- Turning systemd on or converting WSL1: it needs sudo and a restart of WSL (or `wsl --set-version`) from Windows; the kit names it, the user runs it. The kit never edits /etc/wsl.conf, so a file with other sections or a `systemd=false` is the user's to change in place, as the line says.
- Telling WSL1 from WSL2 in rudnik/detect.py: doctor reads it from the found `kernel` that detect already writes.
- `rudnik run` in a terminal on a WSL box without systemd: it works as on any box; only the service needs systemd.
