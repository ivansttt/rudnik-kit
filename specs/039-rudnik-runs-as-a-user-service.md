# Rudnik runs as a user service

## Size: ~90 lines

## What
After this, `rudnik service install` keeps the loop running after the terminal closes and after a
reboot, with no root. Why a user service: the loop must outlive a login to be worth owning a box
for, and a system service would need sudo, which the kit never asks for.

`rudnik service install | remove | status`:
- `install` writes `~/.config/systemd/user/rudnik.service`: it starts `rudnik run` by the
  command's absolute path, restarts it on failure, and kills only the main process on a stop
  (`KillMode=process`), so a restart of the loop never cuts a build or a gate. Then it reloads the
  user's systemd and enables and starts the unit.
- The service sees what the installer saw, minus secrets and the login session. The unit sets,
  as `Environment=` lines, exactly three variables from the installer's environment: `PATH` (so
  seat discovery, spec 006, finds the same vendor CLIs) and `RUDNIK_CONFIG` and `RUDNIK_STATE` when
  they are set, each resolved to an absolute path (so the loop reads the same config and the same
  registered projects; when unset, the service's HOME gives the same defaults). No other variable
  is copied. Each value is written in systemd's quoting (`"NAME=value"`, with `%`, `\` and `"`
  escaped); a value holding a newline is refused with exit 2 and no file written. The unit also
  has `UnsetEnvironment=SSH_AUTH_SOCK`: the service never pushes through a login session's ssh
  agent, which is gone after a reboot.
- When the user's lingering is off, it prints the one command that turns it on
  (`loginctl enable-linger`), and that without it the loop stops at logout. It does not run it.
- A service has no terminal and a short environment. Keys and tokens are read from `keys.env`
  (spec 006), never from a shell's profile or the unit, and a push needs a credential that works
  with no prompt and no agent. `install` proves it where the service will run: after starting the
  unit it runs doctor's push proof (spec 031) with the service's environment — the installer's
  `HOME`, `USER` and `LOGNAME` plus the three variables above, nothing else, so no `SSH_AUTH_SOCK`
  — and prints its one line as `push (as the service): ...`, with spec 031's two fixes when it is
  refused. A refused push does not undo the install (the loop still builds and gates; a landing
  waits) and the exit is 0. A `rudnik doctor` run in a terminal proves the terminal's push, not
  the service's; `install` says so in its last line, `next: rudnik doctor`.
- `remove` stops and disables the unit and deletes the file. `status` prints systemd's one-line
  state and the unit's last ten log lines.
- On a box with no user systemd (some WSL setups) each form is refused with one line: run
  `rudnik run` in a terminal multiplexer.

## Acceptance
- [x] `test_the_service_is_a_user_unit_that_never_cuts_a_running_step`, under the kit's home with
  fakes for `systemctl` and `loginctl` that record their calls, one project added from the kit's
  remote, and `RUDNIK_CONFIG`, `RUDNIK_STATE`, `SSH_AUTH_SOCK` and a vendor key variable set in the
  installer's environment:
  - `service install` writes the unit file; it holds the absolute path of `rudnik`, the word
    `run`, a restart on failure, `KillMode=process`, `UnsetEnvironment=SSH_AUTH_SOCK`, and
    `Environment=` lines carrying the installer's `PATH`, `RUDNIK_CONFIG` and `RUDNIK_STATE`; it
    holds no other variable and neither the key's value nor any token;
  - the fake `systemctl` got `--user daemon-reload`, then `--user enable --now rudnik.service`;
  - the output holds a `push (as the service):` line for the kit's project, and the last line is
    `next: rudnik doctor`;
  - with `loginctl` reporting no lingering, the output holds the `enable-linger` line, and
    `loginctl` was not called to change it;
  - `service remove` disables the unit and the file is gone;
  - with `systemctl --user` failing as it does where no user systemd runs, `install` exits 2 and
    names the other way, and no unit file is written.
- [x] `just check` is green.

## Files
- rudnik/verbs/service.py
- tests/test_service.py

## Depends on
- 026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick
