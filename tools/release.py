#!/usr/bin/env python3
"""usage: release.py --words FILE [--if-new] — publish main's newest landing as one clean commit on the release repository, tagged on it and origin."""

import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

PRIVACY = Path(__file__).resolve().parent / "privacy.py"
WHO = {"NAME": "ivansttt", "EMAIL": "299481760+ivansttt@users.noreply.github.com"}
OWNER = {f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in WHO.items()}
READ_ROW = re.compile(r"(?m)^read-.*\n?")
CLAIM_ROW = re.compile(r"(?m)^(\S+) \S+ building$")
LAND = re.compile(r"Land (\S+)\n\nTested-On: ([0-9a-f]{40})\n")


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run as the no-reply owner, so a commit or a tag never carries a personal address."""
    env = os.environ | OWNER
    return subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


def _out(cwd: Path, *args: str) -> str:
    done = _run(cwd, *args)
    if done.returncode != 0:
        said = (done.stderr.strip().splitlines() or [""])[-1]
        raise SystemExit(f"release: {' '.join(args[:3])} failed: {said}")
    return done.stdout.strip()


def _said(src: Path, sha: str) -> str:
    return _out(src, "git", "log", "-1", "--format=%B", sha) + "\n"


def _row(src: Path, sha: str) -> bool:
    """A board row's commit: one parent, and specs/ORDER.md its one change (git diff-tree lists none for a merge or a root)."""
    return _out(src, "git", "diff-tree", "--name-only", "-r", sha).split()[1:] == [
        "specs/ORDER.md"
    ]


def _source(src: Path) -> tuple[str, str, str]:
    """HEAD checked (origin's main, clean, on a landing the gate passed); the landing, the tag and the release repository."""
    head = _out(src, "git", "rev-parse", "HEAD")
    if _out(src, "git", "ls-remote", "origin", "refs/heads/main")[:40] != head:
        raise SystemExit(f"release: HEAD {head[:12]} is not origin's main")
    if _out(src, "git", "status", "--porcelain", "--untracked-files=normal"):
        raise SystemExit("release: the tree is dirty")
    # Since 25 Nov 2026 GitHub Actions stays off here (its failure mails), so a release's proof is the gate's own green
    # `just check`: a `Land <spec>` merge of a gated branch onto its `Tested-On` main, and ORDER.md says it landed.
    # The board's rows (a take, a free, a stop) land on top as commits that change specs/ORDER.md alone: they are stepped
    # over by their shape, never their message, and the landing's own tree is released.
    land = head
    while _row(src, land):
        land = _out(src, "git", "rev-parse", f"{land}^")
    parents = _out(src, "git", "rev-parse", f"{land}^@").split()
    found = LAND.match(_said(src, land))
    order = _run(src, "git", "show", f"{land}:specs/ORDER.md").stdout.splitlines()
    if not (found and parents[:1] == [found[2]] and len(parents) == 2):
        raise SystemExit(f"release: {land[:12]} is not a landing the gate passed")
    if f"{found[1]} landed {parents[1][:12]}" not in order:
        raise SystemExit(f"release: ORDER.md does not say {found[1]} landed")
    meta = tomllib.loads((src / "pyproject.toml").read_text(encoding="utf-8"))
    return land, f"v{meta['project']['version']}", meta["project"]["urls"]["Repository"]


def _privacy(clone: Path, words: str, *args: str) -> None:
    done = _run(clone, sys.executable, str(PRIVACY), "--words", words, *args)
    if done.returncode != 0:
        hits = "; ".join(done.stdout.splitlines()) or done.stderr.strip()
        raise SystemExit(f"release: privacy refuses the release: {hits}")


def _stage(src: Path, land: str, clone: Path, url: str, words: str) -> str:
    """The release repository cloned with the landing's tree staged, ORDER.md's working rows settled; the tree id."""
    _ = _out(src, "git", "clone", "-q", url, str(clone))
    _ = _out(clone, "git", "rm", "-rq", "--ignore-unmatch", ".")
    _ = _out(src, "git", "archive", "-o", str(clone.parent / "tree.tar"), land)
    _ = _out(clone, "tar", "-xf", str(clone.parent / "tree.tar"))
    order = clone / "specs" / "ORDER.md"
    if order.is_file():
        rows = READ_ROW.sub("", order.read_text(encoding="utf-8"))
        _ = order.write_text(CLAIM_ROW.sub(r"\1 ready", rows), encoding="utf-8")
    _ = _out(clone, "git", "add", "-A", "--force")
    _privacy(clone, words)
    return _out(clone, "git", "write-tree")


def _commit(clone: Path, url: str, tree: str, tag: str, words: str) -> None:
    last = _run(clone, "git", "rev-parse", "--verify", "origin/main").stdout.split()
    parent = ["-p", *last] if last else []
    commit = _out(clone, "git", "commit-tree", tree, *parent, "-m", f"rudnik {tag[1:]}")
    _privacy(clone, words, "--commits", f"{commit}^!")
    refs = (f"{commit}:refs/heads/main", f"{commit}:refs/tags/{tag}")
    _ = _out(clone, "git", "push", url, "--atomic", *refs)


def release(src: Path, words: str) -> str:
    """Publish the landing HEAD is on; a release whose push to origin failed only gets origin's tag."""
    land, tag, url = _source(src)
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "release"
        tree = _stage(src, land, clone, url, words)
        held = _run(clone, "git", "rev-parse", f"refs/tags/{tag}^{{tree}}")
        if held.returncode != 0:
            _commit(clone, url, tree, tag, words)
        elif held.stdout.strip() != tree:
            raise SystemExit(f"release: {tag} on {url} holds another tree")
        elif _out(src, "git", "ls-remote", "origin", f"refs/tags/{tag}"):
            raise SystemExit(f"release: {tag} is already released")
    _ = _out(src, "git", "tag", "-f", tag, land)
    _ = _out(src, "git", "push", "origin", f"refs/tags/{tag}")
    return f"released {tag} to {url} and origin"


def main(argv: list[str]) -> int:
    new = "--if-new" in argv[:1] + argv[2:]  # after the two words or before them
    if new:
        argv = argv[:2] if argv[2:] == ["--if-new"] else argv[1:]
    if len(argv) != 2 or argv[0] != "--words" or not argv[1]:
        print("usage: release.py --words FILE [--if-new]", file=sys.stderr)
        return 2
    src = Path(_out(Path.cwd(), "git", "rev-parse", "--show-toplevel"))
    if new:  # spec 371: the owner's timer; a version whose tag is on origin is out, and nothing is cloned
        meta = tomllib.loads(_out(src, "git", "show", "HEAD:pyproject.toml"))
        tag = f"v{meta['project']['version']}"
        if _out(src, "git", "ls-remote", "origin", f"refs/tags/{tag}"):
            print(f"release: {tag} is out")
            return 0
    print(release(src, str(Path(argv[1]).resolve())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
