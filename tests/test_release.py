"""The release (spec 199): one clean commit on the release repository and `v<version>` on both remotes; its proof (spec 295) is
the gate's own landing, `Land <spec>`, not a GitHub check run; the board's rows on top of it are stepped over (spec 296).

Every private string is joined from parts, so this file passes tools/privacy.py.
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOL = ROOT / "tools" / "release.py"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit

KIT = "https://github.com/ivansttt/rudnik-kit"
CORE = "https://github.com/ivansttt/rudnik-core"
OWNER = "ivansttt <299481760+ivansttt@users.noreply.github.com>"


def _j(*parts: str) -> str:
    return "".join(parts)


def _git(env: dict[str, str], cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _release(env: dict[str, str], src: Path, words: Path) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(TOOL), "--words", str(words)],
        cwd=src,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=50,
    )
    return done.returncode, done.stdout + done.stderr


def _land(env: dict[str, str], src: Path, spec: str, row: bool = True) -> str:
    """HEAD's commit as the board lands it: `Land <spec>` merging it onto its parent, ORDER.md naming it landed (unless not row)."""
    main, head = _git(env, src, "rev-parse", "HEAD^", "HEAD").split()
    order = src / "specs" / "ORDER.md"
    order.parent.mkdir(exist_ok=True)
    rows = order.read_text(encoding="utf-8") if order.is_file() else ""
    _ = order.write_text(rows + f"{spec} landed {head[:12]}\n" * row, encoding="utf-8")
    _git(env, src, "add", "specs/ORDER.md")
    tree = _git(env, src, "write-tree")
    text = f"Land {spec}\n\nTested-On: {main}\nTests: the whole suite"
    land = _git(env, src, "commit-tree", tree, "-p", main, "-p", head, "-m", text)
    _git(env, src, "reset", "-q", "--hard", land)
    _git(env, src, "push", "-q", "origin", "main")
    return land


def _bump(env: dict[str, str], src: Path, version: str, base: str) -> None:
    text = re.sub(r'(?m)^version = ".*"$', f'version = "{version}"', base)
    (src / "pyproject.toml").write_text(text, encoding="utf-8")
    _git(env, src, "commit", "-q", "-am", f"bump to {version}")
    _ = _land(env, src, f"9-bump-{version}")


def _refused(
    env: dict[str, str], src: Path, words: Path, release: Path, *named: str
) -> None:
    refs = _git(env, release, "for-each-ref")
    code, out = _release(env, src, words)
    assert code == 1, out
    assert len(out.strip().splitlines()) == 1, out
    assert all(name in out for name in named), out
    assert _git(env, release, "for-each-ref") == refs, out


