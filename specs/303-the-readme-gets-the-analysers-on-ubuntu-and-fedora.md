# The README gets the analysers on Ubuntu and Fedora too

## What
The README's analysers line (the one that holds "the analysers" and "pacman") says how to get each analyser on Arch only. On
Ubuntu 24.04 and Fedora 43, a stranger who installs `plugins/analysers` has no line to follow, and the obvious one fails: Ubuntu's
own gitleaks is 8.16, which has no `gitleaks dir` (`Error: unknown command "dir" for "gitleaks"`), and tools.toml runs
`gitleaks dir`; neither system packages osv-scanner.

After this change, the same line (README.md stays 152 lines) goes on after its Arch text with Ubuntu's and Fedora's lines:
`sudo apt install -y shellcheck default-jre-headless unzip curl` and `sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl`
stand in for both pacman lines; `ruff` comes by `uv tool install` there too; `gitleaks` from its release's
`gitleaks_<version>_linux_x64.tar.gz` unpacked into `~/.local/bin`; `osv-scanner` from its release's `osv-scanner_linux_amd64`, saved
there as `osv-scanner` and made executable. pmd's release zip, basedpyright and semgrep are as on Arch. Both package lines hold
`curl` and `-y`, as test_readme_report.py's `test_the_readme_installs_with_one_command_and_no_terminal` asks of every install line,
and neither is a prerequisite line of `PACKAGE_LINES` (test_rehearse.py).

Each line was verified on a fresh VM (the rehearsal runner's cloud images, 27 Nov 2026): on Ubuntu 24.04 and on Fedora 43, the
lines as written installed every tool (gitleaks 8.30.1, osv-scanner 2.7.1, pmd 7.29.0, OpenJDK 21 and 25), and each tool ran
tools.toml's own command on a sample and gave findings: ruff 4, shellcheck 1, basedpyright 5, pmd 3, cpd a report, gitleaks 1
(a planted token), osv-scanner 1 vulnerable package, semgrep `p/java` a SARIF run.

Apply exactly this diff (paths from the repository root, against main 4a4e966b; it carries no index lines, so apply it by content):
```diff
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -18,7 +18,7 @@ and run it. Following this README includes that sudo command, so do not stop to
 Ubuntu/Debian: `sudo apt update && sudo apt install -y git python3 podman curl ca-certificates`,
 Fedora: `sudo dnf install -y git python3 podman curl`,
 Arch: `sudo pacman -Syu --needed --noconfirm git python podman curl` (Arch's `python` provides `python3`); if it upgraded the kernel (rudnik doctor says so), reboot before going on.
-On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`.
+On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`. On Ubuntu `sudo apt install -y shellcheck default-jre-headless unzip curl` and on Fedora `sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl` stand in for both pacman lines; there `ruff` comes by `uv tool install` too, `gitleaks` from `gitleaks_<version>_linux_x64.tar.gz` of github.com/gitleaks/gitleaks/releases unpacked into `~/.local/bin` (Ubuntu's own has no `gitleaks dir`), and `osv-scanner` from `osv-scanner_linux_amd64` of github.com/google/osv-scanner/releases, saved there as `osv-scanner` and made executable.
 
 Two subscription families are enough, with no metered key: Claude, and ChatGPT through Codex CLI. Reuse
 `CLAUDE_CODE_OAUTH_TOKEN` and `~/.codex/auth.json` when present, without asking the owner for accounts or a login;
diff --git a/tests/test_readme.py b/tests/test_readme.py
--- a/tests/test_readme.py
+++ b/tests/test_readme.py
@@ -475,3 +475,26 @@ def test_the_readme_names_what_add_pushes_and_what_runs_the_analysers() -> None:
     # The suite's set-up runs `python3 -m venv` on the host (rudnik/sandbox.py VENV_FIRST), which Debian and Ubuntu ship apart.
     developing = text[text.index("## Developing") : text.index("## When it stops")]
     assert "the package `python3-venv`" in developing, developing
+
+
+def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
+    """Spec 303: the analysers line gives, beside pacman's, the apt and dnf lines each verified on a fresh Ubuntu 24.04 and
+    Fedora 43, and the release binaries gitleaks and osv-scanner come from there (Ubuntu's gitleaks 8.16 has no `dir`)."""
+    analysers = next(
+        line
+        for line in README.read_text(encoding="utf-8").splitlines()
+        if "the analysers" in line and "pacman" in line
+    )
+    for named in (
+        "sudo apt install -y shellcheck default-jre-headless unzip curl",
+        "sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl",
+        "gitleaks_<version>_linux_x64.tar.gz",
+        "osv-scanner_linux_amd64",
+    ):
+        assert f"`{named}`" in analysers, (named, analysers)
+    assert analysers.index("`sudo apt install") > analysers.index(
+        "by `uv tool install`"
+    ), (
+        "the pacman lines come first, as the prerequisite lines do",
+        analysers,
+    )
```

## Acceptance
- [x] `uv run pytest tests/test_readme.py tests/test_readme_report.py tests/test_doctor.py tests/test_hold.py tests/test_note.py
      tests/test_push_commit.py tests/test_gemini_seat.py` passes: README.md is 152 lines and the Arch section's analysers are
      unchanged. `test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too` fails with main's README.md.
- [x] `uv run pytest tests/test_rehearse.py` passes.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial with specs 301, 302 and 304 beside it on main 4a4e966b: 493 passed in localhost/agent-base:pinned.)

## Inputs
- what: README.md's analysers line
- from: the tree (`plugins/analysers/rudnik_analysers/tools.toml` commands) and the two fresh VMs above

## Files
- README.md
- tests/test_readme.py

## Depends on
-

## Size
README.md: one line grows, none added. Tests +23.

## Out of scope
- arm64 boxes: the asset names are the x86_64 ones; an arm64 line is a spec of its own once verified on one.
- Doctor naming how to install a missing analyser per system: it points at the README's line, which now covers all three.
