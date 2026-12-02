# 335 — rudnik service keeps the local seat's ollama running

## What
A box can review with its own model server, the seat `local` (spec 249): `rudnik init` finds an ollama at
127.0.0.1:11434 and writes `[seats.local]`. `rudnik service install` (rudnik/verbs/service.py) keeps the loop and the
board running past logout and reboot, but not the server. After a reboot, or after an ollama started by hand in a
terminal ends, the seat answers `connection refused` and is paused as throttled, so reviews move to another family or
wait until someone starts ollama again.

After this spec, `UNITS` gains `"ollama": ("rudnik-ollama.service", "the model server the local seat reviews with")`,
and `_install` writes and enables that unit when the new `_ollama()` returns its text. `_ollama()` reads the local row
from `seats.table()` and takes its `local.endpoint`. It returns "" (no unit) unless all three hold: the row names a
model, the url's host is `127.0.0.1` or `localhost` (a server on another box is not this box's to run), and `ollama` is
on PATH. A url `urllib.parse` cannot read (`http://[localhost:11434/v1`, which `local.endpoint` accepts) raises
ValueError there; `_ollama()` catches it and returns "", so install still writes the loop's unit and never crashes. The unit:
- `Environment="OLLAMA_HOST=<host>:<port>"` from the url (the host alone when the url names no port), so ollama serves
  where the seat asks;
- `ExecStart=/bin/sh -c 'while "$$0" list >/dev/null 2>&1; do sleep 10; done; exec "$$0" serve' "<ollama's absolute path>"`:
  while another server answers at that host (`ollama list` exits 0: one a terminal started, or the distribution's own
  system unit), the unit waits; once it stops answering, the unit serves in its place. So an ollama started in a terminal
  that answers at install time, and later ends, is replaced within ten seconds. No second server is started against a busy port.
- `Restart=always`, `RestartSec=10`, `WantedBy=default.target`.
The path is checked by `_one_line` and quoted by `QUOTING`, as the loop's ExecStart is.

A repeat install reconciles the unit with the seat. It reads the unit file already there before writing. If `_ollama()` now
returns "" (the seat moved to another box, ollama left PATH, the url became unreadable), install sends
`--user disable --now rudnik-ollama.service` and deletes the file before `daemon-reload`. If the text changed (a new
port, a new path), install sends `--user restart rudnik-ollama.service` after the enables, because `enable --now` leaves
a running server on the old port. An unchanged unit is not restarted, so a review in flight is never cut.
`_remove` already walks every `UNITS` entry whose file is there, so it disables and deletes the unit. macOS's launchd
agents are unchanged.

The change adds 38 lines under rudnik/, granted by
`tests/grants/335-rudnik-service-keeps-the-local-seats-ollama-running.txt`.

The change is exactly the diff below. It was tried on rudnik-core 0fd966d0: tests/test_service.py fails at the base with
`FileNotFoundError: ... rudnik-ollama.service` and passes with the change, the suites below pass, ruff check and
format are clean, and `tools/privacy.py` is clean on the files the diff touches.

## Acceptance
- [x] tests/test_service.py's `test_the_service_is_a_user_unit_that_never_cuts_a_running_step` passes with its new
  checks.
  - The first install, with no local seat, writes no `rudnik-ollama.service`.
  - With a fake `ollama` in the kit's bin and `[seats.local]` naming `http://models.example:11434/v1`, the install with the
    update plug-in writes no ollama unit.
  - With `[seats.local]` naming `http://127.0.0.1:11999/v1` and `model = "kit-small:1b"`, install writes the unit. Its
    environment is exactly `OLLAMA_HOST=127.0.0.1:11999`, its Restart is `always`, systemctl gets
    `--user enable --now rudnik-ollama.service`, and no restart is sent.
  - Its ExecStart, run as systemd runs it, keeps waiting (still running after two seconds, no `serve`) while the fake
    `ollama list` succeeds. Once that fails, it runs `<fake ollama> serve` with that OLLAMA_HOST and exits 0.
  - With the seat moved to `127.0.0.1:11998`, install rewrites the unit with that host and sends
    `--user restart rudnik-ollama.service`.
  - With the url `http://[localhost:11434/v1`, install exits 0, enables the loop's unit, and sends
    `--user disable --now rudnik-ollama.service`; the unit file is gone. With `http://localhost:11998/v1`, install
    writes the unit again with `OLLAMA_HOST=localhost:11998`.
  - `rudnik service remove` sends `--user disable --now rudnik-ollama.service` and deletes the unit.
  It fails at the base.
