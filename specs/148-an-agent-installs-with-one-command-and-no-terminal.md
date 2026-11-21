# An agent installs with one command and no terminal

## What
19 Nov 2026: a coding agent installed rudnik-core from the README alone, in a fresh `ubuntu:24.04` container, as root, with no
terminal. It got as far as the owner's login steps, but these got in its way:

- `./install.sh` built the package, then init refused with `stdin is not a terminal, so init cannot ask: pass --yes` and exited 2.
  install.sh itself refuses `--yes` (`usage: install.sh [--dry-run]`), so that advice led nowhere. The README's second block (uv,
  PATH, `rudnik init --yes`, `rudnik doctor`) was the only path that worked, but its lead-in "with the subscriptions supplied" reads
  as being for people who already have logins.
- The prerequisite lines have no `-y`, so `apt install` stops to ask when no one is at the terminal. As root in a plain image
  `sudo` is not there (`sudo: not found`). `curl` is not named, though the uv, Claude and Codex installers need it. In plain Ubuntu,
  `curl ... | sh` exits 0 while printing `curl: command not found`, so that failure is silent.

The change makes `./install.sh` the one path:
- `install.sh` takes `--yes` and passes it to `rudnik init`. It takes at most one argument, `--dry-run` or `--yes`; anything else,
  both together included, prints `usage: install.sh [--dry-run | --yes]` and exits 2. The `--dry-run` lines do not change.
- README.md's Install section keeps one block, unchanged (`git clone`, `cd rudnik-core`, `./install.sh`). Its prose says to run
  `./install.sh --yes` with no terminal or as an agent, and `./install.sh` for a person who wants the question. The second block
  and its prose go; what `--yes` does to a metered seat (`use = false` until the owner opts in) stays, said of `./install.sh --yes`.
- The prerequisite lines are `sudo apt update && sudo apt install -y git python3 podman curl ca-certificates`,
  `sudo dnf install -y git python3 podman curl`, and `sudo pacman -Syu --needed --noconfirm git python podman curl`. One clause
  says to drop `sudo` when already root (`id -u` prints 0).
- One clause says the `export PATH=...` line holds only for the shell it runs in, so an agent whose every command is a new shell
  puts it in front of each one.
- Two existing tests pinned the old text and move with it, nothing else in them changes: `tests/test_install_check.py`'s
  twice-`--dry-run` case reads the new usage line, and `tests/test_rehearse.py`'s README walk reads the new package lines and the
  `./install.sh --yes` path.

## Acceptance
- [x] Test first: extend `test_install_finds_and_initialises_its_own_rudnik` in `tests/test_install_source.py`. `install.sh --yes`
  runs the installed rudnik's `init --yes`, reading no answer from stdin, and then doctor. `install.sh --yes --dry-run`,
  `install.sh --dry-run --yes` and `install.sh --no` print `usage: install.sh [--dry-run | --yes]` and exit 2. On the kit as it is,
  `--yes` prints the old usage line and exits 2.
- [x] Test first: in `tests/test_readme_report.py`, the README holds `./install.sh --yes` and no `rudnik init --yes` line. Every
  prerequisite line that installs packages holds `curl` and one of `-y` or `--noconfirm`. On the kit as it is, none of that holds.
- [x] `tests/test_install_check.py::test_install_names_what_is_missing_and_runs_none_of_it` passes, its twice-`--dry-run` case
  asserting the first line is `usage: install.sh [--dry-run | --yes]`; its three `--dry-run` lines are as before.
- [x] `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` passes. Its `PACKAGE_LINES` are
  `sudo apt install -y git python3 podman curl ca-certificates`, `sudo dnf install -y git python3 podman curl` and
  `sudo pacman -Syu --needed --noconfirm git python podman curl`. Its `--yes` path reads `./install.sh --yes` in the Install section
  after the clone, in place of `uv tool install --force .`, `rudnik init --yes` and `rudnik doctor`, and the assertion that the
  `--yes` path does not go through the installer goes; the row `./install.sh` it finds as `install_at` stays.
- [x] `tests/test_readme.py`'s `test_every_command_the_readme_shows_is_one_the_kit_has` still passes.
- [x] Bounded growth: README.md shrinks, and install.sh grows by no more than 6 lines.

## Files
- install.sh
- README.md
- tests/test_install_source.py
- tests/test_readme_report.py
- tests/test_install_check.py
- tests/test_rehearse.py

## Out of scope
Building the sandbox image inside a rootless nested container (`insufficient UIDs`) belongs to the box, not to the README. The
one-family line init prints with no ready seat is spec 149. Naming `init --yes` in the `--dry-run` lines: `--dry-run` and `--yes`
do not go together.

## Size
~6 lines in install.sh; README.md shorter by the second block; 1 line in tests/test_install_check.py; ~25 lines in
tests/test_rehearse.py (3 constants, the `--yes` path walk)
