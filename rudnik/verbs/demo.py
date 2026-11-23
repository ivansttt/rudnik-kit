"""Make a project with one feature to land, beside a bare remote of its own, and add it: `rudnik demo [folder]`."""

import os
import subprocess
import tempfile
from pathlib import Path

from rudnik import cli, gate, project, role, route
from rudnik.verbs import add

DEFAULT_FOLDER = "rudnik-demo"
BARE = "rudnik-demo.git"
BRANCH = "main"
ONE_FAMILY = "one-family"
# `git rev-parse --local-env-vars` but the configuration ones, and GIT_NAMESPACE, which moves every ref.
REPOSITORY_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_IMPLICIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
    "GIT_NO_REPLACE_OBJECTS",
    "GIT_REPLACE_REF_BASE",
    "GIT_PREFIX",
    "GIT_NAMESPACE",
)
WORDS = '''"""Count the words of a text: `python3 words.py FILE` prints how many FILE holds."""

import sys

USAGE_EXIT = 2


def count(text: str) -> int:
    """The number of words in text, a word being a run of non-space characters."""
    return len(text.split())


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python3 words.py FILE", file=sys.stderr)
        return USAGE_EXIT
    with open(argv[0], encoding="utf-8") as file:
        print(count(file.read()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''
TEST_WORDS = """import unittest

import words


class CountTest(unittest.TestCase):
    def test_an_empty_text_has_no_words(self) -> None:
        self.assertEqual(words.count(" \\n"), 0)

    def test_words_are_split_on_any_space(self) -> None:
        self.assertEqual(words.count("the cat\\nand  the hat"), 5)


if __name__ == "__main__":
    unittest.main()
"""
PLAN = """# Words

- [ ] words.py --top N prints the N most frequent words of a file, one a line with its count, most frequent first
"""
AGENTS = """Tests are `unittest` from the standard library: run `python3 -m unittest discover -s tests`.
Nothing may be installed: use only the standard library.
"""
README = """This folder is a small project `rudnik demo` made, to watch Rudnik land one feature.
`words.py` counts the words of a file; PLAN.md asks for `--top N`.
Its remote is `rudnik-demo.git` here; `rudnik run` builds the plan and lands it on its main.
Nothing here is yours: delete the folder when you are done.
"""
FILES = {
    "words.py": WORDS,
    "tests/test_words.py": TEST_WORDS,
    project.SETTINGS: 'check = "python3 -m unittest discover -s tests -q"\n',
    "specs/ORDER.md": add.FIRST_ORDER,
    **{path: source.read_text(encoding="utf-8") for path, source in add.SKILLS.items()},
    "PLAN.md": PLAN,
    "AGENTS.md": AGENTS,
    "README.md": README,
}


def _git(env: dict[str, str], bare: Path, *args: str, stdin: str = "") -> str:
    """Git on bare alone, named by --git-dir; its output."""
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "--git-dir", str(bare), *args],
        input=stdin,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        raise cli.Refused(f"git {' '.join(args)} in {bare}: {done.stderr.strip()}")
    return done.stdout.strip()


def _folder(args: list[str]) -> Path:
    if len(args) > 1 or (args and args[0].startswith("-")):
        raise cli.Refused("usage: rudnik demo [folder]")
    folder = Path(args[0]) if args else Path.home() / DEFAULT_FOLDER
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise cli.Refused(f"{folder} exists and is not empty; name another folder")
    return folder.resolve()


def _make(bare: Path) -> None:
    """A bare repository whose HEAD is main, and one commit of FILES on its main, by the kit.

    Built from blobs and a scratch index, with no work tree: no ignore rule, attribute filter or hook
    of the user's git config can drop or change a file, or refuse the commit."""
    env = {**os.environ, **gate.MERGE_IDENTITY}
    _ = _git(env, bare, "init", "-q", "--bare")
    _ = _git(env, bare, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    blobs = [
        _git(env, bare, "hash-object", "-w", "--stdin", stdin=text)
        for text in FILES.values()
    ]
    entries = "".join(
        f"100644 {blob}\t{name}\0" for blob, name in zip(blobs, FILES, strict=True)
    )
    with tempfile.TemporaryDirectory() as scratch:
        index_env = {**env, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        _ = _git(
            index_env,
            bare,
            "update-index",
            "--add",
            "-z",
            "--index-info",
            stdin=entries,
        )
        tree = _git(index_env, bare, "write-tree")
    sha = _git(env, bare, "commit-tree", tree, "-m", "rudnik demo: words.py")
    # The empty old value makes the update fail if main already exists.
    _ = _git(env, bare, "update-ref", f"refs/heads/{BRANCH}", sha, "")


def _forget_other_repositories() -> None:
    """Drop the inherited variables that point git at a repository, an index or objects other than
    the one a call names: set by the user's shell or hook, they would aim every git call of this
    verb (add's included) at the user's own repository."""
    for name in REPOSITORY_VARIABLES:
        _ = os.environ.pop(name, None)


def main(args: list[str]) -> int:
    folder = _folder(args)
    _forget_other_repositories()
    bare = folder / BARE
    folder.mkdir(parents=True, exist_ok=True)
    _make(bare)
    _ = add.main([str(bare), add.YES])
    print(f"demo made in {folder}. Next:")
    print("  rudnik run      builds and lands the plan's one line")
    print("  rudnik status   shows how far it is")
    print(f"  git clone {bare} shows the result")
    why = route.why_none("build", role.seats_here(), route.load_ranks())
    if why is not None and why[0] == ONE_FAMILY:
        print(f"{why[1]}; the demo is made and builds when a second family is here")
    return 0
