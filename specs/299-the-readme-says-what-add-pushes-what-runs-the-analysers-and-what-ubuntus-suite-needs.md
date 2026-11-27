# The README says what add pushes, what runs the analysers, and what Ubuntu's suite needs

## What
Three README sentences a stranger follows are not what the kit does (SHIP1, 26 Nov 2026, fresh Ubuntu 24.04, Fedora 43 and Arch VMs,
kit v0.2.1):
1. "What it does to your repository": "it pushes order commits ... and one `Land` commit for each landed feature. Nothing else".
   `rudnik add` also pushes one commit of the files `add._proposal` finds missing: `project.SETTINGS` (`.rudnik.toml`), `order.ORDER`
   (`specs/ORDER.md`) and the two of `add.SKILLS` (`.claude/skills/rudnik-spec/SKILL.md`, `.claude/skills/rudnik-plan/SKILL.md`).
   On the VMs: `toy: pushed .rudnik.toml, specs/ORDER.md, .claude/skills/rudnik-spec/SKILL.md, .claude/skills/rudnik-plan/SKILL.md to main`.
2. "the analysers: `ruff`, `shellcheck`, ..." reads as if installing them is enough. They run only through the `plugins/analysers`
   plug-in, which `./install.sh --yes` does not install (only `--join` installs every plug-in). On the VMs, after the README's own
   analyser lines, `rudnik doctor` named no analyser and no review would run one.
3. "## Developing": `uv sync --group dev` then `uv run just check` fails on a stock Ubuntu 24.04 (3 failed, 65 passed with -x):
   two walks run `sandbox.VENV_FIRST` (`python3 -m venv`) on the host, and Ubuntu ships `ensurepip` apart in `python3-venv`. With
   it, one more walk fails there: `test_a_runner_s_wait_stands_only_when_its_check_gave_that_wait` writes five modules into one folder
   within a clock tick, and the import system's cached folder listing misses the fifth (`No module named 'gate_runner_passes_on_its_kill'`;
   the first four "pass" for the same wrong reason). `importlib.invalidate_caches()` after each write fixes it. Arch passed all 486.

