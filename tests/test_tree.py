"""The builder's tree is given, set up and taken as bundles: `rudnik.build` walked over a project added from the kit's remote."""

import importlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import cli, conf, handover, sandbox

# Imported at the top, so the gate's load records name rudnik/build.py.
try:
    from rudnik import build as _build_module
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    _build_module = None

SPEC = "020-the-builders-tree-is-given-set-up-and-taken-as-bundles"
CLAIM = "0a1b2c3d"
JUSTFILE = "check:\n    echo ok\n"
ORDER = "next 1\n"
SECRET = "kit-credential-5e1f"
CREDENTIALS = ("ANTHROPIC_API_KEY", "GH_TOKEN", "OPENAI_API_KEY")
# Every hook git may run on a client; each one planted notes when it ran outside a gate sandbox.
HOOKS = (
    "applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit",
    "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge",
    "pre-push", "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite",
    "post-index-change", "fsmonitor-watchman",
)  # fmt: skip
# The variable the kit's wrapper of sandbox._spawn gives every command it runs: the kind of sandbox it runs in.
KIND_VARIABLE = "KIT_SANDBOX_KIND"
NO_HOOKS = ("-c", "core.hooksPath=/dev/null")

# A fake runtime: it records each call's arguments and environment, and every call succeeds; `ps` lists no
# containers, as `[]`.
FAKE_RUNTIME = """#!{python}
import json, os, sys
with open({calls!r}, "a", encoding="utf-8") as out:
    out.write(json.dumps({{"argv": sys.argv[1:], "env": dict(os.environ)}}) + "\\n")
if sys.argv[1:2] == ["ps"]:
    print("[]")
"""