- [x] tests/test_service_mac.py, test_readme.py, test_module_budget.py, test_privacy*.py and test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: tests/test_service.py's walk (fake systemctl and loginctl, the kit's home), with a fake `ollama` script in the
  kit's bin: `serve` writes its OLLAMA_HOST to a file; any other verb exits 0 only while a marker file exists.

## Files
- rudnik/verbs/service.py
- tests/test_service.py
- tests/grants/335-rudnik-service-keeps-the-local-seats-ollama-running.txt

## Depends on
-

## Out of scope
- ollama on macOS (a launchd agent), and installing ollama or pulling a model.
- The server's tuning (parallel slots, context length, keep-alive, model folder): ollama's own defaults hold, and the
  user sets more in a drop-in.
- A url with no port (`http://localhost/v1`): the unit's OLLAMA_HOST is then `localhost`, so ollama serves on its own
  default port, which may not be the url's.
- A unit whose server is the distribution's for good: it waits for as long as that one answers, asking `ollama list` every ten seconds.
- `rudnik service status` reporting the ollama unit; `rudnik doctor` naming a stopped server.

## Exactly
```diff
diff --git a/rudnik/verbs/service.py b/rudnik/verbs/service.py
index b3a3f1e..3abfac2 100644
--- a/rudnik/verbs/service.py
+++ b/rudnik/verbs/service.py
@@ -1,4 +1,4 @@
-"""Keep `rudnik run` (and `rudnik board` as rudnik-board.service, when installed) going as user services past logout and reboot: `rudnik service install | remove | status`."""
+"""Keep `rudnik run` (and `rudnik board` as rudnik-board.service, when installed, and the local seat's ollama) going as user services past logout and reboot: `rudnik service install | remove | status`."""
 
 import os
 import platform
@@ -6,19 +6,22 @@ import plistlib
 import shutil
 import subprocess
 import sys
+import urllib.parse
 from collections.abc import Iterator
 from contextlib import contextmanager
 from pathlib import Path
 
-from rudnik import cli, conf
+from rudnik import cli, conf, local, seats
 from rudnik.verbs import doctor
 
 UNIT = "rudnik.service"
 BACK = "rudnik-back.service"  # with the update plug-in: its put-back, when the loop cannot start (spec 275)
+OLLAMA = "rudnik-ollama.service"  # with [seats.local] on this box: its model server (spec 335)
 UNITS = {
     "run": (UNIT, "the loop that moves every project's features a step a tick"),
     "board": ("rudnik-board.service", "the board page on 127.0.0.1"),
     "update": (BACK, "the last kit back when a new one cannot start"),
+    "ollama": (OLLAMA, "the model server the local seat reviews with"),
 }
 # launchd's labels on macOS (spec 289), and launchctl's exits for a service not loaded ("No such process", "Could not find
 # service").
@@ -53,15 +56,27 @@ def _install() -> int:
     variables = _service_variables()
     rudnik = _rudnik()
     verbs = ["run", *sorted({v for v, _, _ in cli.plugin_verbs() if v in UNITS})]
+    ollama, served = _ollama(), _unit_path(OLLAMA)
+    verbs += ["ollama"] if ollama else []
+    was = served.read_text(encoding="utf-8") if served.exists() else ""
+    # The seat moved off this box, or ollama off PATH: the unit there goes (spec 335).
+    if was and not ollama:
+        _ = _systemctl("disable", "--now", OLLAMA)
+        served.unlink()
+        print(f"removed {served}")
     for verb in verbs:
         path = _unit_path(UNITS[verb][0])
         path.parent.mkdir(parents=True, exist_ok=True)
         text = _unit(rudnik, verb, variables, back="update" in verbs)
-        _ = path.write_text(text if verb != "update" else _back(), encoding="utf-8")
+        text = ollama if verb == "ollama" else _back() if verb == "update" else text
+        _ = path.write_text(text, encoding="utf-8")
     _ = _systemctl("daemon-reload")
     for unit in (UNITS[verb][0] for verb in verbs if verb != "update"):
         _ = _systemctl("enable", "--now", unit)
         print(f"installed {_unit_path(unit)}; it runs as {unit}")
+    # enable --now leaves a running server where the old unit said.
+    if was and ollama and was != ollama:
+        _ = _systemctl("restart", OLLAMA)
     return _proved(variables)
 
 
@@ -249,6 +264,29 @@ def _back() -> str:
     )
 
 
+def _ollama() -> str:
+    """rudnik-ollama.service (spec 335) when [seats.local] names a model on a url of this box and ollama is on PATH: it
+    waits while another server answers where the url points (`ollama list` exits 0), then serves there; "" else."""
+    row = seats.table().get(local.NAME)
+    url, model = local.endpoint(row) if conf.is_table(row) else ("", "")
+    found = shutil.which("ollama")
+    try:
+        where = urllib.parse.urlsplit(url)
+        host = f"{where.hostname}:{where.port}" if where.port else where.hostname
+    except ValueError:  # a url Python cannot read (`http://[localhost:11434/v1`): no unit, as for a server elsewhere
+        return ""
+    if not model or where.hostname not in ("127.0.0.1", "localhost") or not found:
+        return ""
+    binary = _one_line("ollama's path", str(Path(found).absolute()))
+    quoted = f'"{binary.translate(QUOTING)}"'
+    wait = 'while "$$0" list >/dev/null 2>&1; do sleep 10; done; exec "$$0" serve'
+    return (
+        f"[Unit]\nDescription=rudnik: {UNITS['ollama'][1]}\n\n[Service]\n"
+        f"Environment=\"OLLAMA_HOST={host}\"\nExecStart=/bin/sh -c '{wait}' {quoted}\n"
+        "Restart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n"
+    )
+
+
 def _push_as_service(variables: dict[str, str]) -> str:
     """Doctor's push proof (spec 031) with the service's environment: the login names and the copied variables."""
     login = {name: os.environ[name] for name in LOGIN if name in os.environ}
