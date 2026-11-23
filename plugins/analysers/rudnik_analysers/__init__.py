"""The analysers judge (spec 90): static analysers read the branch before the review; only a finding the branch added, of
a rule that names a flaw by definition, blocks. Every other new finding is a note, and so is a tool that cannot run. A
finding is matched by what it says, not by its line, so an edit above an old finding leaves it old. The tools: ruff,
shellcheck, basedpyright, and PMD and CPD for Java (spec 171), which run no build: Error Prone, Infer and SpotBugs would
run the branch's code outside the sandbox. cpd reads every Java file, as basedpyright does: a copy shows only among those.
gitleaks names a secret in a changed file and osv-scanner a known vulnerability of a changed lockfile's packages (spec 279).

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
"""

import fnmatch
import functools
import hashlib
import json
import shutil
import subprocess
import tempfile
import tomllib
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree  # expat: no external entity, expansion capped

from rudnik import conf, project

TOOLS = Path(__file__).with_name("tools.toml")
TIMEOUT_SECONDS = 300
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
    """Read SARIF 2.1.0's results, a `file:` URI (PMD writes absolute ones) as a path."""
    try:
        found: list[Said] = []
        for item in (i for r in json.loads(output)["runs"] for i in r["results"]):
            at = item["locations"][0]["physicalLocation"]
            uri = str(at["artifactLocation"]["uri"])
            name = unquote(urlparse(uri).path) if uri[:5].lower() == "file:" else uri
            rule, text = str(item["ruleId"]), str(item["message"]["text"])
            found.append((rule, name, int(at["region"]["startLine"]), text))
        return found
    except (ValueError, LookupError, TypeError, OverflowError, RecursionError) as err:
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


READERS: dict[str, Callable[[str], list[Said]]] = {
    "ruff_json": ruff_json,
    "shellcheck_json1": shellcheck_json1,
    "basedpyright_json": basedpyright_json,
    "sarif": sarif,
    "cpd_xml": cpd_xml,
    "gitleaks_json": gitleaks_json,
    "osv_json": osv_json,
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
    if not isinstance(whole, bool) or not isinstance(each, bool):
        raise CouldNotRunError("its whole or each is not a boolean")
    return Tool(
        name,
        command,
        files,
        READERS[reader],
        _words(table, "blocks"),
        _exits(table),
        whole,
        each,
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


def _git(tree: Path, *args: str) -> str:
    words = ["git", "--literal-pathspecs", "-C", str(tree), *args]
    return _call(words).decode(errors="replace")


def _unpack(tree: Path, base: str, root: Path) -> Path:
    """base's files unpacked into root, read from the repository alone; root."""
    try:
        archive = _call(["git", "-C", str(tree), "archive", "--format=tar", base])
        _ = _call(["tar", "-x", "-C", str(root)], data=archive)
    except (OSError, subprocess.SubprocessError) as err:
        raise CouldNotRunError(f"the base {base} could not be unpacked: {err}") from err
    return root


def _symbol_and_text(lines: list[str], line: int) -> tuple[str, str]:
    """The nearest def or class line above with less indentation, and the line with its whitespace folded."""
    here = lines[line - 1] if 1 <= line <= len(lines) else ""
    indent = len(here) - len(here.lstrip())
    above = reversed(lines[: max(line - 1, 0)])
    outer = (each.strip() for each in above if len(each) - len(each.lstrip()) < indent)
    symbol = next((each for each in outer if each.startswith(SYMBOL_STARTS)), "")
    return symbol, " ".join(here.split())


def _relative(root: Path, filename: str) -> str:
    named, at = (root / filename).resolve(), root.resolve()  # absolute replaces root
    return (named.relative_to(at) if named.is_relative_to(at) else named).as_posix()


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _run(tool: Tool, root: Path, paths: list[str]) -> list[Finding]:
    """The tool's findings on paths (relative to root), run in root: once a path for a tool that reads one (each)."""
    if tool.each and len(paths) > 1:
        return [found for path in paths for found in _run(tool, root, [path])]
    # A path that starts with - is read as an option (a branch's `--help` file would stop the scan): ./ keeps it a path.
    named = [f"./{p}" if p.startswith("-") else p for p in paths]
    words = [w for word in tool.command for w in (named if word == FILES else [word])]
    try:
        output = _call(words, root, exits=tool.exits).decode(errors="replace")
    except subprocess.CalledProcessError as err:  # a crash, or a signal (negative)
        raise CouldNotRunError(f"it exited with status {err.returncode}") from err
    except FileNotFoundError as err:
        raise CouldNotRunError(f"{words[0]} is not on PATH") from err
    except subprocess.TimeoutExpired as err:
        raise CouldNotRunError(f"over {TIMEOUT_SECONDS} s") from err
    except OSError as err:
        raise CouldNotRunError(str(err)) from err
    return _findings(tool, root, output)


def _findings(tool: Tool, root: Path, output: str) -> list[Finding]:
    """The tool's output read into findings, each with its symbol and line text from root's files."""
    texts: dict[str, list[str]] = {}
    found: list[Finding] = []
    for rule, filename, line, message, *about in tool.reader(output):
        path = _relative(root, filename)
        if path not in texts:
            texts[path] = _lines(root / path)
        symbol, text = _symbol_and_text(texts[path], line)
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
    tree: Path,
    base: str,
    head: str,
    changed: list[str],
    scratch: Callable[[], Path],
) -> list[Finding]:
    """Compare whole revisions or changed files, retaining only the branch's new findings."""
    if tool.whole:
        paths = _matching(
            tool, _git(tree, "ls-tree", "-r", "-z", "--name-only", head).split("\0")
        )
        old = _matching(
            tool, _git(tree, "ls-tree", "-r", "-z", "--name-only", base).split("\0")
        )
        heads = _run(tool, tree, paths) if paths else []
        bases = _run(tool, scratch(), old) if old else []
        wanted = set(changed)
        return _new(
            [f for f in heads if f.path in wanted],
            [f for f in bases if f.path in wanted],
        )
    paths = _matching(tool, changed)
    heads = _run(tool, tree, paths) if paths else []
    flagged = sorted({f.path for f in heads} & set(paths))
    if not flagged:
        return heads
    listed = _git(tree, "ls-tree", "-r", "-z", "--name-only", base, "--", *flagged)
    old = sorted(set(flagged) & set(listed.split("\0")))
    return _new(heads, _run(tool, scratch(), old) if old else [])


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
    del project_name, spec  # one judging for any project and spec
    names = _git(tree, "diff", "--name-only", "-z", base, head, "--").split("\0")
    changed = [name for name in names if name and (tree / name).is_file()]
    blocking: list[Finding] = []
    others: list[Finding] = []
    failed: list[str] = []
    with tempfile.TemporaryDirectory(prefix="rudnik-analysers-") as scratch:
        base_root = functools.cache(lambda: _unpack(tree, base, Path(scratch)))
        for name, table in _tables().items():
            try:
                tool = _tool(name, table)
                new = _judge_tool(tool, tree, base, head, changed, base_root)
            except CouldNotRunError as err:
                failed.append(f"analyser {name} could not run: {err}")
                continue
            for finding in sorted(new, key=lambda f: (f.path, f.line)):
                ruled = "*" in tool.blocks or finding.rule in tool.blocks
                (blocking if ruled else others).append(finding)
    return [_line(finding) for finding in blocking], _notes(others) + failed
