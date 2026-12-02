"""The build-running analysers (spec 309): a `sandbox` table of the analysers plug-in runs only in the gate's sandbox, its
words through `gate.check` in place of the check with its pinned downloads mounted read-only, and never on this machine.

The walk reuses spec 022's project (tests/test_gate.py): the kit's home, a project brought in by `rudnik add` from the kit's
remote and its two hands. Its runtime is a stand-in podman that records each call and runs a `run`'s command here, in the
folder mounted at /work, its mounts' targets read as their sources; the shipped error-prone table's words are a stand-in
build that writes javac's diagnostics, as Error Prone's javac does, for each `// dead` line of App.java."""

import hashlib
import http.client
import importlib
import io
import json
import platform
import signal
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
from importlib.metadata import entry_points
from itertools import groupby
from pathlib import Path
from types import ModuleType
from typing import Self

import pytest

from rudnik import cli, conf, feature, mounts, project, sandbox

walk = importlib.import_module("test_gate")

SPEC = walk.SPEC
PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "analysers"
# A runtime that runs: each call recorded, `ps` listing no container, and a `run`'s command run in the folder mounted at
# /work with the environment it was given (a bare `--env NAME` from this one), every mount target in a word or a PATH
# entry read as its source.
RUNTIME = """#!{python}
import json, os, subprocess, sys
args = sys.argv[1:]
with open({calls!r}, "a", encoding="utf-8") as out:
    out.write(json.dumps(args) + "\\n")
if args[:1] == ["ps"]:
    print("[]")
if args[:1] != ["run"]:
    sys.exit(0)
valued = {{"--name", "--cap-drop", "--security-opt", "--pids-limit", "--memory", "--cpus", "--label", "--mount",
          "--workdir", "--network", "--env", "--user"}}
at, mounts, env = 1, {{}}, {{}}
while args[at].startswith("-"):
    if args[at] == "--mount":
        fields = dict(part.partition("=")[::2] for part in args[at + 1].split(","))
        mounts[fields["target"]] = os.path.realpath(fields["source"])
    if args[at] == "--env":
        key, eq, value = args[at + 1].partition("=")
        env[key] = value if eq else os.environ[key]
    at += 2 if args[at] in valued else 1
def here(text):
    return ":".join(next((s + p[len(t):] for t, s in mounts.items() if p == t or p.startswith(t + "/")), p)
                    for p in text.split(":"))
command = [here(word) for word in args[at + 1:]]
sys.exit(subprocess.run(command, cwd=mounts["/work"], env={{k: here(v) for k, v in env.items()}}).returncode)
"""
# A build: javac's line for each `// dead` line of App.java, at its path in the sandbox, and exit 1 as a build failed by an
# Error Prone error does; `// broken` fails it with no diagnostic, `// slow` outlasts the gate. It notes that it ran, and
# what it found of the pinned download.
BUILD = """import os, pathlib, sys, time
with open(sys.argv[1], "a", encoding="utf-8") as ran:
    jar = pathlib.Path(os.environ["RUDNIK_TOOLS"], "error-prone", "ep.jar")
    ran.write(jar.read_text(encoding="utf-8") if jar.is_file() else "no jar")
text = open("App.java", encoding="utf-8").read()
if "// broken" in text:
    sys.exit("BUILD FAILURE: cannot find symbol")
if "// slow" in text:
    time.sleep(60)
said = [f"/work/App.java:{n}: error: [DeadException] Exception created but not thrown"
        for n, line in enumerate(text.splitlines(), start=1) if "// dead" in line]
with open(os.path.join(os.environ["RUDNIK_OUT"], "javac.txt"), "w", encoding="utf-8") as out:
    out.write("".join(line + "\\n" for line in said) + "1 error\\n")
sys.exit(1 if said else 0)
"""
APP = 'class App {\n    void old() {\n        new IllegalStateException("old"); // dead\n    }\n}\n'
NEW = APP.replace(
    "}\n}\n",
    '}\n    void added() {\n        new IllegalStateException("new"); // dead\n    }\n}\n',
)


