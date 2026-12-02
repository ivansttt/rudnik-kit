"""The analysers plug-in blocks only a finding the branch added (spec 90): its `judge` walked over a real git repo, installed
from plugins/analysers as `uv tool install --with` would, with stand-in `ruff`, `shellcheck` and `basedpyright` on PATH and no real
one (spec 91: the shell and type readers, and basedpyright's whole-project runs at head and base; spec 171: a stand-in `pmd`
whose `check` reads Java with PMD's rules and whose `cpd` finds copies across every Java file; spec 172: a stand-in `semgrep`
reading C# and Java, one registry config a language; spec 279: a stand-in `gitleaks` that, like the real one, reads only the
first path it is given and honours the branch's .gitleaksignore and gitleaks:allow unless told not to, and a stand-in
`osv-scanner` naming a lockfile's known vulnerabilities). Spec 310: no table runs semgrep, so its stand-in is never run."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

JUDGES = "rudnik.judges"
COULD_NOT_RUN = "analyser ruff could not run: "
FLEET_TOOLS = (
    "actionlint",
    "hadolint",
    "biome",
    "sqlfluff",
    "squawk",
    "trivy",
    "pylint",
    "vulture",
    "lizard",
    "trufflehog",
    "jscpd",
)  # spec 325, spec 353, spec 354
ANALYSERS = (
    "ruff",
    "shellcheck",
    "basedpyright",
    "pmd",
    "semgrep",
    "gitleaks",
    "osv-scanner",
    *FLEET_TOOLS,
)
NO_LEAKS = "#!/bin/sh\necho '[]'\n"

# A stand-in gitleaks: `dir --report-format json`'s list for each `SECRET-<word>` on a line of the ONE path it reads, the first
# it is given, as the real `gitleaks dir` does, the matched word its Secret. Like the real one it skips a fingerprint
# (`<file>:<rule>:<line>`) listed in the .gitleaksignore of the folder it runs in, unless --gitleaks-ignore-path names
# another, and a line marked gitleaks:allow, unless --ignore-gitleaks-allow; it exits 0 under --exit-code 0.
GITLEAKS = """#!{python}
import json, os, re, sys

args = sys.argv[1:]
valued = {{"--report-format", "--report-path", "--exit-code", "--config", "--gitleaks-ignore-path"}}
paths = [a for at, a in enumerate(args) if at and not a.startswith("-") and args[at - 1] not in valued]
ignore = args[args.index("--gitleaks-ignore-path") + 1] if "--gitleaks-ignore-path" in args else "."
ignore = os.path.join(ignore, ".gitleaksignore") if os.path.isdir(ignore) else ignore
ignored = open(ignore, encoding="utf-8").read().split() if os.path.isfile(ignore) else []
found = []
with open(paths[0], encoding="utf-8") as text:
    for row, line in enumerate(text, start=1):
        secret = re.search(r"SECRET-[a-z]+", line)
        fingerprint = paths[0] + ":generic-api-key:" + str(row)
        allowed = "gitleaks:allow" in line and "--ignore-gitleaks-allow" not in args
        if secret and fingerprint not in ignored and not allowed:
            found.append({{
                "RuleID": "generic-api-key",
                "Description": "Detected a Generic API Key",
                "StartLine": row,
                "Match": line.strip(),
                "Secret": secret.group(),
                "File": paths[0],
                "Fingerprint": fingerprint,
            }})
print(json.dumps(found))
sys.exit(0 if args[args.index("--exit-code") + 1] == "0" or not found else 1)
"""

# A stand-in osv-scanner: `scan --format json`'s results for each `name==version` line of the lockfiles it is given, their
# vulnerabilities from KNOWN, each group of aliases once in `groups`; like the real one it names each lockfile by its
# absolute path, exits 1 when it found a vulnerability, and 128 with no output when the lockfiles hold no package.
OSV = """#!{python}
import json, os, sys

# Each vulnerability under two aliases, as osv-scanner names them: its groups say which ids are one.
KNOWN = {{"django==3.0.0": [["PYSEC-2020-31", "GHSA-old-1"]], "requests==2.0.0": [["PYSEC-2014-14", "GHSA-new-1"], ["PYSEC-2015-9"]]}}
results, packages = [], 0
for name in [a for a in sys.argv[1:] if a not in ("scan", "--format", "json")]:
    with open(name, encoding="utf-8") as text:
        pins = [line.strip() for line in text if "==" in line]
    packages += len(pins)
    held = [{{
        "package": {{"name": pin.split("==")[0], "version": pin.split("==")[1], "ecosystem": "PyPI"}},
        "vulnerabilities": [{{"id": v, "summary": "known flaw " + g[0]}} for g in KNOWN[pin] for v in g],
        "groups": [{{"ids": g, "aliases": g, "max_severity": "7.5"}} for g in KNOWN[pin]],
    }} for pin in pins if pin in KNOWN]
    if held:
        results.append({{"source": {{"path": os.path.abspath(name), "type": "lockfile"}}, "packages": held}})
if not packages:
    sys.exit(128)
print(json.dumps({{"results": results}}))
sys.exit(1 if results else 0)
"""

# A stand-in ruff: ruff's JSON shape for each line holding a `# <CODE>` marker, its message the code before the marker (so an
# old and a new finding of the same line say the same). Like ruff, it writes .ruff_cache where it runs unless told not to.
RUFF = """#!{python}
import json, os, re, sys

args = sys.argv[1:]
if "--no-cache" not in args:
    os.makedirs(".ruff_cache", exist_ok=True)
    with open(os.path.join(".ruff_cache", "CACHEDIR.TAG"), "w") as tag:
        tag.write("Signature: 8a477f597d28d172789f06886806bc55\\n")
found = []
for name in [arg for arg in args if arg.endswith((".py", ".pyi"))]:
    with open(name, encoding="utf-8") as text:
        for row, line in enumerate(text, start=1):
            marker = re.search(r"# ([A-Z]+[0-9]+)\\b", line)
            if marker:
                found.append({{
                    "code": marker.group(1),
                    "message": line.split("#")[0].strip(),
                    "filename": os.path.abspath(name),
                    "location": {{"row": row, "column": 1}},
                    "end_location": {{"row": row, "column": len(line)}},
                    "fix": None,
                    "url": "",
                    "noqa_row": row,
                }})
