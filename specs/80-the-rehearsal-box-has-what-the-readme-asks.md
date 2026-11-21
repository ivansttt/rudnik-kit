# The rehearsal box has what the README asks

## Size: ~60 lines, the README and existing create command and one extended gate walk

## What
Found 15 Nov 2026 at 02:00 by `just rehearse` on a test box, with `CLAUDE_CODE_OAUTH_TOKEN` set. Systems passed: 0 of 3. In all three containers Claude Code read the README and stopped before installing. Its final message listed no git, python3, uv or pipx, podman or docker, and only one visible model family. `tools/rehearse.py` bootstraps transport, sudo and Claude Code, but `_start` creates an unprivileged container with `create --name N IMAGE sleep infinity`. The README asks for a container runtime and uses `git clone` and a Python installer, but never names git or python3 as prerequisites.

1. **A README defect.** Spec 71 point 3 forbids preinstalling Rudnik or its prerequisites: a missing prerequisite or undocumented step is evidence, not something the harness silently repairs. `docs/ready.md` says to fix a step the session cannot do from the README. Fix `README.md`: `What you need` names git and python3 (3.11 or newer) beside podman or docker. It gives one package command per distribution, run with sudo by the reader, that installs git, Python 3 and podman, using the same package names as spec 67's table (install.sh's `missing:` lines):
   - Ubuntu/Debian: `sudo apt install git python3 podman`
   - Fedora: `sudo dnf install git python3 podman`
   - Arch: `sudo pacman -S git python podman` (Arch's Python 3 package is `python`; it provides `python3`)
   Keep it short: one line per distribution. `install.sh` itself still never runs sudo. Leave uv and pipx to the README's install path: `install.sh` already says how to get uv when neither is present. The harness must not install git, Python or podman.

2. **The box, not a prerequisite.** `_start` creates the container so rootless podman can run inside it once the reader installs it. A VM would have this; a plain container does not. Use the smallest flags podman's own podman-in-a-container documentation gives for this setup, for both podman and docker as the outer runtime, using each runtime's syntax where it differs. A comment dated 15 Nov 2026 names the documentation source and explains the chosen flags. This is the rehearsal container, not a change to Rudnik's sandbox. A real nested run is not a gate requirement: the session proves it afterwards with `just rehearse` on a box with a runtime, network and two model families. The gate never runs `just rehearse` against a real runtime.

3. **Unchanged.** The second family needs no new harness path. `_stage` already forwards README-documented `*_KEY` / `*_TOKEN` values that are set, and copies `~/.codex/auth.json` when present. The README's Kimi and DeepSeek key paths use the Claude Code CLI already bootstrapped (the vendor commands in `rudnik/vendors.toml.d/`), so a second family need not be Codex. Keep that forwarding, the existing CLI bootstrap and the `SYSTEMS` bootstrap package commands exactly as they are on main: transport and user setup only (curl, ca-certificates, sudo, and on Fedora shadow-utils for `useradd`). Add no package to them; in particular, never git, Python or podman. Add no accounts, keys or second-family CLI installation to the harness. Add no timeout, sleep or retry; `DEFAULT_DEADLINE_SECONDS` stays 7200 and `SETUP_SECONDS` stays 1800.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`, using its existing stand-in runtime and recorded argv and bootstrap execs.
  - In its existing Podman and Docker outer-runtime cases, prove the create argv carries the chosen nested-podman flags before the image.
  - Prove the README the walk stages contains these three sudo package commands, one per line: `sudo apt install git python3 podman`, `sudo dnf install git python3 podman` and `sudo pacman -S git python podman`.
  - Keep `PREINSTALLED` and its assertion exactly as they are. Keep the credential-forwarding and empty-home assertions. Prove the recorded bootstrap execs name none of git, python or podman as a package.
  - The walk uses stand-ins only and needs no podman or network. It fails on main before the fix, because the README package commands and create flags are absent. This extension is the only locked test. Add no test file and no other test.
- [x] By source inspection: README's `What you need` names git and python3 beside podman or docker, with the three package-command lines above; `install.sh` never runs sudo. `_start` carries the documented nested-podman flags for both outer runtimes, with a dated comment explaining the choice and naming its source. `PREINSTALLED`, its assertion, the `SYSTEMS` bootstrap package commands, credential forwarding and the CLI bootstrap are unchanged from main. No prerequisite installation, timeout, sleep or retry is added; `DEFAULT_DEADLINE_SECONDS` is 7200 and `SETUP_SECONDS` is 1800. This check needs no podman or network.
- [x] Affected suites `tests/test_rehearse.py` and `tests/test_rehearse_plea_judged.py` are green using their stand-ins, with no podman or network. The gate does not run a real rehearsal.

## Files
- tools/rehearse.py
- README.md
- tests/test_rehearse.py

## Depends on
- none

## Out of scope
- New provisioning or credential mechanisms, accounts or keys, second-family CLI installation, and changing Rudnik's sandbox or vendor definitions.
- Installing uv or pipx in the bootstrap, changing the session's task or guidance, judgment or reporting, and any timeout, sleep or retry change.
- Changing install.sh's package mapping (spec 67).
- Making a real `just rehearse` run a gate acceptance condition; the session runs it afterwards.