def test_a_build_running_analyser_runs_only_in_the_gates_sandbox(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files = {
        "justfile": walk.JUSTFILE,
        ".rudnik.toml": walk._settings("true"),
        "specs/ORDER.md": walk.ORDER,
        "App.java": APP,
    }
    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, walk.CLAIM)
    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
    (tmp_path / "site").mkdir()
    assert (
        walk.kit.plugin("analysers", tmp_path / "site", monkeypatch)
        == "rudnik_analysers"
    )
    (entry,) = [
        e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "analysers"
    ]
    judge = entry.load().judge
    calls, ran, jar = (
        tmp_path / "calls.jsonl",
        tmp_path / "ran.txt",
        tmp_path / "ep.jar",
    )
    _ = jar.write_text("the pinned jar", encoding="utf-8")
    pin = hashlib.sha256(jar.read_bytes()).hexdigest()
    _ = (tmp_path / "build.py").write_text(BUILD, encoding="utf-8")
    fake = tmp_path / "bin" / "podman"
    _ = fake.write_text(
        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
    )
    fake.chmod(0o755)
    shipped = tomllib.loads(
        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
    )
    assert {"error-prone", "spotbugs", "roslyn"} <= {
        n for n, t in shipped.items() if t.get("sandbox")
    }

    def configured(more: str = "", sha256: str = pin) -> None:
        """Every shipped table but error-prone reads no file; error-prone's words are the stand-in build and its
        download the local jar."""
        off = "".join(
            f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "error-prone"
        )
        words = json.dumps([sys.executable, str(tmp_path / "build.py"), str(ran)])
        mine = f'{more}{off}[analysers.error-prone]\ncommand = {words}\nfetch = [["{jar.as_uri()}", "{sha256}"]]\n'
        conf.write_atomic(conf.mine_path(), mine)

    def judged(app: str) -> list[str]:
        head = hands.head(sha, {"App.java": app})
        project.fetch(name)
        blocking, notes = judge(name, SPEC, hands.branch_work, sha, head)
        assert blocking == [], blocking
        return notes

    # No sandbox: one plain line, and the build never ran here.
    configured('sandbox = "none"\n')
    assert judged(NEW) == [
        (
            "analysers error-prone skipped: they build the branch, which runs its code, so only in the gate's sandbox,"
            ' and config.toml says sandbox = "none", which runs every command on this machine'
        )
    ]
    assert not ran.exists() and not calls.exists()

    # A runtime: the build runs in the gate's container, with no network, no home, no credential and the pinned jar
    # mounted read-only; only the finding the branch added is a note (the old one is the base's too), at its tree path.
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
        }
    )
    configured()
    for variable in walk.CREDENTIALS:
        monkeypatch.setenv(variable, walk.SECRET)
    assert judged(NEW) == [
        "App.java:6 ANALYSER error-prone DeadException Exception created but not thrown"
    ]
    assert ran.read_text(encoding="utf-8") == "the pinned jar" * 2  # head, then base
    runs = [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]
    runs = [argv for argv in runs if argv[:1] == ["run"]]
    assert len(runs) == 2, runs
    tools = conf.state_dir() / "analysers-tools"
    assert (tools / "error-prone" / "ep.jar").read_bytes() == jar.read_bytes()
    assert (tools / "build.sh").read_bytes() == (
        PLUGIN / "rudnik_analysers" / "build.sh"
    ).read_bytes()
    for argv in runs:
        assert argv[argv.index("--network") + 1] == "none", argv
        (mount,) = [m for m in argv if f"target={mounts.TOOLS}" in m]
        source = dict(part.partition("=")[::2] for part in mount.split(","))["source"]
        assert (
            "readonly" in mount.split(",") and Path(source).resolve() == tools.resolve()
        ), mount
        passed = {
            argv[i + 1].partition("=")[0] for i, a in enumerate(argv) if a == "--env"
        }
        assert "HOME" not in passed and not passed & set(walk.CREDENTIALS), passed
        assert walk.SECRET not in json.dumps(argv)
    folder = conf.state_dir() / name / "analysers" / SPEC / "error-prone"
    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))

    # A head with no finding needs no build of the base.
    _ = calls.unlink()
    assert judged(APP.replace("// dead", "// thrown")) == []
    assert (
        len(
            [
                c
                for c in calls.read_text(encoding="utf-8").splitlines()
                if c.startswith('["run"')
            ]
        )
        == 1
    )

    # A build that fails, one that outlasts the gate, and a download that is not the pinned one: skipped, never a block.
    assert judged(NEW + "// broken\n") == [
        "analyser error-prone skipped: its build exited 1 in the gate's sandbox: BUILD FAILURE: cannot find symbol"
    ]
    configured("[limits.gate]\nminutes = 0.02\n")
    assert judged(NEW + "// slow\n") == [
        "analyser error-prone skipped: the gate's sandbox gave: wait - out-of-time the check ran past its 0.02 minutes"
    ]
    configured(sha256="0" * 64)
    assert judged(NEW) == [
        f"analyser error-prone skipped: {jar.as_uri()} has sha256 {pin}, not the pinned {'0' * 64}"
    ]