diff --git a/tests/grants/335-rudnik-service-keeps-the-local-seats-ollama-running.txt b/tests/grants/335-rudnik-service-keeps-the-local-seats-ollama-running.txt
new file mode 100644
index 0000000..e8254dc
--- /dev/null
+++ b/tests/grants/335-rudnik-service-keeps-the-local-seats-ollama-running.txt
@@ -0,0 +1 @@
+rudnik +38 rudnik service keeps the local seat ollama running
diff --git a/tests/test_service.py b/tests/test_service.py
index 746ab76..120ea40 100644
--- a/tests/test_service.py
+++ b/tests/test_service.py
@@ -44,6 +44,7 @@ TOOLS = {
 UNIT = "rudnik.service"
 BOARD_UNIT = "rudnik-board.service"
 BACK_UNIT = "rudnik-back.service"
+OLLAMA_UNIT = "rudnik-ollama.service"
 VENDOR_KEY = "kit-service-anthropic-key"
 TOKEN = "kit-service-github-token"
 NO_BUS = "Failed to connect to bus: No medium found"
@@ -295,6 +296,8 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
     # No board plug-in installed: no board unit, and systemctl never hears of one (spec 224).
     assert not board_path.exists(), board_path.read_text(encoding="utf-8")
     assert not any(BOARD_UNIT in argv for argv in calls), calls
+    # No local seat: no ollama unit (spec 335).
+    assert not unit_path.with_name(OLLAMA_UNIT).exists()
 
     pushes = [line for line in lines if line.startswith("push (as the service):")]
     assert len(pushes) == 1, said
@@ -350,6 +353,16 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
         unit_path.read_text(encoding="utf-8"), "OnFailure"
     )
 
