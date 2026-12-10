"""The analysers judge (spec 90): static analysers read the branch before the review; only a finding the branch added, of
a rule that names a flaw by definition, blocks. Every other new finding is a note, and so is a tool that cannot run. A
finding is matched by what it says, not by its line, so an edit above an old finding leaves it old. The tools: ruff,
shellcheck, basedpyright, and PMD and CPD for Java (spec 171), which run no build. cpd reads every Java file, as basedpyright
does: a copy shows only among those. gitleaks names a secret in a changed file and osv-scanner a known vulnerability of a
changed lockfile's packages (spec 279). Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code, so
a `sandbox` table runs only in the gate's sandbox (spec 309): the project's setup with the network, the build with none, its
pinned `fetch` downloads mounted read-only; with no sandbox, or a build that fails or runs out of time, it is skipped in one line.
Every other table builds nothing, yet its tool follows the branch's own config and paths (a `source` line, an `extend`, an
interpreter to ask), so it too runs only in a sandbox, never over the branch's tree here (spec 324): `sandbox.run` in a
container of the project's image with no network, no home and no credential, over a throwaway copy of the revision in the
state; a `network` table (osv-scanner) has the network. With sandbox = "none" it runs here, as the gate does. Its tool is
the image's, or its own `fetch` downloads for this machine's architecture, mounted read-only with each `bin` link first on
PATH (spec 339).

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
"""

import bisect
import errno
import fnmatch
import functools
import hashlib
import http.client
import json
import os
import platform
import posixpath
import re
import shlex
import shutil
import stat
import subprocess
import tarfile
import tempfile
import tomllib
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from xml.etree import ElementTree  # expat: no external entity, expansion capped

from rudnik import cli, conf, gate, mounts, project, sandbox

TOOLS = Path(__file__).with_name("tools.toml")
BUILD_SCRIPT = Path(__file__).with_name("build.sh")
TIMEOUT_SECONDS = 300
FETCH_SECONDS = 300
BUILT = ".rudnik-analysers"  # what a sandbox table's run writes in the gate's tree, kept (spec 309)
TEMP = ".rudnik-"  # a download or unpacking not yet in place, which no other judge's pruning removes
OUT = ".rudnik-analysers.out"  # where a reading table's run writes its output, in its copy (spec 324)
# A reading table's line: its first word looked up first, so a missing tool exits NOT_FOUND, which no shipped table's
# exits hold, where the shell's 127 would be read by sandbox.run as the runtime failing (125 to 127).
NOT_FOUND = 123
READ_BYTES = (
    64 << 20
)  # the most read of a sandboxed run's output, and of all the files it names together
SHELL = f'command -v "$1" > /dev/null || exit {NOT_FOUND}; exec "$@" > {OUT}'
# The check's line in the gate's sandbox: the tool's words with RUDNIK_TOOLS (the fetched folder, build.sh in it) on PATH,
# writing into RUDNIK_OUT; the names of what it wrote and its exit are kept beside, so a failed build is read, not a red
# gate, and a file the gate's keep left out is known.
BUILD = (
    f'rm -rf {BUILT}; export RUDNIK_OUT="$PWD/{BUILT}/out" PATH="$RUDNIK_TOOLS:$PATH"; mkdir -p "$RUDNIK_OUT" || exit; '
    f'{{words}}; code=$?; (cd "$RUDNIK_OUT" && find . -type f -print0) > {BUILT}/made; echo "$code" > {BUILT}/exit'
)
JAVAC = re.compile(
    r"^(.+\.java):(\d+): (?:error|warning): \[([A-Z]\w*)\] (.+)$", re.MULTILINE
)
VULTURE = re.compile(r"^(.+?):(\d+): ((\S+) (\S+) .*)$", re.MULTILINE)  # spec 353
LIZARD = re.compile(
    r"^(.+?):(\d+): warning: (.+?) has \d+ NLOC, (\d+) CCN", re.MULTILINE
)
MAX_NOTES = 20
SYMBOL_STARTS = ("def ", "class ", "async def ")
FILES = "{files}"

# What a reader reads of one finding in a tool's output: (rule, filename, line, message), and for one that names no line the
# symbol it is about (osv-scanner's package), so the pairing by line text, which a line 0 leaves empty, still tells them apart.
Said = tuple[str, str, int, str] | tuple[str, str, int, str, str]


class CouldNotRunError(Exception):
    """A tool gave no findings: why is the message."""


@dataclass(frozen=True)
class Finding:
    tool: str
    rule: str
    path: str
    symbol: str
    text: str
    message: str
    line: int


@dataclass(frozen=True)
class Tool:
    name: str
    command: list[str]
    files: list[str]
    reader: Callable[[str], list[Said]]
    blocks: list[str]
    exits: tuple[int, ...]
    whole: bool
    each: bool
    sandbox: bool
    fetch: dict[str, str]
    network: bool
    bins: dict[str, str]


def ruff_json(output: str) -> list[Said]:
    """ruff's `--output-format json`: a list of {code, message, filename, location: {row}}."""
    try:
        items: list[dict[str, object]] = json.loads(output)
        return [
            (
                str(item["code"] or "syntax-error"),
                str(item["filename"]),
                int(item["location"]["row"]),  # pyright: ignore[reportIndexIssue, reportUnknownArgumentType] -- a bad shape is caught
                str(item["message"]),
            )
            for item in items
        ]
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not ruff's JSON: {err}") from err


def _diagnostics(output: str, key: str) -> list[conf.Table]:
    document: conf.Table = json.loads(output)
    items = document[key]
    if not isinstance(items, list):
        raise TypeError(f"{key} is not a list")
    diagnostics = [item for item in items if conf.is_table(item)]
    if len(diagnostics) != len(items):
        raise TypeError(f"{key} contains a non-object")
    return diagnostics