def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_both(
    tmp_path: Path,
) -> None:
    # One name serves readers, installs and the tool.
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    urls = project["project"]["urls"]
    assert (urls["Repository"], urls["Issues"]) == (KIT, f"{KIT}/issues"), urls
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"```sh\ngit clone {KIT}\ncd rudnik-kit\n./install.sh\n```" in readme
    conf = (HERE / "test_conf.py").read_text(encoding="utf-8")
    assert f'REPOSITORY = "{KIT}"' in conf

    # A temp HOME whose git config sends the release URL to a bare `release` and origin's URL to a bare origin.
    env = kit.home(tmp_path)
    del env["GIT_CONFIG_GLOBAL"]
    personal = _j("ana.kova", "c", "@", "posta", ".hr")
    env.update(GIT_AUTHOR_EMAIL=personal, GIT_COMMITTER_EMAIL=personal)
    release = tmp_path / "release.git"
    origin = tmp_path / "ivansttt" / "rudnik-core.git"
    for bare in (release, origin):
        _git(env, tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    gitconfig = Path(env["HOME"]) / ".gitconfig"
    gitconfig.write_text(
        f'[url "{release}"]\n\tinsteadOf = {KIT}\n[url "{origin}"]\n\tinsteadOf = {CORE}\n',
        encoding="utf-8",
    )
    # No gh on PATH: the proof is the gate's landing, read from git alone.
    (tmp_path / "bin" / "gh").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (tmp_path / "bin" / "gh").chmod(0o755)

    # 1. A source repository: two commits by a personal address, an archive/x tag, a box's claim rows in ORDER.md.
    box = _j("rov", "ka-07")
    word = _j("braz", "dica")
    words = tmp_path / "words"
    words.write_text(f"{box}\n{word}\n", encoding="utf-8")
    src = tmp_path / "src"
    _git(env, tmp_path, "init", "-q", "-b", "main", str(src))
    base = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    (src / "pyproject.toml").write_text(
        re.sub(r'(?m)^version = ".*"$', 'version = "0.1.0"', base), encoding="utf-8"
    )
    (src / "tools").mkdir()
    privacy = (ROOT / "tools" / "privacy.py").read_text(encoding="utf-8")
    (src / "tools" / "privacy.py").write_text(privacy, encoding="utf-8")
    (src / "specs").mkdir()
    order = f"read-008-b {box} 1795183931\nnext 9\n007-a {box} building\n006-c landed 4a30e38ebcd1\n"
    (src / "specs" / "ORDER.md").write_text(order, encoding="utf-8")
    _git(env, src, "add", "-A")
    _git(env, src, "commit", "-q", "-m", "first")
    _git(env, src, "tag", "archive/x")
    (src / "README.md").write_text("# demo\n", encoding="utf-8")
    _git(env, src, "add", "-A")
    _git(env, src, "commit", "-q", "-m", "second")
    _git(env, src, "remote", "add", "origin", CORE)
    _git(env, src, "push", "-q", "origin", "main", "archive/x")
    second = _git(env, src, "rev-parse", "HEAD")
    _ = _land(env, src, "008-b")
    history = _git(env, src, "rev-list", "HEAD").split()
    head = history[0]

    code, out = _release(env, src, words)
    assert code == 0, out
    first = _git(env, release, "rev-parse", "main")
    assert _git(env, release, "rev-list", "--all").split() == [first]
    assert _git(env, release, "tag").split() == ["v0.1.0"]
    assert _git(env, release, "rev-parse", "v0.1.0^{commit}") == first
    shown = _git(env, release, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%s|%P", first)
    assert shown == f"{OWNER}|{OWNER}|rudnik 0.1.0|", shown
    taggers = _git(env, release, "for-each-ref", "--format=%(taggeremail)", "refs/tags")
    assert set(taggers.split()) <= {OWNER.split(" ")[1]}, taggers
    # HEAD's tree, but ORDER.md's working rows: a read- row dropped, a claimed row `<slug> ready`.
    released = _git(env, release, "ls-tree", "-r", first).splitlines()
    ours = _git(env, src, "ls-tree", "-r", "HEAD").splitlines()
    assert [r for r in released if not r.endswith("specs/ORDER.md")] == [
        r for r in ours if not r.endswith("specs/ORDER.md")
    ]
    shipped = _git(env, release, "show", f"{first}:specs/ORDER.md") + "\n"
    landed = f"006-c landed 4a30e38ebcd1\n008-b landed {second[:12]}\n"
    assert shipped == "next 9\n007-a ready\n" + landed, shipped
    assert _git(env, origin, "rev-parse", "v0.1.0^{commit}") == head
    for sha in history:
        assert (
            subprocess.run(
                ["git", "cat-file", "-e", sha], cwd=release, env=env, check=False
            ).returncode
            != 0
        ), sha

    # 2. 0.1.1 with origin refusing every push: the release repository gets it, origin is named; the rerun only tags origin.
    # Spec 296: two board rows on top of its landing, each a commit of ORDER.md alone, are stepped over: the landing is released.
    _bump(env, src, "0.1.1", base)
    bumped = _git(env, src, "rev-parse", "HEAD")
    for row, said in ((f"014-d {box} building", "takes"), ("014-d ready", "frees")):
        rows = (src / "specs" / "ORDER.md").read_text(encoding="utf-8")
        (src / "specs" / "ORDER.md").write_text(rows + row + "\n", encoding="utf-8")
        _git(env, src, "commit", "-q", "-am", f"{box} {said} a spec")
    _git(env, src, "push", "-q", "origin", "main")
    hook = origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    code, out = _release(env, src, words)
    assert code == 1 and "origin" in out, out
    second = _git(env, release, "rev-parse", "main")
    assert _git(env, release, "rev-parse", "v0.1.1^{commit}") == second
    assert (
        _git(env, release, "log", "-1", "--format=%P|%s", second)
        == f"{first}|rudnik 0.1.1"
    )
    assert "v0.1.1" not in _git(env, origin, "tag").split()
    assert "014-d" not in _git(env, release, "show", f"{second}:specs/ORDER.md")
    hook.unlink()
    code, out = _release(env, src, words)
    assert code == 0, out
    assert _git(env, release, "rev-list", "main").split() == [second, first]
    assert _git(env, origin, "rev-parse", "v0.1.1^{commit}") == bumped

    # 3. The same version again is refused, naming the tag; 6. the release repository is unchanged.
    _refused(env, src, words, release, "v0.1.1")

    # 4. A HEAD the gate did not land is refused, naming it: a commit pushed by hand (one that writes ORDER.md as well is no
    # board row, and a board row on top of it is stepped over only to it), a `Land` whose ORDER.md lacks its row, a `Land`
    # whose Tested-On is not its first parent.
    _bump(env, src, "0.1.2", base)
    (src / "hand.md").write_text("# by hand\n", encoding="utf-8")
    rows = (src / "specs" / "ORDER.md").read_text(encoding="utf-8")
    (src / "specs" / "ORDER.md").write_text(rows + "015-e ready\n", encoding="utf-8")
    _git(env, src, "add", "hand.md", "specs/ORDER.md")
    _git(env, src, "commit", "-q", "-m", "Land 010-hand")
    hand = _git(env, src, "rev-parse", "HEAD")
    (src / "specs" / "ORDER.md").write_text(
        rows + f"015-e {box} building\n", encoding="utf-8"
    )
    _git(env, src, "commit", "-q", "-am", f"{box} takes a spec")
    _git(env, src, "push", "-q", "origin", "main")
    _refused(env, src, words, release, "not a landing the gate passed", hand[:12])
    _ = _land(env, src, "011-rowless", row=False)
    _refused(env, src, words, release, "ORDER.md", "011-rowless")
    (src / "hand.md").write_text("# by hand again\n", encoding="utf-8")
    _git(env, src, "commit", "-q", "-am", "again")
    land = _land(env, src, "012-mistested")
    text = f"Land 012-mistested\n\nTested-On: {land}\n"
    forged = _git(
        env,
        src,
        "commit-tree",
        "HEAD^{tree}",
        "-p",
        "HEAD^",
        "-p",
        "HEAD^2",
        "-m",
        text,
    )
    _git(env, src, "reset", "-q", "--hard", forged)
    _git(env, src, "push", "-q", "-f", "origin", "main")
    _refused(env, src, words, release, "not a landing the gate passed")

    # 5. A private word in a tracked file is refused by file and line, never the word; ORDER.md's claim rows are no hit.
    (src / "notes.md").write_text(f"# notes\nsee {word} here\n", encoding="utf-8")
    _git(env, src, "add", "notes.md")
    _git(env, src, "commit", "-q", "-m", "notes")
    _ = _land(env, src, "013-notes")
    refs = _git(env, release, "for-each-ref")
    code, out = _release(env, src, words)
    assert code == 1 and "notes.md:2" in out, out
    assert word not in out.lower() and box not in out.lower(), out
    assert "ORDER.md" not in out, out
    assert _git(env, release, "for-each-ref") == refs, out


def _world(
    tmp_path: Path, head: str, gitconfig: str
) -> tuple[dict[str, str], Path, Path, Path]:
    """A green source repository with origin, a release repository whose HEAD names `head`, a words file."""
    env = kit.home(tmp_path)
    del env["GIT_CONFIG_GLOBAL"]
    release, origin = tmp_path / "release.git", tmp_path / "origin.git"
    _git(env, tmp_path, "init", "-q", "--bare", "-b", head, str(release))
    _git(env, tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    (Path(env["HOME"]) / ".gitconfig").write_text(
        f'[url "{release}"]\n\tinsteadOf = {KIT}\n[url "{origin}"]\n\tinsteadOf = {CORE}\n'
        + gitconfig,
        encoding="utf-8",
    )
    words = tmp_path / "words"
    words.write_text(_j("braz", "dica") + "\n", encoding="utf-8")
    src = tmp_path / "src"
    _git(env, tmp_path, "init", "-q", "-b", "main", str(src))
    (src / "tools").mkdir()
    privacy = (ROOT / "tools" / "privacy.py").read_text(encoding="utf-8")
    (src / "tools" / "privacy.py").write_text(privacy, encoding="utf-8")
    (src / "README.md").write_text("# demo\n", encoding="utf-8")
    base = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    seed = re.sub(r'(?m)^version = ".*"$', 'version = "0.0.9"', base)
    (src / "pyproject.toml").write_text(seed, encoding="utf-8")
    _git(env, src, "add", "-A")
    _git(env, src, "commit", "-q", "-m", "first")
    _git(env, src, "remote", "add", "origin", CORE)
    _bump(env, src, "0.1.0", base)
    return env, src, release, words


def test_a_release_carries_every_tracked_file_whatever_the_ignore_rules(
    tmp_path: Path,
) -> None:
    # The owner's global excludes and the tree's own .gitignore both name tracked files.
    excludes = tmp_path / "excludes"
    excludes.write_text("README.md\n", encoding="utf-8")
    env, src, release, words = _world(
        tmp_path, "main", f"[core]\n\texcludesFile = {excludes}\n"
    )
    (src / ".gitignore").write_text("tools/\n", encoding="utf-8")
    _git(env, src, "add", ".gitignore")
    _git(env, src, "commit", "-q", "-m", "ignore")
    _ = _land(env, src, "010-ignore")

    code, out = _release(env, src, words)
    assert code == 0, out
    released = _git(env, release, "ls-tree", "-r", "--name-only", "v0.1.0")
    ours = _git(env, src, "ls-tree", "-r", "--name-only", "HEAD")
    assert released.split() == ours.split(), released


def test_the_next_release_follows_main_when_the_release_repository_head_is_another_branch(
    tmp_path: Path,
) -> None:
    env, src, release, words = _world(tmp_path, "master", "")
    code, out = _release(env, src, words)
    assert code == 0, out
    first = _git(env, release, "rev-parse", "main")

    _bump(env, src, "0.1.1", (src / "pyproject.toml").read_text(encoding="utf-8"))
    code, out = _release(env, src, words)
    assert code == 0, out
    second = _git(env, release, "rev-parse", "main")
    assert _git(env, release, "rev-list", "main").split() == [second, first]
    assert _git(env, release, "rev-parse", "v0.1.1^{commit}") == second


def test_if_new_releases_a_new_version_once_and_then_says_it_is_out(
    tmp_path: Path,
) -> None:
    # Spec 371: `--if-new` is what the owner's timer runs every 15 minutes; a tag already on origin is a quiet exit 0.
    env, src, release, words = _world(tmp_path, "main", "")
    _bump(env, src, "0.9.0", (src / "pyproject.toml").read_text(encoding="utf-8"))

    def run(*args: str) -> tuple[int, str, str]:
        done = subprocess.run(
            [sys.executable, str(TOOL), *args],
            cwd=src,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=50,
        )
        return done.returncode, done.stdout, done.stderr

    # A landing at 0.9.0 with no tag: released; the flag comes after the two words or before them.
    code, out, err = run("--words", str(words), "--if-new")
    assert code == 0, (out, err)
    assert _git(env, release, "rev-parse", "--verify", "refs/tags/v0.9.0")
    first = _git(env, release, "rev-parse", "main")

    # The same HEAD again: its tag is on origin, so it is out and nothing moves.
    code, out, err = run("--if-new", "--words", str(words))
    assert code == 0, (out, err)
    assert out.strip() == "release: v0.9.0 is out", (out, err)
    assert _git(env, release, "rev-parse", "main") == first

    # A HEAD that is not origin's main, its version untagged: refused as today.
    text = (src / "pyproject.toml").read_text(encoding="utf-8")
    (src / "pyproject.toml").write_text(
        re.sub(r'(?m)^version = ".*"$', 'version = "0.9.1"', text), encoding="utf-8"
    )
    _git(env, src, "commit", "-q", "-am", "bump to 0.9.1, never pushed")
    head = _git(env, src, "rev-parse", "HEAD")
    code, out, err = run("--words", str(words), "--if-new")
    assert code != 0, (out, err)
    assert f"release: HEAD {head[:12]} is not origin's main" in out + err, (out, err)
    assert _git(env, release, "rev-parse", "main") == first

    # The ready bar's §4 gives the timer that runs it, and promises no time.
    ready = (ROOT / "docs" / "ready").with_suffix(".md").read_text(encoding="utf-8")
    going = ready.split("\n## 4.", 1)[1].split("\n## ", 1)[0]
    for said in (
        "--if-new",
        "OnCalendar=*:0/15",
        "WorkingDirectory=",
        "rudnik-release.timer",
    ):
        assert said in going, said
    promise = r"(?i)\bwithin\s+(\d+|a|an|one|two|fifteen|the next)\b|\bat most \d+ ?min"
    assert re.search(promise, going) is None, re.search(promise, going)
