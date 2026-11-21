# install.sh names what is missing

## Size: ~60 lines of POSIX shell added to install.sh, one test

## What
After this, `install.sh` checks the box before it installs anything, and a stranger missing
python, git or a container runtime reads one line each that names the package to get, for their
distribution, and nothing is run for them. Why it only prints the `sudo` line: the installer never
asks for root (spec 041-one-command-installs-it-and-the-readme-is-enough), and a stranger who runs
it should see exactly what they would be trusting.

It changes `install.sh` of spec 041-one-command-installs-it-and-the-readme-is-enough, and keeps all
of that spec's behaviour (its locked test stays green, unchanged). Its order becomes: arguments,
checkout, `--dry-run`, the check below, then 041's steps.

- **Arguments.** `install.sh [--dry-run]`. Any other argument, or more than one, prints the usage
  line `usage: install.sh [--dry-run]` and exits 2.
- **`--dry-run`**, after the checkout is resolved and found to hold `pyproject.toml`, prints
  exactly these three lines, with `<checkout>` replaced by the absolute checkout path and
  everything else literal (the text `<installer's bin dir>` included, since it asks no
  installer):
  `1. check python3 3.11, git 2.38, podman or docker`,
  `2. install <checkout> with uv tool install --force, else pipx install --force`, and
  `3. run <installer's bin dir>/rudnik init, then rudnik doctor`.
  It runs no external command at all (not even the probes) and exits 0.
- **Check.** It probes, in this order and only so: `python3 --version` (prints `Python X.Y.Z`),
  `git --version` (prints `git version X.Y.Z` and maybe more words), and `command -v podman`,
  then `command -v docker`. A command that `command -v` does not find is missing and is not run.
  A `python3 --version` or `git --version` probe that exits nonzero counts as missing, whatever
  it printed; its output is not read for a version. Python must be 3.11 or newer and git 2.38 or
  newer, compared as whole numbers by major then minor (3.10 is newer than 3.9; a patch part like
  `18`, `0rc1` or `2.windows.1` is ignored); an output whose major or minor is not all digits
  counts as missing, and so does a version below the bar. Podman or docker, either one. For each
  one missing, in the order python, git, container runtime, it prints one line,
  `missing: <what>, install it with: <line>`, where `<what>` is `python3 3.11`, `git 2.38` or
  `podman or docker`, then exits 2 after the last, before any `uv`, `pipx` or `rudnik` runs. It
  runs none of those lines. The line comes from the first word, among `ID` and then each word of
  `ID_LIKE` in turn (space-separated), that the table names, read with the builtin `read` from the
  file `$RUDNIK_OS_RELEASE`, or `/etc/os-release` when that variable is unset or empty. Its lines
  are `KEY=value`, the value bare or in `"` or `'` quotes; other lines are skipped.
  | ID or ID_LIKE word | Python | git | container runtime |
  |---|---|---|---|
  | debian, ubuntu | `sudo apt install python3` | `sudo apt install git` | `sudo apt install podman` |
  | fedora, rhel, centos | `sudo dnf install python3` | `sudo dnf install git` | `sudo dnf install podman` |
  | arch | `sudo pacman -S python` | `sudo pacman -S git` | `sudo pacman -S podman` |
  | opensuse, suse | `sudo zypper install python311` | `sudo zypper install git` | `sudo zypper install podman` |
  With no file, an unreadable one, or no word of the table, the line is
  `your distribution's package manager`. The line names a package, never a version: a
  distribution whose package is older than the bar is the stranger's to upgrade.

The external commands the script may call grow by `python3`, `git`, `podman` and `docker`, only
as the probes above; everything else stays shell builtins, as spec 041 says.

## Inputs
- what: the script's arguments (none, or `--dry-run`); the environment's `PATH` and
  `RUDNIK_OS_RELEASE`; an os-release file of `KEY=value` lines, values quoted or not; the outputs
  and exit codes of `python3 --version` and `git --version`.
- from: a stranger's Linux box, run as that stranger.
- outputs: lines on stdout a person reads; the exit code, read by the ready bar.

## Acceptance
- [x] `tests/test_install_check.py::test_install_names_what_is_missing_and_runs_none_of_it` runs
  `/bin/sh <repo>/install.sh` as a subprocess with a `PATH` that is only directories of logging
  `#!/bin/sh` fakes (they may call system tools by absolute path; the script may not), a fake
  `sudo` among them, the fake `uv` and `rudnik` built as in spec
  041-one-command-installs-it-and-the-readme-is-enough's test, and `RUDNIK_OS_RELEASE` naming a
  fake os-release. In one walk:
  - a `python3` that prints `Python 3.9.18` and no `podman` or `docker`, under `ID=fedora`: exit 2,
    the stdout lines are `missing: python3 3.11, install it with: sudo dnf install python3` then
    `missing: podman or docker, install it with: sudo dnf install podman`, and no `uv`, `pipx`
    or `rudnik` is in the log;
  - a `git` that prints `git version 2.37.1` under `ID=linuxmint` and `ID_LIKE="ubuntu debian"`:
    exit 2 and stdout holds `sudo apt install git`; with `RUDNIK_OS_RELEASE` naming no file, it
    holds `your distribution's package manager`;
  - no `python3` at all: exit 2 and stdout holds `missing: python3 3.11`; a `Python 3.10.2`: exit
    2 and it is missing; a `python3` that prints `Python 3.12.1` but exits 1: exit 2, stdout holds
    `missing: python3 3.11`, and no `uv`, `pipx` or `rudnik` is in the log;
  - a `git` that prints `git version 2.45.0` but exits 1: exit 2 and stdout holds
    `missing: git 2.38`;
  - a `python3` printing `Python 3.11.0rc1`, a `git` printing `git version 2.39.2.windows.1` and
    only `docker`, both exiting 0: nothing is missing, `uv tool install --force <checkout>` is in
    the log and the exit is 0;
  - `--dry-run`: exactly the three lines of ## What, exit 0, and an empty log; `--dry-run --dry-run`:
    exit 2 and stdout starts `usage: install.sh [--dry-run]`;
  - the fake `sudo` is never in the log, in any case above.
- [x] `tests/test_install.py::test_install_runs_the_installed_rudnik_and_never_sudo` still passes, unchanged.
- [x] `python3 tools/privacy.py install.sh` exits 0.
- [x] `just check` is green.

## Files
- install.sh
- tests/test_install_check.py

## Depends on
- 69-install-proves-the-box-and-shows-the-path

## Out of scope
- Installing any prerequisite: the script only prints the line.
- Distributions outside the table: they get the generic line.
- `README.md`: spec 66-readme-is-enough.
