# One command installs it

## Size: ~60 lines of POSIX shell, one test (split after three stopped builds: the prerequisite check and `--dry-run` moved to the spec 67-install-names-what-is-missing, which depends on this one; mended after a fourth: every edge a review raised is now decided below)

## What
After this, a stranger with a checkout runs one command and has Rudnik installed, initialised and
its box proven. Why the installer never runs sudo: it is the first thing a stranger runs, and a
script that asks for root gets, and deserves, no trust.

`install.sh`, POSIX `sh`, run from anywhere, taking no argument. It works in this order:
arguments, checkout, then steps 1 to 4. It does not use `set -e`; each step reads the exit code
of the command it ran, as below.

- **Arguments.** Any argument at all prints the usage line `usage: install.sh` and exits 2.
- **Checkout.** The checkout it installs is the directory holding `install.sh`: the part of `$0`
  before its last `/`, or `.` when `$0` holds no `/` (so `sh install.sh` run inside the checkout
  works), made absolute with `CDPATH= cd -P -- <dir>` and `pwd -P` (so a `CDPATH` in the
  environment changes nothing and prints nothing). It is never the current directory as such. A
  checkout with no `pyproject.toml` file prints `not a checkout: <checkout>` and exits 2.

All its own messages go to stdout, printed with `printf '%s\n'` (never `echo`, so a backslash in a
path prints as is). The output of `uv tool install`, `pipx install`, `rudnik init` and
`rudnik doctor` passes through as it comes, and their stdin is the script's own. The one output
it captures is the bin-directory query's stdout in step 2; that query's stderr passes through.
The script calls no external command but `uv`, `pipx`, and the installed `rudnik` by its absolute
path. Everything else (paths, taking a first line, splitting `PATH`, testing a file is executable)
is done with shell builtins (`command -v`, `case`, `test`, `cd`, `pwd`, `printf`, parameter
expansion), so a `PATH` that holds only those commands runs it. It never runs `sudo`.

1. **Install.** With `uv` found by `command -v` it runs `uv tool install --force <checkout>`; else
   with `pipx` found it runs `pipx install --force <checkout>` (`--force`, so a second run
   replaces the installed one). With neither, it prints
   `missing: uv, get it with: curl -LsSf https://astral.sh/uv/install.sh | sh` and exits 2,
   running nothing. If the install command exits nonzero, it prints `failed: <the command>` (its
   words joined by single spaces, the checkout as an absolute path and unquoted) and exits with
   that command's code; it runs no `rudnik`.
2. **Find what it installed.** It asks the installer that installed it, and only that one, for
   its bin directory: `uv tool dir --bin`, or `pipx environment --value PIPX_BIN_DIR`, taking the
   first line it prints (the text before the first newline, by parameter expansion). If that
   command exits nonzero or its first line is empty, it prints `failed: <the command>` and exits 1;
   if `<bin dir>/rudnik` is not a regular file that is executable (`test -f` and `test -x`), it
   prints `not found: <bin dir>/rudnik` and exits 1. It never resolves `rudnik` through `PATH`: it
   runs `<bin dir>/rudnik`, so it works when the bin directory is not on `PATH` and when an older
   `rudnik` comes first on `PATH`.
3. **Init and prove.** It runs `<bin dir>/rudnik init` (never with `--yes`: the question init
   asks is the stranger's), then `<bin dir>/rudnik doctor`. If `init` exits nonzero (a stdin that
   is not a terminal is one such case: init refuses and says to pass `--yes`), the script exits
   with init's code, does not run `doctor`, and prints no PATH line. An init the stranger answers
   no exits 0, and doctor runs as after a yes. Otherwise the script's exit code is doctor's: 0
   when the box passes, doctor's own code when it does not.