def shellcheck_json1(output: str) -> list[Said]:
    """Read shellcheck's json1 comments."""
    try:
        return [
            (
                f"SC{item['code']}",
                str(item["file"]),
                int(item["line"]),  # pyright: ignore[reportArgumentType] -- a bad shape is caught
                str(item["message"]),
            )
            for item in _diagnostics(output, "comments")
        ]
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not shellcheck's JSON: {err}") from err


def basedpyright_json(output: str) -> list[Said]:
    """Read basedpyright's diagnostics, converting zero-based lines."""
    try:
        return [
            (
                str(item.get("rule", "error")),
                str(item["file"]),
                int(item["range"]["start"]["line"]) + 1,  # pyright: ignore[reportIndexIssue, reportUnknownArgumentType] -- a bad shape is caught
                str(item["message"]),
            )
            for item in _diagnostics(output, "generalDiagnostics")
        ]
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not basedpyright's JSON: {err}") from err


def sarif(output: str) -> list[Said]:
    """Read SARIF 2.1.0's results, a `file:` URI (PMD writes absolute ones) as a path, one under a `uriBaseId` its run's
    `originalUriBaseIds` names resolved against that base (SpotBugs': the source folder); a result at no location says no line."""
    try:
        found: list[Said] = []
        runs = json.loads(output)["runs"]
        for bases, item in (
            (r.get("originalUriBaseIds") or {}, i) for r in runs for i in r["results"]
        ):
            if not item.get("locations"):
                continue
            at = item["locations"][0]["physicalLocation"]
            uri, base = (
                str(at["artifactLocation"]["uri"]),
                at["artifactLocation"].get("uriBaseId"),
            )
            uri = urljoin(str(bases[base]["uri"]), uri) if base in bases else uri
            name = unquote(urlparse(uri).path) if uri[:5].lower() == "file:" else uri
            rule, text = str(item["ruleId"]), str(item["message"]["text"])
            found.append((rule, name, int(at["region"]["startLine"]), text))
        return found
    except (
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as err:
        raise CouldNotRunError(f"its output is not SARIF: {err}") from err


def cpd_xml(output: str) -> list[Said]:
    """Read CPD's XML, its elements by local name: a finding at each copy, naming the others."""
    try:
        root = ElementTree.fromstring(output)
        if root.tag.rpartition("}")[2] != "pmd-cpd":
            raise ValueError(f"the root is {root.tag}")
        found: list[Said] = []
        for copy in (e for e in root if e.tag.rpartition("}")[2] == "duplication"):
            files = [f for f in copy if f.tag.rpartition("}")[2] == "file"]
            at = [f"{f.attrib['path']}:{int(f.attrib['line'])}" for f in files]
            size = f"{copy.attrib['lines']} lines ({copy.attrib['tokens']} tokens)"
            for f, here in zip(files, at, strict=True):
                said = f"{size} also at {', '.join(o for o in at if o != here)}"
                found.append(("CPD", f.attrib["path"], int(f.attrib["line"]), said))
        return found
    except (ElementTree.ParseError, ValueError, KeyError) as err:
        raise CouldNotRunError(f"its output is not CPD's XML: {err}") from err


def gitleaks_json(output: str) -> list[Said]:
    """gitleaks' `--report-format json`: a list of {RuleID, Description, StartLine, File, Secret}. The message names the
    secret by the first 12 hex digits of its sha256, never by itself, so a secret swapped for another on its line is new."""
    try:
        items: list[dict[str, object]] = json.loads(output)
        return [
            (
                str(i["RuleID"]),
                str(i["File"]),
                int(i["StartLine"]),  # pyright: ignore[reportArgumentType] -- a bad shape is caught
                f"{i['Description']} (secret sha256 {hashlib.sha256(str(i['Secret']).encode('utf-8')).hexdigest()[:12]})",
            )
            for i in items
        ]
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not gitleaks' JSON: {err}") from err


def osv_json(output: str) -> list[Said]:
    """osv-scanner's `--format json`: one finding for each group of a lockfile's package (a vulnerability under its aliases,
    PYSEC and GHSA), its first id sorted the rule, at line 0 (it names no line). No output is a lockfile holding no
    package (osv-scanner exits 128): nothing to find."""
    if not output.strip():
        return []
    try:
        found: list[Said] = []
        for result in json.loads(output)["results"]:
            for item in result["packages"]:
                said = {
                    str(v["id"]): str(v.get("summary") or v["id"])
                    for v in item["vulnerabilities"]
                }
                groups = item.get("groups") or [{"ids": [each]} for each in said]
                name = str(item["package"]["name"])
                package = f"{name} {item['package'].get('version', '')}".strip()
                for ids in (sorted(str(each) for each in g["ids"]) for g in groups):
                    text = next((said[each] for each in ids if each in said), ids[0])
                    found.append(
                        (
                            ids[0],
                            str(result["source"]["path"]),
                            0,
                            f"{package}: {text}",
                            name,
                        )
                    )
        return found
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not osv-scanner's JSON: {err}") from err


def javac_text(output: str) -> list[Said]:
    """javac's diagnostics of Error Prone's checks, `<file>:<line>: warning: [Check] message`; javac's own (`[deprecation]`,
    an error with no check) are not Error Prone's."""
    return [
        (rule, path, int(line), text)
        for path, line, rule, text in JAVAC.findall(output)
    ]


def pylint_json(output: str) -> list[Said]:
    """pylint's cyclic-import, "Cyclic import (pkg.a -> pkg.b)", which it says at the module it read last: a finding at each
    module of the cycle, the cycle its symbol, at line 0 (spec 353). A module's file is under the source root of the one
    pylint named, as `<root><pkg>/<a>.py` or a package's `<root><pkg>/<a>/__init__.py`: a name no file has is never a
    changed file, so it is dropped."""
    try:
        loaded: object = json.loads(output)
    except (ValueError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not pylint's JSON: {err}") from err
    if not isinstance(loaded, list):
        raise CouldNotRunError(
            f"its output is not pylint's JSON: a {type(loaded).__name__}, not a list"
        )
    items: list[object] = loaded
    try:
        return [said for item in items for said in _cyclic_import(item)]
    except (LookupError, TypeError, AttributeError) as err:
        raise CouldNotRunError(f"its output is not pylint's JSON: {err!r}") from err


def _cyclic_import(item: object) -> list[Said]:
    """One record of pylint's list: a cyclic-import's finding at each module of its cycle, any other none."""
    record: dict[str, object] = item  # pyright: ignore[reportAssignmentType]  # a record not a dict fails its lookup
    if record["symbol"] != "cyclic-import":
        return []  # a file pylint could not parse is said too
    stem = str(record["path"]).removesuffix(".py").removesuffix("/__init__")
    named = str(record["module"]).removesuffix(".__init__").replace(".", "/")
    root = stem.removesuffix(named) if stem.endswith(named) else ""
    message = str(record["message"])
    cycle = message.removeprefix("Cyclic import (").removesuffix(")")
    ats = [root + module.replace(".", "/") for module in cycle.split(" -> ")]
    return [
        ("cyclic-import", path, 0, message, cycle)
        for at in ats
        for path in (f"{at}.py", f"{at}/__init__.py")
    ]


def vulture_text(output: str) -> list[Said]:
    """vulture's `a.py:4: unused function 'dead' (60% confidence)`, its kind the rule (`unused-function`); an unused import
    is ruff's F401, one flaw read once (spec 353)."""
    return [
        (f"{a}-{b}", path, int(line), text)
        for path, line, text, a, b in VULTURE.findall(output)
        if (a, b) != ("unused", "import")
    ]


def lizard_warnings(output: str) -> list[Said]:
    """lizard's `--warnings_only` line for a function over its complexity bar, `a.py:1: warning: tangled has 36 NLOC, 18
    CCN, ...`, as rule CCN (spec 353)."""
    return [
        ("CCN", path, int(line), f"{name} has cyclomatic complexity {ccn}")
        for path, line, name, ccn in LIZARD.findall(output)
    ]


def trufflehog_json(output: str) -> list[Said]:
    """trufflehog's `--json` lines, each a secret: rule trufflehog-verified for a key its provider accepted, a live one, and
    trufflehog-unknown for one it could not check. The message names the detector and the key by the first 12 hex digits
    of its sha256, as gitleaks_json's, so a key swapped for another on its line is new; neither the key nor trufflehog's
    VerificationError, which may quote it, is read into a finding (spec 354)."""
    try:
        found: list[Said] = []
        for row in output.splitlines():
            if not row.strip():
                continue
            item: object = json.loads(row)
            if not isinstance(item, dict):
                raise TypeError(f"a line is {type(item).__name__}, not an object")
            at = _dig(item, "SourceMetadata.Data.Filesystem")
            live = _dig(item, "Verified")
            if not isinstance(live, bool):
                raise TypeError("Verified is not true or false")
            key = hashlib.sha256(str(_dig(item, "Raw")).encode("utf-8")).hexdigest()
            said = f"{_dig(item, 'DetectorName')}: {'live' if live else 'unchecked'} (secret sha256 {key[:12]})"
            rule = "trufflehog-verified" if live else "trufflehog-unknown"
            found.append(
                (rule, str(_dig(at, "file")), int(str(_dig(at, "line"))), said)
            )
        return found
    except (ValueError, LookupError, TypeError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not trufflehog's JSON: {err}") from err


def jscpd_json(output: str) -> list[Said]:
    """jscpd's json report: a finding at each place of a copy, naming the other, as cpd_xml's (spec 354)."""
    try:
        found: list[Said] = []
        for copy in _records(json.loads(output), "duplicates.*"):
            at = [
                (str(_dig(copy, f"{k}.name")), int(str(_dig(copy, f"{k}.start"))))
                for k in ("firstFile", "secondFile")
            ]
            size = f"{_dig(copy, 'lines')} lines ({_dig(copy, 'tokens')} tokens)"
            for (path, line), (other, there) in zip(at, at[::-1], strict=True):
                found.append(
                    ("duplicate", path, line, f"{size} also at {other}:{there}")
                )
        return found
    except (ValueError, LookupError, TypeError, RecursionError) as err:
        raise CouldNotRunError(f"its output is not jscpd's JSON: {err}") from err


def _records(
    node: object, path: str, outer: dict[str, object] | None = None
) -> list[object]:
    """The items at path in a JSON document, `*` each item of a list; each item also holds the fields of the records it
    sits in, as a sqlfluff violation its file's `filepath` (spec 325)."""
    outer = outer or {}
    if not path:
        return [{**outer, **node} if isinstance(node, dict) else node]  # pyright: ignore[reportUnknownArgumentType] -- JSON's object
    key, _, rest = path.partition(".")
    if key != "*" and isinstance(node, dict):
        outer = {**outer, **{k: v for k, v in node.items() if k != key}}  # pyright: ignore[reportUnknownVariableType] -- JSON's object
    items = node if key == "*" else [node[key]]  # pyright: ignore[reportIndexIssue] -- a bad shape is caught
    if not isinstance(items, list):
        raise TypeError(f"{key} is not a list")
    return [r for item in items for r in _records(item, rest, outer)]  # pyright: ignore[reportUnknownVariableType] -- JSON's list


def _dig(record: object, path: str) -> object:
    for key in path.split("."):
        record = record[key]  # pyright: ignore[reportIndexIssue] -- a bad shape is caught
    return record


def _json_reader(
    name: str, records: str, *fields: str, first: int = 1
) -> Callable[[str], list[Said]]:
    """A reader of a tool's JSON: each record at records gives (file, line, rule, message) at its fields, its line counted
    from first (spec 325)."""

    def read(output: str) -> list[Said]:
        try:
            return [
                (
                    str(_dig(r, rule)),
                    str(_dig(r, file)),
                    int(str(_dig(r, line))) + 1 - first,
                    str(_dig(r, text)),
                )
                for r in _records(json.loads(output or "[]"), records)
                for file, line, rule, text in [fields]
            ]
        except (
            ValueError,
            LookupError,
            TypeError,
            OverflowError,
            RecursionError,
        ) as err:
            raise CouldNotRunError(f"its output is not {name}'s JSON: {err}") from err

    return read


READERS: dict[str, Callable[[str], list[Said]]] = {
    "ruff_json": ruff_json,
    "shellcheck_json1": shellcheck_json1,
    "basedpyright_json": basedpyright_json,
    "sarif": sarif,
    "cpd_xml": cpd_xml,
    "gitleaks_json": gitleaks_json,
    "osv_json": osv_json,
    "javac_text": javac_text,
    "pylint_json": pylint_json,
    "vulture_text": vulture_text,
    "lizard_warnings": lizard_warnings,
    "trufflehog_json": trufflehog_json,
    "jscpd_json": jscpd_json,
    "actionlint_json": _json_reader(
        "actionlint", "*", "filepath", "line", "kind", "message"
    ),
    "hadolint_json": _json_reader("hadolint", "*", "file", "line", "code", "message"),
    "biome_rdjson": _json_reader(
        "biome",
        "diagnostics.*",
        "location.path",
        "location.range.start.line",
        "code.value",
        "message",
    ),
    "sqlfluff_json": _json_reader(
        "sqlfluff", "*.violations.*", "filepath", "start_line_no", "code", "description"
    ),
    "squawk_json": _json_reader(
        "squawk", "*", "file", "line", "rule_name", "message", first=0
    ),
}


def _words(table: conf.Table, key: str) -> list[str]:
    value = table.get(key)
    if not isinstance(value, list) or (key == "command" and not value):
        raise CouldNotRunError(f"its {key} is not a list of strings")
    return [str(word) for word in value]  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType] -- TOML's list


def _exits(table: conf.Table) -> tuple[int, ...]:
    """The exit statuses with which the tool read the files: 0 alone unless the table says."""
    value: object = table.get("exits", [0])
    items: list[object] = value if isinstance(value, list) else [None]  # pyright: ignore[reportUnknownVariableType] -- TOML's list
    exits = tuple(
        each for each in items if isinstance(each, int) and not isinstance(each, bool)
    )
    if len(exits) != len(items):
        raise CouldNotRunError("its exits is not a list of integers")
    return exits


def _tool(name: str, table: object) -> Tool:
    if not conf.is_table(table):
        raise CouldNotRunError("its entry is not a table")
    reader = table.get("reader")
    if not isinstance(reader, str) or reader not in READERS:
        raise CouldNotRunError(f"its reader {reader!r} is none of {sorted(READERS)}")
    command, files = _words(table, "command"), _words(table, "files")
    whole, each = table.get("whole", False), table.get("each", False)
    boxed, fetch = table.get("sandbox", False), table.get("fetch", [])
    network, bins = table.get("network", False), table.get("bin", {})
    if not (
        isinstance(whole, bool)
        and isinstance(each, bool)
        and isinstance(boxed, bool)
        and isinstance(network, bool)
    ):
        raise CouldNotRunError("its whole, each, sandbox or network is not a boolean")
    # A table of lists, one for each machine (spec 339): one this machine is not named in fetches nothing.
    if conf.is_table(fetch):
        fetch = fetch.get(platform.machine(), [])
    if not conf.is_table(bins) or not all(isinstance(g, str) for g in bins.values()):
        raise CouldNotRunError("its bin is not a table of globs")
    pairs: list[object] = fetch if isinstance(fetch, list) else [None]  # pyright: ignore[reportUnknownVariableType] -- TOML's list
    pins = [
        p
        for p in pairs
        if isinstance(p, list) and len(p) == 2 and all(isinstance(w, str) for w in p)
    ]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType] -- checked
    if len(pins) != len(pairs):
        raise CouldNotRunError("its fetch is not a list of [URL, sha256] pairs")
    return Tool(
        name,
        command,
        files,
        READERS[reader],
        _words(table, "blocks"),
        _exits(table),
        whole,
        each,
        boxed,
        {str(url): str(pin) for url, pin in pins},  # pyright: ignore[reportUnknownVariableType] -- two strings each
        network,
        {name: str(glob) for name, glob in bins.items()},
    )


def unset() -> str | None:
    """The analysers this box cannot run, for doctor (spec 272): each table's first command word not on PATH, named once;
    None when every one is found. A judge with a missing tool only notes it to the reviewer, so the owner learns it here.
    Only a table whose files some project on this box holds at origin/main counts (spec 280): a Python project's box is
    not told of pmd; a box with no project, or one whose tree doctor cannot read, hears of every table."""
    held = _held()
    words: set[str] = set()
    for table in _tables().values():
        try:
            tool = _tool("unset", table)
        except CouldNotRunError:
            continue  # the judge names a broken table itself, as a note
        if tool.sandbox:
            continue  # its words run in the project's image, never on this box
        wanted = held is None or _matching(tool, held)
        if wanted and shutil.which(tool.command[0]) is None:
            words.add(tool.command[0])
    if not words:
        return None
    return f"not on PATH, so never run: {', '.join(sorted(words))}; the README's analysers line says how to get each"


def _held() -> list[str] | None:
    """Every file the projects on this box hold at origin/main as last fetched; None when there is no project or any
    project's tree cannot be read, so that every table counts."""
    names = project.projects() if conf.state_path().is_dir() else []
    if not names:
        return None
    held: list[str] = []
    for name in names:
        done = project.git(name, "ls-tree", "-r", "-z", "--name-only", "origin/main")
        if done.returncode != 0:
            return None  # an unreadable tree is not an empty one: name every table
        held += [path for path in done.stdout.split("\0") if path]
    return held


def _tables() -> conf.Table:
    shipped = tomllib.loads(TOOLS.read_text(encoding="utf-8"))
    mine = conf.load().get("analysers")
    return conf.merge(shipped, mine if conf.is_table(mine) else {})


def _call(
    words: list[str],
    cwd: Path | None = None,
    data: bytes = b"",
    exits: tuple[int, ...] = (0,),
) -> bytes:
    """The words' output; an exit not in exits, or a signal, raises."""
    done = subprocess.run(
        words,
        cwd=cwd,
        input=data,
        capture_output=True,
        check=False,
        timeout=TIMEOUT_SECONDS,
    )
    if done.returncode < 0 or done.returncode not in exits:
        raise subprocess.CalledProcessError(
            done.returncode, words, done.stdout, done.stderr
        )
    return done.stdout


def _git(tree: Path, *args: str) -> bytes:
    """Git's output in tree, every path literal; a failure raises."""
    done = project.raw(tree, "--literal-pathspecs", *args)
    if done.returncode != 0:
        raise subprocess.CalledProcessError(
            done.returncode, done.args, done.stdout, done.stderr
        )
    return done.stdout


def _unpack(tree: Path, base: str, root: Path) -> Path:
    """The revision base's files unpacked into root, read from the repository alone; root."""
    try:
        archive = _git(tree, "archive", "--format=tar", base)
        _ = _call(["tar", "-x", "-C", str(root)], data=archive)
    except (OSError, subprocess.SubprocessError) as err:
        raise CouldNotRunError(f"the base {base} could not be unpacked: {err}") from err
    return root


def _symbols(lines: list[str], wanted: set[int]) -> dict[int, tuple[str, str]]:
    """Each wanted line's nearest def or class line above with less indentation, and the line with its whitespace folded,
    in one pass over lines: the def lines still open kept by rising indent. One pair a line, however many findings name
    it, so a run that names one long line many times costs one pass and one text, not one a finding (spec 324)."""
    indents: list[int] = []
    opened: list[str] = []
    done, got = 0, {}
    for line in sorted(wanted):
        for each in lines[done : max(line - 1, 0)]:
            indent = len(each) - len(each.lstrip())
            if each.strip().startswith(SYMBOL_STARTS):
                while indents and indents[-1] >= indent:
                    del indents[-1], opened[-1]
                indents.append(indent)
                opened.append(each.strip())
        done = max(done, line - 1)
        here = lines[line - 1] if 1 <= line <= len(lines) else ""
        at = bisect.bisect_left(indents, len(here) - len(here.lstrip())) - 1
        got[line] = (opened[at] if at >= 0 else "", " ".join(here.split()))
    return got


def _relative(root: Path, filename: str) -> str:
    named, at = (root / filename).resolve(), root.resolve()  # absolute replaces root
    return (named.relative_to(at) if named.is_relative_to(at) else named).as_posix()


def _regular(path: Path, most: int = READ_BYTES) -> bytes:
    """path's first most bytes, opened without following a link (O_NONBLOCK: a FIFO cannot hang it) and read only if a
    regular file; an OSError otherwise. A sandboxed run chose what path is (spec 324)."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as read:
        if not stat.S_ISREG(os.fstat(read.fileno()).st_mode):
            raise OSError(errno.EINVAL, "not a regular file")
        return read.read(most)


def _named(root: Path, path: str, most: int) -> bytes:
    """At most most bytes of a file the tool named, read only inside root (no link out, no device, no FIFO): none
    otherwise."""
    named = root / path
    if most <= 0 or not named.resolve().is_relative_to(root.resolve()):
        return b""
    try:
        return _regular(named, most)
    except OSError:
        return b""


def _run(tool: Tool, root: Path, paths: list[str], project_name: str) -> list[Finding]:
    """The tool's findings on paths (relative to root), run over root in its sandbox: once a path for a tool that reads one
    (each)."""
    if tool.each and len(paths) > 1:
        return [f for path in paths for f in _run(tool, root, [path], project_name)]
    # A path that starts with - is read as an option (a branch's `--help` file would stop the scan): ./ keeps it a path.
    named = [f"./{p}" if p.startswith("-") else p for p in paths]
    words = [w for word in tool.command for w in (named if word == FILES else [word])]
    said = tool.reader(_contained(tool, words, root, project_name))
    return _findings(tool, root, [_in_work(each) for each in said])


def _contained(tool: Tool, words: list[str], root: Path, project_name: str) -> str:
    """The words' output, run by sandbox.run over root, a copy inside the state (spec 324): kind gate (no network, no home,
    no credential), or build for a `network` table, with its fetched `bin` folder first on PATH (spec 339); with
    sandbox = "none" on this machine, on its PATH."""
    out, log = root / OUT, root.with_name(f"{root.name}.log")
    here = conf.load().get("sandbox") == "none"
    try:  # a full disk or an unwritable state while fetching or linking is a note, as a failed download is
        tools = None if here or not tool.fetch else _bin(tool)
    except OSError as err:
        raise CouldNotRunError(
            f"its fetched tools gave: {cli.one_line(str(err))}"
        ) from err
    script, first = SHELL, []
    if tools:  # its bin folder first on PATH, never an empty entry, which is the copy
        script = f'PATH="$1:$PATH" && shift && {SHELL}'
        first = [f"{mounts.TOOLS}/{tool.name}/bin"]
    try:  # the revision's own output name goes first: a folder there is an OSError, a note
        out.unlink(missing_ok=True)
        code = sandbox.run(
            ["sh", "-c", script, "sh", *first, *words],
            root,
            "build" if tool.network else "gate",
            timeout=TIMEOUT_SECONDS,
            log=log,
            env={"PATH": os.environ.get("PATH", "")} if here else {},
            project=project_name,
            tools=tools,
        )
    except (cli.Refused, sandbox.Cannot, OSError) as err:
        raise CouldNotRunError(f"its sandbox gave: {cli.one_line(str(err))}") from err
    if code == NOT_FOUND:
        # a `sh -c` table's script exits so too, naming its tool as its $0 (spec 354)
        named = words[3] if words[:2] == ["sh", "-c"] and len(words) > 3 else words[0]
        raise CouldNotRunError(f"{named} is not on PATH")
    if code == sandbox.TIMED_OUT:
        raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s")
    if code not in tool.exits:  # a crash, a signal, or a hung run
        raise CouldNotRunError(f"it exited with status {code}")
    return _output(out)


def _output(out: Path) -> str:
    """The run's output file, opened without following a link the sandboxed run left there, and read only if it is a
    regular file; none is no output."""
    try:
        return _regular(out).decode(errors="replace")
    except FileNotFoundError:
        return ""
    except OSError as err:  # a link (ELOOP), a device, a FIFO, or what cannot be opened
        raise CouldNotRunError(
            f"its output {OUT} is not a file: {err.strerror}"
        ) from err


def _findings(tool: Tool, root: Path, said: list[Said]) -> list[Finding]:
    """What the tool's reader read, as findings, each with its symbol and line text from root's files. The run chose the
    names: all the files it names share one READ_BYTES, so a thousand big files cost the judge no more than one (spec
    324), and a file past it is read as empty."""
    left = READ_BYTES
    texts: dict[str, list[str]] = {}
    wanted: defaultdict[str, set[int]] = defaultdict(set)
    named = [(_relative(root, each[1]), each) for each in said]
    for path, (_, _, line, *_) in named:
        if path not in texts:
            data = _named(root, path, left)
            left -= len(data)
            texts[path] = data.decode(errors="replace").splitlines()
        wanted[path].add(line)
    pairs = {path: _symbols(texts[path], lines) for path, lines in wanted.items()}
    found: list[Finding] = []
    for path, (rule, _, line, message, *about) in named:
        symbol, text = pairs[path][line]
        symbol = about[0] if about else symbol
        found.append(Finding(tool.name, rule, path, symbol, text, message, line))
    return found


def _unpaired(
    heads: list[Finding], bases: list[Finding], *, by_text: bool
) -> tuple[list[Finding], list[Finding]]:
    """The head findings no base finding pairs with one for one, and the base findings left."""

    def key(f: Finding) -> tuple[str, ...]:
        return f.tool, f.rule, f.path, f.symbol, f.text if by_text else f.message

    waiting: defaultdict[tuple[str, ...], list[Finding]] = defaultdict(list)
    for finding in bases:
        waiting[key(finding)].append(finding)
    left: list[Finding] = []
    for finding in heads:
        if waiting[key(finding)]:
            _ = waiting[key(finding)].pop()
        else:
            left.append(finding)
    return left, [finding for group in waiting.values() for finding in group]


def _new(heads: list[Finding], bases: list[Finding]) -> list[Finding]:
    """The head findings the base has not: paired by their text first, then by their message."""
    heads, bases = _unpaired(heads, bases, by_text=True)
    return _unpaired(heads, bases, by_text=False)[0]


def _matching(tool: Tool, names: list[str]) -> list[str]:
    return [
        p for p in names if p and any(fnmatch.fnmatchcase(p, g) for g in tool.files)
    ]


def _judge_tool(
    tool: Tool,
    at: tuple[str, Path, str, str],
    changed: list[str],
    copy: Callable[[str], Path],
) -> list[Finding]:
    """Compare whole revisions or changed files, retaining only the branch's new findings; each revision is read in its
    copy (spec 324)."""
    project_name, tree, base, head = at
    if tool.whole:
        paths = _matching(
            tool,
            _git(tree, "ls-tree", "-r", "-z", "--name-only", head)
            .decode(errors="replace")
            .split("\0"),
        )
        old = _matching(
            tool,
            _git(tree, "ls-tree", "-r", "-z", "--name-only", base)
            .decode(errors="replace")
            .split("\0"),
        )
        heads = _run(tool, copy(head), paths, project_name) if paths else []
        bases = _run(tool, copy(base), old, project_name) if old else []
        wanted = set(changed)
        return _new(
            [f for f in heads if f.path in wanted],
            [f for f in bases if f.path in wanted],
        )
    paths = _matching(tool, changed)
    heads = _run(tool, copy(head), paths, project_name) if paths else []
    flagged = sorted({f.path for f in heads} & set(paths))
    if not flagged:
        return heads
    listed = _git(
        tree, "ls-tree", "-r", "-z", "--name-only", base, "--", *flagged
    ).decode(errors="replace")
    old = sorted(set(flagged) & set(listed.split("\0")))
    return _new(heads, _run(tool, copy(base), old, project_name) if old else [])


def _line(finding: Finding) -> str:
    f = finding
    return f"{f.path}:{f.line} ANALYSER {f.tool} {f.rule} {f.message}"


def _notes(findings: list[Finding]) -> list[str]:
    """At most MAX_NOTES, the first finding of each rule before any repeat."""
    seen: set[tuple[str, str]] = set()
    repeats: list[bool] = []
    for finding in findings:
        repeats.append((finding.tool, finding.rule) in seen)
        seen.add((finding.tool, finding.rule))
    ranked = sorted(zip(repeats, findings, strict=True), key=lambda pair: pair[0])
    return [_line(finding) for _, finding in ranked[:MAX_NOTES]]


def judge(
    project_name: str, spec: str, tree: Path, base: str, head: str
) -> tuple[list[str], list[str]]:
    """Spec 89's judge: the blocking lines (a new finding of a blocking rule) and the notes."""
    names = (
        _git(tree, "diff", "--name-only", "-z", base, head, "--")
        .decode(errors="replace")
        .split("\0")
    )
    changed = [name for name in names if name and (tree / name).is_file()]
    blocking: list[Finding] = []
    others: list[Finding] = []
    failed: list[str] = []
    boxed: list[Tool] = []
    held = conf.state_dir() / project_name / "analysers" / spec
    held.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="copies-", dir=held) as scratch:
        copy = functools.cache(
            lambda rev: _unpack(tree, rev, Path(tempfile.mkdtemp(dir=scratch)))
        )
        base_root = functools.partial(copy, base)
        found: list[tuple[Tool, list[Finding]]] = []
        for name, table in _tables().items():
            try:
                tool = _tool(name, table)
                if tool.sandbox:
                    boxed += [tool] if _matching(tool, names) else []  # a deletion too
                    continue
                at = (project_name, tree, base, head)
                found.append((tool, _judge_tool(tool, at, changed, copy)))
            except CouldNotRunError as err:
                failed.append(f"analyser {name} could not run: {err}")
        why = _no_sandbox() if boxed else None
        if why is not None:
            named = ", ".join(tool.name for tool in boxed)
            failed.append(
                f"analysers {named} skipped: they build the branch, which runs its code, so only in the gate's sandbox, and {why}"
            )
            boxed = []
        for tool in boxed:
            try:
                at = (project_name, spec, tree, base, head)
                new, gaps = _built(tool, at, changed, base_root)
                found.append((tool, new))
                failed += [f"analyser {tool.name} read in part: {gap}" for gap in gaps]
            except (CouldNotRunError, OSError) as err:  # never a failed judge
                failed.append(f"analyser {tool.name} skipped: {err}")
    for tool, new in found:
        for finding in sorted(new, key=lambda f: (f.path, f.line)):
            ruled = "*" in tool.blocks or finding.rule in tool.blocks
            (blocking if ruled else others).append(finding)
    return [_line(finding) for finding in blocking], _notes(others) + failed


