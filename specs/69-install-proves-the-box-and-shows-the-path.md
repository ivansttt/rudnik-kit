# Install proves the box and shows the PATH

## Size: ~20 lines of POSIX shell added, one test-first walk

## What
Split from 041-one-command-installs-it-and-the-readme-is-enough after 3 builds. The tag `archive/041-one-command-installs-it-and-the-readme-is-enough` is not in every clone. Where `git tag -l` lists it, its `tests/test_install.py` may be read and reused where it fits. Where it is missing, nothing waits on it: write the walk below from this spec alone, test first.

Complete 68-install-finds-and-initialises-its-own-rudnik's installer by running doctor after a successful init
and printing the PATH hint. Keep its argument, checkout, installation, bin discovery, stdout,
stdin and no-sudo contracts unchanged. Its walk `tests/test_install_source.py::test_install_finds_and_initialises_its_own_rudnik`
stays green and is not edited. The final order is arguments, checkout, install,
find the installed executable, init, doctor, PATH hint. Use shell builtins for PATH comparison;
do not use `set -e` or introduce another external command. Bin paths are absolute with no
newline, colon, `'`, `"`, `$`, backtick or backslash. Checkout paths have no newline. All script messages use `printf '%s\n'`.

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
   is). The bin directory is printed as is, with no escaping: the characters that would need it
   are outside what this spec takes (see Out of scope). It edits no profile itself. When the bin
   directory is on `PATH` this line is not printed.

## Acceptance
- [x] Write first, before implementation, the locked walk
  `tests/test_install.py::test_install_runs_the_installed_rudnik_and_never_sudo`. It runs
  `/bin/sh <repo>/install.sh` as a subprocess (the shell by its absolute path) with a `PATH` that
  is only directories of fakes. Each fake appends its name and arguments as one line to one
  call log, and a fake `sudo` is among them. The fakes are `#!/bin/sh` scripts and may call system tools
  by absolute path (`/bin/chmod`); the script under test may not. Fakes of a sound box stand on
  `PATH` in every case (a `python3` printing `Python 3.12.1`, a `git` printing
  `git version 2.43.0`, a `podman`), so a check added in front of the install later finds nothing
  missing. The fake `uv` answers `tool dir --bin` with a temporary directory that is not on `PATH`.
  On `tool install` it writes a logging fake `rudnik` there whose `init` and `doctor` exit with
  codes the case sets. The fake `pipx` does the same for `install` and
  `environment --value PIPX_BIN_DIR`. A second, "old" fake `rudnik` stands first on `PATH`.
  In one walk:
  - one argument `--bogus`: exit 2, stdout starts `usage: install.sh`, and an empty log;
  - everything present: among the log's lines, `uv tool install --force <checkout>`, then the
    installed `rudnik init`, then the installed `rudnik doctor` stand in that order, and the exit
    is 0. The same with no `uv` holds `pipx install --force <checkout>` first. With neither, exit
    2 and stdout holds `missing: uv`;
  - the old `rudnik` on `PATH` is never in the log. With `SHELL=/usr/bin/zsh` the last line of
    stdout is exactly
    `not on PATH: <bin dir>; add it with: echo 'export PATH="<bin dir>:$PATH"' >> ~/.zshrc`. With
    `<bin dir>/` (a trailing `/`) added to `PATH`, no line of stdout starts `not on PATH`;
  - a `uv tool install` that exits 3: exit 3, stdout holds
    `failed: uv tool install --force <checkout>`, and no `rudnik` in the log. A `tool dir --bin`
    that prints nothing: exit 1 and no `rudnik` in the log. An `init` that exits 4: exit 4, no
    `doctor` in the log and no `not on PATH` line. A `doctor` that exits 5: exit 5 and the
    `not on PATH` line still last;
  - the fake `sudo` is never in the log, in any case above.
- [x] `python3 tools/privacy.py install.sh` exits 0.
- [x] `just check` is green (run both installer walks this change touches:
  `tests/test_install.py` and `tests/test_install_source.py`).

## Files
- install.sh
- tests/test_install.py

## Depends on
- 68-install-finds-and-initialises-its-own-rudnik

## Out of scope
- Checking python, git and a container runtime, the hint lines that name a package, and
  `--dry-run`: the spec 67-install-names-what-is-missing, which depends on 69-install-proves-the-box-and-shows-the-path.
- `README.md`, and what it says about install.sh: spec 66-readme-is-enough, which depends on 69-install-proves-the-box-and-shows-the-path.
- Rebuilding a checkout whose version did not change on a second run (uv may serve a local
  build from its cache): not promised here; `--force` only replaces what is installed.
- Passing `--yes` to init, or any other way to install with no terminal.
- macOS, BSD and Windows; a root user; shells' profiles other than the three named; a checkout
  path holding a newline. A bin directory holding a newline, `:`, `'`, `"`, `$`, a backtick or a
  backslash, and shell-escaping the printed PATH line for one.
- Installing any prerequisite, or `uv` itself: the script only prints the line.