def _build() -> ModuleType:
    assert _build_module is not None, "rudnik/build.py does not exist yet"
    return importlib.import_module("rudnik.build")


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _is_ancestor(env: dict[str, str], git_dir: list[str], old: str, new: str) -> bool:
    done = subprocess.run(
        ["git", *git_dir, "merge-base", "--is-ancestor", old, new],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode in (0, 1), done.stderr
    return done.returncode == 0


def _project(
    tmp: Path,
    files: dict[str, str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[dict[str, str], Path, str]:
    """The kit's home as this process's environment and a project brought in by `rudnik add` from the kit's remote."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    remote = Path(kit.remote(tmp, files))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    return env, remote, remote.name.removesuffix(".git")


def _push(env: dict[str, str], remote: Path, work: Path, path: str, text: str) -> str:
    """Commit path holding text on the remote's main, from a clone of the test's own, and return the commit."""
    if not work.exists():
        kit.clone(remote, work, env)
    _ = _git(env, "-C", str(work), "pull", "-q", "origin", "main")
    (work / path).write_text(text, encoding="utf-8")
    _ = _git(env, "-C", str(work), "add", "--force", path)
    _ = _git(
        env,
        "-C",
        str(work),
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        f"main moves: {path}",
    )
    _ = _git(env, "-C", str(work), "push", "-q", "origin", "HEAD:main")
    return _git(env, "-C", str(work), "rev-parse", "HEAD")


class Watch:
    """While a build call runs: every host process that runs git naming the tree outside sandbox._spawn is a fault,
    every _spawn says its kind to what it runs, and a trap may leave a link at out.bundle after each run in the tree.
    """

    def __init__(self, tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.trees = {str(tree), str(tree.resolve())}
        self.real_tree = tree.resolve()
        self.watching = False
        self.inside = 0
        self.faults: list[str] = []
        self.spawned: list[tuple[str, Path | None]] = []
        self.trap: Path | None = None
        real_spawn = sandbox._spawn  # pyright: ignore[reportPrivateUsage]
        watch = self

        def spawn(
            line: list[str],
            cwd: Path | None,
            env: dict[str, str],
            timeout: float,
            log: Path,
        ) -> int:
            caller = sys._getframe(1)  # pyright: ignore[reportPrivateUsage]
            kind = str(caller.f_locals.get("kind"))
            watch.spawned.append((kind, cwd))
            watch.inside += 1
            try:
                code = real_spawn(line, cwd, {**env, KIND_VARIABLE: kind}, timeout, log)
            finally:
                watch.inside -= 1
            if (
                watch.trap is not None
                and cwd is not None
                and Path(cwd).resolve() == watch.real_tree
            ):
                out = watch.real_tree / ".rudnik" / "out.bundle"
                out.unlink(missing_ok=True)
                out.symlink_to(watch.trap)
            return code

        real_popen = subprocess.Popen

        class Spy(real_popen):  # type: ignore[misc, valid-type]
            def __init__(self, args: Sequence[str], *rest, **options) -> None:  # type: ignore[no-untyped-def]
                watch.seen(args, options.get("cwd"), options.get("env"))
                super().__init__(args, *rest, **options)

        monkeypatch.setattr(sandbox, "_spawn", spawn)
        monkeypatch.setattr(subprocess, "Popen", Spy)

    def seen(self, args: object, cwd: object, env: object) -> None:
        if not self.watching or self.inside:
            return
        words = [args] if isinstance(args, (str, bytes, os.PathLike)) else list(args)  # type: ignore[arg-type]
        text = " ".join(os.fsdecode(word) for word in words)  # type: ignore[arg-type]
        if not re.search(r"(^|[\s/])git(\s|$)", text):
            return
        named = [text]
        if isinstance(env, dict):
            named += [str(env.get(key, "")) for key in ("GIT_DIR", "GIT_WORK_TREE")]
        under = cwd is not None and Path(os.fsdecode(cwd)).resolve().is_relative_to(
            self.real_tree
        )  # type: ignore[arg-type]
        if under or any(tree in part for tree in self.trees for part in named):
            self.faults.append(f"{text} (cwd {cwd})")

    @contextmanager
    def host(self) -> Iterator[None]:
        self.watching = True
        try:
            yield
        finally:
            self.watching = False


def test_work_goes_in_and_comes_out_as_bundles_and_the_host_runs_no_git_in_the_tree(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    env, remote, name = _project(tmp_path, {"justfile": JUSTFILE}, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    tree = Path(f.tree)
    in_tree = ["-C", str(tree), *NO_HOOKS]
    in_repo = ["--git-dir", str(f.repo)]
    branch = f"refs/heads/{SPEC}"
    watch = Watch(tree, monkeypatch)

    # The first give makes the tree, checked out at the branch, with host/main at the remote's main.
    with watch.host():
        build.give(f)
    main_sha = _git(env, "--git-dir", str(remote), "rev-parse", "refs/heads/main")
    assert _git(env, *in_tree, "symbolic-ref", "HEAD") == branch
    assert _git(env, *in_tree, "rev-parse", "HEAD") == sha
    assert _git(env, *in_tree, "rev-parse", "host/main") == main_sha

    # From here a hook in the tree notes every run outside a gate sandbox.
    outside_runs = tmp_path / "hooks-ran-outside"
    hooks = tree / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    for hook in HOOKS:
        script = hooks / hook
        script.write_text(
            f'#!/bin/sh\n[ "${KIND_VARIABLE}" = gate ] || echo "$0 $*" >> {str(outside_runs)!r}\nexit 0\n',
            encoding="utf-8",
        )
        script.chmod(0o755)

    # A commit made in the tree reaches f.repo's branch through take, which returns it.
    (tree / "work.txt").write_text("the builder's work\n", encoding="utf-8")
    _ = _git(env, *in_tree, "add", "work.txt")
    _ = _git(env, *in_tree, "commit", "-q", "-m", "the builder's commit")
    new = _git(env, *in_tree, "rev-parse", "HEAD")
    with watch.host():
        assert build.take(f) == new
    assert _git(env, *in_repo, "rev-parse", branch) == new

    # Taken again, nothing is new.
    with watch.host():
        assert build.take(f) is None
    assert _git(env, *in_repo, "rev-parse", branch) == new

    # An out.bundle that is a link to a file outside is never read, though that file is a real bundle of a new commit.
    (tree / "more.txt").write_text("more work\n", encoding="utf-8")
    _ = _git(env, *in_tree, "add", "more.txt")
    _ = _git(env, *in_tree, "commit", "-q", "-m", "the builder's second commit")
    outside_bundle = tmp_path / "outside.bundle"
    _ = _git(env, *in_tree, "bundle", "create", str(outside_bundle), f"{new}..{SPEC}")
    watch.trap = outside_bundle
    with watch.host():
        assert build.take(f) is None
    watch.trap = None
    assert _git(env, *in_repo, "rev-parse", branch) == new

    # Over the cap, a real bundle of a new commit is refused, the branch stays, and take.log says so on one line.
    take_log = Path(f.work) / "take.log"

    def take_lines() -> list[str]:
        if not take_log.exists():
            return []
        return [
            line
            for line in take_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    before = take_lines()
    cap = handover.BUNDLE_CAP_BYTES
    monkeypatch.setattr(handover, "BUNDLE_CAP_BYTES", 10)
    with watch.host():
        assert build.take(f) is None
    monkeypatch.setattr(handover, "BUNDLE_CAP_BYTES", cap)
    assert _git(env, *in_repo, "rev-parse", branch) == new
    assert len(take_lines()) == len(before) + 1, take_lines()

    # Main moves on the remote: the next give moves host/main in the tree and merges nothing into the branch.
    moved = _push(env, remote, tmp_path / "mover", "later.txt", "main moved on\n")
    with watch.host():
        build.give(f)
    assert _git(env, *in_tree, "rev-parse", "host/main") == moved
    assert _git(env, *in_tree, "symbolic-ref", "HEAD") == branch
    assert not _is_ancestor(env, in_tree, moved, "HEAD")
    assert not _is_ancestor(env, in_repo, moved, branch)
    assert _git(env, *in_repo, "rev-parse", branch) == new

    # A link at in.bundle is replaced, never written through.
    handoff = tree / ".rudnik"
    host_file = tmp_path / "host-file"
    host_file.write_bytes(b"the host's own file\n")
    (handoff / "in.bundle").unlink()
    (handoff / "in.bundle").symlink_to(host_file)
    with watch.host():
        build.give(f)
    assert host_file.read_bytes() == b"the host's own file\n"
    assert stat.S_ISREG((handoff / "in.bundle").lstat().st_mode)

    # A link at .rudnik itself is removed, not followed: the folder it named is as it was.
    host_folder = tmp_path / "host-folder"
    host_folder.mkdir()
    (host_folder / "kept").write_bytes(b"kept\n")
    listing = sorted(os.listdir(host_folder))
    shutil.rmtree(handoff)
    handoff.symlink_to(host_folder, target_is_directory=True)
    with watch.host():
        build.give(f)
    assert sorted(os.listdir(host_folder)) == listing
    assert (host_folder / "kept").read_bytes() == b"kept\n"
    assert stat.S_ISDIR(handoff.lstat().st_mode)
    assert stat.S_ISREG((handoff / "in.bundle").lstat().st_mode)
    last_given = (handoff / "in.bundle").read_bytes()

    # With the remote gone, give is refused and the bundle last given stays as it was.
    _ = remote.rename(remote.with_name(remote.name + ".moved"))
    with watch.host(), pytest.raises(cli.Refused):
        build.give(f)
    assert (handoff / "in.bundle").read_bytes() == last_given

    # The host ran no git in the tree: every run there was a gate sandbox, and no hook ran outside one.
    assert watch.faults == [], watch.faults
    in_the_tree = [
        kind
        for kind, cwd in watch.spawned
        if cwd is not None and Path(cwd).resolve() == tree.resolve()
    ]
    assert in_the_tree, "no sandbox ran in the tree"
    assert set(in_the_tree) == {"gate"}, in_the_tree
    ran = outside_runs.read_text(encoding="utf-8") if outside_runs.exists() else ""
    assert ran == "", ran


def test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    settings = 'check = "true"\nsetup = "pip install six"\n'
    files = {"justfile": JUSTFILE, ".rudnik.toml": settings, "specs/ORDER.md": ORDER}
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    tree, deps = Path(f.tree), Path(f.deps) / "build"
    tree.mkdir(parents=True, exist_ok=True)
    editor = tmp_path / "editor"

    def set_up_with(line: str | None) -> None:
        text = 'check = "true"\n' + (
            f"setup = {json.dumps(line)}\n" if line is not None else ""
        )
        _ = _push(env, remote, editor, ".rudnik.toml", text)
        project.fetch(name)

    # A fake podman records every call; the sandbox is podman's, with a gate's limits.
    calls = tmp_path / "podman-calls.jsonl"
    fake = tmp_path / "bin" / "podman"
    fake.write_text(
        FAKE_RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
    )
    fake.chmod(0o755)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    for variable in CREDENTIALS:
        monkeypatch.setenv(variable, SECRET)

    def records() -> list[dict[str, object]]:
        if not calls.exists():
            return []
        return [
            json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
        ]

    def runs() -> list[list[str]]:
        found = [list(map(str, record["argv"])) for record in records()]  # type: ignore[call-overload]
        return [argv for argv in found if argv[:1] == ["run"]]

    def options(argv: list[str], flag: str) -> list[str]:
        return [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == flag] + [
            arg[len(flag) + 1 :] for arg in argv if arg.startswith(flag + "=")
        ]

    # One setup container: the network on, no home, no credential, the deps at /deps, the venv made before the line.
    assert build.setup(f, tree, deps) is None
    assert len(runs()) == 1, runs()
    argv = runs()[0]
    assert all(
        n.startswith("rudnik-setup-") for n in options(argv, "--name")
    ) and options(argv, "--name"), argv
    assert "none" not in options(argv, "--network") + options(argv, "--net"), argv
    mounts = [
        dict(part.partition("=")[::2] for part in spec.split(","))
        for spec in options(argv, "--mount")
    ]
    targets = {
        m.get("target") or m.get("destination") or m.get("dst"): m for m in mounts
    }
    assert sandbox.CONTAINER_HOME not in targets, argv
    assert "/deps" in targets, argv
    source = targets["/deps"].get("source") or targets["/deps"].get("src") or ""
    assert Path(source).resolve() == deps.resolve(), (source, deps)
    passed = {
        value.partition("=")[0]
        for value in options(argv, "--env") + options(argv, "-e")
    }
    assert "HOME" not in passed and not passed & set(CREDENTIALS), passed
    started = [record for record in records() if list(record["argv"])[:1] == ["run"]]  # type: ignore[call-overload]
    assert len(started) == 1 and SECRET not in json.dumps(started[0]), started
    joined = " ".join(argv)
    assert "-m venv" in joined and "pip install six" in joined, argv
    assert joined.index("-m venv") < joined.index("pip install six"), argv

    # With no sandbox: what setup puts in the deps and the tree, a gate run on them finds.
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    set_up_with('echo x > "$RUDNIK_DEPS/marker" && echo y > built.txt')
    assert build.setup(f, tree, deps) is None
    gate_log = tmp_path / "gate.log"
    code = sandbox.run(
        ["sh", "-c", 'cat "$RUDNIK_DEPS/marker" built.txt > read'],
        tree,
        "gate",
        deps=deps,
        timeout=30,
        log=gate_log,
    )
    assert code == 0, gate_log.read_text(encoding="utf-8")
    assert (tree / "read").read_text(encoding="utf-8") == "x\ny\n"

    # A later setup starts from an empty deps folder but for its two download caches.
    (deps / "pip").mkdir(exist_ok=True)
    (deps / "pip" / "kept-download.whl").write_bytes(b"wheel\n")
    (deps / "npm-cache").mkdir(exist_ok=True)
    (deps / "npm-cache" / "kept-tarball.tgz").write_bytes(b"tarball\n")
    set_up_with('ls -R "$RUDNIK_DEPS" > seen')
    assert build.setup(f, tree, deps) is None
    seen = [
        line.strip()
        for line in (tree / "seen").read_text(encoding="utf-8").splitlines()
    ]
    assert "marker" not in seen, seen
    assert "kept-download.whl" in seen and "kept-tarball.tgz" in seen, seen

    # A failure returns its own last line, never an earlier setup's.
    set_up_with("echo first; exit 1")
    assert build.setup(f, tree, deps) == "first"
    assert "first" in (Path(f.work) / "setup.log").read_text(encoding="utf-8")
    set_up_with("exit 3")
    failed = build.setup(f, tree, deps)
    assert isinstance(failed, str) and failed.strip(), failed
    assert re.search(r"\b3\b", failed) and "first" not in failed, failed

    # Past the limit, the line names the limit.
    monkeypatch.setattr(handover, "SETUP_SECONDS", 1)
    set_up_with("sleep 30")
    began = time.monotonic()
    late = build.setup(f, tree, deps)
    assert time.monotonic() - began < 20
    assert isinstance(late, str) and re.search(r"\b1(\.0)? s\b", late), late

    # A project with no setup starts no container, and the deps hold the two caches' files alone.
    conf.mine_path().unlink()
    set_up_with(None)
    before = len(records())
    assert build.setup(f, tree, deps) is None
    assert records()[before:] == [], records()[before:]
    left = {p.relative_to(deps).as_posix() for p in deps.rglob("*") if not p.is_dir()}
    assert left == {"pip/kept-download.whl", "npm-cache/kept-tarball.tgz"}, left


def test_a_tree_the_host_may_not_search_is_a_refusal_in_take_log_not_a_crash(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = _build()
    env, _remote, name = _project(tmp_path, {"justfile": JUSTFILE}, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    tree = Path(f.tree)
    in_tree = ["-C", str(tree), *NO_HOOKS]
    in_repo = ["--git-dir", str(f.repo)]
    branch = f"refs/heads/{SPEC}"
    build.give(f)

    # The builder commits and leaves a real bundle of that commit at .rudnik/out.bundle.
    (tree / "work.txt").write_text("the builder's work\n", encoding="utf-8")
    _ = _git(env, *in_tree, "add", "work.txt")
    _ = _git(env, *in_tree, "commit", "-q", "-m", "the builder's commit")
    _ = _git(
        env,
        *in_tree,
        "bundle",
        "create",
        "-q",
        ".rudnik/out.bundle",
        SPEC,
        "^host/main",
    )
    assert (tree / ".rudnik" / "out.bundle").is_file()

    # From here the gate runs in a container (a fake podman that runs nothing, so out.bundle stays).
    fake = tmp_path / "bin" / "podman"
    fake.write_text(
        FAKE_RUNTIME.format(
            python=sys.executable, calls=str(tmp_path / "podman-calls.jsonl")
        ),
        encoding="utf-8",
    )
    fake.chmod(0o755)
    conf.mine_path().unlink()
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )

    # The builder takes search permission off its tree. Root ignores mode bits, so the host's view of a path
    # under the tree is denied here too, as the kernel denies it to any other user.
    real_tree = str(tree.resolve())

    def under_tree(path: object) -> bool:
        if isinstance(path, int):
            return False
        text = os.path.abspath(os.fsdecode(path))  # type: ignore[arg-type]
        return text.startswith((real_tree + os.sep, str(tree) + os.sep))

    def denied(real: object) -> object:
        def call(path: object, *rest: object, **options: object) -> object:
            if options.get("dir_fd") is None and under_tree(path):
                raise PermissionError(13, "Permission denied", os.fsdecode(path))  # type: ignore[arg-type]
            return real(path, *rest, **options)  # type: ignore[operator]

        return call

    take_log = Path(f.work) / "take.log"
    before = (
        take_log.read_text(encoding="utf-8").splitlines() if take_log.exists() else []
    )
    tree.chmod(0)
    try:
        with pytest.MonkeyPatch.context() as denial:
            for function in ("lstat", "stat", "open", "scandir", "listdir", "access"):
                denial.setattr(os, function, denied(getattr(os, function)))
            taken = build.take(f)
            # give looks at the same hand-off path: refused as cli.Refused, never a raw OSError.
            with pytest.raises(cli.Refused):
                build.give(f)
    finally:
        tree.chmod(0o755)

    # take returns None, the branch stays, and take.log says on one new line that out.bundle was refused.
    assert taken is None
    assert _git(env, *in_repo, "rev-parse", branch) == sha
    after = [
        line
        for line in take_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    added = after[len([line for line in before if line.strip()]) :]
    assert len(added) == 1, after
    assert "out.bundle" in added[0], added