# A shellcheck: json1's comment for each `# SC2086` line of each file it is given, and where it ran, with which variables.
READER = """import json, os, sys
with open(sys.argv[1], "a", encoding="utf-8") as ran:
    ran.write(json.dumps([os.getcwd(), sorted(os.environ)]) + "\\n")
said = [{"file": p, "line": n, "code": 2086, "message": "Double quote to prevent globbing."}
        for p in sys.argv[2:] for n, line in enumerate(open(p, encoding="utf-8"), start=1) if "# SC2086" in line]
for p in sys.argv[2:]:  # a branch's `# LINK <path>`: its output swapped for a link to a file of this machine
    for line in open(p, encoding="utf-8"):
        if line.startswith("# LINK "):
            os.unlink(".rudnik-analysers.out")
            os.symlink(line.split()[2], ".rudnik-analysers.out")
print(json.dumps({"comments": said}))
"""


def test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec 324: a table that builds nothing, shellcheck here, runs through sandbox.run in a container with no network, no
    home and no credential, over a copy of each revision in the state that goes after the judge, never in the branch's
    tree; only the finding the branch added is a note."""
    script = "echo $a # SC2086\n"
    files = {
        "justfile": walk.JUSTFILE,
        ".rudnik.toml": walk._settings("true"),
        "specs/ORDER.md": walk.ORDER,
        "run.sh": script,
    }
    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, walk.CLAIM)
    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
    (tmp_path / "site").mkdir()
    assert (
        walk.kit.plugin("analysers", tmp_path / "site", monkeypatch)
        == "rudnik_analysers"
    )
    (entry,) = [
        e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "analysers"
    ]
    calls, ran = tmp_path / "calls.jsonl", tmp_path / "ran.jsonl"
    _ = (tmp_path / "reader.py").write_text(READER, encoding="utf-8")
    fake = tmp_path / "bin" / "podman"
    _ = fake.write_text(
        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
    )
    fake.chmod(0o755)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
        }
    )
    shipped = tomllib.loads(
        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
    )
    off = "".join(
        f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "shellcheck"
    )
    words = json.dumps(
        [sys.executable, str(tmp_path / "reader.py"), str(ran), "{files}"]
    )
    conf.write_atomic(
        conf.mine_path(),
        f"{off}[analysers.shellcheck]\ncommand = {words}\nfetch = []\n",
    )
    for variable in walk.CREDENTIALS:
        monkeypatch.setenv(variable, walk.SECRET)

    head = hands.head(sha, {"run.sh": script + "rm $b # SC2086\n"})
    project.fetch(name)
    blocking, notes = entry.load().judge(name, SPEC, hands.branch_work, sha, head)
    assert (blocking, notes) == (
        [],
        ["run.sh:2 ANALYSER shellcheck SC2086 Double quote to prevent globbing."],
    )

    said = calls.read_text(encoding="utf-8") if calls.is_file() else ""
    runs = [json.loads(line) for line in said.splitlines() if line.startswith('["run"')]
    held = conf.state_dir() / name / "analysers" / SPEC
    assert len(runs) == 2, runs  # head, then base
    for argv in runs:
        assert argv[argv.index("--network") + 1] == "none", argv
        (mount,) = [m for m in argv if f"target={sandbox.WORK}," in m]
        source = Path(
            dict(part.partition("=")[::2] for part in mount.split(","))["source"]
        ).resolve()
        assert source.is_relative_to(held.resolve()), mount
        passed = {
            argv[i + 1].partition("=")[0] for i, a in enumerate(argv) if a == "--env"
        }
        assert "HOME" not in passed and not passed & set(walk.CREDENTIALS), passed
        assert walk.SECRET not in json.dumps(argv)
    seen = [json.loads(line) for line in ran.read_text(encoding="utf-8").splitlines()]
    assert len(seen) == 2 and all(
        Path(cwd).resolve().is_relative_to(held.resolve()) for cwd, _ in seen
    ), seen
    assert all(
        "HOME" not in names and not set(names) & set(walk.CREDENTIALS)
        for _, names in seen
    ), seen
    assert sorted(p.name for p in held.iterdir()) == [], "the copies outlived the judge"

    # Each could-not-run is a note, never a block nor a crash: a revision holding the output's name as a folder; a run
    # that swaps its output for a link to a file here (never read); a tool the sandbox's PATH lacks.
    host = tmp_path / "host.json"
    _ = host.write_text(
        json.dumps(
            {
                "comments": [
                    {"file": "run.sh", "line": 1, "code": 1, "message": "read here"}
                ]
            }
        ),
        encoding="utf-8",
    )
    cases = [
        (
            {"run.sh": script + "# x\n", ".rudnik-analysers.out/keep": ""},
            "its sandbox gave: ",
        ),
        (
            {"run.sh": script + f"# LINK {host}\n"},
            "its output .rudnik-analysers.out is not a file",
        ),
    ]
    # The folder the first case's keep goes in.
    (hands.branch_work / ".rudnik-analysers.out").mkdir()
    for changes, why in cases:
        head = hands.head(sha, changes)
        project.fetch(name)
        blocking, notes = entry.load().judge(name, SPEC, hands.branch_work, sha, head)
        assert blocking == [] and len(notes) == 1, notes
        assert notes[0].startswith(f"analyser shellcheck could not run: {why}"), notes
    conf.write_atomic(
        conf.mine_path(),
        f'{off}[analysers.shellcheck]\ncommand = ["no-shellcheck", "{{files}}"]\nfetch = []\n',
    )
    assert entry.load().judge(name, SPEC, hands.branch_work, sha, head) == (
        [],
        ["analyser shellcheck could not run: no-shellcheck is not on PATH"],
    )
    assert sorted(p.name for p in held.iterdir()) == [], "the copies outlived the judge"


# A shellcheck, as its release unpacks: json1's comment for each `# SC2086` line, and the path it was run by.
FETCHED = """#!{python}
import json, sys
with open({ran!r}, "a", encoding="utf-8") as ran:
    ran.write(sys.argv[0] + "\\n")