print(json.dumps(found))
"""
NO_JSON = "#!/bin/sh\necho 'ruff: something broke inside (stand-in)'\n"

# A stand-in shellcheck: `--format=json1`'s comments for each `# SC<n>` marker in the files it is given (named as given), its
# message the code before the marker; like shellcheck, it exits 1 when it printed a comment.
SHELLCHECK = """#!{python}
import json, re, sys

comments = []
for name in [arg for arg in sys.argv[1:] if not arg.startswith("-")]:
    with open(name, encoding="utf-8") as text:
        for row, line in enumerate(text, start=1):
            marker = re.search(r"# SC([0-9]+)\\b", line)
            if marker:
                comments.append({{
                    "file": name,
                    "line": row,
                    "endLine": row,
                    "column": 1,
                    "endColumn": len(line),
                    "level": "info",
                    "code": int(marker.group(1)),
                    "message": line.split("#")[0].strip(),
                    "fix": None,
                }})
print(json.dumps({{"comments": comments}}))
sys.exit(1 if comments else 0)
"""

# A stand-in basedpyright: `--outputjson`'s generalDiagnostics for each `# report<Rule>` marker in the files it is given (an
# absolute file, a 0-based line), its message the code before the marker; it logs where it ran and its file arguments (as
# paths relative to where it ran), and like basedpyright it exits 1 when it printed a diagnostic.
BASEDPYRIGHT = """#!{python}
import json, os, re, sys

files = [arg for arg in sys.argv[1:] if not arg.startswith("-")]
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps({{"cwd": os.getcwd(), "files": [os.path.relpath(os.path.abspath(f)) for f in files]}}) + "\\n")
found = []
for name in [f for f in files if f.endswith((".py", ".pyi"))]:
    with open(name, encoding="utf-8") as text:
        for row, line in enumerate(text):
            marker = re.search(r"# (report[A-Za-z]+)\\b", line)
            if marker:
                found.append({{
                    "file": os.path.abspath(name),
                    "severity": "error",
                    "message": line.split("#")[0].strip(),
                    "range": {{"start": {{"line": row, "character": 4}}, "end": {{"line": row, "character": 9}}}},
                    "rule": marker.group(1),
                }})
summary = {{"filesAnalyzed": len(files), "errorCount": len(found), "warningCount": 0, "informationCount": 0}}
print(json.dumps({{"version": "1.31.0", "time": "0", "generalDiagnostics": found, "summary": summary}}))
sys.exit(1 if found else 0)
"""

# A stand-in pmd 7, reading the files after `-d`. `pmd check` writes SARIF 2.1.0 with a result for each line ending in a
# `// <Rule>` marker (the file a `file:` URI, as PMD writes it; the message the code before the marker). `pmd cpd` writes
# CPD's namespaced XML, as PMD 7 does: a `file` for each file read, and one `duplication` for every two lines carrying the same
# `// CPD <name>` marker (paths as given). Like pmd, it exits 4 on a finding unless told --no-fail-on-violation.
PMD = """#!{python}
import json, os, re, sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

command, args = sys.argv[1], sys.argv[2:]
files = args[args.index("-d") + 1:]
lines = []
for name in files:
    with open(name, encoding="utf-8") as text:
        lines += [(name, row, line.rstrip()) for row, line in enumerate(text, start=1)]
