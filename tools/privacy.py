#!/usr/bin/env python3
"""Refuse a file that names a person, a machine, a network or a secret.

usage: privacy.py [--words FILE] [--commits RANGE] [PATH...]

Reads the files git tracks (or the PATHs given) and prints one line a hit, `<path>:<line>: <rule>`;
exit 0 when clean, 1 on a hit, 2 when a named private list is missing (or git cannot list RANGE).
`--words FILE` reads FILE as the private list, instead of RUDNIK_PRIVATE_WORDS and the default list.
`--commits` reads the author, the committer and the message of each commit `git rev-list RANGE`
lists, `<sha>:<field>: <rule>`, and no file unless PATHs are given. A hit of the private list
prints the rule `private-list` and never the word, because a gate log may be public.
"""

import ipaddress
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterator
from pathlib import Path

DEFAULT_LIST = Path("~/.config/rudnik/private-words")
# The no-reply local part, `<id>+ivansttt` or `ivansttt`, at the end of the run before `@`.
OWNER_LOCAL = re.compile(r"(?:^|[^\w.+-])(?:\d*\+)?ivansttt$", re.IGNORECASE)
OWNER_DOMAIN = "users.noreply.github.com"
# RFC 2606 and RFC 6761: the example domains and the reserved top-level names.
EXAMPLE_DOMAIN = re.compile(
    r"(?:.+\.)?example\.(?:com|net|org)|.+\.(?:example|invalid|test|localhost)"
)
PRIVATE_NETS = tuple(
    ipaddress.ip_network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
)
TAILNET = re.compile(r"[\w-]\.ts\.net(?![\w-])", re.IGNORECASE)
# An address, with the prefix length when it is written as a network (`10.0.0.0/8`).
IPV4 = re.compile(
    r"(?<!\d)(?<!\d\.)(\d{1,3}(?:\.\d{1,3}){3})(?!\d|\.\d)(/\d{1,2}(?!\d))?"
)
# A name is found by what ends it, never by a list of the characters it may hold: such a list reads a
# name in another script, or one with a combining mark, as a shorter name or as none at all.
# The user name is the whole path segment after the home folder.
HOME_PATH = re.compile(r"(?:/home|/Users|\b(?i:[a-z]:[\\/]+users))[\\/]+([^\s/\\]*)")
PLACEHOLDER = re.compile(
    r"you|user|<name>|rudnik", re.IGNORECASE
)  # rudnik: the sandbox's own account, no person
# One letter stands for a name in prose (`/home/X`); no account name is that short in practice.
MIN_NAME = 2
# A local part is found by what ends it: a quoted string of anything (`"a b"@`, the closing quote
# right before `@`), or the run back to whitespace or an RFC 5322 special. The domain runs to
# whitespace, a special or `/`; the whole of it decides.
SPECIALS = r"\s\"(),:;<>@\[\]\\"
EMAIL = re.compile(rf'("[^"]*"|(?<![^{SPECIALS}])[^{SPECIALS}]+)@([^{SPECIALS}/]+)')
# IDNA reads the ideographic and full-width full stops as dots.
DOTS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})
MIN_LABELS = 2
MIN_TOP_LEVEL = 2
# The token shapes of the vendors and of git hosts, and a PEM private key header.
SECRET_SHAPES = (
    r"\bsk-ant-[\w-]+",
    r"\bsk-(?:proj-)?[\w-]{20,}",
    r"\bgh[pousr]_[A-Za-z0-9]{36}",
    r"\bgithub_pat_\w+",
    r"\bglpat-[\w-]{20}",
    r"\bAKIA[0-9A-Z]{16}",
    r"\bxox[abprs]-[\w-]+",
    r"\bAIza[\w-]{35}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
)
SECRET = re.compile("|".join(SECRET_SHAPES), re.ASCII)
MASK = "***"
# History that belongs in specs/ (the project's record), refused elsewhere: a dated note, a dated lead-in (a date
# with its year, then `:`, or set off by commas), and spec and note numbers (the core's specs run below 1000).
MONTH = r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b"
DATED_NOTE = re.compile(rf"\([^()]*{MONTH}[^()]*[):]|{MONTH} \d{{4}}(?: \([^()]*\))?:|, {MONTH} \d{{4}},")  # fmt: skip
PRIVATE_SPEC = re.compile(r"\bspec \d{4,}\b|\bNOTE\.\d+")
RECORD = "specs/"
# One commit a NUL-led record: the sha, `name <address>` of the author and of the committer, the message.
COMMIT_FORMAT = "%x00%H%n%an <%ae>%n%cn <%ce>%n%B"
USAGE = "usage: privacy.py [--words FILE] [--commits RANGE] [PATH...]"