said = [{{"file": p, "line": n, "code": 2086, "message": "Double quote to prevent globbing."}}
        for p in sys.argv[2:] for n, line in enumerate(open(p, encoding="utf-8"), start=1) if "# SC2086" in line]
print(json.dumps({{"comments": said}}))
"""


def test_a_reading_analyser_runs_its_pinned_download_for_this_machine_in_the_sandbox(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec 339: shellcheck's shipped words find shellcheck in its pinned download for this machine, fetched once into the
    state, mounted read-only, its bin link first on the sandbox's PATH."""
    files = {
        "justfile": walk.JUSTFILE,
        ".rudnik.toml": walk._settings("true"),
        "specs/ORDER.md": walk.ORDER,
        "run.sh": "echo $a # SC2086\n",
    }
    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, walk.CLAIM)
    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
    (tmp_path / "site").mkdir()
    assert (
        walk.kit.plugin("analysers", tmp_path / "site", monkeypatch)
        == "rudnik_analysers"
    )
    (entry,) = [
        e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "analysers"
    ]
    calls, ran = tmp_path / "calls.jsonl", tmp_path / "ran.txt"
    fake = tmp_path / "bin" / "podman"
    _ = fake.write_text(
        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
    )
    fake.chmod(0o755)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
        }
    )
    # The release's layout, as the shipped table's bin glob reads it.
    release = tmp_path / "release" / "shellcheck-v0.10.0.linux.x86_64.tar.xz"
    release.parent.mkdir()
    script = FETCHED.format(python=sys.executable, ran=str(ran)).encode()
    with tarfile.open(release, "w:xz") as archive:
        member = tarfile.TarInfo("shellcheck-v0.10.0/shellcheck")
        member.size, member.mode = len(script), 0o644
        archive.addfile(member, io.BytesIO(script))
    pin = hashlib.sha256(release.read_bytes()).hexdigest()
    shipped = tomllib.loads(
        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
    )
    off = "".join(
        f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "shellcheck"
    )
    mine = f'[analysers.shellcheck.fetch]\n{platform.machine()} = [["{release.as_uri()}", "{pin}"]]\n'
    conf.write_atomic(conf.mine_path(), off + mine)

    head = hands.head(sha, {"run.sh": "echo $a # SC2086\nrm $b # SC2086\n"})
    project.fetch(name)
    # The second judge finds the download in the state: there is none to fetch.
    for _ in range(2):
        assert entry.load().judge(name, SPEC, hands.branch_work, sha, head) == (
            [],
            ["run.sh:2 ANALYSER shellcheck SC2086 Double quote to prevent globbing."],
        )
        release.unlink(missing_ok=True)

    assert {"x86_64", "aarch64"} <= set(shipped["shellcheck"]["fetch"])
    tools = conf.state_dir() / "analysers-tools"
    linked = tools / "shellcheck" / "bin" / "shellcheck"
    assert (
        ran.read_text(encoding="utf-8").split()
        == [str(linked.parent.resolve() / "shellcheck")] * 4
    )
    assert (
        linked.resolve()
        == next(tools.glob("shellcheck/*.d/shellcheck-v0.10.0/shellcheck")).resolve()
    )
    runs = [json.loads(c) for c in calls.read_text(encoding="utf-8").splitlines()]
    runs = [argv for argv in runs if argv[:1] == ["run"]]
    assert len(runs) == 4, runs  # head and base, twice
    for argv in runs:
        assert argv[argv.index("--network") + 1] == "none", argv
        (mount,) = [m for m in argv if f"target={mounts.TOOLS}" in m]
        fields = dict(part.partition("=")[::2] for part in mount.split(","))
        assert (
            "readonly" in mount.split(",")
            and Path(fields["source"]).resolve() == tools.resolve()
        ), mount
        assert f"{mounts.TOOLS}/shellcheck/bin" in argv and "shellcheck" in argv, argv


