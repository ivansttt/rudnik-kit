# `rudnik service install` keeps the board running beside the loop, when the board plug-in is installed

## What
21 Nov 2026: an audit of the board against the fleet it was cut from found nothing keeps `rudnik board` running. The loop runs
as the user unit `rudnik.service` (spec 039, rudnik/verbs/service.py), but the board page dies with the terminal that started
it, so the page is gone after a logout or a reboot. The board should run as a second user unit, written and removed by the same
verb, from the same unit text.

The change is in rudnik/verbs/service.py alone, and it fits in the rudnik/ budget main has left (12 lines). It does not raise
`RUDNIK_LINES_BEFORE_143`. Spec 219 raises that bound, and tests/test_sandbox.py pins the bound's value until spec 220 lands.

- `UNIT = "rudnik.service"` stays as it is. Directly under it: `UNITS = {"run": (UNIT, "the loop that moves every project's
  features a step a tick"), "board": ("rudnik-board.service", "the board page on 127.0.0.1")}`, verb to (unit name, description).
  The `run` entry stays on one line, so ruff format keeps the dict at 4 lines.
- `_unit(rudnik, variables)` becomes `_unit(rudnik, verb, variables)`. The unit text is the same, except
  `Description=rudnik: <UNITS[verb][1]>` and `ExecStart="<rudnik>" <verb>`. Everything else in the unit (Restart, KillMode, the
  copied Environment lines, UnsetEnvironment=SSH_AUTH_SOCK, WantedBy) is the same for both.
- `_unit_path()` becomes `_unit_path(unit: str)`.
- `_install` takes the verbs `["run", *{v for v, _, _ in cli.plugin_verbs() if v == "board"}]`. It writes each verb's unit
  (one `path` local in the loop), then runs one `daemon-reload`, then for each unit, the loop's first, runs `enable --now <unit>`
  and prints `installed <path>; it runs as <unit>`. The push proof and the closing lines are as today, printed once. There is no
  separate `_verbs()` helper.
- `_remove` goes over `UNITS.values()`. It disables (`disable --now`), deletes and prints `removed <path>` for the loop's unit
  always, and for the board's unit only when its file exists (a `disable` of a unit systemd does not know fails). Then it runs one
  `daemon-reload`.
- The module docstring names `rudnik board` and rudnik-board.service.

The planner measured this shape with ruff format on 21 Nov 2026: service.py goes from 167 to 174 lines (+7).

## Acceptance
- [x] `test_the_service_is_a_user_unit_that_never_cuts_a_running_step` (tests/test_service.py) is extended. Its first
  `service install` (no board plug-in installed) writes no `~/.config/systemd/user/rudnik-board.service`, and no systemctl call
  names `rudnik-board.service`.
- [x] Same walk, after its `service remove` and before the lingering-off part: the board plug-in is installed with
  `kit.plugin("board", <a fresh tmp folder>, monkeypatch)`, and `service install` exits 0 and writes both units. The board
  unit's one `ExecStart` is the same absolute `rudnik` with the arguments `["board"]`. Its `Environment=` names are exactly
  COPIED, with the installer's values, and it holds no VENDOR_KEY, TOKEN or agent socket path. The systemctl calls hold
  `["--user", "enable", "--now", "rudnik-board.service"]` after the reload.
- [x] Same walk: `service remove` then exits 0, a systemctl call disables `rudnik-board.service`, and neither unit file exists.
  The walk's later parts (lingering off, a resolved line break, no user systemd) still pass with the plug-in installed.
- [x] rudnik/ grows by at most 12 lines, so tests/test_module_budget.py passes with `RUDNIK_LINES_BEFORE_143` as main holds it.
  tests/test_module_budget.py is not edited.
- [x] tests/test_service.py and tests/test_module_budget.py pass.

## Files
- rudnik/verbs/service.py
- tests/test_service.py

## Size
Measured: +7 lines in service.py (167 to 174 after ruff format), within the 12 the rudnik/ budget has left on main. About +25
lines in the walk; tests/ has no budget.

## Out of scope
- Raising the rudnik/ budget: spec 219 does that, after spec 220.
- The board page's actions and its token: spec 223.
- `rudnik service status` for the board unit: it reports the loop's unit, as today.
- `rudnik release <project>`: a later spec.