def _punctuation(char: str) -> bool:
    return char == "`" or unicodedata.category(char).startswith(
        "P"
    )  # a code span's mark ends a path as a comma does


def _strip_punctuation(text: str) -> str:
    start, end = 0, len(text)
    while start < end and _punctuation(text[start]):
        start += 1
    while end > start and _punctuation(text[end - 1]):
        end -= 1
    return text[start:end]


def _host_char(char: str) -> bool:
    return char in ".-" or unicodedata.category(char)[0] in "LMN"


def _home_user(segment: str) -> bool:
    """A segment names a user unless it has no letter or digit or all of it is a placeholder."""
    name = _strip_punctuation(segment)
    return sum(c.isalnum() for c in name) >= MIN_NAME and not PLACEHOLDER.fullmatch(
        name
    )


def _private_ip(address: str, prefix: str | None) -> bool:
    """A private address; the four private ranges themselves, written as networks, are no host."""
    try:
        host = ipaddress.IPv4Address(address)
        if prefix and ipaddress.IPv4Network(address + prefix) in PRIVATE_NETS:
            return False
    except ValueError:
        return False
    return any(host in net for net in PRIVATE_NETS)


def _address(local: str, raw_domain: str) -> bool:
    """A mailbox the rule refuses: a host name that is not an example one, and not the owner's address."""
    domain = raw_domain.translate(DOTS).lower()
    # A host name holds letters, marks and digits of any script, dots and hyphens; any other
    # character ends it (a full-width comma, a closing typographic quote), and so does a closing dot.
    end = next((i for i, c in enumerate(domain) if not _host_char(c)), len(domain))
    domain = domain[:end].rstrip(".-")
    labels = domain.split(".")
    # Not a host name: a version (`pkg@1.2.3`) or an attribute (`a@b.T`).
    if (
        len(labels) < MIN_LABELS
        or len(labels[-1]) < MIN_TOP_LEVEL
        or not labels[-1][0].isalpha()
    ):
        return False
    # A bare local part of symbols alone is markup (`` `@pytest.mark` ``), no mailbox.
    if EXAMPLE_DOMAIN.fullmatch(domain) or not any(c.isalnum() for c in local):
        return False
    return not (domain == OWNER_DOMAIN and OWNER_LOCAL.search(local))


def line_rules(line: str, private: list[re.Pattern[str]]) -> Iterator[str]:
    """The names of the rules one line of text breaks."""
    checks = (
        ("tailnet", lambda: TAILNET.search(line)),
        ("home-path", lambda: any(_home_user(m[1]) for m in HOME_PATH.finditer(line))),
        (
            "private-ip",
            lambda: any(_private_ip(m[1], m[2]) for m in IPV4.finditer(line)),
        ),
        ("email", lambda: any(_address(m[1], m[2]) for m in EMAIL.finditer(line))),
        ("secret", lambda: SECRET.search(line)),
        ("private-list", lambda: any(word.search(line) for word in private)),
    )
    return (rule for rule, broken in checks if broken())


def note_rules(line: str) -> Iterator[str]:
    """The names of the rules on the kit's history that one line outside specs/ breaks."""
    checks = (("dated-note", DATED_NOTE), ("private-spec", PRIVATE_SPEC))
    return (rule for rule, pattern in checks if pattern.search(line))


EDGE = r"(?!(?<=[^\W_])[^\W_])"  # no letter or digit of a match touches one outside it


def _pattern(entry: str) -> re.Pattern[str]:
    for form in (f"{EDGE}(?:{entry}){EDGE}", entry):
        try:
            return re.compile(form, re.IGNORECASE)
        except re.error:
            pass
    return re.compile(f"{EDGE}(?:{re.escape(entry)}){EDGE}", re.IGNORECASE)