if command == "check":
    results = []
    for name, row, line in lines:
        marker = re.search(r"// ([A-Za-z]+)$", line)
        if marker and marker.group(1) != "CPD":
            location = {{
                "artifactLocation": {{"uri": Path(os.path.abspath(name)).as_uri()}},
                "region": {{"startLine": row, "startColumn": 5, "endLine": row, "endColumn": 20}},
            }}
            results.append({{
                "ruleId": marker.group(1),
                "ruleIndex": len(results),
                "message": {{"text": line.split("//")[0].strip()}},
                "locations": [{{"physicalLocation": location}}],
            }})
    run = {{"tool": {{"driver": {{"name": "PMD", "version": "7.7.0", "rules": []}}}}, "results": results, "invocations": []}}
    print(json.dumps({{"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [run]}}))
    found = bool(results)
elif command == "cpd":
    marks = {{}}
    for name, row, line in lines:
        marker = re.search(r"// CPD ([a-z]+)$", line)
        if marker:
            marks.setdefault(marker.group(1), []).append((name, row, line))
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<pmd-cpd xmlns="https://pmd-code.org/schema/cpd-report" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" pmdVersion="7.7.0" version="1.0.0">',
    ]
    out += ['   <file path=%s totalNumberOfTokens="120"/>' % quoteattr(name) for name in files]
    found = False
    for copies in marks.values():
        for pair in zip(copies[0::2], copies[1::2]):
            found = True
            out.append('   <duplication lines="1" tokens="100">')
            for name, row, line in pair:
                out.append(
                    '      <file begintoken="0" column="5" endcolumn="40" endline="%d" endtoken="99" line="%d" path=%s/>'
                    % (row, row, quoteattr(name))
                )
            out.append("      <codefragment><![CDATA[%s]]></codefragment>" % pair[0][2])
            out.append("   </duplication>")
    out.append("</pmd-cpd>")
    print("\\n".join(out))
else:
    sys.exit(2)
sys.exit(4 if found and "--no-fail-on-violation" not in args else 0)
"""

# A stand-in semgrep: `scan --sarif`'s SARIF 2.1.0 with a result for each `// rule:<id>` marker in the files it is given (the
# file's URI the path as given, as semgrep writes it; the message the code before the marker). It logs each run's --config and
# its files, and like semgrep it exits 0 on findings.
SEMGREP = """#!{python}
import json, re, sys

args = sys.argv[1:]
config = args[args.index("--config") + 1] if "--config" in args else None
files = [
    arg for at, arg in enumerate(args)
    if not arg.startswith("-") and arg != "scan" and (at == 0 or args[at - 1] != "--config")
]
with open({scans!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps({{"config": config, "files": files}}) + "\\n")
results = []
for name in files:
    with open(name, encoding="utf-8") as text:
        for row, line in enumerate(text, start=1):
            marker = re.search(r"// rule:([A-Za-z0-9_.-]+)$", line.rstrip())
            if marker:
                location = {{
                    "artifactLocation": {{"uri": name, "uriBaseId": "%SRCROOT%"}},
                    "region": {{"startLine": row, "startColumn": 9, "endLine": row, "endColumn": 30}},
                }}
                results.append({{
                    "ruleId": marker.group(1),
                    "message": {{"text": line.split("//")[0].strip()}},
                    "locations": [{{"physicalLocation": location}}],
                }})
run = {{"tool": {{"driver": {{"name": "Semgrep OSS", "semanticVersion": "1.95.0", "rules": []}}}}, "results": results}}
print(json.dumps({{"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [run]}}))
"""

BASE_MOD = "import os  # F401\n\n\ndef keep():\n    return 1\n"
# Two lines above the old finding, a new F401 of the same text in a new function, a new E501.
HEAD_MOD = (
    '"""A module of the kit\'s."""\n'
    "\n"
    "import os  # F401\n"
    "\n"
    "\n"
    "def keep():\n"
    "    return 1\n"
    "\n"
    "\n"
    "def helper():\n"
    "    import os  # F401\n"
    "    return 2\n"
    "\n"
    "\n"
    'LONG = "a line the stand-in calls too long"  # E501\n'
)
EXTRA = "def compute():\n    unused = 1  # F841\n    return 2\n"

# An old possibly-unbound finding the head moves down two lines, a new unknown member type and a new undefined name.
BASE_TYPED = (
    "def load(flag):\n"
    "    if flag:\n"
    "        value = 1\n"
    "    return value  # reportPossiblyUnboundVariable\n"
)
HEAD_TYPED = (
    '"""Typed things."""\n'
    "\n"
    "def load(flag):\n"
    "    if flag:\n"
    "        value = 1\n"
    "    return value  # reportPossiblyUnboundVariable\n"
    "\n"
    "\n"
    "def fetch(thing):\n"
    "    return thing.size  # reportUnknownMemberType\n"
    "\n"
    "\n"
    "def broken():\n"
    "    return missing  # reportUndefinedVariable\n"
)
# A file the branch leaves alone, holding an undefined name; one the branch deletes; a new shell script.
STILL = "def lonely():\n    return nowhere  # reportUndefinedVariable\n"
GONE = "def helper():\n    return 3\n"
SCRIPT = "#!/bin/sh\necho $1  # SC2086\n"

# An old unused local the head moves down two lines; a new unused private field and System.out.println; two new copies of one
# method within App.java, and a new copy of a method Lib.java (which the branch leaves alone) already holds.
BASE_APP = (
    "class App {\n"
    "    void run() {\n"
    "        int unused = 1; // UnusedLocalVariable\n"
    "    }\n"
    "}\n"
)
HEAD_APP = (
    "class App {\n"
    "    private int count = 0; // UnusedPrivateField\n"
    "    void run() {\n"
    '        System.out.println("run"); // SystemPrintln\n'
    "        int unused = 1; // UnusedLocalVariable\n"
    "    }\n"
    "    int twice(int a) { return a + a; } // CPD inner\n"
    "    int again(int a) { return a + a; } // CPD inner\n"
    "    int triple(int a) { return a * 3; } // CPD shared\n"
    '    String name() { return "app"; } // rule:java.c\n'
    "}\n"
)
# An old semgrep finding the head moves down two lines, and a new one.
BASE_CS = (
    "class Program {\n"
    "    static void Main() {\n"
    "        var old = 1; // rule:csharp.a\n"
    "    }\n"
    "}\n"
)
HEAD_CS = (
    "using System;\n"
    "\n"
    "class Program {\n"
    "    static void Main() {\n"
    "        var old = 1; // rule:csharp.a\n"
    '        Console.WriteLine("hi"); // rule:csharp.b\n'
    "    }\n"
    "}\n"
)
LIB = "class Lib {\n    int triple(int a) { return a * 3; } // CPD shared\n}\n"


def _row(text: str, needle: str) -> int:
    (row,) = [
        n
        for n, line in enumerate(text.splitlines(), start=1)
        if line.startswith(needle)
    ]
    return row


def _git(tree: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(tree), *args], check=True, capture_output=True, text=True
    )
    return done.stdout


def _path_without_analysers(to: Path) -> Path:
    """A folder of links to every program on PATH but the analysers, so the judge still finds git, tar and the rest."""
    to.mkdir()
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        try:
            programs = sorted(Path(folder).iterdir()) if folder else []
        except OSError:
            continue
        for program in programs:
            link = to / program.name
            if program.name in ANALYSERS or os.path.lexists(link):
                continue
            if program.is_file() and os.access(program, os.X_OK):
                link.symlink_to(program)
    return to


def _judge_with(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    log: str = "",
    scans: str = "",
    **scripts: str,
) -> Callable[[str, str, Path, str, str], tuple[list[str], list[str]]]:
    """The plug-in's judge, installed from plugins/analysers as `uv tool install --with` would (its entry point found in the
    judges group), on a PATH of tmp_path/bin's stand-ins, one a script, before every program but a real analyser."""
    programs = _path_without_analysers(tmp_path / "programs")
    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")) and name not in env:
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    # Spec 309's sandbox tables build the branch in the gate's sandbox: these walks read the files with no sandbox, so on
    # this machine (spec 324).
    config = Path(env["RUDNIK_CONFIG"])
    config.mkdir(exist_ok=True)
    # Spec 325's, 353's and 354's tables read only where a walk gives their stand-in.
    unread = [
        n
        for n in ("error-prone", "spotbugs", "roslyn", *FLEET_TOOLS)
        if n not in scripts
    ]
    off = 'sandbox = "none"\n' + "".join(
        f"[analysers.{n}]\nfiles = []\n" for n in unread
    )
    _ = (config / "config.toml").write_text(off, encoding="utf-8")
    stand_in = tmp_path / "bin"
    monkeypatch.setenv("PATH", os.pathsep.join([str(stand_in), str(programs)]))
    stand_in.mkdir(exist_ok=True)
    for name, script in scripts.items():
        _ = (stand_in / name).write_text(
            script.format(python=sys.executable, log=log, scans=scans), encoding="utf-8"
        )
        (stand_in / name).chmod(0o755)
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("analysers", site, monkeypatch) == "rudnik_analysers"
    found = [entry for entry in entry_points(group=JUDGES) if entry.name == "analysers"]
    assert [(entry.value, entry.dist and entry.dist.name) for entry in found] == [
        ("rudnik_analysers", "rudnik-analysers")
    ]
    return found[0].load().judge


def test_only_a_finding_the_branch_added_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "basedpyright.log"
    semgrep, scans = tmp_path / "bin" / "semgrep", tmp_path / "semgrep.log"
    judge = _judge_with(
        tmp_path,
        monkeypatch,
        shellcheck=SHELLCHECK,
        basedpyright=BASEDPYRIGHT,
        pmd=PMD,
        semgrep=SEMGREP,
        gitleaks=NO_LEAKS,
        log=str(runs),
        scans=str(scans),
    )
    ruff, pmd = tmp_path / "bin" / "ruff", tmp_path / "bin" / "pmd"

    # A repo whose base holds an old F401 and whose head adds above it, a new F401 in a new function, an E501 and a new file;
    # whose head moves an old type finding down two lines and adds two new ones, adds a shell script, deletes a file and
    # leaves one holding an undefined name alone; whose head moves an old unused local in App.java down two lines and adds an
    # unused private field, a println, two copies of a method and a copy of one in Lib.java, which it leaves alone, and a new
    # semgrep finding; and whose head moves an old semgrep finding in Program.cs down two lines and adds a new one.
    tree = tmp_path / "tree"
    tree.mkdir()
    _git(tree, "init", "-q", "-b", "main")
    (tree / "mod.py").write_text(BASE_MOD, encoding="utf-8")
    (tree / "typed.py").write_text(BASE_TYPED, encoding="utf-8")
    (tree / "still.py").write_text(STILL, encoding="utf-8")
    (tree / "gone.py").write_text(GONE, encoding="utf-8")
    _ = (tree / "App.java").write_text(BASE_APP, encoding="utf-8")
    _ = (tree / "Lib.java").write_text(LIB, encoding="utf-8")
    _ = (tree / "Program.cs").write_text(BASE_CS, encoding="utf-8")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "base")
    (tree / "mod.py").write_text(HEAD_MOD, encoding="utf-8")
    (tree / "extra.py").write_text(EXTRA, encoding="utf-8")
    (tree / "typed.py").write_text(HEAD_TYPED, encoding="utf-8")
    (tree / "run.sh").write_text(SCRIPT, encoding="utf-8")
    (tree / "gone.py").unlink()
    _ = (tree / "App.java").write_text(HEAD_APP, encoding="utf-8")
    _ = (tree / "Program.cs").write_text(HEAD_CS, encoding="utf-8")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "head")
    base, head = _git(tree, "rev-parse", "HEAD~1", "HEAD").split()
    before = _git(tree, "status", "--porcelain", "--ignored")

    def judged() -> tuple[list[str], list[str]]:
        blocking, notes = judge(
            "kit-project",
            "90-the-analysers-plug-in-blocks-only-new-findings",
            tree,
            base,
            head,
        )
        assert _git(tree, "status", "--porcelain", "--ignored") == before, (
            "the judge wrote the tree"
        )
        return list(blocking), list(notes)

    # Only what the branch added blocks: the new F401 (an old one of the same text moved down two lines stays old), the
    # new file's F841 and the new undefined name (the old possibly-unbound one moved down two lines stays old, the one in
    # the file the branch left alone is not the branch's) and the new unused private field (the old unused local moved down two
    # lines stays old); the new E501, unknown member type, SC2086, println and each new copy are notes, a copy naming the
    # other, but none at Lib.java, which the branch did not change. Semgrep never runs (spec 310): its stand-in's markers in
    # Program.cs and App.java give no note.
    ruff.write_text(RUFF.format(python=sys.executable), encoding="utf-8")
    ruff.chmod(0o755)
    blocking, notes = judged()
    new_f401 = _row(HEAD_MOD, "    import os")
    field = f"App.java:{_row(HEAD_APP, '    private int count')} ANALYSER pmd UnusedPrivateField private int count = 0;"
    undefined = f"typed.py:{_row(HEAD_TYPED, '    return missing')} ANALYSER basedpyright reportUndefinedVariable return missing"
    python = [
        f"mod.py:{new_f401} ANALYSER ruff F401 import os",
        f"extra.py:{_row(EXTRA, '    unused')} ANALYSER ruff F841 unused = 1",
        undefined,
    ]
    assert sorted(blocking) == sorted([*python, field]), blocking
    type_and_shell = [
        f"typed.py:{_row(HEAD_TYPED, '    return thing')} ANALYSER basedpyright reportUnknownMemberType return thing.size",
        f"run.sh:{_row(SCRIPT, 'echo')} ANALYSER shellcheck SC2086 echo $1",
    ]
    twice, again = _row(HEAD_APP, "    int twice"), _row(HEAD_APP, "    int again")
    copy = "ANALYSER cpd CPD 1 lines (100 tokens) also at"
    java = [
        f'App.java:{_row(HEAD_APP, "        System")} ANALYSER pmd SystemPrintln System.out.println("run");',
        f"App.java:{twice} {copy} App.java:{again}",
        f"App.java:{again} {copy} App.java:{twice}",
        f"App.java:{_row(HEAD_APP, '    int triple')} {copy} Lib.java:{_row(LIB, '    int triple')}",
    ]
    long = f'mod.py:{_row(HEAD_MOD, "LONG")} ANALYSER ruff E501 LONG = "a line the stand-in calls too long"'
    assert sorted(notes) == sorted([long, *type_and_shell, *java]), notes
    assert not any("semgrep" in note for note in notes), notes
    assert not scans.exists(), "semgrep ran"

    # basedpyright reads the whole project: once on the head's .py files, once on the base's, which name the deleted file
    # the head's do not; each in a copy, never in the tree (spec 324).
    logged = [
        json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines()
    ]
    assert sorted(sorted(run["files"]) for run in logged) == [
        ["extra.py", "mod.py", "still.py", "typed.py"],
        ["gone.py", "mod.py", "still.py", "typed.py"],
    ], logged
    assert all(Path(run["cwd"]).resolve() != tree.resolve() for run in logged), logged

    # A ruff that is not on PATH, or that prints no JSON, never blocks: one note says it could not run, beside the others'.
    for missing in (True, False):
        if missing:
            ruff.unlink()
        else:
            ruff.write_text(NO_JSON, encoding="utf-8")
            ruff.chmod(0o755)
        blocking, notes = judged()
        assert sorted(blocking) == sorted([undefined, field]), (missing, blocking)
        failed = [note for note in notes if note.startswith(COULD_NOT_RUN)]
        assert len(failed) == 1 and sorted(set(notes) - set(failed)) == sorted(
            type_and_shell + java
        ), (missing, notes)

    # A pmd that is not on PATH never blocks: pmd and cpd say so in a note, and their findings are gone; with semgrep gone too,
    # no note names it.
    pmd.unlink()
    semgrep.unlink()
    _ = ruff.write_text(RUFF.format(python=sys.executable), encoding="utf-8")
    blocking, notes = judged()
    assert sorted(blocking) == sorted(python), blocking
    not_on_path = [
        f"analyser {name} could not run: pmd is not on PATH" for name in ("pmd", "cpd")
    ]
    assert sorted(notes) == sorted([long, *type_and_shell, *not_on_path]), notes


def test_sarif_keeps_a_uri_that_is_not_a_file_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PMD's SARIF reader reads a `file:` URI as a path and keeps any other URI, its case included, as written."""
    assert kit.plugin("analysers", tmp_path, monkeypatch) == "rudnik_analysers"
    (entry,) = [e for e in entry_points(group=JUDGES) if e.name == "analysers"]
    uris = [
        "file:///src/My%20App.java",
        "HTTPS://example.com/App.java",
        "C:/src/App.java",
    ]
    results = [
        {
            "ruleId": "UnusedPrivateField",
            "message": {"text": "private int count = 0;"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": uri},
                        "region": {"startLine": 2},
                    }
                }
            ],
        }
        for uri in uris
    ]
    output = json.dumps({"version": "2.1.0", "runs": [{"results": results}]})
    said = entry.load().READERS["sarif"](output)
    assert [name for _, name, _, _ in said] == [
        "/src/My App.java",
        "HTTPS://example.com/App.java",
        "C:/src/App.java",
    ], said


def test_a_secret_or_a_vulnerable_package_the_branch_added_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 279: gitleaks runs once on each changed file and osv-scanner on each changed lockfile; only a secret or a known
    vulnerability the branch added blocks, once under its aliases; one the base already held, moved or not, stays old; a
    secret swapped on its line is new, and the branch's own .gitleaksignore or gitleaks:allow hides none."""
    judge = _judge_with(
        tmp_path, monkeypatch, gitleaks=GITLEAKS, **{"osv-scanner": OSV}
    )
    tree = tmp_path / "tree"
    tree.mkdir()
    _git(tree, "init", "-q", "-b", "main")
    _ = (tree / "deploy.yml").write_text("token: SECRET-old\n", encoding="utf-8")
    _ = (tree / "app.env").write_text("API=SECRET-one\n", encoding="utf-8")
    _ = (tree / "requirements.txt").write_text("django==3.0.0\n", encoding="utf-8")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "base")
    # The head moves the old secret down two lines, swaps another for a new one on its line, and adds two in a new file,
    # one listed in its own .gitleaksignore and one marked gitleaks:allow; its lockfile keeps django's old vulnerability
    # and adds requests with two; a new web/ lockfile holds no package; a file holds nothing to find.
    _ = (tree / "deploy.yml").write_text(
        "# deploy\n\ntoken: SECRET-old\n", encoding="utf-8"
    )
    _ = (tree / "app.env").write_text("API=SECRET-two\n", encoding="utf-8")
    _ = (tree / "settings.env").write_text(
        "NAME=app\nKEY=SECRET-new\nPASS=SECRET-hidden # gitleaks:allow\n",
        encoding="utf-8",
    )
    _ = (tree / ".gitleaksignore").write_text(
        "settings.env:generic-api-key:2\n", encoding="utf-8"
    )
    _ = (tree / "notes.txt").write_text("nothing here\n", encoding="utf-8")
    _ = (tree / "requirements.txt").write_text(
        "django==3.0.0\nrequests==2.0.0\n", encoding="utf-8"
    )
    (tree / "web").mkdir()
    _ = (tree / "web" / "requirements-dev.txt").write_text(
        "# none yet\n", encoding="utf-8"
    )
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "head")
    base, head = _git(tree, "rev-parse", "HEAD~1", "HEAD").split()

    blocking, notes = judge(
        "kit-project",
        "279-a-secret-or-a-vulnerable-package-the-branch-added-blocks",
        tree,
        base,
        head,
    )
    assert sorted(blocking) == [
        "app.env:1 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 35b6be6ff74a)",
        "requirements.txt:0 ANALYSER osv-scanner GHSA-new-1 requests 2.0.0: known flaw PYSEC-2014-14",
        "requirements.txt:0 ANALYSER osv-scanner PYSEC-2015-9 requests 2.0.0: known flaw PYSEC-2015-9",
        "settings.env:2 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 19d5ae069366)",
        "settings.env:3 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 e76e8b9fc6d3)",
    ], blocking
    assert notes == [], notes
    assert all("SECRET-" not in line for line in blocking), blocking

    # A gitleaks or osv-scanner that is not on PATH never blocks: each says so in a note.
    for name in ("gitleaks", "osv-scanner"):
        (tmp_path / "bin" / name).unlink()
    blocking, notes = judge(
        "kit-project",
        "279-a-secret-or-a-vulnerable-package-the-branch-added-blocks",
        tree,
        base,
        head,
    )
    assert (blocking, sorted(notes)) == (
        [],
        [
            "analyser gitleaks could not run: gitleaks is not on PATH",
            "analyser osv-scanner could not run: osv-scanner is not on PATH",
        ],
    ), (blocking, notes)