4. **PATH.** After doctor has run, whatever its result, when the bin directory is not an entry of
   `PATH` (entries split on `:`; each entry and the bin directory compared exactly after one
   trailing `/` is dropped from each; an empty entry matches nothing), the last line of stdout is
   `not on PATH: <bin dir>; add it with: echo 'export PATH="<bin dir>:$PATH"' >> <profile>`,
   where `<profile>` is `~/.zshrc` when `$SHELL` ends in `zsh`, `~/.bashrc` when it ends in `bash`,
   and `~/.profile` otherwise, an unset or empty `SHELL` included (the `~` and `$PATH` printed as
   is). It edits no profile itself. When the bin directory is on `PATH` this line is not printed.

## Inputs
- what: the script's arguments (none expected); `$0`, a path to `install.sh`, absolute or
  relative, holding no newline; the environment's `PATH`, `SHELL` and `CDPATH`; the outputs and
  exit codes of the commands named above, in the shapes step 2 names: the bin directory an
  absolute path holding no newline and no `:`.
- from: a stranger's Linux box, run as that stranger, from a terminal or not.
- outputs: lines on stdout a person reads; the exit code, read by the ready bar.

## Acceptance
- [ ] `tests/test_install.py::test_install_runs_the_installed_rudnik_and_never_sudo` runs
  `/bin/sh <repo>/install.sh` as a subprocess (the shell by its absolute path) with a `PATH` that
  is only directories of fakes, each fake appending its name and arguments as one line to one
  call log, a fake `sudo` among them. The fakes are `#!/bin/sh` scripts and may call system tools
  by absolute path (`/bin/chmod`); the script under test may not. Fakes of a sound box stand on
  `PATH` in every case (a `python3` printing `Python 3.12.1`, a `git` printing
  `git version 2.43.0`, a `podman`), so a check added in front of the install later finds nothing
  missing. The fake `uv` answers `tool dir --bin` with a temporary directory that is not on `PATH`
  and, on `tool install`, writes a logging fake `rudnik` there whose `init` and `doctor` exit with
  codes the case sets; the fake `pipx` does the same for `install` and
  `environment --value PIPX_BIN_DIR`. A second, "old" fake `rudnik` stands first on `PATH`.
  In one walk:
  - one argument `--bogus`: exit 2, stdout starts `usage: install.sh`, and an empty log;
  - everything present: among the log's lines, `uv tool install --force <checkout>`, then the
    installed `rudnik init`, then the installed `rudnik doctor` stand in that order, and the exit
    is 0; the same with no `uv` holds `pipx install --force <checkout>` first; with neither, exit
    2 and stdout holds `missing: uv`;
  - the old `rudnik` on `PATH` is never in the log; with `SHELL=/usr/bin/zsh` the last line of
    stdout is exactly
    `not on PATH: <bin dir>; add it with: echo 'export PATH="<bin dir>:$PATH"' >> ~/.zshrc`; with
    `<bin dir>/` (a trailing `/`) added to `PATH`, no line of stdout starts `not on PATH`;
  - a `uv tool install` that exits 3: exit 3, stdout holds
    `failed: uv tool install --force <checkout>`, and no `rudnik` in the log; a `tool dir --bin`
    that prints nothing: exit 1 and no `rudnik` in the log; an `init` that exits 4: exit 4, no
    `doctor` in the log and no `not on PATH` line; a `doctor` that exits 5: exit 5 and the
    `not on PATH` line still last;
  - the fake `sudo` is never in the log, in any case above.
- [ ] `python3 tools/privacy.py install.sh` exits 0.
- [ ] `just check` is green.

## Files
- install.sh
- tests/test_install.py

## Depends on
- 031-doctor-proves-the-box

## Out of scope
- Checking python, git and a container runtime, the hint lines that name a package, and
  `--dry-run`: the spec 67-install-names-what-is-missing, which depends on this one.
- `README.md`, and what it says about install.sh: spec 66-readme-is-enough, which depends on this one.
- Rebuilding a checkout whose version did not change on a second run (uv may serve a local
  build from its cache): not promised here; `--force` only replaces what is installed.
- Passing `--yes` to init, or any other way to install with no terminal.
- macOS, BSD and Windows; a root user; shells' profiles other than the three named; a checkout
  path or bin directory holding a newline, or a bin directory holding `:`.
- Installing any prerequisite, or `uv` itself: the script only prints the line.
