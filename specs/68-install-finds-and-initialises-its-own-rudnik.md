# Install finds and initialises its own Rudnik

## Size: ~50 lines of POSIX shell, one test-first walk

## What
Split from 041-one-command-installs-it-and-the-readme-is-enough after 3 builds. No earlier build is kept in this repository (there is no archive tag): write `install.sh` and its walk from this spec alone, test first.

After this, a stranger runs `./install.sh` from anywhere to install the checkout and answer
its installed Rudnik's init question. Doctor and the PATH hint land separately in 69-install-proves-the-box-and-shows-the-path.

`install.sh`, POSIX `sh`, run from anywhere, taking no argument. It works in this order:
arguments, checkout, then steps 1 and 2 below and init. It does not use `set -e`; each step reads the exit code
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
   uses `<bin dir>/rudnik`, so it works when the bin directory is not on `PATH` and when an older
   `rudnik` comes first on `PATH`.
3. **Init.** Run `<bin dir>/rudnik init`, never with `--yes`, with the script's stdin.
   Exit with init's code. A non-terminal refusal is init's to explain; a no answer exits 0.
   No doctor or PATH hint is required until 69-install-proves-the-box-and-shows-the-path lands.

## Acceptance
- [x] Write first `tests/test_install_source.py::test_install_finds_and_initialises_its_own_rudnik`:
  a functional subprocess walk through `/bin/sh <checkout>/install.sh`, using only logging
  `#!/bin/sh` fakes on PATH (helpers may use absolute system tools). Supply sound-box python3,
  git and podman fakes for compatibility with spec 67. Fake uv and pipx install an executable
  logging rudnik in the bin directory they report; place an old rudnik and a fake sudo on PATH.
  Run from outside a checkout whose path contains spaces and a backslash, with CDPATH set.
  Assert uv's exact install then bin-query then installed init calls; repeat without uv for
  pipx. Repeat with `sh install.sh` inside the checkout and with a second install, asserting
  `--force` each time. Neither the old rudnik nor sudo is called. One bogus argument and a
  checkout missing pyproject.toml exit 2 with the specified messages and no calls. Neither
  installer exits 2 with the uv hint. Install exit 3 propagates with the exact failure line
  and no init; a failed bin query, empty first line, or absent/non-executable rudnik exits 1
  with the specified message and no init. A multi-line bin answer uses only its first line.
  Init exit 4 propagates and no doctor runs. Successful cases exit 0; allow the later spec to
  add doctor and the PATH hint after successful init, without changing these assertions.
- [x] `python3 tools/privacy.py install.sh` exits 0.
- [x] `just check` is green (run the installer suite this change touches).

## Files
- install.sh
- tests/test_install_source.py

## Depends on
- 031-doctor-proves-the-box

## Out of scope
- Doctor and PATH reporting: 69-install-proves-the-box-and-shows-the-path.
- Checking python, git and a container runtime, the hint lines that name a package, and
  `--dry-run`: the spec 67-install-names-what-is-missing, which depends on 69-install-proves-the-box-and-shows-the-path.
- `README.md`, and what it says about install.sh: spec 66-readme-is-enough, which depends on 69-install-proves-the-box-and-shows-the-path.
- Rebuilding a checkout whose version did not change on a second run (uv may serve a local
  build from its cache): not promised here; `--force` only replaces what is installed.
- Passing `--yes` to init, or any other way to install with no terminal.
- macOS, BSD and Windows; a root user; any shell profile; a checkout
  path or bin directory holding a newline, or a bin directory holding `:`.
- Installing any prerequisite, or `uv` itself: the script only prints the line.
