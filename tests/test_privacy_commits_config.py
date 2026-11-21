"""The commit check reads the same records whatever the repository's log settings print around them.

Every planted string is joined from parts, so this file passes the check it tests.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "tools" / "privacy.py"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

# A stand-in for gpg: it signs anything and calls every signature good, so no key is needed.
FAKE_GPG = """\
import sys
sys.stdin.read()
if "--verify" in sys.argv:
    sys.stdout.write("[GNUPG:] GOODSIG 0000000000000000 Signer\\n")
    sys.stderr.write("gpg: Good signature from Signer\\n")
else:
    sys.stderr.write("\\n[GNUPG:] SIG_CREATED D 22 8 00 0 0\\n")
    sys.stdout.write("-----BEGIN PGP SIGNATURE-----\\n\\nZmFrZQ==\\n-----END PGP SIGNATURE-----\\n")
"""


def _j(*parts: str) -> str:
    return "".join(parts)


def _git(env: dict[str, str], cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def test_a_signed_commit_under_show_signature_keeps_its_sha_and_fields(
    tmp_path: Path,
) -> None:
    env = kit.home(tmp_path)
    words = tmp_path / "private-words"
    words.write_text("", encoding="utf-8")
    env["RUDNIK_PRIVATE_WORDS"] = str(words)
    gpg = tmp_path / "fake-gpg"
    gpg.write_text(f"#!{sys.executable}\n{FAKE_GPG}", encoding="utf-8")
    gpg.chmod(0o700)

    work = tmp_path / "work"
    _git(env, tmp_path, "init", "-q", "-b", "main", str(work))
    for key, value in (
        ("gpg.program", str(gpg)),
        ("user.signingkey", "0"),
        ("log.showSignature", "true"),
    ):
        _git(env, work, "config", key, value)
    owner = _j("ivansttt", "@", "users.noreply", ".github.com")
    env.update(
        GIT_AUTHOR_NAME="Alice Smith",
        GIT_AUTHOR_EMAIL=_j("alice.smith", "@", "fast", "mail", ".com"),
        GIT_COMMITTER_NAME="ivansttt",
        GIT_COMMITTER_EMAIL=owner,
    )
    _git(env, work, "commit", "-q", "-S", "--allow-empty", "-m", "Add the notes")
    sha = _git(env, work, "rev-parse", "HEAD")
    # The setting is live: git log prints the signature check before the commit.
    assert "Good signature" in _git(env, work, "log", "-1", "--format=%H")

    hit = subprocess.run(
        [sys.executable, str(TOOL), "--commits", "HEAD"],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )
    assert hit.returncode == 1, (hit.stdout, hit.stderr)
    assert hit.stdout.splitlines() == [f"{sha}:author: email"], hit.stdout