def load_private_list(words: str | None = None) -> list[re.Pattern[str]] | None:
    """The private list's patterns; [] and one stderr line with no list; None when a named list is missing."""
    source, named = (
        ("--words", words)
        if words is not None
        else ("RUDNIK_PRIVATE_WORDS", os.environ.get("RUDNIK_PRIVATE_WORDS"))
    )
    path = Path(named) if named else DEFAULT_LIST.expanduser()
    if not path.is_file():
        if named:
            print(
                f"privacy: {source} names {path}, which is not a file",
                file=sys.stderr,
            )
            return None
        print(
            f"privacy: no private list at {DEFAULT_LIST}; only the generic rules ran",
            file=sys.stderr,
        )
        return []
    entries = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [_pattern(entry) for entry in entries if entry and not entry.startswith("#")]


def check_file(
    root: Path, name: str, private: list[re.Pattern[str]]
) -> Iterator[tuple[str, int, str]]:
    """The hits of one file: its path and the file-level rules on line 0, then its lines."""
    shown = name
    for word in private:
        shown = word.sub(MASK, shown)
    for rule in line_rules(name, private):
        yield shown, 0, rule
    if name.startswith("ref/"):
        yield shown, 0, "reference"
    try:
        text = (root / name).read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        yield shown, 0, "binary"
        return
    record = name.startswith(RECORD)
    for number, line in enumerate(text.splitlines(), start=1):
        for rule in line_rules(line, private):
            yield shown, number, rule
        for rule in () if record else note_rules(line):
            yield shown, number, rule


class GitError(Exception):
    """A git command failed; the message is its stderr."""


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise GitError(done.stderr.strip())
    return done.stdout


def check_commits(
    revisions: str, private: list[re.Pattern[str]]
) -> Iterator[tuple[str, str, str]]:
    """The hits of each commit in the range: its sha, the field (author, committer, message), the rule."""
    # rev-list is plumbing: no log.* setting (a signature check, a decoration) changes the records.
    log = _git(
        "rev-list",
        "--no-commit-header",
        f"--format={COMMIT_FORMAT}",
        "--end-of-options",
        revisions,
        "--",
    )
    for record in filter(None, log.split("\0")):
        sha, author, committer, *message = record.split("\n")
        for field, lines in (
            ("author", [author]),
            ("committer", [committer]),
            ("message", message),
        ):
            rules = (rule for line in lines for rule in line_rules(line, private))
            for rule in dict.fromkeys(rules):
                yield sha, field, rule


def _tracked() -> tuple[Path, list[str]]:
    root = Path(_git("rev-parse", "--show-toplevel").strip())
    return root, [
        name for name in _git("-C", str(root), "ls-files", "-z").split("\0") if name
    ]


def _given(paths: list[str]) -> list[str]:
    files: list[str] = []
    for path in map(Path, paths):
        files.extend(
            sorted(p.as_posix() for p in path.rglob("*") if p.is_file())
            if path.is_dir()
            else [path.as_posix()]
        )
    return files


def _file_hits(argv: list[str], private: list[re.Pattern[str]]) -> list[str]:
    root, names = (Path(), _given(argv)) if argv else _tracked()
    hits = sorted(
        {
            hit
            for name in names
            if (root / name).is_file()
            for hit in check_file(root, name, private)
        }
    )
    return [f"{path}:{line}: {rule}" for path, line, rule in hits]


def main(argv: list[str]) -> int:
    words = None
    if argv[:1] == ["--words"]:
        if not argv[1:] or not argv[1]:
            print(USAGE, file=sys.stderr)
            return 2
        words, argv = argv[1], argv[2:]
    private = load_private_list(words)
    if private is None:
        return 2
    hits: list[str] = []
    if argv[:1] == ["--commits"]:
        if not argv[1:]:
            print(USAGE, file=sys.stderr)
            return 2
        revisions, argv = argv[1], argv[2:]
        try:
            hits = [
                f"{sha}:{field}: {rule}"
                for sha, field, rule in check_commits(revisions, private)
            ]
        except GitError as err:
            print(
                f"privacy: git cannot list {revisions}: {err}",
                file=sys.stderr,
            )
            return 2
        if argv:
            hits += _file_hits(argv, private)
    else:
        hits = _file_hits(argv, private)
    for hit in hits:
        print(hit)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
