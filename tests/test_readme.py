"""Spec 066: the README is enough. It shows only verbs the kit has, says "two" and "families" before the first command,
names each vendor's one login as the vendor table makes it, says how to install and whose it is, fits in 120 lines, and
names no person, machine, network or secret beyond the owner's public handle.

The verbs are what `rudnik help` prints (the first word of each line); the logins are `login.make` of every vendor
`rudnik.vendors.load()` reads from `rudnik/vendors.toml.d/*.toml`, so a verb or a vendor added later is held to the same page.

Spec 070: the README's shell lines for your own repository are run as written in a stranger's checkout, after `rudnik add`
pushed its first commit and again after the kit pushed to main on its own; each time the plan line reaches the remote's main.

Spec 154: the README says how far along the project is (a `**Status**:` line naming the v0.x that pyproject.toml's version
is), and its `## Developing` section gives the two lines that get the gate's tools and run the gate; those tools are
pyproject.toml's dev group, and the GitHub workflow, once the owner has committed it, runs the same two lines.

Spec 159: the README's `## Plug-ins` section, before `## Developing`, names every folder of `plugins/` and no other, fences
the line that installs the kit with plug-ins beside it, and the **Update** line says to run it again with `--with`.

Spec 175: the README's **Uninstall** text ends, in order, the service (first printing the folders it used), the sandboxes
the loop started, the command, the two folders the kit wrote (named as conf resolves them) and the sandbox images (named
as image.tag makes them), each podman list fed through `xargs -r` so an empty one runs nothing.

Spec 179: **More boxes** and **Update** name `./install.sh --yes --join <git url>...` as the one way to join or update a
box, and say it installs every plug-in, adds each url with `--yes`, installs the service and needs uv; the Plug-ins
section keeps its `--with` line for picking plug-ins by hand.

Spec 219: the Plug-ins section is a table with a row for each folder of `plugins/`, and names the settings a joined box
needs (`[alerts] url`, `[night] at`, `[seats.<name>] account`, the board's `--port`) as `[table] key`; no backticked
example holds a `[table]` header and `=` together, since `[table] key = value` pasted into config.toml is not TOML.
"""

import io
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import cli, conf, image, mounts, order, project, sweep, vendors
from rudnik.verbs import add, service

README = ROOT / "README.md"
# 122 lines on main before spec 154, plus the eight at most it gives the Status line and the Developing section;
# 130 before spec 159, plus the 13 at most it gives the Plug-ins section and the Update line;
# 143 before spec 175, plus the 5 at most it gives the Uninstall steps;
# 148 before spec 179, plus the 4 at most it gives More boxes and Update;
# 152 before spec 219, plus the 2 at most its settings table gives the Plug-ins section.
README_MAX_LINES = 154
PRIVACY = ROOT / "tools" / "privacy.py"
FENCE = re.compile(r"^\s*(```|~~~)")
FIRST_FEATURE = "## Your first feature"
PLACEHOLDER = re.compile(r"<[^<>]+>")
PYPROJECT = ROOT / "pyproject.toml"
WORKFLOW = ROOT / ".github" / "workflows" / "check.yml"
DEVELOP = ["uv sync --group dev", "uv run just check"]
RUN_LINE = re.compile(r"^\s*(?:-\s+)?run:\s*(.*?)\s*$")
PACKAGE = re.compile(r"[A-Za-z0-9._-]+")
PLUGINS = ROOT / "plugins"
PLUGIN_NAMED = re.compile(r"(?<![\w-])plugins/([A-Za-z0-9_-]+)")
PLUGIN_PATH = re.compile(r"\./plugins/([A-Za-z0-9_-]+)")
UPDATE = re.compile(r"\*\*Update\*\*(.*?)(?:\*\*|\Z)", re.DOTALL)
MORE_BOXES = re.compile(r"\*\*More boxes\*\*(.*?)(?:\*\*|\Z)", re.DOTALL)
JOIN = "./install.sh --yes --join"
# Spec 175: the Uninstall text, up to the next line that opens a **...** entry or a section, or the end.
UNINSTALL = re.compile(r"\*\*Uninstall\*\*.*?(?=\n\*\*|\n#|\Z)", re.DOTALL)
# Spec 219: an inline code span, and a `[table]` header inside one.
SPAN = re.compile(r"`([^`\n]+)`")
HEADER = re.compile(r"\[[^\[\]]+\]")
SETTINGS = ("[alerts] url", "[night] at", "[seats.<name>] account", "--port")
# Spec 373: the board's row gives three ways to its page and what Web Push needs; the company network's name is the
# README's one (tests use .test names), and the README's bound is tests/test_creds.py's.
BOARD_ROW = (
    "ssh -L",
    "[board] listen",
    "ca_cert",
    "--pair",
    "tailscale serve",
    "push.apple.com",
    "board.corp.lan",
)
LOOPBACK_ONLY = "listens on 127.0.0.1 only"
CREDS_MAX_LINES = 152