+    # The local seat on another box's server and ollama on PATH (spec 335): no ollama unit here.
+    ollama_path = unit_path.with_name(OLLAMA_UNIT)
+    up, served = tmp / "up", tmp / "served"
+    fake = f'#!/bin/sh\nif [ "$1" = serve ]; then echo "$OLLAMA_HOST" > {served}; else test -e {up}; fi\n'
+    ollama = _script(tmp / "bin" / "ollama", fake)
+    seat = '[seats.local]\nurl = "http://{}/v1"\nmodel = "kit-small:1b"\n'
+    config = Path(installer["RUDNIK_CONFIG"]) / "config.toml"
+    config.parent.mkdir(parents=True, exist_ok=True)
+    _ = config.write_text(seat.format("models.example:11434"), encoding="utf-8")
+
     # The update plug-in installed too (spec 275): rudnik-back.service beside the loop's unit, written but never enabled or
     # started, and the loop's unit names it as its OnFailure with a start limit of five starts a minute.
     assert kit.plugin("update", site, monkeypatch) == "rudnik_update"
@@ -393,6 +406,56 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
     assert marker.read_text(encoding="utf-8") == "ran\n"
     posts = [words(value)[1:] for value in _settings(back_unit, "ExecStartPost")]
     assert posts == [["--user", "reset-failed", UNIT], ["--user", "start", UNIT]], posts
+    assert not ollama_path.exists(), ollama_path.read_text(encoding="utf-8")
+
+    # The local seat on this box: install writes and starts ollama's unit, which waits while another server answers where
+    # the seat's url points (`ollama list` exits 0: a terminal's, or the distribution's), then serves there.
+    _ = config.write_text(seat.format("127.0.0.1:11999"), encoding="utf-8")
+    before = len(_calls(systemctl))
+    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
+    assert code == 0, said
+    unit = ollama_path.read_text(encoding="utf-8")
+    assert _environment(unit) == {"OLLAMA_HOST": "127.0.0.1:11999"}, unit
+    assert _settings(unit, "Restart") == ["always"], unit
+    later = [call["argv"] for call in _calls(systemctl)][before:]
+    assert ["--user", "enable", "--now", OLLAMA_UNIT] in later, later
+    assert not any("restart" in argv for argv in later), later
+    (start,) = [words(value) for value in _settings(unit, "ExecStart")]
+    assert start[-1] == str(ollama), start
+    host = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11999"}
+    up.touch()
+    with pytest.raises(subprocess.TimeoutExpired):
+        _ = subprocess.run(start, env=host, check=False, timeout=2)
+    assert not served.exists()
+    up.unlink()
+    assert subprocess.run(start, env=host, check=False, timeout=30).returncode == 0
+    assert served.read_text(encoding="utf-8") == "127.0.0.1:11999\n"
+
+    # The seat's port changed: the rewritten unit is restarted, so the server moves with it.
+    _ = config.write_text(seat.format("127.0.0.1:11998"), encoding="utf-8")
+    before = len(_calls(systemctl))
+    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
+    assert code == 0, said
+    unit = ollama_path.read_text(encoding="utf-8")
+    assert _environment(unit) == {"OLLAMA_HOST": "127.0.0.1:11998"}, unit
+    later = [call["argv"] for call in _calls(systemctl)][before:]
+    assert ["--user", "restart", OLLAMA_UNIT] in later, later
+
+    # A url Python cannot read writes no ollama unit and still installs the loop; the unit there goes, stopped and disabled.
+    _ = config.write_text(seat.format("[localhost:11434"), encoding="utf-8")
+    before = len(_calls(systemctl))
+    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
+    assert code == 0, said
+    later = [call["argv"] for call in _calls(systemctl)][before:]
+    assert ["--user", "disable", "--now", OLLAMA_UNIT] in later, later
+    assert ["--user", "enable", "--now", UNIT] in later, later
+    assert not ollama_path.exists(), said
+    _ = config.write_text(seat.format("localhost:11998"), encoding="utf-8")
+    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
+    assert code == 0, said
+    assert _environment(ollama_path.read_text(encoding="utf-8")) == {
+        "OLLAMA_HOST": "localhost:11998"
+    }
 
     # remove: every unit stopped, disabled and gone; the put-back unit, never enabled, is only deleted.
     before = len(_calls(systemctl))
@@ -405,6 +468,8 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
     assert not any(BACK_UNIT in argv for argv in later), later
     assert not unit_path.exists() and not board_path.exists(), said
     assert not back_path.exists(), said
+    assert ["--user", "disable", "--now", OLLAMA_UNIT] in later, later
+    assert not ollama_path.exists(), said
 
     # Lingering off (spec 193): install is refused with the one fix, before it writes the unit, reloads or enables.
     (loginctl / "lingering").unlink()
```