def test_a_download_the_disk_refuses_is_a_note_on_the_fetched_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 339: an OSError while a reading table's pinned download is fetched is its note "its fetched tools gave", the
    URL named, never a crashed judge."""
    analysers = _plugin(monkeypatch)
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))

    def refused(*_: object, **__: object) -> None:
        raise PermissionError(13, "Permission denied")

    url = "https://example.invalid/shellcheck.tar.xz"
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    table = {
        "reader": "shellcheck_json1",
        "command": ["shellcheck"],
        "files": ["*.sh"],
        "blocks": [],
    }
    tool = analysers._tool(
        "shellcheck",
        {**table, "fetch": [[url, "0" * 64]], "bin": {"shellcheck": "*/shellcheck"}},
    )
    root = tmp_path / "copy"
    root.mkdir()
    with pytest.raises(analysers.CouldNotRunError) as caught:
        analysers._contained(tool, ["shellcheck"], root, "p")
    assert str(caught.value).startswith(f"its fetched tools gave: {url}"), caught.value


def _plugin(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(PLUGIN))
    return importlib.import_module("rudnik_analysers")


def test_a_truncated_download_skips_the_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server that closes before its Content-Length is a download that failed, not a crashed judge."""
    analysers = _plugin(monkeypatch)
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))

    class Truncated:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            raise http.client.IncompleteRead(b"part", 10)

    url = "https://example.invalid/ep.jar"
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: Truncated())
    table = {
        "reader": "javac_text",
        "command": ["build"],
        "files": ["*.java"],
        "blocks": [],
        "sandbox": True,
    }
    tool = analysers._tool("error-prone", {**table, "fetch": [[url, "0" * 64]]})
    with pytest.raises(analysers.CouldNotRunError, match="could not be fetched"):
        analysers._fetched(tool)