def _no_sandbox() -> str | None:
    """Why this box has no sandbox for the branch's build, or None when its container runtime is on PATH."""
    if conf.load().get("sandbox") == "none":
        return 'config.toml says sandbox = "none", which runs every command on this machine'
    try:
        runtime = sandbox.machine_runtime("")
    except cli.Refused as err:
        return str(err)
    return None if shutil.which(runtime) else f"{runtime} is not on PATH"


def _built(
    tool: Tool,
    at: tuple[str, str, Path, str, str],
    changed: list[str],
    scratch: Callable[[], Path],
) -> tuple[list[Finding], list[str]]:
    """A sandbox table's new findings on the changed files and what of its output went unread: its build on head in the
    gate's sandbox, then on base only when head gave one. A base run that fails or leaves a gap raises, naming the base:
    a finding its unread output held would read as new."""
    project_name, spec, tree, base, head = at
    tools = _fetched(tool)
    wanted = set(changed)
    run = functools.partial(_boxed, tool, project_name, spec, tree, tools=tools)
    found, gaps = run(head, base, tree)
    heads = [f for f in found if f.path in wanted]
    if not heads:
        return [], gaps
    try:
        found, lost = run(base, base, scratch())
    except CouldNotRunError as err:
        raise CouldNotRunError(f"on the base {base[:12]}, {err}") from err
    if lost:  # what the base's unread output held cannot be told old
        raise CouldNotRunError(
            f"on the base {base[:12]}, read in part: {'; '.join(lost)}"
        )
    bases = [f for f in found if f.path in wanted]
    return _new(heads, bases), gaps