def _base_and_head(
    tree: Path, base: dict[str, str], head: dict[str, str]
) -> tuple[str, str]:
    """A new repo in tree whose base commit writes base's files and whose head writes head's over them: their ids."""
    tree.mkdir()
    _ = _git(tree, "init", "-q", "-b", "main")
    for files, message in ((base, "base"), (head, "head")):
        for name, text in files.items():
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            _ = (tree / name).write_text(text, encoding="utf-8")
        _ = _git(tree, "add", "-A")
        _ = _git(tree, "commit", "-q", "-m", message)
    first, second = _git(tree, "rev-parse", "HEAD~1", "HEAD").split()
    return first, second


# Like the real gitleaks and osv-scanner, an argument that starts with -- and is none of their options is read as one:
# `--help` prints the usage and exits 0, any other exits 127; otherwise the stand-in of the same name, `<name>-real`, runs.
FLAGS = """#!{python}
import os, sys

OPTIONS = {{
    "gitleaks": {{"--report-format", "--report-path", "--gitleaks-ignore-path", "--ignore-gitleaks-allow", "--exit-code", "--no-banner"}},
    "osv-scanner": {{"--format"}},
}}
name = os.path.basename(sys.argv[0])
for arg in sys.argv[1:]:
    if arg.startswith("--") and arg not in OPTIONS[name]:
        print("Usage: " + name)
        sys.exit(0 if arg == "--help" else 127)
os.execv(sys.argv[0] + "-real", [sys.argv[0] + "-real", *sys.argv[1:]])
"""