After this change: (1) the README's first bullet of that section names the four files `rudnik add` pushes and the gated commits
`rudnik push` lands (`rudnik/verbs/push.py` `_land`: the clone's HEAD, under a `Merge main into` commit when main moved), before
"Nothing else", so the list is whole for `main`; (2) the
analyser line says only the `plugins/analysers` plug-in runs them and how to install it; (3) the Developing sentence names the Debian
and Ubuntu package `python3-venv` (as words, not an `apt` command: tests/test_readme_report.py reads every `apt install` line as the
prerequisite line), and the walk invalidates the import caches. README.md stays 152 lines.

Apply exactly this diff (paths from the repository root, against main 71489d24; the diff carries no index lines, so apply it by content):
```diff
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -18,7 +18,7 @@ and run it. Following this README includes that sudo command, so do not stop to
 Ubuntu/Debian: `sudo apt update && sudo apt install -y git python3 podman curl ca-certificates`,
 Fedora: `sudo dnf install -y git python3 podman curl`,
 Arch: `sudo pacman -Syu --needed --noconfirm git python podman curl` (Arch's `python` provides `python3`); if it upgraded the kernel (rudnik doctor says so), reboot before going on.
-On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers: `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`.
+On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to build and its `pmd-bin` is PMD 6), `basedpyright` and `semgrep` by `uv tool install`.
 
 Two subscription families are enough, with no metered key: Claude, and ChatGPT through Codex CLI. Reuse
 `CLAUDE_CODE_OAUTH_TOKEN` and `~/.codex/auth.json` when present, without asking the owner for accounts or a login;
@@ -100,7 +100,7 @@ A token or key goes in the environment or in `~/.config/rudnik/keys.env` (`NAME=
 
 ## What it does to your repository and your accounts
 
-- On your repository's `main` it pushes order commits (the claims and steps of each feature) and one `Land` commit
+- On your repository's `main`, `rudnik add` pushes one commit of the files it lacks of `.rudnik.toml`, `specs/ORDER.md`, `.claude/skills/rudnik-spec/SKILL.md` and `.claude/skills/rudnik-plan/SKILL.md`; `rudnik push` pushes the commits checked out in your clone once the gate passes them (under a `Merge main into` commit when `main` moved); the kit pushes order commits (the specs you push, the claims and steps of each feature) and one `Land` commit
   for each landed feature. Nothing else: each push only moves `main` forward, and only while `main` is still where
   the kit last saw it. On a subscription it leaves a reserve: a seat running low is passed over before it is empty.
 - A metered key spends nothing until you say yes in `rudnik init` (after `--yes`, until you write `use = true` under
@@ -125,7 +125,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 uv tool install --force . --with ./plugins/board --with ./plugins/night   # the kit with two plug-ins
 ```
 ## Developing
-The gate's tools come from the dev group in `pyproject.toml`; `just check` is the gate a pull request must pass.
+The gate's tools come from the dev group in `pyproject.toml` (on Debian and Ubuntu the suite also needs the package `python3-venv`); `just check` is the gate a pull request must pass.
 ```sh
 uv sync --group dev
 uv run just check
diff --git a/tests/test_gate.py b/tests/test_gate.py
--- a/tests/test_gate.py
+++ b/tests/test_gate.py
@@ -853,6 +853,8 @@ def test_a_runner_s_wait_stands_only_when_its_check_gave_that_wait(
             encoding="utf-8",
         )
         monkeypatch.delitem(sys.modules, module, raising=False)
+        # A finder caches its folder's listing by the folder's mtime, which four writes in one clock tick leave unchanged.
+        importlib.invalidate_caches()
         monkeypatch.setattr(gate, "check", lambda *_, gave=gave: gave)
         entry = EntryPoint(name, module, cli.PLUGIN_RUNNERS)
         line = gate._run_by(entry, f, "main-sha", "merge-sha", tmp_path)  # pyright: ignore[reportPrivateUsage]
diff --git a/tests/test_readme.py b/tests/test_readme.py
--- a/tests/test_readme.py
+++ b/tests/test_readme.py
@@ -46,8 +46,8 @@ for path in (HERE, ROOT):
 
 import kit
 
-from rudnik import cli, conf, image, mounts, project, sweep, vendors
-from rudnik.verbs import service
+from rudnik import cli, conf, image, mounts, order, project, sweep, vendors
+from rudnik.verbs import add, service
 
 README = ROOT / "README.md"
 # 122 lines on main before spec 154, plus the eight at most it gives the Status line and the Developing section;
@@ -450,3 +450,26 @@ def test_the_readmes_own_push_reaches_main_after_add_and_after_the_kit_pushes(
     assert plan.count(wanted) == 2, plan
     _ = _git(env, "--git-dir", str(bare), "merge-base", "--is-ancestor", landed, "main")
     assert _git(env, "--git-dir", str(bare), "show", "main:specs/ORDER.md") == "next 2"
+
+
+def test_the_readme_names_what_add_pushes_and_what_runs_the_analysers() -> None:
+    """Spec 299: "Nothing else" stands after what `rudnik add` and `rudnik push` push, and the analysers say what runs them."""
+    text = README.read_text(encoding="utf-8")
+    start = text.index("## What it does to your repository")
+    section = text[start : text.index("\n## ", start + 1)]
+    for path in (project.SETTINGS, order.ORDER, *add.SKILLS):
+        assert f"`{path}`" in section, path
+    assert section.index("`rudnik add` pushes") < section.index("Nothing else"), section
+    assert section.index("`rudnik push` pushes") < section.index("Nothing else"), section
+    analysers = next(
+        line
+        for line in text.splitlines()
+        if "the analysers" in line and "pacman" in line
+    )
+    assert (
+        "`plugins/analysers`" in analysers and "--with ./plugins/analysers" in analysers
+    ), analysers
+    assert (ROOT / "plugins" / "analysers" / "pyproject.toml").is_file()
+    # The suite's set-up runs `python3 -m venv` on the host (rudnik/sandbox.py VENV_FIRST), which Debian and Ubuntu ship apart.
+    developing = text[text.index("## Developing") : text.index("## When it stops")]
+    assert "the package `python3-venv`" in developing, developing
```

## Acceptance
- [x] `uv run pytest tests/test_readme.py` passes. `test_the_readme_names_what_add_pushes_and_what_runs_the_analysers` fails on
      main 71489d24's README.md (no `rudnik add` pushes or `rudnik push` pushes before "Nothing else").
- [x] `uv run pytest tests/test_gate.py tests/test_readme_report.py tests/test_push_commit.py tests/test_note.py tests/test_hold.py
      tests/test_gemini_seat.py` passes: README.md is 152 lines, and the only `apt install` line is the prerequisite line.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial on a build box: `just check` 495 passed in localhost/agent-base:pinned with the push spec beside it; on a fresh Ubuntu
      24.04 VM with `python3-venv`, `uv run just check` 495 passed and the gate walk passed 3 runs of 3.)

## Inputs
- what: README.md and the names `rudnik add` pushes
- from: the tree (`project.SETTINGS`, `order.ORDER`, `add.SKILLS`)

## Files
- README.md
- tests/test_readme.py
- tests/test_gate.py

## Depends on
-

## Size
README.md: 3 lines changed, none added. Tests +25.

## Out of scope
- Analyser install lines for Ubuntu and Fedora (the README gives pacman's only): a spec of its own.
- Installing `plugins/analysers` by default in `./install.sh --yes`: a product choice for the owner.
- Fedora 43's SELinux: 10 unit walks of the suite fail on a stock Fedora VM (chcon / container_file_t on pytest's /tmp); `just real`
  passes there. A spec of its own.
- `rudnik add --all` also force-pushes an announcement ref (`add._announce`), and plug-ins keep cards and verdicts on the remote; this
  README bullet is about `main`.
