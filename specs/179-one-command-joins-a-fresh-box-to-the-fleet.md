# 179 — One command joins a fresh box to the fleet

## What
20 Nov 2026: a team puts rudnik on ten fresh Arch boxes, all doing the same job. Today a box joins in four
steps: `./install.sh --yes`, the `uv tool install --force . --with ./plugins/<each>` line, `rudnik add <url>` for each project, and
`rudnik service install`. Each step can be forgotten on one box out of ten, and a later `./install.sh` drops the plug-ins
(README "Update"). After this, `./install.sh --yes --join <git url>...` runs the same steps in one go and asks nothing.

1. **Plug-ins.** With uv, the install line is `uv tool install --force <checkout>` followed by one `--with <checkout>/plugins/<name>`
   for each folder of `<checkout>/plugins/` that holds a `pyproject.toml`. The paths are absolute, because the script runs from any
   directory. The script keeps `set -f` everywhere else and turns globbing on only for that one listing.
2. **pipx.** `--join` needs uv. When uv is absent, `--join` prints `missing: uv, --join installs the plug-ins with uv tool install --with; get it with: curl -LsSf https://astral.sh/uv/install.sh | sh`
   and exits 2 before it installs or runs anything. Without `--join`, the pipx path is unchanged.
3. **Steps and failures.** The steps are init `--yes`, doctor, `add <url> --yes` for each url in the order given, then `service install`.
   `--yes` on add pushes the proposed `.rudnik.toml` / `specs/ORDER.md` without a prompt, because `--yes` on the installer is the owner's consent.
   A re-run finds the project held and nothing to add, so it is the update. Under `--join`, every step's failure stops the run.
   A failing init or doctor exits with its code, and no add or service install follows. A failing add exits with its code, and no later
   add or service install follows. A failing service install exits with its code. The PATH hint is still printed before any of these exits.
   With every step at 0, the exit is 0. Without `--join`, the run is unchanged: doctor's code is the exit, after the PATH hint.
4. **Usage.** `usage: install.sh [--dry-run | --yes [--join <git url>...]]`. `--join` with no url, `--join` without `--yes`, or
   `--join` after `--dry-run` prints the usage and exits 2, and nothing runs.

## Acceptance
- [x] Test first: extend `test_install_runs_the_installed_rudnik_and_never_sudo` in `tests/test_install.py`. The fake installed rudnik
  gets `FAKE_ADD_EXIT` / `FAKE_SERVICE_EXIT` beside the init and doctor ones. `install.sh --yes --join U1 U2` with uv makes the fake uv's
  install line carry exactly one `--with <checkout>/plugins/<name>` for each folder of `plugins/` that holds a `pyproject.toml`. The fake
  rudnik's log reads `init --yes`, `doctor`, `add U1 --yes`, `add U2 --yes`, `service install`, in that order, and the exit is 0.
  A failing `add U1` exits with its code, with no `add U2` and no `service install`. A failing doctor exits with its code, with no `add`.
  With only pipx on PATH, `--join U1` prints the `missing: uv` line, exits 2, and leaves pipx's log empty. `--join` with no url, or
  without `--yes`, prints the usage and exits 2. The cases the walk already has, which run without `--join`, still pass unchanged.
- [x] Update the Update assertion in `tests/test_readme.py::test_every_command_the_readme_shows_is_one_the_kit_has` (lines 189–194):
  the **Update** text names `./install.sh --yes --join` and no longer has to name `--with`. The Plug-ins section's assertions stay.
- [x] README.md "More boxes" and "Update" name `./install.sh --yes --join <git url>...` as the way to join or update a box. They say
  that it installs every plug-in, adds each url with `--yes`, installs the service, and needs uv. They drop the separate plug-in line
  from Update. The Plug-ins section's `uv tool install ... --with` line stays for picking plug-ins by hand.
- [x] install.sh keeps to builtins plus the commands its header names (the header now names `rudnik add` and `rudnik service`
  through the installed rudnik). It never runs sudo. The `--dry-run` text lists the join steps.

## Files
- install.sh
- tests/test_install.py
- tests/test_readme.py
- README.md

## Size
~40 lines in install.sh, ~30 in the install walk, ~5 in the readme walk, ~6 in README.md
