"""`rudnik add` edges the locked walk leaves out: the project's name and the refusal for a missing credential."""

import subprocess
from pathlib import Path

import pytest

from rudnik import cli, project
from rudnik.verbs import add

TOKEN = "example-token"


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://git.example.invalid/kit/widget.git", "widget"),
        ("git@git.example.invalid:kit/widget.git", "widget"),
        ("/srv/repos/widget/", "widget"),
        ("https://example.com/team/.widget.git", ".widget"),
        ("https://example.com/team/café.git", "café"),
        ("https://example.com/team/a:b.git", "a:b"),
        ("git.example.invalid:widget.git", "widget"),
    ],
)
def test_the_name_is_the_last_part_without_git(url: str, name: str) -> None:
    assert add._name(url) == name  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    "url",
    ["https://git.example.invalid/.git", "https://git.example.invalid/team/.."],
)
def test_a_url_with_no_name_is_refused(url: str) -> None:
    with pytest.raises(cli.Refused, match="no project name"):
        _ = add._name(url)  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    "url",
    [
        "https://[::1]/team/widget.git",
        "https://git.example.invalid:8443/team/widget.git",
        "https://kit@git.example.invalid/team/widget.git",
    ],
)
def test_git_matches_the_token_header_to_the_remote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_CONFIG_COUNT", raising=False)
    tokens = tmp_path / "config" / "tokens"
    tokens.mkdir(parents=True)
    (tokens / "widget").write_text(TOKEN + "\n", encoding="utf-8")
    (tokens / "widget").chmod(0o600)
    found = subprocess.run(
        ["git", "config", "--get-urlmatch", "http.extraheader", url],
        env=project.env("widget", url),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert found.returncode == 0, found.stderr
    assert found.stdout.startswith("Authorization: Basic ")


def test_a_missing_credential_names_both_fixes() -> None:
    said = "git push from /x: fatal: could not read Username for 'https://git.example.invalid'"
    refused = add._refusal("widget", said)  # pyright: ignore[reportPrivateUsage]
    assert "ssh key that needs no passphrase" in str(refused)
    assert "tokens/widget" in str(refused)
    assert "600" in str(refused)


def test_another_failure_is_passed_on_as_it_is() -> None:
    said = "git push from /x: remote: hook declined"
    assert str(add._refusal("widget", said)) == said  # pyright: ignore[reportPrivateUsage]
