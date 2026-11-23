# The README gets pmd from its release zip and the uninstall leaves nothing behind

## What
23 Nov 2026, the README followed by hand on a fresh Arch VM (cloud image, `pacman -Syu`, then `./install.sh --yes --join <url>`,
`rudnik service install`, landings, a reboot, then the **Uninstall** text word for word). Two README lines are wrong:

1. **`pmd` from the AUR fails.** The AUR's `pmd` (7.12.0) builds from source with maven; under Arch's jdk-openjdk 27 its unit test
   `ClasspathClassLoaderTest.findModuleInfoFromJar` errors and makepkg aborts. The AUR's `pmd-bin` installs PMD 6.11.0, which has
   no `pmd check` and no `pmd cpd`, the commands plugins/analysers/rudnik_analysers/tools.toml `[pmd]` and `[cpd]` run. What
   worked: PMD's own release zip (7.29.0, `https://github.com/pmd/pmd/releases/latest`), unzipped under `~/.local/share`, its
   `bin/pmd` linked into `~/.local/bin`, with `jre-openjdk` from pacman. The analysers judge then ran pmd from the service's PATH
   and blocked a new `UnusedLocalVariable` in a Java file.
2. **The Uninstall text leaves three things.** After every step it gives, the VM still held: the base image the kit built its
   image from (`docker.io/library/debian:stable-slim`, 81 MB; rudnik/image.py `BASE`), the mount-links folder
   `/tmp/rudnik-mounts-1000` with one dangling link for each folder a container was given (rudnik/mounts.py `MOUNT_LINKS`, made in
   `tempfile.gettempdir()`), and lingering, which the README turned on for the kit.

Also the lock's Plug-ins row says what spec 266 adds: it steps aside for a check that runs no named test file alone.

README.md stays at 152 lines (tests/test_creds.py `README_MAX_LINES = 152`): each change is inside an existing line.
- Line `On a headless box ...`: `` `pmd` from the AUR, `` becomes
  `` `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked
  into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its
  `pmd-bin` is PMD 6), `` (one line, as now; `curl` is in that pacman command because tests/test_readme_report.py
  `test_the_readme_installs_with_one_command_and_no_terminal` wants every package line to install curl, and the zip is fetched with it).
- The Plug-ins table's `plugins/lock` row: `... locked on the remote before a build. |` becomes `... locked on the remote before a
  build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. |`
- **Uninstall**: the words `Last` (end of the line holding `as the service printed them.`) and the next line
  `` the images: `podman images -q --filter reference=rudnik | xargs -r podman image rm`. `docker` works the same for both. ``
  become `Then` and
  `` the images: `podman images -q --filter reference=rudnik | xargs -r podman image rm`, and the bases they were built from if
  nothing else uses them: `podman image rm debian:stable-slim` and each `from` a project's `.rudnik.toml` names. Last the mount
  links, `for d in /tmp /var/tmp $XDG_RUNTIME_DIR $TMPDIR $TEMP $TMP; do rm -rf "$d/rudnik-mounts-$(id -u)"; done` (the kit
  makes them in the first of those it can write outside its state), and `sudo loginctl disable-linger $USER` if you turned
  lingering on for the kit. `docker` works the same for both. `` (one line; the test folds whitespace, so it may be long).
  A project's own base (`from` in its `.rudnik.toml`, rudnik/mounts.py `base_of`) is named by the file the owner keeps in the
  project, not by the state the step before deleted; the mount links' folder is wherever rudnik/mounts.py `_links_place`
  found one: `tempfile.gettempdir()` (`$TMPDIR`, `$TEMP`, `$TMP`, else `/tmp`), `$XDG_RUNTIME_DIR`, then `FIXED_TEMPS`.

## Acceptance
- [x] Test first: in tests/test_readme.py `test_every_command_the_readme_shows_is_one_the_kit_has`, the Uninstall `needles` list
  gets four more entries after the `"--filter reference=" + ...` one, under the comment `# Spec 268: what a fresh Arch VM still
  held after the steps above: the bases, the mount links, lingering.`: `f"podman image rm {image.BASE}"`,
  `` f"each `from` a project's `{project.SETTINGS}` names" ``,
  `"for d in " + " ".join(mounts.FIXED_TEMPS) + ' $XDG_RUNTIME_DIR $TMPDIR $TEMP $TMP; do rm -rf "$d/' + mounts.MOUNT_LINKS.format(uid="$(id -u)") + '"; done'`
  and `"sudo loginctl disable-linger $USER"` (the import line becomes
  `from rudnik import cli, conf, image, mounts, project, sweep, vendors`). On main it fails: `the Uninstall text does not name
  'podman image rm debian:stable-slim'`.
- [x] Test first: in tests/test_doctor.py `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot`,
  after `assert "pacman" in arch and ("AUR" in arch or "uv tool install" in arch), arch`, the comment `# Spec 268: pmd 7 comes from
  its release zip with a Java runtime; the AUR's pmd fails to build on a current Arch.` and
  `assert "pmd-dist-<version>-bin.zip" in arch and "jre-openjdk" in arch, arch`. On main it fails.
- [x] README.md is 152 lines; `pytest tests/test_readme.py tests/test_readme_report.py tests/test_doctor.py tests/test_creds.py -x`
  passes and `uv run just check` is green.
- [ ] **you:** on a fresh Arch box, follow the Arch line's pmd words and then the Uninstall text: does `pmd --version` print 7.x,
  and does `find ~ /tmp -iname '*rudnik*'` (outside the checkout and uv's cache) plus `podman images` show nothing of the kit?

## Files
- README.md
- tests/test_readme.py
- tests/test_doctor.py

## Depends on
- 266-the-lock-steps-aside-for-a-check-that-runs-no-named-file-alone

## Size
4 README lines changed (none added), about +10 lines in test_readme.py (after `just fmt`), +2 in test_doctor.py; nothing under
rudnik/ or tools/, so no grant.

## Out of scope
- Pruning the mount links while the kit runs (they are tiny; a tmpfs /tmp empties at boot).
- uv's own cache (`~/.cache/uv`): it is uv's, shared with every uv tool.
- The analysers' tools themselves (ruff, shellcheck, pmd, basedpyright, semgrep) and Claude Code / Codex CLI: the README's
  prerequisites, kept or removed as the owner likes.