def test_a_deletion_a_null_result_and_a_worse_earlier_exit_are_not_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review that only deletes a Java file still asks for the sandbox build, a SARIF log holding a null result is a
    file the reader cannot read (not a crashed judge), and Roslyn's run exits with its worst build's exit, not its last."""
    analysers = _plugin(monkeypatch)
    tree = tmp_path / "tree"
    tree.mkdir()
    _ = (tree / "Gone.java").write_text("class Gone {}\n", encoding="utf-8")
    for words in (
        ["init", "-q"],
        ["add", "."],
        [
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "commit",
            "-qm",
            "base",
        ],
    ):
        _ = subprocess.run(["git", "-C", str(tree), *words], check=True)
    base = analysers._git(tree, "rev-parse", "HEAD").strip()
    _ = subprocess.run(["git", "-C", str(tree), "rm", "-q", "Gone.java"], check=True)
    _ = subprocess.run(
        [
            "git",
            "-C",
            str(tree),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "commit",
            "-qm",
            "gone",
        ],
        check=True,
    )
    head = analysers._git(tree, "rev-parse", "HEAD").strip()
    table = {
        "reader": "javac_text",
        "command": ["build"],
        "files": ["*.java"],
        "blocks": [],
        "sandbox": True,
    }
    monkeypatch.setattr(analysers, "_tables", lambda: {"error-prone": table})
    monkeypatch.setattr(analysers, "_no_sandbox", lambda: "no sandbox here")
    _, notes = analysers.judge("p", SPEC, tree, base, head)
    assert notes == [
        "analysers error-prone skipped: they build the branch, which runs its code, so only in the gate's sandbox, and no sandbox here"
    ]

    with pytest.raises(analysers.CouldNotRunError, match="its output is not SARIF"):
        analysers.sarif('{"runs": [{"results": [null]}]}')

    bin_dir, out = tmp_path / "bin", tmp_path / "out"
    bin_dir.mkdir()
    out.mkdir()
    dotnet = bin_dir / "dotnet"
    _ = dotnet.write_text(
        '#!/bin/sh\ncase "$2" in *A.sln) exit 137;; *) exit 1;; esac\n',
        encoding="utf-8",
    )
    dotnet.chmod(0o755)
    for solution in ("A.sln", "B.sln"):
        _ = (tree / solution).write_text("", encoding="utf-8")
    run = subprocess.run(
        ["sh", str(PLUGIN / "rudnik_analysers" / "build.sh"), "roslyn"],
        cwd=tree,
        env={
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "RUDNIK_OUT": str(out),
            "RUDNIK_DEPS": str(tmp_path),
        },
        check=False,
    )
    assert run.returncode == 137


NAMER = """import json, os
os.symlink({host!r}, "inside.sh")
os.mkfifo("pipe.sh")
named = [{host!r}, "inside.sh", "pipe.sh", "run.sh"]
print(json.dumps({{"comments": [{{"file": p, "line": 1, "code": 1, "message": "m"}} for p in named]}}))
"""


def _named_by(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, namer: str
) -> list[tuple[str, str]]:
    """(path, text) of each finding a reading table's run of namer, a python script run in its copy, names: its copy holds
    run.sh, echo in-the-copy."""
    analysers = _plugin(monkeypatch)
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    _ = (tmp_path / "namer.py").write_text(namer, encoding="utf-8")
    root = tmp_path / "state" / "p" / "analysers" / SPEC / "copy"
    root.mkdir(parents=True)
    _ = (root / "run.sh").write_text("echo in-the-copy\n", encoding="utf-8")
    tool = analysers._tool(
        "shellcheck",
        {
            "reader": "shellcheck_json1",
            "command": [sys.executable, str(tmp_path / "namer.py"), "{files}"],
            "files": ["*.sh"],
            "blocks": [],
        },
    )
    # Reading a FIFO here never ends: an alarm makes that a failure, not a hung suite.
    _ = signal.signal(
        signal.SIGALRM, lambda *_: pytest.fail("a named file hung the judge")
    )
    _ = signal.alarm(30)
    try:
        found = analysers._run(tool, root, ["run.sh"], "p")
    finally:
        _ = signal.alarm(0)
    return sorted((f.path, f.text) for f in found)


def test_a_file_the_sandboxed_run_names_is_read_only_inside_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 324's review: a file a reading table's run names in its findings, a path of this machine, a link out of its
    copy or a FIFO, is never read here; its text is empty, and the copy's own file is read."""
    host = tmp_path / "host.sh"
    _ = host.write_text("echo host-only-line\n", encoding="utf-8")
    found = _named_by(tmp_path, monkeypatch, NAMER.format(host=str(host)))
    # A link is named by what it points at: the host file.
    assert found == [
        (str(host), ""),
        (str(host), ""),
        ("pipe.sh", ""),
        ("run.sh", "echo in-the-copy"),
    ]


