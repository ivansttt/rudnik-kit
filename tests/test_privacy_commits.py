"""The privacy check reads commit metadata: a mailbox or a private word in a commit is refused, the owner passes.

Every planted string is joined from parts, so this file passes the check it tests.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOL = ROOT / "tools" / "privacy.py"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit


def _j(*parts: str) -> str:
    return "".join(parts)


def _git(env: dict[str, str], cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _commit(
    env: dict[str, str],
    cwd: Path,
    message: str,
    author: tuple[str, str],
    committer: tuple[str, str],
) -> str:
    """Commit under the given author and committer identities; the commit's full sha."""
    who = dict(env)
    who.update(
        GIT_AUTHOR_NAME=author[0],
        GIT_AUTHOR_EMAIL=author[1],
        GIT_COMMITTER_NAME=committer[0],
        GIT_COMMITTER_EMAIL=committer[1],
    )
    _git(who, cwd, "commit", "-q", "--allow-empty", "-m", message)
    return _git(env, cwd, "rev-parse", "HEAD")


def _check(
    env: dict[str, str], cwd: Path, *args: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )


def test_commits_refuses_a_mailbox_and_passes_the_allowed_identity(
    tmp_path: Path,
) -> None:
    env = kit.home(tmp_path)

    # The private list lives in the test's own folder, outside the repository.
    word = _j("zel", "vor", "an")
    words = tmp_path / "private-words"
    words.write_text(word + "\n", encoding="utf-8")
    env["RUDNIK_PRIVATE_WORDS"] = str(words)

    work = tmp_path / "work"
    _git(env, tmp_path, "init", "-q", "-b", "main", str(work))
    (work / "README.md").write_text("# demo\n", encoding="utf-8")
    _git(env, work, "add", "README.md")

    owner = ("ivansttt", _j("ivansttt", "@", "users.noreply", ".github.com"))

    # A root commit authored and committed by the owner, with a clean message, passes.
    root = _commit(env, work, "Start the demo\n\nA first README.", owner, owner)
    clean = _check(env, work, "--commits", "HEAD")
    assert clean.returncode == 0, (clean.stdout, clean.stderr)
    assert clean.stdout.strip() == "", clean.stdout

    # A commit whose author address is a real mailbox, committed by the owner.
    mailbox = ("Alice Smith", _j("alice.smith", "@", "fast", "mail", ".com"))
    authored = _commit(env, work, "Add the notes", mailbox, owner)

    # A commit by the owner whose message names a private-list word on a later line.
    told = _commit(
        env, work, _j("Tidy the notes\n\nAsk ", word.upper(), " first."), owner, owner
    )

    hit = _check(env, work, "--commits", "HEAD")
    out = hit.stdout + hit.stderr
    assert hit.returncode == 1, (hit.stdout, hit.stderr)
    lines = {line for line in hit.stdout.splitlines() if line.strip()}
    assert lines == {
        f"{authored}:author: email",
        f"{told}:message: private-list",
    }, hit.stdout
    assert len(authored) == len(told) == 40
    assert root not in hit.stdout, hit.stdout
    # The word is never printed, in any case.
    assert word.lower() not in out.lower(), out

    # The root commit alone, by its sha, is still clean.
    alone = _check(env, work, "--commits", root)
    assert alone.returncode == 0, (alone.stdout, alone.stderr)