# A stand-in for spec 325's readers, by the name it runs as: for each line of a file it reads holding its name in capitals
# and a rule (`HADOLINT DL3007`), a finding in its output's shape: hadolint's JSON list, squawk's (its lines from 0),
# sqlfluff's (a record per file, its violations under it) and trivy's SARIF, which reads every file under the folder it is
# given, never a list.
READS = """#!{python}
import json, os, sys
tool = os.path.basename(sys.argv[0])
names = [a for a in sys.argv[1:] if os.path.isfile(a)]
if tool == "trivy":
    names = [os.path.relpath(os.path.join(d, f)) for d, _, fs in os.walk(sys.argv[-1]) for f in fs]
mark = tool.upper() + " "
hits = [(p, n, line.split(mark)[1].strip()) for p in names
        for n, line in enumerate(open(p, encoding="utf-8"), start=1) if mark in line]
if tool == "hadolint":
    out = [{{"file": p, "line": n, "code": r, "level": "warning", "message": "pin the image"}} for p, n, r in hits]
elif tool == "squawk":
    out = [{{"file": p, "line": n - 1, "rule_name": r, "level": "Warning", "message": "locks the table"}} for p, n, r in hits]
elif tool == "sqlfluff":
    out = [{{"filepath": p, "violations": [{{"start_line_no": n, "code": r, "description": "keywords in capitals"}}
            for q, n, r in hits if q == p]}} for p in names]
else:
    out = {{"version": "2.1.0", "runs": [{{"results": [
        {{"ruleId": r, "level": "error", "message": {{"text": "runs as root"}},
          "locations": [{{"physicalLocation": {{"artifactLocation": {{"uri": p}}, "region": {{"startLine": n}}}}}}]}}
        for p, n, r in hits]}}]}}
print(json.dumps(out))
sys.exit(1 if hits and tool != "trivy" else 0)
"""


