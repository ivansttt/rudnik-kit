"""The privacy check: a planted private detail is refused by its rule, a clean tree and this repository pass.

Every planted string is joined from parts, so this file passes the check it tests.
"""

import os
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


def _git(env: dict[str, str], cwd: Path, *args: str) -> None:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)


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


def test_a_planted_private_detail_is_refused_by_its_rule_and_a_clean_tree_passes(
    tmp_path: Path,
) -> None:
    env = kit.home(tmp_path)

    # A clean tree: a placeholder home path, an example.com address, the kit's address and the owner's no-reply address.
    clean = {
        "README.md": _j(
            "# demo\n",
            "Clone it to /home/<name>/code/demo.\n",
            "Write to someone@example.com.\n",
            "The kit commits as kit@example.invalid.\n",
            "Copyright (c) 2026 ivansttt, ivansttt@users.noreply.github.com\n",
        ),
        "src/app.py": "print('hello')\n",
    }
    work = kit.clone(kit.remote(tmp_path, clean), tmp_path / "work", env)

    # The private list lives in the test's own folder, outside the repository.
    word = "zelvoran"
    words = tmp_path / "private-words"
    words.write_text(word + "\n", encoding="utf-8")
    env["RUDNIK_PRIVATE_WORDS"] = str(words)

    # One planted file a text rule, each on line 2 under a clean first line.
    planted = {
        "tailnet.md": ("tailnet", _j("box.", "tail0abc1", ".ts", ".net")),
        "home.md": ("home-path", _j("/ho", "me/", "alice", "/code/demo")),
        "ip.md": ("private-ip", _j("192.", "168.", "1.20")),
        "mail.md": ("email", _j("alice.smith", "@", "fastmail", ".com")),
        "token.md": ("secret", _j("gh", "p_", "a1B2" * 9)),
        "plan.md": ("private-list", _j("ask ", word.upper(), " first")),
    }
    for name, (_, text) in planted.items():
        (work / name).write_text("notes\nsee " + text + " here\n", encoding="utf-8")
    # A word of a second list, on line 2 of a file no rule of the first list refuses.
    other = "quorvesk"
    (work / "roster.md").write_text(f"notes\nsee {other} here\n", encoding="utf-8")
    # The file-level rules: a clean file under ref/ and a file that is not UTF-8.
    ref_dir = "re" + "f"
    (work / ref_dir / "kit").mkdir(parents=True)
    (work / ref_dir / "kit" / "notes.md").write_text("notes\n", encoding="utf-8")
    (work / "blob.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\xff\xfe\x80\x81")
    _git(env, work, "add", "-A")
    _git(env, work, "commit", "-q", "-m", "plant")

    hit = _check(env, work)
    out = hit.stdout + hit.stderr
    assert hit.returncode == 1, out
    expected = sorted(
        [f"{name}:2: {rule}" for name, (rule, _) in planted.items()]
        + [f"{ref_dir}/kit/notes.md:0: reference", "blob.bin:0: binary"]
    )
    assert hit.stdout.splitlines() == expected, out
    assert word not in out.lower(), out

    # A list file that is named but missing stops the check.
    gone = {**env, "RUDNIK_PRIVATE_WORDS": str(tmp_path / "no-such-list")}
    missing = _check(gone, work)
    assert missing.returncode == 2, missing.stdout + missing.stderr
    assert len(missing.stderr.strip().splitlines()) == 1, missing.stderr

    # --words names the list instead: the environment's list is not read, so plan.md's word is no hit,
    # the second list's word is, and the other rules still run. Neither word is printed.
    second = tmp_path / "second-words"
    second.write_text(other + "\n", encoding="utf-8")
    named = _check(env, work, "--words", str(second))
    out = named.stdout + named.stderr
    assert named.returncode == 1, out
    instead = sorted(
        [line for line in expected if not line.startswith("plan.md:")]
        + ["roster.md:2: private-list"]
    )
    assert named.stdout.splitlines() == instead, out
    assert word not in out.lower() and other not in out.lower(), out

    # --words naming a missing file stops the check, as a missing named list does.
    absent = _check(env, work, "--words", str(tmp_path / "no-such-words"))
    assert absent.returncode == 2, absent.stdout + absent.stderr
    assert len(absent.stderr.strip().splitlines()) == 1, absent.stderr

    # The same tree without the planted files passes, with the list and with none at all.
    _git(env, work, "rm", "-q", "-r", *planted, ref_dir, "blob.bin", "roster.md")
    _git(env, work, "commit", "-q", "-m", "unplant")
    passed = _check(env, work)
    assert passed.returncode == 0, passed.stdout + passed.stderr
    no_list = {k: v for k, v in env.items() if k != "RUDNIK_PRIVATE_WORDS"}
    bare = _check(no_list, work)
    assert bare.returncode == 0, bare.stdout + bare.stderr
    assert len(bare.stderr.strip().splitlines()) == 1, bare.stderr


def test_this_repository_passes_its_own_check(tmp_path: Path) -> None:
    # The real environment: the machine's private list is read when it has one.
    done = _check(dict(os.environ), ROOT)
    assert done.returncode == 0, done.stdout + done.stderr

    # The release's list: the hosts this history names ("<host> takes a spec") and the trial's word.
    # Only specs/ORDER.md's claim rows may hold them; the release rewrites those.
    subjects = subprocess.run(
        ["git", "log", "--format=%s", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    suffix = " takes a spec"
    hosts = sorted({s[: -len(suffix)] for s in subjects if s.endswith(suffix)})
    words = tmp_path / "words"
    words.write_text("".join(f"{h}\n" for h in hosts) + "p[i]lot\n", encoding="utf-8")
    release = _check(dict(os.environ), ROOT, "--words", str(words))
    stray = [
        line
        for line in release.stdout.splitlines()
        if not line.startswith("specs/ORDER.md:")
    ]
    assert stray == [], release.stdout + release.stderr

    # The private kit's copies are not in the tree, and a kit that writes them again adds nothing.
    tracked = subprocess.run(
        ["git", "ls-files", ".claude/skills", ".claude/kit-copies"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert tracked == "", tracked
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {".claude/skills/", ".claude/kit-copies"} <= set(ignored), ignored

    # The budget walk allows the --words growth and the release tool's, and says why.
    budget = (HERE / "test_module_budget.py").read_text(encoding="utf-8")
    assert "# Spec 195's --words grows tools/ by +20 at most: 1747 + 20." in budget
    grant = "# Spec 199's release tool grows tools/ by +100 at most: 1767 + 100."
    bound = 'glob("tools/*.*")) <= 1867'
    assert grant in budget and bound in budget, budget
    assert budget.index(grant) < budget.index(bound)