def _fenced(lines: list[str]) -> tuple[int, list[str]]:
    """The index of the first fence line, and every line inside a fenced code block."""
    first = -1
    inside: list[str] = []
    fence = ""
    for number, line in enumerate(lines):
        match = FENCE.match(line)
        if match and (not fence or match.group(1) == fence):
            if first < 0:
                first = number
            fence = "" if fence else match.group(1)
            continue
        if fence:
            inside.append(line)
    assert not fence, "README.md: a fenced code block is never closed"
    return first, inside


def test_every_command_the_readme_shows_is_one_the_kit_has(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert README.is_file(), "README.md is missing"
    text = README.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) <= README_MAX_LINES, (
        f"README.md is {len(lines)} lines, over {README_MAX_LINES}"
    )

    assert cli.main(["help"]) == 0
    listed = {
        line.split()[0] for line in capsys.readouterr().out.splitlines() if line.strip()
    }
    assert {"demo", "add", "run", "status", "retry", "stop", "service"} <= listed, (
        listed
    )

    first, inside = _fenced(lines)
    assert first >= 0, "README.md has no fenced code block"
    commands = [line.strip() for line in inside if line.strip().startswith("rudnik ")]
    unknown = [line for line in commands if line.split()[1] not in listed]
    assert not unknown, f"README.md shows verbs `rudnik help` does not list: {unknown}"
    # Spec 235: add's fenced line names --yes, and one line names the checks add finds and the .rudnik.toml for any
    # other; the README grows by no line, so it stays within tests/test_creds.py's bound, the tighter of the two.
    adds = [line for line in commands if line.startswith("rudnik add <git url>")]
    assert adds, (
        f"README.md fences no line that begins `rudnik add <git url>`: {commands}"
    )
    assert all("--yes" in line for line in adds), (
        f"README.md's fenced `rudnik add` line does not name --yes: {adds}"
    )
    checks = [
        line
        for line in lines
        if ".rudnik.toml" in line
        and all(
            needle in line
            for needle in ('check = "<command>"', "`check` recipe", "npm", "pytest")
        )
    ]
    assert checks, (
        'no README.md line naming `.rudnik.toml` names check = "<command>", the `check` recipe, npm and pytest'
    )
    assert README_MAX_LINES == 154, README_MAX_LINES
    bound = re.search(
        r"^README_MAX_LINES = (\d+)$",
        (HERE / "test_creds.py").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert bound and int(bound.group(1)) == 152, bound
    assert len(lines) <= int(bound.group(1)), (
        f"README.md is {len(lines)} lines, over tests/test_creds.py's {bound.group(1)}"
    )

    above = "\n".join(lines[:first])
    for word in ("two", "families"):
        assert re.search(rf"\b{word}\b", above, re.IGNORECASE), (
            f"the word {word!r} is not above the first fenced code block"
        )

    table = vendors.load()
    assert table, "rudnik.vendors.load() read no vendor"
    for vendor, entry in table.items():
        login = entry.get("login")
        assert isinstance(login, dict), f"vendor {vendor!r} has no login table"
        make = login.get("make")
        assert isinstance(make, str) and make, f"vendor {vendor!r} has no login.make"
        assert make in text, (
            f"README.md does not name {vendor}'s login verbatim: {make!r}"
        )

    for needle in ("./install.sh", "ivansttt"):
        assert needle in text, f"README.md does not say {needle!r}"

    # Spec 154: how far along the project is, right after the opening paragraph, as the version pyproject.toml gives.
    status = [i for i, line in enumerate(lines) if line.startswith("**Status**:")]
    assert status, "README.md has no line beginning **Status**:"
    assert "v0." in lines[status[0]], (
        f"the Status line does not name v0.: {lines[status[0]]!r}"
    )
    headings = [i for i, line in enumerate(lines) if line.startswith("## ")]
    assert headings and status[0] < headings[0], (
        "the Status line is not before the README's first section"
    )
    with PYPROJECT.open("rb") as f:
        pyproject = tomllib.load(f)
    version = pyproject["project"]["version"]
    assert version.startswith("0."), (
        f"pyproject.toml's version {version!r} is not the v0.x the README says"
    )

    # The Developing section, before When it stops, fences exactly the two lines that get the tools and run the gate.
    developing = [i for i in headings if lines[i].strip() == "## Developing"]
    assert developing, "README.md has no '## Developing' section"
    stops = [i for i in headings if lines[i].strip() == "## When it stops"]
    assert stops and developing[0] < stops[0], (
        "the Developing section is not before '## When it stops'"
    )
    end = next((i for i in headings if i > developing[0]), len(lines))
    _, shown = _fenced(lines[developing[0] + 1 : end])
    shown = [line.strip() for line in shown if line.strip()]
    assert shown == DEVELOP, (
        f"the Developing section fences {shown}, not {DEVELOP} in that order"
    )

    # Spec 159: the Plug-ins section, before Developing, names each folder of plugins/ and no other, and fences the
    # line that installs the kit with plug-ins; every ./plugins/<name> a fenced line shows is a package there.
    plugins = [i for i in headings if lines[i].strip() == "## Plug-ins"]
    assert plugins, "README.md has no '## Plug-ins' section"
    assert plugins[0] < developing[0], (
        "the Plug-ins section is not before '## Developing'"
    )
    end = next((i for i in headings if i > plugins[0]), len(lines))
    section = lines[plugins[0] + 1 : end]
    folders = {path.name for path in PLUGINS.iterdir() if path.is_dir()}
    assert folders, "plugins/ holds no folder"
    listed_plugins = set(PLUGIN_NAMED.findall("\n".join(section)))
    assert listed_plugins == folders, (
        f"the Plug-ins section names plugins/{sorted(listed_plugins - folders)} that are not folders and leaves out "
        f"plugins/{sorted(folders - listed_plugins)}"
    )
    _, install = _fenced(section)
    assert any(
        "uv tool install" in line and PLUGIN_PATH.search(line) and "--with" in line
        for line in install
    ), (
        f"the Plug-ins section fences no `uv tool install ... --with ./plugins/<name>` line: {install}"
    )
    for line in inside:
        for name in PLUGIN_PATH.findall(line):
            assert (PLUGINS / name / "pyproject.toml").is_file(), (
                f"README.md fences ./plugins/{name}, which holds no pyproject.toml: {line.strip()!r}"
            )
    # Spec 219: one table row per folder, the settings named as `[table] key`, and no one-line `[table] key = value`.
    rows = [line for line in section if line.startswith("|")]
    in_rows = {name for row in rows for name in PLUGIN_NAMED.findall(row)}
    assert folders <= in_rows, (
        f"the Plug-ins section has no table row for plugins/{sorted(folders - in_rows)}: {rows}"
    )
    flat = " ".join(" ".join(section).split())
    for setting in SETTINGS:
        assert setting in flat, f"the Plug-ins section does not name {setting!r}"
    pasted = [
        span
        for line in section
        if not FENCE.match(line)
        for span in SPAN.findall(line)
        if HEADER.search(span) and "=" in span
    ]
    assert not pasted, (
        f"the Plug-ins section shows `[table] key = value` examples, which are not TOML: {pasted}"
    )
    # Spec 179: More boxes and Update both name the one join command, and say what it does and that it needs uv.
    update = UPDATE.search(text)
    assert update, "README.md has no **Update** line"
    more = MORE_BOXES.search(text)
    assert more, "README.md has no **More boxes** line"
    joining = {}
    for entry, found in (("More boxes", more), ("Update", update)):
        joining[entry] = " ".join(found.group(1).split())  # a needle may wrap
        assert JOIN in joining[entry], (
            f"the {entry} text does not name {JOIN!r}: {joining[entry]!r}"
        )
    both = " ".join(joining.values())
    for needle in (r"plug-in", r"\badd", r"--yes", r"service", r"\buv\b"):
        assert re.search(needle, both), (
            f"More boxes and Update do not say {needle!r} of the join: {both!r}"
        )

    # Spec 175: Uninstall ends the service, the sandboxes, the command, the two folders and the images, in that order;
    # every name it gives is the one the kit uses.
    monkeypatch.setenv("HOME", str(tmp_path))
    for variable in ("RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.delenv(variable, raising=False)
    assert conf.config_dir() == tmp_path / ".config" / "rudnik", conf.config_dir()
    assert conf.state_path() == tmp_path / ".local" / "state" / "rudnik", (
        conf.state_path()
    )
    assert image.tag("x").startswith("rudnik:"), image.tag("x")
    assert sweep.OWNER_LABEL == "rudnik.owner", sweep.OWNER_LABEL
    assert service.UNIT == "rudnik.service", service.UNIT
    assert {"RUDNIK_CONFIG", "RUDNIK_STATE"} <= set(service.COPIED_PATHS), (
        service.COPIED_PATHS
    )
    with pytest.raises(cli.Refused) as refused:
        _ = service.main([])
    assert "remove" in str(refused.value).split(), str(refused.value)
    uninstall = UNINSTALL.search(text)
    assert uninstall, "README.md has no **Uninstall** text"
    said = " ".join(
        uninstall.group(0).split()
    )  # a needle may wrap where the text is reflowed
    needles = [
        f"systemctl --user show -p Environment {service.UNIT}",
        "rudnik service remove",
        f"--filter label={sweep.OWNER_LABEL} | xargs -r",
        "uv tool uninstall rudnik",
        "~/" + conf.config_dir().relative_to(tmp_path).as_posix(),
        "~/" + conf.state_path().relative_to(tmp_path).as_posix(),
        "--filter reference=" + image.tag("x").split(":")[0] + " | xargs -r",
        # Spec 268: what a fresh Arch VM still held after the steps above: the bases, the mount links, lingering.
        f"podman image rm {image.BASE}",
        f"each `from` a project's `{project.SETTINGS}` names",
        "for d in "
        + " ".join(mounts.FIXED_TEMPS)
        + ' $XDG_RUNTIME_DIR $TMPDIR $TEMP $TMP; do rm -rf "$d/'
        + mounts.MOUNT_LINKS.format(uid="$(id -u)")
        + '"; done',
        "sudo loginctl disable-linger $USER",
    ]
    at = 0
    for number, needle in enumerate(needles):
        found = said.find(needle, at)
        assert found >= 0, (
            f"the Uninstall text does not name {needle!r} after {needles[:number]}: {said}"
        )
        at = found + len(needle)
    for variable in ("RUDNIK_CONFIG", "RUDNIK_STATE", "docker"):
        assert variable in said, f"the Uninstall text does not name {variable}: {said}"

    # Those tools are the dev group, and every push and pull request runs the same two lines.
    dev = pyproject.get("dependency-groups", {}).get("dev", [])
    named = {
        match.group(0).lower()
        for entry in dev
        if isinstance(entry, str) and (match := PACKAGE.match(entry))
    }
    # Spec 365: Web Push needs cryptography, and tests load plug-ins from their folders without installing them, so the
    # dev group has it; the gate runs the setup of main's .rudnik.toml, so that line installs it too.
    tools = {"pytest", "pytest-xdist", "ruff", "rust-just", "cryptography"}
    assert tools <= named, (
        f"pyproject.toml's dependency-groups.dev lacks {sorted(tools - named)}: {dev}"
    )
    with (ROOT / ".rudnik.toml").open("rb") as f:
        kit_toml = tomllib.load(f)
    assert "cryptography" in str(kit_toml.get("setup", "")).split(), (
        f".rudnik.toml's setup does not install cryptography: {kit_toml.get('setup')!r}"
    )
    # The owner commits the workflow by hand (a build branch's token cannot push .github/workflows/); once it is there,
    # its run: lines are the README's two.
    if WORKFLOW.is_file():
        runs = [
            match.group(1)
            for line in WORKFLOW.read_text(encoding="utf-8").splitlines()
            if (match := RUN_LINE.match(line))
        ]
        assert runs == DEVELOP, (
            f"the workflow's run: lines are {runs}, not the README's {DEVELOP}"
        )

    # README_MAX_LINES is the README's one bound: the dated ones of specs 144 and 148 went with this change.
    report = (HERE / "test_readme_report.py").read_text(encoding="utf-8")
    assert not re.search(r"_BEFORE_14[48]", report), (
        "tests/test_readme_report.py still holds a README bound dated to spec 144 or 148"
    )

    privacy = subprocess.run(
        [sys.executable, str(PRIVACY), "README.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert privacy.returncode == 0, privacy.stdout + privacy.stderr


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, timeout=30, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _follow(script: str, checkout: Path, env: dict[str, str]) -> None:
    """The README's own lines, run as written in the user's checkout; each must succeed."""
    done = subprocess.run(
        ["sh", "-ec", script],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert done.returncode == 0, (
        f"README.md's lines for your own repository fail in a checkout:\n{script}\n{done.stdout}{done.stderr}"
    )


def test_the_readmes_own_push_reaches_main_after_add_and_after_the_kit_pushes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stranger with an up-to-date checkout runs `rudnik add`, says yes, and follows the README's shell lines for their
    own repository: the plan line reaches the remote's main on top of what add pushed. Done again after the kit has
    pushed to main on its own (an order or `Land` commit), the same lines still reach main, and nothing the kit
    pushed is lost."""
    lines = README.read_text(encoding="utf-8").splitlines()
    start = lines.index(FIRST_FEATURE)
    end = next(
        (n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")),
        len(lines),
    )
    _, inside = _fenced(lines[start:end])
    shell = [
        line.strip()
        for line in inside
        if line.strip()
        and not line.strip().startswith(("rudnik ", "#"))
        and not PLACEHOLDER.search(line)
    ]
    script = "\n".join(shell)
    assert "git push" in script, f"{FIRST_FEATURE} shows no `git push`: {shell}"
    wanted = next(
        (m.group(1) for line in shell if (m := re.search(r"'(- \[ \] [^']+)'", line))),
        None,
    )
    assert wanted, f"{FIRST_FEATURE} shows no open `- [ ] ` line to plan: {shell}"

    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    # The user's repository, with no .rudnik.toml and no specs/ORDER.md, and their checkout of it, up to date.
    bare = kit.remote(tmp_path, {"justfile": "check:\n    echo ok\n"})
    mine = kit.clone(bare, tmp_path / "mine", env)

    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n"))
    _ = capsys.readouterr()
    assert cli.main(["add", str(bare)]) == 0, capsys.readouterr()
    added = _git(env, "--git-dir", str(bare), "rev-parse", "main")
    _ = _git(env, "--git-dir", str(bare), "show", "main:.rudnik.toml")

    _follow(script, mine, env)
    plan = _git(env, "--git-dir", str(bare), "show", "main:PLAN.md").splitlines()
    assert wanted in plan, plan
    _ = _git(env, "--git-dir", str(bare), "merge-base", "--is-ancestor", added, "main")
    assert _git(env, "-C", str(mine), "status", "--porcelain") == ""

    # The kit pushes to main on its own while the user's checkout sits where it was: their next feature still lands.
    other = kit.clone(bare, tmp_path / "kit", env)
    (other / "specs" / "ORDER.md").write_text("next 2\n", encoding="utf-8")
    _ = _git(env, "-C", str(other), "commit", "-qam", "Land 1-the-feature-you-want")
    _ = _git(env, "-C", str(other), "push", "-q", "origin", "main")
    landed = _git(env, "--git-dir", str(bare), "rev-parse", "main")

    _follow(script, mine, env)
    plan = _git(env, "--git-dir", str(bare), "show", "main:PLAN.md").splitlines()
    assert plan.count(wanted) == 2, plan
    _ = _git(env, "--git-dir", str(bare), "merge-base", "--is-ancestor", landed, "main")
    assert _git(env, "--git-dir", str(bare), "show", "main:specs/ORDER.md") == "next 2"


def test_the_readme_names_what_add_pushes_and_what_runs_the_analysers() -> None:
    """Spec 299: "Nothing else" stands after what `rudnik add` and `rudnik push` push, and the analysers say what runs them."""
    text = README.read_text(encoding="utf-8")
    start = text.index("## What it does to your repository")
    section = text[start : text.index("\n## ", start + 1)]
    for path in (project.SETTINGS, order.ORDER, *add.SKILLS):
        assert f"`{path}`" in section, path
    assert section.index("`rudnik add` pushes") < section.index("Nothing else"), section
    assert section.index("`rudnik push` pushes") < section.index("Nothing else"), (
        section
    )
    analysers = next(
        line
        for line in text.splitlines()
        if "the analysers" in line and "pacman" in line
    )
    assert (
        "`plugins/analysers`" in analysers and "--with ./plugins/analysers" in analysers
    ), analysers
    assert (ROOT / "plugins" / "analysers" / "pyproject.toml").is_file()
    # The suite's set-up runs `python3 -m venv` on the host (rudnik/sandbox.py VENV_FIRST), which Debian and Ubuntu ship apart.
    developing = text[text.index("## Developing") : text.index("## When it stops")]
    assert "the package `python3-venv`" in developing, developing


def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
    """Spec 303: the analysers line gives, beside pacman's, the apt and dnf lines each verified on a fresh Ubuntu 24.04 and
    Fedora 43, and the release binaries gitleaks and osv-scanner come from there (Ubuntu's gitleaks 8.16 has no `dir`).
    The line grows and none is added (README.md stays 152 lines), its Arch text is as it was but for spec 310's dropped `semgrep`, and neither new package line
    is one of the prerequisites' sudo package commands, which the rehearsal holds to one a line."""
    lines = README.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 152, len(lines)
    analysers = next(
        line for line in lines if "the analysers" in line and "pacman" in line
    )
    arch = (
        "On a headless box `sudo loginctl enable-linger $USER` keeps the loop past logout; the analysers, which only the"
        " `plugins/analysers` plug-in runs (`--with ./plugins/analysers` on the install line under Plug-ins, or"
        " `--join`): `ruff`, `shellcheck`, `gitleaks` and `osv-scanner` by pacman, `pmd` 7 from its release zip"
        " (`pmd-dist-<version>-bin.zip` of github.com/pmd/pmd/releases unzipped, its `bin/pmd` linked into"
        " `~/.local/bin`, with `sudo pacman -S --needed --noconfirm jre-openjdk unzip curl`; the AUR's `pmd` fails to"
        " build and its `pmd-bin` is PMD 6), `basedpyright` by `uv tool install`."
    )
    assert analysers.startswith(arch + " "), ("the Arch text is unchanged", analysers)
    for named in (
        "sudo apt install -y shellcheck default-jre-headless unzip curl",
        "sudo dnf install -y ShellCheck java-25-openjdk-headless unzip curl",
        "gitleaks_<version>_linux_x64.tar.gz",
        "osv-scanner_linux_amd64",
    ):
        assert f"`{named}`" in analysers, (named, analysers)
    assert analysers.index("`sudo apt install") > analysers.index(
        "by `uv tool install`"
    ), (
        "the pacman lines come first, as the prerequisite lines do",
        analysers,
    )
    for prerequisite in (
        "sudo apt install -y git python3 podman curl ca-certificates",
        "sudo dnf install -y git python3 podman curl",
        "sudo pacman -Syu --needed --noconfirm git python podman curl",
    ):
        assert prerequisite not in analysers, (prerequisite, analysers)
        assert sum(prerequisite in line for line in lines) == 1, prerequisite
    # Spec 392: what a company box takes beside the analysers (a model server, the reviewer's build tools, an emulator's
    # libraries), Arch's line then Ubuntu's, each run as written on a fresh Arch and a fresh Ubuntu 24.04.
    company = next(line for line in lines if "**A company box**:" in line)
    for arch_line, ubuntu_line in (
        (
            "sudo pacman -S --needed --noconfirm ollama curl",
            "curl -fsSL https://ollama.com/install.sh | sh",
        ),
        (
            "sudo pacman -S --needed --noconfirm jdk-openjdk maven gradle kotlin dotnet-sdk jq curl",
            "sudo apt install -y default-jdk-headless maven jq unzip curl",
        ),
        (
            "sudo pacman -S --needed --noconfirm libpulse nss libxcomposite libxcursor libxdamage libxi libxtst libxkbfile alsa-lib curl",
            "sudo apt install -y libpulse0 libnss3 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libasound2t64 curl",
        ),
    ):
        assert f"`{arch_line}`" in company, (arch_line, company)
        assert company.index(f"`{ubuntu_line}`") > company.index(arch_line), (
            ubuntu_line,
            company,
        )
    for named in (
        "apt-cache pkgnames dotnet-sdk-",
        "gradle-<version>-bin.zip",
        "kotlin-compiler-<version>.zip",
    ):
        assert f"`{named}`" in company, (named, company)
    assert company.index("ollama pull") < company.index("--join"), company
    # Spec 394: the two steps an Ubuntu box still took by hand: the emulator's /dev/kvm, and the board started before its table.
    assert company.index("`sudo usermod -aG kvm $USER`") > company.index(
        "libasound2t64"
    ), company
    assert company.index(
        "`systemctl --user restart rudnik-board.service`"
    ) > company.index("`[board] listen`"), company


def test_the_readmes_board_row_gives_three_ways_in_and_what_web_push_needs() -> None:
    """Spec 373: the board's one Plug-ins row gives the three ways to its page, over SSH, on a company network (its own
    cert or one rudnik makes from the company CA, then `--pair`) and on a tailnet, and what Web Push needs; it no longer
    says the board listens on 127.0.0.1 only. The README gains no line, no Plug-ins span pastes `[table] key = value`,
    and the README and the tests that name the board's company names pass the privacy check.

    Spec 386: the README says how a company box is set up, as one run of sentences, `**A company box**:`, naming in the
    order the installer runs them the token in `keys.env`, the local model under `[seats.local]`, the install with
    `--join`, the board on the company's name (`[board] listen`) and `rudnik doctor` last."""
    text = README.read_text(encoding="utf-8")
    company = text.find("**A company box**:")
    assert company >= 0, "the README has no **A company box**: sentences"
    at = company
    for needle in (
        "keys.env",
        "[seats.local]",
        "--join",
        "[board] listen",
        "rudnik doctor",
    ):
        found = text.find(needle, at)
        assert found >= 0, (needle, text[company : company + 1200])
        at = found + len(needle)
    lines = text.splitlines()
    bound = re.search(
        r"^README_MAX_LINES = (\d+)$",
        (HERE / "test_creds.py").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert bound and int(bound.group(1)) == CREDS_MAX_LINES, bound
    assert len(lines) <= CREDS_MAX_LINES, len(lines)
    start = lines.index("## Plug-ins")
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    section = lines[start + 1 : end]
    rows = [
        line
        for line in section
        if line.startswith("|") and "board" in PLUGIN_NAMED.findall(line)
    ]
    assert len(rows) == 1, rows
    row = " ".join(rows[0].split())
    missing = [needle for needle in BOARD_ROW if needle not in row]
    assert not missing, (missing, row)
    assert LOOPBACK_ONLY not in row, row
    pasted = [
        span
        for line in section
        if not FENCE.match(line)
        for span in SPAN.findall(line)
        if HEADER.search(span) and "=" in span
    ]
    assert not pasted, pasted

    privacy = subprocess.run(
        [
            sys.executable,
            str(PRIVACY),
            "README.md",
            "tests/test_board.py",
            "tests/test_readme.py",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert privacy.returncode == 0, privacy.stdout + privacy.stderr