def test_the_fleets_other_reading_tools_note_and_block_only_what_the_branch_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 325: hadolint on a Dockerfile in a folder, squawk on a migration (its lines from 0), sqlfluff (its violations
    under their file's record) and trivy (the whole revision, SARIF) each give only the finding the branch added:
    hadolint's, squawk's and sqlfluff's a note, trivy's a block; an old one that moved down stays old, and trivy's finding
    in a file the branch left alone is not read."""
    judge = _judge_with(
        tmp_path,
        monkeypatch,
        gitleaks=NO_LEAKS,
        hadolint=READS,
        squawk=READS,
        sqlfluff=READS,
        trivy=READS,
    )
    docker = "FROM debian # HADOLINT DL3007\n"
    migration = "ALTER TABLE t ADD COLUMN a int; -- SQUAWK adding-required-field\n"
    compose = "user: root # TRIVY KSV012\n"
    query = "SELECT a FROM t; -- SQLFLUFF LT01\n"
    tree = tmp_path / "tree"
    base, head = _base_and_head(
        tree,
        {
            "app/Dockerfile": docker,
            "db/migrations/001.sql": migration,
            "db/report.sql": query,
            "deploy/compose.yaml": compose,
            "other.yaml": compose,
        },
        {
            "app/Dockerfile": "# a comment\n"
            + docker
            + "FROM alpine # HADOLINT DL3006\n",
            "db/migrations/001.sql": "\n"
            + migration
            + "CREATE INDEX i ON t (a); -- SQUAWK require-concurrent-index\n",
            "db/report.sql": "\n" + query + "select b from t; -- SQLFLUFF CP01\n",
            "deploy/compose.yaml": compose + "privileged: true # TRIVY KSV017\n",
        },
    )

    blocking, notes = judge("kit-project", "readers", tree, base, head)
    assert blocking == ["deploy/compose.yaml:2 ANALYSER trivy KSV017 runs as root"], (
        blocking
    )
    assert sorted(notes) == [
        "app/Dockerfile:3 ANALYSER hadolint DL3006 pin the image",
        "db/migrations/001.sql:3 ANALYSER squawk require-concurrent-index locks the table",
        "db/report.sql:3 ANALYSER sqlfluff CP01 keywords in capitals",
    ], notes


def test_a_changed_path_that_looks_like_an_option_is_still_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A branch's file named `--help`, or a lockfile under a `--all/` folder, is read as a path, not taken for an option
    that stops gitleaks or osv-scanner: its secret and its new vulnerabilities block."""
    judge = _judge_with(
        tmp_path,
        monkeypatch,
        gitleaks=FLAGS,
        **{"gitleaks-real": GITLEAKS, "osv-scanner": FLAGS, "osv-scanner-real": OSV},
    )
    tree = tmp_path / "tree"
    base, head = _base_and_head(
        tree,
        {"notes.txt": "nothing here\n"},
        {"--help": "KEY=SECRET-flag\n", "--all/requirements.txt": "requests==2.0.0\n"},
    )

    blocking, notes = judge("kit-project", "flags", tree, base, head)
    assert sorted(blocking) == [
        "--all/requirements.txt:0 ANALYSER osv-scanner GHSA-new-1 requests 2.0.0: known flaw PYSEC-2014-14",
        "--all/requirements.txt:0 ANALYSER osv-scanner PYSEC-2015-9 requests 2.0.0: known flaw PYSEC-2015-9",
        "--help:1 ANALYSER gitleaks generic-api-key Detected a Generic API Key (secret sha256 2ae3b13ace40)",
    ], blocking
    assert notes == [], notes


def test_a_package_swapped_for_another_with_its_vulnerability_is_new(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """osv-scanner names no line, so a vulnerability pairs with an old one only on the same package: one that another
    package brings in its place is new, while the old package bumped to a version that keeps it stays old."""
    shared = '"django==3.0.1": [["PYSEC-2020-31", "GHSA-old-1"]], "flask==1.0.0": [["PYSEC-2020-31", "GHSA-old-1"]], '
    osv = OSV.replace('"requests==2.0.0": [', shared + '"requests==2.0.0": [', 1)
    assert osv != OSV
    judge = _judge_with(
        tmp_path, monkeypatch, gitleaks=NO_LEAKS, **{"osv-scanner": osv}
    )
    tree = tmp_path / "tree"
    base, head = _base_and_head(
        tree,
        {"requirements.txt": "django==3.0.0\n"},
        {"requirements.txt": "flask==1.0.0\ndjango==3.0.1\n"},
    )

    blocking, notes = judge("kit-project", "swap", tree, base, head)
    assert blocking == [
        "requirements.txt:0 ANALYSER osv-scanner GHSA-old-1 flask 1.0.0: known flaw PYSEC-2020-31"
    ], blocking
    assert notes == [], notes


# A stand-in for spec 353's readers, by the name it runs as. pylint names a cycle for each `# CYCLE <a> -> <b>` line of the
# files it reads, once, as the real one does: at the last file it read, by its module under src/. vulture names an unused
# function for each `# DEAD` line and an unused import for each `# IMPORT` line; lizard a function over its complexity bar
# for each `// TANGLED` line. Each exits as its real one does on a finding: pylint 8, vulture 3, lizard 1.
PYTHON_READS = """#!{python}
import json, os, re, sys
tool = os.path.basename(sys.argv[0])
names = [a for a in sys.argv[1:] if os.path.isfile(a)]
lines = [(p, n, line) for p in names for n, line in enumerate(open(p, encoding="utf-8"), start=1)]
if tool == "pylint":
    cycles = sorted({{line.split("# CYCLE ")[1].strip() for _, _, line in lines if "# CYCLE " in line}})
    module = names[-1].removeprefix("src/").removesuffix(".py").replace("/", ".")
    print(json.dumps([{{"type": "refactor", "module": module, "obj": "", "line": 1, "column": 0, "path": names[-1],
        "symbol": "cyclic-import", "message": "Cyclic import (" + c + ")", "message-id": "R0401"}} for c in cycles]))
    sys.exit(8 if cycles else 0)
if tool == "vulture":
    said = [p + ":" + str(n) + ": unused function '" + re.search(r"def (\\w+)", line).group(1) + "' (60% confidence)"
            for p, n, line in lines if "# DEAD" in line]
    said += [p + ":" + str(n) + ": unused import 'json' (90% confidence)" for p, n, line in lines if "# IMPORT" in line]
    print("\\n".join(said))
    sys.exit(3 if said else 0)
said = [p + ":" + str(n) + ": warning: tangled has 20 NLOC, 18 CCN, 165 token, 1 PARAM, 20 length, 0 ND"
        for p, n, line in lines if "// TANGLED" in line]
print("\\n".join(said))
sys.exit(1 if said else 0)
"""


def test_import_cycles_dead_code_and_complexity_the_branch_added_are_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 353: pylint (every Python file; its cycle said at the file it read last, src/shop/zz.py, which the branch left
    alone), vulture (every Python file) and lizard (a TypeScript file) each note only what the branch added, blocking
    nothing: the new cycle at both its changed modules, an old cycle and an old dead function that moved down stay old, and
    vulture's unused import is ruff's alone."""
    judge = _judge_with(
        tmp_path,
        monkeypatch,
        gitleaks=NO_LEAKS,
        ruff=NO_LEAKS,
        basedpyright="#!/bin/sh\necho '{{\"generalDiagnostics\": []}}'\n",
        pylint=PYTHON_READS,
        vulture=PYTHON_READS,
        lizard=PYTHON_READS,
    )
    old = "def stale():  # DEAD\n    return 1\n"
    tree = tmp_path / "tree"
    base, head = _base_and_head(
        tree,
        {
            "src/shop/__init__.py": "",
            "src/shop/a.py": "from shop import b  # CYCLE shop.a -> shop.b\n",
            "src/shop/cart.py": old,
            "src/shop/price.py": "RATE = 2\n",
            "src/shop/zz.py": "",
            "web/report.ts": "export const x = 1;\n",
        },
        {
            "src/shop/a.py": "\nfrom shop import b  # CYCLE shop.a -> shop.b\n",
            "src/shop/cart.py": "import json  # IMPORT\nfrom shop import price  # CYCLE shop.cart -> shop.price\n\n"
            + old
            + "\ndef fresh():  # DEAD\n    return 2\n",
            "src/shop/price.py": "from shop import cart\nRATE = 2\n",
            "web/report.ts": "export const x = 1;\nfunction tangled(n: number) {} // TANGLED\n",
        },
    )

    blocking, notes = judge("kit-project", "python-readers", tree, base, head)
    assert blocking == [], blocking
    cycle = "ANALYSER pylint cyclic-import Cyclic import (shop.cart -> shop.price)"
    assert sorted(notes) == [
        f"src/shop/cart.py:0 {cycle}",
        "src/shop/cart.py:7 ANALYSER vulture unused-function unused function 'fresh' (60% confidence)",
        f"src/shop/price.py:0 {cycle}",
        "web/report.ts:2 ANALYSER lizard CCN tangled has cyclomatic complexity 18",
    ], notes


def test_pylint_output_that_is_not_its_json_list_is_a_could_not_run_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 353: a pylint that exits 0 printing an object, a JSON string or nothing for its JSON list is never read as a
    clean scan: it blocks nothing and one note says it could not run."""
    tree = tmp_path / "tree"
    made: tuple[str, str] | None = None
    for n, printed in enumerate(("{{}}", '""', "")):
        (tmp_path / str(n)).mkdir()
        judge = _judge_with(
            tmp_path / str(n),
            monkeypatch,
            gitleaks=NO_LEAKS,
            ruff=NO_LEAKS,
            basedpyright="#!/bin/sh\necho '{{\"generalDiagnostics\": []}}'\n",
            pylint=f"#!/bin/sh\nprintf '%s' '{printed}'\n",
            vulture=PYTHON_READS,
            lizard=PYTHON_READS,
        )
        # The repo is made after the judge's home, whose git identity commits it: the gate has no global one.
        if made is None:
            made = _base_and_head(
                tree, {"src/a.py": "A = 1\n"}, {"src/a.py": "A = 2\n"}
            )
        base, head = made
        blocking, notes = judge("kit-project", "pylint-shape", tree, base, head)
        assert blocking == [], (printed, blocking)
        said = [note for note in notes if "pylint" in note]
        assert len(said) == 1, (printed, notes)
        assert said[0].startswith(
            "analyser pylint could not run: its output is not pylint's JSON: "
        ), (printed, notes)


# A stand-in trufflehog: a `--json` line for each `LIVE-<word>` (a key its provider accepts) and `ODD-<word>` (one it
# could not check, its VerificationError quoting the key) on a line of the files it is given, as the real one, the key in
# Raw; it exits 0 with its secrets. A stand-in jscpd: like the real one it writes its json report to jscpd-report.json in
# the --output folder alone, one pair for every two lines carrying the same `# COPY <name>` marker, and prints its chatter.
TRUFFLEHOG = """#!{python}
import json, re, sys
for name in [a for a in sys.argv[1:] if not a.startswith("-") and a != "filesystem"]:
    for row, line in enumerate(open(name, encoding="utf-8"), start=1):
        for kind, key in re.findall(r"(LIVE|ODD)-([a-z]+)", line):
            said = {{"SourceMetadata": {{"Data": {{"Filesystem": {{"file": name, "line": row}}}}}}, "DetectorName": "AWS",
                    "Verified": kind == "LIVE", "Raw": kind + "-" + key}}
            if kind == "ODD":
                said["VerificationError"] = "403 for " + said["Raw"]
            print(json.dumps(said))
"""
JSCPD = """#!{python}
import json, os, sys
args = sys.argv[1:]
out = args[args.index("--output") + 1]
marks = {{}}
for name in [a for a in args if os.path.isfile(a)]:
    for row, line in enumerate(open(name, encoding="utf-8"), start=1):
        if "# COPY " in line:
            marks.setdefault(line.split("# COPY ")[1].strip(), []).append({{"name": name, "start": row, "end": row}})
pairs = [{{"format": "typescript", "lines": 12, "tokens": 80, "firstFile": a, "secondFile": b}}
         for at in marks.values() for a, b in zip(at, at[1:])]
os.makedirs(out, exist_ok=True)
json.dump({{"duplicates": pairs, "statistics": {{}}}}, open(os.path.join(out, "jscpd-report.json"), "w"))
print("Detection time: 1ms")
"""


def test_a_live_secret_blocks_and_a_copy_the_branch_made_is_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 354: trufflehog on each changed file blocks a verified secret the branch added and notes one it could not
    check, naming neither key; one the base held stays old, and one swapped for another on its line is new. jscpd reads
    every file of its globs, so a copy the branch made of a file it left alone is a note at the changed file alone, and an
    old copy stays old.
    Without jscpd its `sh -c` script says jscpd is not on PATH."""
    judge = _judge_with(
        tmp_path, monkeypatch, gitleaks=NO_LEAKS, trufflehog=TRUFFLEHOG, jscpd=JSCPD
    )
    tree = tmp_path / "tree"
    base, head = _base_and_head(
        tree,
        {
            "deploy.env": "KEY=LIVE-old\n",
            "prod.env": "KEY=LIVE-old\n",
            "web/a.ts": "let a = 1; # COPY sum\nlet b = 1; # COPY old\n",
            "web/b.ts": "let b = 1; # COPY old\n",
        },
        {
            "deploy.env": "# keys\nKEY=LIVE-old\nNEW=LIVE-new\nTRY=ODD-one\n",
            "prod.env": "KEY=LIVE-swap\n",
            "web/b.ts": "\nlet b = 1; # COPY old\nlet a = 1; # COPY sum\n",
        },
    )

    blocking, notes = judge("kit-project", "secrets-and-copies", tree, base, head)
    live = "ANALYSER trufflehog trufflehog-verified AWS: live (secret sha256"
    assert sorted(blocking) == [
        f"deploy.env:3 {live} 7917bae94d9c)",
        f"prod.env:1 {live} 1d3538a0619e)",
    ], blocking
    assert sorted(notes) == [
        "deploy.env:4 ANALYSER trufflehog trufflehog-unknown AWS: unchecked (secret sha256 02de58b4a4c8)",
        "web/b.ts:3 ANALYSER jscpd duplicate 12 lines (80 tokens) also at web/a.ts:1",
    ], notes
    said = "".join(blocking + notes)
    assert "LIVE-" not in said and "ODD-" not in said, (blocking, notes)

    (tmp_path / "bin" / "jscpd").unlink()
    _, notes = judge("kit-project", "secrets-and-copies", tree, base, head)
    assert "analyser jscpd could not run: jscpd is not on PATH" in notes, notes