def _boxed(
    tool: Tool,
    project_name: str,
    spec: str,
    tree: Path,
    commit: str,
    base: str,
    root: Path,
    *,
    tools: Path,
) -> tuple[list[Finding], list[str]]:
    """The tool's findings on commit and what of its output went unread, its words run by gate.check in place of the
    check, tools mounted; root holds commit's files to read each line from. Every kept file the reader reads is read; one
    it cannot, or one the gate's keep left out, is a gap. A run that wrote no finding and exited non-zero, or left a gap,
    gave none: it raises."""
    folder = conf.state_dir() / project_name / "analysers" / spec / tool.name
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / gate.LOG
    start = log.stat().st_size if log.exists() else 0
    words = shlex.join(word for word in tool.command if word != FILES)
    try:
        line = gate.check(
            project_name,
            tree,
            commit,
            base,
            folder,
            command=BUILD.format(words=words),
            keep=BUILT,
            tools=tools,
        )
    except cli.Refused as err:  # no image for the project, say
        line = f"cannot {err}"
    if line != "green":
        raise CouldNotRunError(f"the gate's sandbox gave: {line}")
    kept, written = folder / BUILT, folder / BUILT / "out"
    try:
        code = int((kept / "exit").read_text(encoding="utf-8"))
        listed = (kept / "made").read_text(encoding="utf-8", errors="replace")
        made = set(listed.split("\0")) - {""}
    except (OSError, ValueError) as err:
        raise CouldNotRunError("its run in the sandbox left no exit status") from err
    outputs = sorted(p for p in written.rglob("*") if p.is_file())
    held = {f"./{p.relative_to(written).as_posix()}" for p in outputs}
    gaps: list[str] = []
    if made - held:  # past the gate's keep, which copies no file over its room
        mib = gate.KEEP_BYTES >> 20
        gaps.append(
            f"the gate kept {len(made & held)} of its {len(made)} output files, {mib} MiB in all"
        )
    said: list[Said] = []
    unread: list[str] = []
    for p in outputs:
        try:
            said += tool.reader(p.read_text(encoding="utf-8", errors="replace"))
        except CouldNotRunError as err:
            unread.append(str(err))
    if unread:
        gaps.append(
            f"{len(unread)} of its {len(outputs)} output files unread: {unread[0]}"
        )
    if not said and gaps and code == 0:
        raise CouldNotRunError("; ".join(gaps))
    if code != 0 and not said:
        with log.open("rb") as out:
            _ = out.seek(start)
            tail = [
                row
                for row in out.read().decode(errors="replace").splitlines()
                if row.strip()
            ]
        raise CouldNotRunError(
            f"its build exited {code} in the gate's sandbox: {tail[-1].strip() if tail else 'no output'}"
        )
    once = dict.fromkeys(_in_work(each) for each in said)  # a project two builds read
    return _findings(tool, root, list(once)), gaps