# Many big files in the copy, each named many times on its one line, after the copy's own file.
MANY = """import json, os
named = ["run.sh"]
for n in range(4):
    with open(f"big{n}.sh", "wb") as out:
        out.truncate(48 << 20)
    named.append(f"big{n}.sh")
print(json.dumps({"comments": [{"file": p, "line": 1, "code": 1, "message": "m"} for p in named * 1000]}))
"""


def test_the_files_a_sandboxed_run_names_share_one_read_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 324's review: the files a reading table's run names are read here within one READ_BYTES together, not one a
    file, so a run that names many big files cannot fill the judge's memory; one past it reads as empty, and a line named
    many times is one text."""
    found = _named_by(tmp_path, monkeypatch, MANY)
    texts = {
        path: {text for _, text in group}
        for path, group in groupby(found, key=lambda f: f[0])
    }
    assert texts["run.sh"] == {"echo in-the-copy"}
    assert all(len(each) == 1 for each in texts.values())
    # 64 MiB in all, run.sh's 17 bytes first: the first big file whole (48 MiB), the rest of it from the next, none after.
    assert [len(next(iter(texts[f"big{n}.sh"]))) for n in range(4)] == [
        48 << 20,
        (16 << 20) - len("echo in-the-copy\n"),
        0,
        0,
    ]
    assert len(found) == 5000
