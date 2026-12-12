"""The README, the only page a tester holds, names `rudnik report`; the package's description is that README, not a design doc that says nothing is built."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_readme_names_the_report_and_the_package_reads_it():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "rudnik report" in readme, (
        "README.md never names `rudnik report`: a tester cannot leave the evidence"
    )
    assert "rudnik-report.md" in readme, (
        "README.md never names the file `rudnik report` writes"
    )

    with (ROOT / "pyproject.toml").open("rb") as f:
        project = tomllib.load(f)["project"]
    assert project["readme"] == "README.md", (
        f"the package reads {project['readme']!r}, not README.md"
    )

    head = (
        (ROOT / "docs/design/product.md").read_text(encoding="utf-8").splitlines()[:5]
    )
    assert not any("Nothing here is built" in line for line in head), (
        "product.md still says nothing is built"
    )

    # Spec 400: v2's several people on one fleet are a design page, not code, and product.md's v2 table points at it.
    people = ROOT / "docs/design/people.md"
    assert people.is_file(), "docs/design/people.md does not exist"
    lines = people.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# Several people on one fleet (v2, not built)", lines[:1]
    assert len(lines) > 2 and lines[2].startswith(
        "Status: design only. Nothing on this page is built."
    ), lines[:3]
    headings = [line for line in lines if re.match(r"## \d+\. ", line)]
    assert headings == [
        "## 1. A person, and whose a spec is",
        "## 2. A person's own accounts and keys",
        "## 3. A fair share of the slots",
        "## 4. Act only on your own work",
        "## 5. The board, cut a person",
    ], headings
    rows = [
        line
        for line in (ROOT / "docs/design/product.md")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.startswith("| people |")
    ]
    assert rows and "people.md" in rows[0], (
        f"product.md has no `| people |` row naming people.md: {rows}"
    )
    privacy = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "privacy.py"), "docs/design/people.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert privacy.returncode == 0 and privacy.stdout == "", (
        privacy.stdout + privacy.stderr
    )


def test_the_first_feature_names_the_push_credential_before_rudnik_add():
    """Spec 144: a stranger reading "Your first feature" learns what `rudnik add` and the kit push with before running `add`."""
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.strip() == "## Your first feature"),
        None,
    )
    assert start is not None, "README.md has no '## Your first feature' section"
    add = next(
        (
            i
            for i in range(start, len(lines))
            if lines[i].lstrip().startswith("rudnik add ")
        ),
        None,
    )
    assert add is not None, "the first-feature section has no `rudnik add` line"
    before = "\n".join(lines[start:add])

    for needle, why in (
        ("tokens/", "the token folder under ~/.config/rudnik"),
        ("chmod 600", "the mode a token file must have"),
        ("passphrase", "an ssh key that needs no passphrase"),
    ):
        assert needle in before, (
            f"before the `rudnik add` line the README never names {needle!r} ({why})"
        )
    assert "tokens/<name>" in before, (
        "the token path is not given as tokens/<name>, keyed by the project's name"
    )
    assert "tokens/<host>" not in "\n".join(lines), (
        "the README keys the token by host; _token reads tokens/<project name>"
    )

    # `rudnik doctor` proves the remote takes a branch and names both remedies; it never says which credential it found.
    paragraphs = "\n".join(lines).lower().split("\n\n")
    for paragraph in paragraphs:
        if "doctor" not in paragraph:
            continue
        for claim in (
            "credential it found",
            "which credential",
            "names the credential",
            "credential found",
            "key it found",
            "token it found",
        ):
            assert claim not in paragraph, (
                f"the README says `rudnik doctor` reports the credential it found ({claim!r}); it does not"
            )


# A command that installs packages with a distribution's package manager.
PACKAGE_INSTALL = re.compile(
    r"\b(apt(-get)?|dnf|yum|zypper|apk)\s+(-\S+\s+)*install\b|\bpacman\s+-S"
)


def test_the_readme_installs_with_one_command_and_no_terminal():
    """Spec 148: `./install.sh --yes` is the one path with no terminal, and every prerequisite line asks nothing."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    lines = text.splitlines()

    assert "./install.sh --yes" in text, "README.md never names `./install.sh --yes`"
    runs_init = [line for line in lines if line.strip().startswith("rudnik init --yes")]
    assert not runs_init, (
        f"README.md still runs `rudnik init --yes` itself: {runs_init}"
    )

    # Every command the README gives, inline or in a fenced block, that installs packages.
    commands = re.findall(r"`([^`\n]+)`", text)
    fenced = False
    for line in lines:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            commands.append(line)
    installing = [command for command in commands if PACKAGE_INSTALL.search(command)]
    for manager in ("apt", "dnf", "pacman"):
        assert any(re.search(rf"\b{manager}\b", c) for c in installing), (
            f"README.md has no prerequisite line for {manager}: {installing}"
        )
    for command in installing:
        words = command.split()
        assert "curl" in words, (
            f"the prerequisite line does not install curl: {command!r}"
        )
        assert "-y" in words or "--noconfirm" in words, (
            f"the prerequisite line stops to ask with no one at the terminal: {command!r}"
        )