def _in_work(said: Said) -> Said:
    """said with its file as the tree's path: one under the sandbox's /work made relative, as the build saw the tree there."""
    folded = posixpath.normpath(said[1])
    work = sandbox.WORK + "/"
    name = folded.removeprefix(work)
    return (said[0], name, *said[2:])  # pyright: ignore[reportReturnType] -- four or five fields, as said had


def _fetched(tool: Tool) -> Path:
    """The state's folder of the sandbox tables' tools: build.sh, and each of tool's `fetch` URLs saved by its name in a
    folder named for the tool, kept while its sha256 is the pinned one; a .tgz is unpacked once beside it, as
    `<name>.<sha256>.d`. Whatever else the tool's folder holds, an older pin's, goes: build.sh's globs find these alone."""
    root = conf.state_dir() / "analysers-tools"
    script = root / BUILD_SCRIPT.name
    root.mkdir(parents=True, exist_ok=True)
    if not script.is_file() or script.read_bytes() != BUILD_SCRIPT.read_bytes():
        _publish(script, BUILD_SCRIPT.read_bytes())
    script.chmod(0o755)
    folder = root / tool.name
    pinned = {url.rsplit("/", 1)[-1]: pin for url, pin in tool.fetch.items()}
    names = {"bin", *pinned, *(f"{name}.{pin}.d" for name, pin in pinned.items())}
    for old in sorted(folder.iterdir()) if folder.is_dir() else []:
        if old.name not in names and not old.name.startswith(TEMP):
            if old.is_dir() and not old.is_symlink():
                shutil.rmtree(old)
            else:
                old.unlink()
    for url, pin in tool.fetch.items():
        saved = folder / url.rsplit("/", 1)[-1]
        if not saved.is_file() or hashlib.sha256(saved.read_bytes()).hexdigest() != pin:
            try:
                with urllib.request.urlopen(url, timeout=FETCH_SECONDS) as answer:
                    data: bytes = answer.read()
            except OSError as err:  # still an OSError: a reading table's note names its fetched tools (spec 339)
                raise OSError(f"{url} could not be fetched: {err}") from err
            except (ValueError, http.client.HTTPException) as err:
                raise CouldNotRunError(f"{url} could not be fetched: {err}") from err
            got = hashlib.sha256(data).hexdigest()
            if got != pin:
                raise CouldNotRunError(f"{url} has sha256 {got}, not the pinned {pin}")
            saved.parent.mkdir(parents=True, exist_ok=True)
            _publish(saved, data)
        unpacked = saved.with_name(f"{saved.name}.{pin}.d")
        if (
            saved.name.endswith((".tgz", ".tar.gz", ".tar.xz"))
            and not unpacked.is_dir()
        ):
            made = tempfile.mkdtemp(dir=saved.parent, prefix=TEMP)
            try:
                with tarfile.open(saved) as archive:
                    archive.extractall(made, filter="data")
                os.replace(made, unpacked)
            except tarfile.TarError as err:  # pinned, yet no safe archive
                shutil.rmtree(made)
                raise CouldNotRunError(
                    f"{url} could not be unpacked: {cli.one_line(str(err))}"
                ) from err
            except OSError:  # another judge unpacked it first, or the disk said no
                shutil.rmtree(made)
                if not unpacked.is_dir():
                    raise
    return root


def _bin(tool: Tool) -> Path:
    """The fetched tools with tool's `bin` folder, each name a link to the one fetched file its glob matches, executable
    (spec 339): a reading table's run has that folder first on its PATH."""
    root = _fetched(tool)
    folder = root / tool.name
    made = folder / "bin"
    made.mkdir(exist_ok=True)
    for name, glob in tool.bins.items():
        found = [p for p in folder.glob(glob) if p.is_file() and made not in p.parents]
        if len(found) != 1:
            raise CouldNotRunError(
                f"its bin {name} {glob} matches {len(found)} fetched files, not one"
            )
        found[0].chmod(found[0].stat().st_mode | 0o555)
        link, target = made / name, os.path.relpath(found[0], made)
        if not link.is_symlink() or os.readlink(link) != target:
            staged = made / f"{TEMP}{name}.{os.getpid()}"
            staged.unlink(missing_ok=True)
            staged.symlink_to(target)
            os.replace(staged, link)
    return root


def _publish(path: Path, data: bytes) -> None:
    """path holding data, whole or not at all: another judge may read it at once."""
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=TEMP, delete=False
    ) as file:
        _ = file.write(data)
    os.replace(file.name, path)
