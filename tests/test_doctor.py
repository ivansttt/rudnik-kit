"""`rudnik doctor` proves the box: each check does the real thing once, small (spec 031).

Both walks run `rudnik doctor` in this process under the kit's home, with PATH holding the kit's bin and a
folder of the host tools the proofs need (git, python3, sh, mkdir, cat, true), so no host CLI, login, key or
runtime shows through. The fake `podman` builds by name and runs what `run` is given on this machine, in the
folder mounted at /work, so a seat's proof goes through the real sandbox line, the real home and the real door.
`claude` and `codex` are the kit's scripted model behind a shim that answers `--version` itself.
"""

import importlib
import json
import os
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import cli, conf, quota, role, sandbox, seats, vendors
from rudnik.verbs import report

# Imported at the top, so the gate's load records name rudnik/verbs/doctor.py.
try:
    from rudnik.verbs import doctor as _doctor_verb
except ImportError:
    # Before the verb exists each walk fails on its first run, not the whole file's collection.
    _doctor_verb = None

kit = importlib.import_module("kit")
walk = importlib.import_module("test_seats")

# Found now, while PATH is still the host's: the walks set PATH to the kit's own folders.
TOOLS = {
    "mkdir": shutil.which("mkdir"),
    "cat": shutil.which("cat"),
    "sh": shutil.which("sh"),
    "true": shutil.which("true"),
    "git": shutil.which("git"),
    "python3": sys.executable,
}

PROMPT = "Answer with the single word ok."
OK = "echo ok"
NOT_LOGGED_IN = "echo 'Error: not logged in. Please run /login' >&2; exit 1"
ANSWERS = 12
CLAUDE_TOKEN = "kit-doctor-claude-token"
DEEPSEEK_KEY = "kit-doctor-deepseek-key"
CODEX_ACCESS = "kit-doctor-codex-access"
CODEX_REFRESH = "kit-doctor-codex-refresh"
VERSIONS = {"claude": "2.1.37 (Claude Code)", "codex": "codex-cli 0.58.0"}
PODMAN_WORDS = "kit-podman: crun: the cgroup of this box is read-only"
SLOW_WORDS = "kit-podman: copying the image's layers"
EXIT_WORDS = "kit-podman: no cgroup cpu here"
PROBE = re.compile(r"refs/heads/rudnik-doctor-[0-9a-f]+")
LINE = re.compile(r"^(ok|MISS) ([a-z][a-z0-9-]*): (.*)$")
PREPARING = "image: preparing it for your user, once (minutes on some podman versions)"
BOX_CHECKS = ("python", "git", "found", "image", "sandbox", "disk", "families", "push")
# The rootless box's checks (spec 193), in this order right after found and before image.
ROOTLESS_CHECKS = ("found", "linger", "subids", "cgroup", "image")
# The kernel check (spec 226), right after hosts and before found.
KERNEL_CHECKS = ("hosts", "kernel", "found")
OLD_KERNEL = "0.0.0-old"
REBOOT = "reboot, then rudnik doctor"
USER = "kit-user"
SUBIDS = f"{USER}:100000:65536\n"
# Another user's range, the one line of both files: the pasted range starts where it ends.
OTHER_SUBIDS = "other:100000:65536\n"
CONTROLLERS = "cpuset cpu io memory pids\n"
NO_MEMORY = "cpuset cpu io pids\n"
LINGER_FIX = (
    f"lingering is off, so the loop stops at logout: sudo loginctl enable-linger {USER}"
)
SUBIDS_FIX = f"sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 {USER} && podman system migrate"
FREE_FIX = f"sudo usermod --add-subuids 165536-231071 --add-subgids 165536-231071 {USER} && podman system migrate"
CGROUP_FIX = (
    "sudo mkdir -p /etc/systemd/system/user@.service.d && "
    r"printf '[Service]\nDelegate=cpu cpuset io memory pids\n' | "
    "sudo tee /etc/systemd/system/user@.service.d/delegate.conf >/dev/null && sudo systemctl daemon-reload"
)
RELOGIN = "log out and back in"
NOT_ROOTLESS = "not a rootless podman box"
# Spec 279: gitleaks and osv-scanner are analysers too, from pacman.
ANALYSERS = (
    "ruff",
    "shellcheck",
    "basedpyright",
    "pmd",
    "gitleaks",
    "osv-scanner",
)

# The fake runtime. Every call is kept in calls.jsonl. `info` and `--version` answer; `build -t <tag>` keeps the tag
# in images.json with an ID of the build's count (kept in builds, so a tag built again has a new ID);
# `image inspect <tag>` prints that ID for a tag it built and is 0, 125 else; `ps` lists no containers (`[]` for json); `rm` ends
# nothing; `inspect --format json <proxy>` shows the proxy's address on its call's network. `run` checks its image,
# then runs the command after it here, in the folder mounted at /work, with the folder mounted at /home/rudnik as HOME
# and stdin passed on; while run-fails exists it says that file's words and exits 125 instead, as a runtime that
# cannot start a container does; while run-does exists (json: says, sleeps, exits) it prints says, sleeps that many
# seconds and exits with exits, as a container that hangs or dies;
# while run-first-sleeps exists it sleeps that many seconds, then removes it and runs on, as a podman's first
# container of an image copies it for the user (one killed in the sleep leaves the copy, and the file, undone).
FAKE_PODMAN = r"""#!{python}
import json, os, sys, time
from pathlib import Path
from typing import cast

HOME = Path({home!r})
IMAGES, CALLS, FAILS = HOME / "images.json", HOME / "calls.jsonl", HOME / "run-fails"
DOES, FIRST, BUILDS = HOME / "run-does", HOME / "run-first-sleeps", HOME / "builds"
argv = sys.argv[1:]
with open(CALLS, "a") as calls:
    calls.write(json.dumps(argv) + "\n")
images = json.loads(IMAGES.read_text()) if IMAGES.exists() else {{}}
sub = argv[0] if argv else ""
if sub in ("--version", "version"):
    print("podman version 5.2.0")
    sys.exit(0)
if sub == "info":
    print("host:\n  arch: amd64\n  os: linux")
    sys.exit(0)
if sub == "build":
    tags = [argv[i + 1] for i, a in enumerate(argv) if a in ("-t", "--tag") and i + 1 < len(argv)]
    count = int(BUILDS.read_text()) + 1 if BUILDS.exists() else 1
    BUILDS.write_text(str(count))
    IMAGES.write_text(json.dumps({{**images, **{{tag: f"{{count:064x}}" for tag in tags}}}}))
    print("STEP 1/1: built by the kit's podman")
    sys.exit(0)
if sub == "image" and argv[1:2] == ["inspect"]:
    known = [a for a in argv[2:] if not a.startswith("-")]
    if known and all(a in images for a in known):
        print(json.dumps([{{"Id": images[known[0]], "RepoTags": known}}]))
        sys.exit(0)
    print("Error: kit-podman: no such image", file=sys.stderr)
    sys.exit(125)
if sub == "ps":
    if "json" in argv:
        print("[]")
    sys.exit(0)
if sub == "inspect" and "json" in argv:  # a call's proxy holds an address on its call's network (spec 241)
    proxy = argv[-1]
    network = "rudnik-egress-" + proxy.removesuffix("-egress")
    print(json.dumps([{{"Name": proxy, "NetworkSettings": {{"Networks": {{network: {{"IPAddress": "192.0.2.2"}}}}}}}}]))
    sys.exit(0)
if sub != "run" or "--detach" in argv:  # a call's proxy (spec 211) is left as started
    sys.exit(0)
if FAILS.exists():
    print(FAILS.read_text().strip(), file=sys.stderr)
    sys.exit(125)
if FIRST.exists():
    time.sleep(float(FIRST.read_text()))
    FIRST.unlink()
if DOES.exists():
    does = json.loads(DOES.read_text())
    print(does["says"], file=sys.stderr, flush=True)
    time.sleep(does["sleeps"])
    sys.exit(does["exits"])
VALUED = ("--add-host", "--name", "--cap-drop", "--security-opt", "--pids-limit", "--memory", "--cpus", "--user", "--label",
          "--mount", "--workdir", "--network", "--env", "-e", "-w", "-v", "--volume")
mounts, sets, i = {{}}, {{}}, 1
while i < len(argv) and argv[i].startswith("-"):
    flag = argv[i]
    if flag in VALUED:
        value = argv[i + 1]
        if flag == "--mount":
            fields = dict(part.split("=", 1) for part in value.split(",") if "=" in part)
            mounts[fields["target"]] = os.path.realpath(fields["source"])
        if flag in ("--env", "-e") and "=" in value:
            name, _, text = value.partition("=")
            sets[name] = text
        i += 2
    else:
        i += 1
image, cmd = argv[i], argv[i + 1:]
if image not in images:
    print(f"Error: kit-podman: {{image}}: image not known", file=sys.stderr)
    sys.exit(125)
env = dict(os.environ)
env.pop("HOME", None)
for name, text in sets.items():
    for target, source in mounts.items():
        if text == target or text.startswith(target + "/"):
            text = source + text[len(target):]
    env[name] = text
os.chdir(mounts["/work"])
os.execvpe(cmd[0], cmd, env)
"""

# The fake loginctl: `show-user <user> --property=Linger --value` prints the linger file's word (yes or no).
FAKE_LOGINCTL = r"""#!{python}
import sys
from pathlib import Path
from typing import cast

word = Path({linger!r}).read_text().strip()
print(word if "--value" in sys.argv else f"Linger={{word}}")
"""


def _box(tmp: Path, monkeypatch: pytest.MonkeyPatch, keys: str) -> Path:
    """The kit's home with the tools, keys.env holding keys, the fake podman and plenty of disk; the podman's folder.

    The box is a rootless one (spec 193): the user USER lingers (tmp/rootless/linger says
    yes to the fake loginctl), doctor's SUBUID and SUBGID are tmp/rootless/subuid and subgid, each with a full range
    for USER, and its CGROUP is tmp/rootless/cgroup, whose user service delegates memory. Its kernel has its
    modules (spec 226): doctor's MODULES is tmp/modules, holding one folder named for the running release.
    """
    env = walk.enter_home(tmp, monkeypatch)
    tools = tmp / "tools"
    tools.mkdir()
    for name, where in TOOLS.items():
        assert where is not None, f"the host has no {name}"
        (tools / name).symlink_to(where)
    monkeypatch.setenv("PATH", os.pathsep.join((env["PATH"], str(tools))))
    walk.write_private(seats.keys_path(), keys)
    # The disk is the box's own; this walk proves the other checks, so it sees a disk with room.
    roomy = os.statvfs_result(
        (4096, 4096, 2**30, 2**30, 2**30, 10**6, 10**6, 10**6, 0, 255)
    )
    monkeypatch.setattr(os, "statvfs", lambda _where: roomy)
    podman = tmp / "podman"
    podman.mkdir()
    runtime = tmp / "bin" / "podman"
    runtime.write_text(
        FAKE_PODMAN.format(python=sys.executable, home=str(podman)), encoding="utf-8"
    )
    runtime.chmod(0o755)
    _rootless(tmp, monkeypatch)
    return podman


def _rootless(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USER", USER)
    monkeypatch.setenv("LOGNAME", USER)
    rootless = tmp / "rootless"
    rootless.mkdir()
    _ = (rootless / "linger").write_text("yes\n", encoding="utf-8")
    loginctl = tmp / "bin" / "loginctl"
    _ = loginctl.write_text(
        FAKE_LOGINCTL.format(python=sys.executable, linger=str(rootless / "linger")),
        encoding="utf-8",
    )
    loginctl.chmod(0o755)
    _ = (rootless / "subuid").write_text(SUBIDS, encoding="utf-8")
    _ = (rootless / "subgid").write_text(SUBIDS, encoding="utf-8")
    controllers = _controllers(tmp)
    controllers.parent.mkdir(parents=True)
    _ = controllers.write_text(CONTROLLERS, encoding="utf-8")
    # raising=False: the other walks of this file run on a doctor without these checks as on one with them.
    monkeypatch.setattr(_doctor_verb, "SUBUID", rootless / "subuid", raising=False)
    monkeypatch.setattr(_doctor_verb, "SUBGID", rootless / "subgid", raising=False)
    monkeypatch.setattr(_doctor_verb, "CGROUP", rootless / "cgroup", raising=False)
    modules = tmp / "modules"
    (modules / os.uname().release).mkdir(parents=True)
    monkeypatch.setattr(_doctor_verb, "MODULES", modules, raising=False)
    # systemd runs the box (spec 284): a WSL host without it would fail linger on its switch, not loginctl's word.
    systemd = tmp / "run-systemd-system"
    systemd.mkdir()
    monkeypatch.setattr(_doctor_verb, "SYSTEMD", systemd, raising=False)


def _controllers(tmp: Path) -> Path:
    uid = os.getuid()
    return (
        tmp
        / "rootless"
        / "cgroup"
        / "user.slice"
        / f"user-{uid}.slice"
        / f"user@{uid}.service"
        / "cgroup.controllers"
    )


def _arch_section() -> str:
    """README's Arch section: from the line that starts `Arch:` to the first blank line after it."""
    rows = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    start = next(n for n, row in enumerate(rows) if row.startswith("Arch:"))
    end = next((n for n in range(start, len(rows)) if not rows[n].strip()), len(rows))
    return "\n".join(rows[start:end])


def _fake(tmp: Path, name: str, *answers: str) -> None:
    """tmp/bin/<name>: answers --version itself, else is the kit's model with these answers, its calls reset."""
    models = tmp / "models"
    shutil.rmtree(models / "calls" / name, ignore_errors=True)
    real = kit.model(models, name, *answers)
    shim = tmp / "bin" / name
    shim.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then echo {shlex.quote(VERSIONS[name])}; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _calls(tmp: Path, name: str) -> list[tuple[list[str], str]]:
    """(argv, prompt) of every start of the fake <name> since it was last made."""
    calls = tmp / "models" / "calls" / name
    count = len(list(calls.glob("*.claim")))
    return [
        (
            (calls / f"{n}.argv").read_text(encoding="utf-8").splitlines(),
            (calls / f"{n}.prompt").read_text(encoding="utf-8"),
        )
        for n in range(1, count + 1)
    ]


def _model_calls(tmp: Path, binary: str, prefix: str) -> list[str]:
    """The prompts of the fake binary's starts whose --model begins with prefix."""
    prompts: list[str] = []
    for argv, prompt in _calls(tmp, binary):
        at = argv.index("--model")
        if argv[at + 1].startswith(prefix):
            prompts.append(prompt)
    return prompts


def _quiet(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, *args: str
) -> None:
    """`rudnik <args>` in this process with stdin at /dev/null; it must exit 0."""
    stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 -- closed below
    monkeypatch.setattr(sys, "stdin", stdin)
    _ = capsys.readouterr()
    try:
        code = cli.main(list(args))
    finally:
        stdin.close()
    said = capsys.readouterr()
    assert code == 0, (args, said.out, said.err)


def _doctor(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, *args: str
) -> tuple[int, list[str], str]:
    """`rudnik doctor <args>`: (exit, stdout's non-blank lines, all it said)."""
    stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 -- closed below
    monkeypatch.setattr(sys, "stdin", stdin)
    _ = capsys.readouterr()
    try:
        code = cli.main(["doctor", *args])
    finally:
        stdin.close()
    said = capsys.readouterr()
    lines = [line.strip() for line in said.out.splitlines() if line.strip()]
    return code, lines, f"exit {code}\n--- stdout\n{said.out}--- stderr\n{said.err}"


def _checks(lines: list[str]) -> dict[str, tuple[str, str]]:
    """code -> (ok or MISS, its text), from the check lines, each code once."""
    found: dict[str, tuple[str, str]] = {}
    for line in lines:
        match = LINE.match(line)
        if match:
            assert match[2] not in found, f"{match[2]} has two lines: {lines}"
            found[match[2]] = (match[1], match[3])
    return found


def _project(
    tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, str]:
    """A project brought in by `rudnik add --yes` from the kit's remote; (the bare remote, its name)."""
    remote = Path(
        kit.remote(
            tmp,
            {
                "pyproject.toml": '[project]\nname = "shop"\n',
                "tests/test_shop.py": "def test_shop():\n    assert True\n",
            },
        )
    )
    _quiet(capsys, monkeypatch, "add", str(remote), "--yes")
    return remote, remote.name.removesuffix(".git")


def _refs(remote: Path) -> str:
    done = subprocess.run(
        [
            "git",
            "--git-dir",
            str(remote),
            "for-each-ref",
            "--format=%(refname) %(objectname)",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _hook(remote: Path, name: str, body: str) -> Path:
    hook = remote / "hooks" / name
    hook.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    hook.chmod(0o755)
    return hook


def _left_folders(state: Path, project: str) -> set[str]:
    """Every folder under the state but the project's clone and the quota folder (a door's own writes)."""
    kept = {state / project / "main", state / "quota"}
    folders: set[str] = set()
    for top, names, _ in os.walk(state):
        names[:] = [name for name in names if Path(top) / name not in kept]
        folders.update(str((Path(top) / name).relative_to(state)) for name in names)
    return folders


def _answer_ok(tmp: Path) -> None:
    for name in ("claude", "codex"):
        _fake(tmp, name, *[OK] * ANSWERS)


def test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    podman = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    walk.write_private(
        Path(os.environ["HOME"]) / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    remote, project = _project(tmp, capsys, monkeypatch)
    pushed = tmp / "pushed.log"
    _ = _hook(
        remote,
        "post-receive",
        f"{shlex.quote(str(TOOLS['cat']))} >> {shlex.quote(str(pushed))}",
    )
    state = conf.state_dir()
    folders = _left_folders(state, project)
    refs = _refs(remote)
    main = re.search(r"^refs/heads/main (\w+)$", refs, re.MULTILINE)
    assert main, refs

    # Everything in place: every line ok, PASS last, exit 0.
    code, lines, said = _doctor(capsys, monkeypatch)
    checks = _checks(lines)
    assert code == 0, said
    assert lines and lines[-1] == "PASS", said
    for name in (*BOX_CHECKS, "kernel", "seat-claude", "seat-codex"):
        assert name in checks, f"no {name} line: {said}"
    assert all(word == "ok" for word, _ in checks.values()), said
    assert not any(line.startswith("MISS") for line in lines), said
    # Each seat's proof was one real call of its model, with the one-word prompt.
    for name in ("claude", "codex"):
        prompts = [prompt for _, prompt in _calls(tmp, name)]
        assert [prompt.strip() for prompt in prompts] == [PROMPT], (name, prompts, said)
    # The sandbox ran in the image the image check built.
    runs = [
        json.loads(line) for line in (podman / "calls.jsonl").read_text().splitlines()
    ]
    assert any(argv[:1] == ["run"] and "true" in argv for argv in runs), runs
    # The push proof pushed origin/main's commit to a scratch branch and deleted it: the remote holds neither.
    log = pushed.read_text(encoding="utf-8") if pushed.exists() else ""
    probes = [line.split() for line in log.splitlines() if PROBE.search(line)]
    assert [new for _, new, _ in probes][:1] == [main[1]], (log, said)
    assert probes[-1][1] == "0" * len(main[1]), (log, said)
    assert _refs(remote) == refs, (refs, _refs(remote))
    assert not PROBE.search(_refs(remote))
    # No home or scratch tree of a proof is left.
    assert _left_folders(state, project) == folders, (folders, said)

    # --no-calls: no model is started, and the doctor says it skipped them.
    _answer_ok(tmp)
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert _calls(tmp, "claude") == [] and _calls(tmp, "codex") == [], said
    assert re.search(r"(?i)no-calls|not called|skipp", said), said
    assert code == 0 and lines[-1] == "PASS", said

    # The rootless box (spec 193): linger, subids and cgroup are checked right after found and before image.
    codes = [match[2] for match in map(LINE.match, lines) if match]
    assert [code for code in codes if code in ROOTLESS_CHECKS] == list(
        ROOTLESS_CHECKS
    ), said
    # The kernel check (spec 226) comes right after hosts and before found, and report names it by its code.
    assert [code for code in codes if code in KERNEL_CHECKS] == list(KERNEL_CHECKS), (
        said
    )
    at = report.CHECKS.index("hosts")
    assert report.CHECKS[at + 1 : at + 2] == ("kernel",), report.CHECKS

    # Each of its misses alone, then put back: doctor exits 1, and its FAIL line is that check's paste-able fix.
    rootless = tmp / "rootless"
    controllers = _controllers(tmp)
    for check, broken, text, fix in (
        ("linger", rootless / "linger", "no\n", LINGER_FIX),
        ("subids", rootless / "subuid", "", SUBIDS_FIX),
        ("subids", rootless / "subgid", "", SUBIDS_FIX),
        ("cgroup", controllers, NO_MEMORY, CGROUP_FIX),
    ):
        kept = broken.read_text(encoding="utf-8")
        _ = broken.write_text(text, encoding="utf-8")
        code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
        assert code == 1, (check, broken.name, said)
        assert _checks(lines).get(check, ("", ""))[0] == "MISS", (
            check,
            broken.name,
            said,
        )
        assert lines[-1].startswith(f"FAIL {check}: "), (check, broken.name, said)
        assert fix in lines[-1], (check, broken.name, fix, said)
        if check == "cgroup":
            assert RELOGIN in lines[-1], said
        _ = broken.write_text(kept, encoding="utf-8")

    # A kernel upgrade took the running kernel's modules (spec 226): /usr/lib/modules holds only the new one's.
    # kernel misses, naming what is left and the reboot, and the later checks still run.
    modules = tmp / "modules"
    running = modules / os.uname().release
    running.rename(modules / OLD_KERNEL)
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    checks = _checks(lines)
    assert code == 1, said
    assert checks.get("kernel", ("", ""))[0] == "MISS", said
    assert lines[-1].startswith("FAIL kernel: "), said
    assert OLD_KERNEL in lines[-1] and REBOOT in lines[-1], said
    assert all(name in checks for name in ROOTLESS_CHECKS + ("push",)), said
    # A box with no modules at all (WSL, a container): the kernel is ok.
    (modules / OLD_KERNEL).rmdir()
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert _checks(lines).get("kernel", ("", ""))[0] == "ok", said
    assert code == 0 and lines[-1] == "PASS", said
    running.mkdir()

    # Both files hold another user's range and none of the user's: the pasted range starts past it, overlapping nothing.
    for name in ("subuid", "subgid"):
        _ = (rootless / name).write_text(OTHER_SUBIDS, encoding="utf-8")
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert code == 1 and lines[-1].startswith("FAIL subids: "), said
    assert FREE_FIX in lines[-1], said
    for name in ("subuid", "subgid"):
        _ = (rootless / name).write_text(SUBIDS, encoding="utf-8")

    # USER and LOGNAME both empty: the user is the passwd name of the running uid (its number where it has none).
    try:
        own = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        own = str(os.getuid())
    monkeypatch.setenv("USER", "")
    monkeypatch.setenv("LOGNAME", "")
    _ = (rootless / "linger").write_text("no\n", encoding="utf-8")
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert code == 1 and lines[-1].startswith("FAIL linger: "), said
    assert re.search(
        rf"sudo loginctl enable-linger {re.escape(own)}(?![\w.-])", lines[-1]
    ), (own, said)
    _ = (rootless / "linger").write_text("yes\n", encoding="utf-8")
    monkeypatch.setenv("USER", USER)
    monkeypatch.setenv("LOGNAME", USER)

    # sandbox = "none" is no rootless podman box: with memory still not delegated, subids and cgroup are ok.
    mine = conf.mine_path()
    held = mine.read_text(encoding="utf-8") if mine.exists() else None
    _ = controllers.write_text(NO_MEMORY, encoding="utf-8")
    conf.write_atomic(mine, f'sandbox = "none"\n{held or ""}')
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    checks = _checks(lines)
    for check in ("subids", "cgroup"):
        word, text = checks.get(check, ("", ""))
        assert word == "ok" and NOT_ROOTLESS in text, (check, said)
    assert checks.get("linger", ("", ""))[0] == "ok", said
    _ = controllers.write_text(CONTROLLERS, encoding="utf-8")
    if held is None:
        mine.unlink()
    else:
        conf.write_atomic(mine, held)
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert code == 0 and lines[-1] == "PASS", said

    # A runtime that builds but cannot run a container: the image is ok, the sandbox misses in the runtime's words.
    (podman / "run-fails").write_text(PODMAN_WORDS, encoding="utf-8")
    _answer_ok(tmp)
    code, lines, said = _doctor(capsys, monkeypatch)
    checks = _checks(lines)
    assert code == 1, said
    assert checks.get("image", ("", ""))[0] == "ok", said
    word, fix = checks.get("sandbox", ("", ""))
    assert word == "MISS" and PODMAN_WORDS in fix, said
    assert fix in lines[-1], said
    (podman / "run-fails").unlink()

    # A container that says a line and then hangs past the proof's time: the sandbox misses saying it did not
    # finish in that time, with the line it said (spec 136). --no-calls: no seat's proof runs a container.
    monkeypatch.setattr(_doctor_verb, "PROOF_SECONDS", 2)
    does = podman / "run-does"
    does.write_text(json.dumps({"says": SLOW_WORDS, "sleeps": 20, "exits": 0}))
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, fix = _checks(lines).get("sandbox", ("", ""))
    assert code == 1, said
    assert word == "MISS" and "did not finish in 2 s" in fix and SLOW_WORDS in fix, said
    assert fix in lines[-1], said

    # A container that says a line and exits 3: the sandbox misses with the exit and that line.
    does.write_text(json.dumps({"says": EXIT_WORDS, "sleeps": 0, "exits": 3}))
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, fix = _checks(lines).get("sandbox", ("", ""))
    assert code == 1, said
    assert word == "MISS" and "exited 3" in fix and EXIT_WORDS in fix, said
    assert fix in lines[-1], said
    does.unlink()
    monkeypatch.setattr(_doctor_verb, "PROOF_SECONDS", 120.0)

    # A remote whose hook refuses every update: push misses with both fixes, and the remote is as it was.
    _ = _hook(
        remote, "pre-receive", "echo 'kit-remote: no update is taken here' >&2\nexit 1"
    )
    _answer_ok(tmp)
    code, lines, said = _doctor(capsys, monkeypatch)
    word, fix = _checks(lines).get("push", ("", ""))
    assert code == 1, said
    assert word == "MISS", said
    assert "ssh key" in fix.lower() and f"tokens/{project}" in fix, said
    assert _refs(remote) == refs, (refs, _refs(remote))
    (remote / "hooks" / "pre-receive").unlink()

    # A Claude that is not logged in: its seat misses, naming the state and how to log in.
    _fake(tmp, "claude", NOT_LOGGED_IN)
    _fake(tmp, "codex", *[OK] * ANSWERS)
    code, lines, said = _doctor(capsys, monkeypatch)
    word, fix = _checks(lines).get("seat-claude", ("", ""))
    assert code == 1, said
    assert word == "MISS" and "login" in fix and "claude setup-token" in fix, said

    # One family: Codex is installed but not set up (spec 177). Its seat is ok, naming that routing skips it and
    # its need; families misses, naming a second family and a DeepSeek key, and is the last line.
    (Path(os.environ["HOME"]) / ".codex" / "auth.json").unlink()
    _quiet(capsys, monkeypatch, "init", "--yes")
    need = role.seats_here(versions=False)["codex"]["need"]
    _fake(tmp, "claude", *[OK] * ANSWERS)
    code, lines, said = _doctor(capsys, monkeypatch)
    checks = _checks(lines)
    word, text = checks.get("seat-codex", ("", ""))
    assert word == "ok" and "not set up" in text and str(need) in text, (need, said)
    word, fix = checks.get("families", ("", ""))
    assert code == 1, said
    assert word == "MISS" and "famil" in fix and "DEEPSEEK_API_KEY" in fix, said
    assert lines[-1] == f"FAIL families: {fix}", said

    # No found.toml: the one miss says to run init.
    conf.found_path().unlink()
    code, lines, said = _doctor(capsys, monkeypatch)
    misses = [line for line in lines if LINE.match(line) and line.startswith("MISS")]
    assert code == 1, said
    assert len(misses) == 1 and "rudnik init" in misses[0], said
    assert _checks(lines).get("kernel", ("", ""))[0] == "ok", said

    # The README's Arch section says how to keep the loop past logout and how to get each analyser on Arch.
    arch = _arch_section()
    assert "sudo loginctl enable-linger" in arch, arch
    for tool in ANALYSERS:
        assert re.search(rf"\b{tool}\b", arch), (tool, arch)
    assert "pacman" in arch and ("AUR" in arch or "uv tool install" in arch), arch
    # Spec 268: pmd 7 comes from its release zip with a Java runtime; the AUR's pmd fails to build on a current Arch.
    assert "pmd-dist-<version>-bin.zip" in arch and "jre-openjdk" in arch, arch
    # Its install line says to reboot when that upgrade took the kernel (spec 226).
    assert "reboot before going on" in arch.splitlines()[0], arch


# A loginctl that never answers: it sleeps past any proof's clock.
HUNG_LOGINCTL = """#!{python}
import time

time.sleep(60)
"""


def test_a_linger_probe_that_never_answers_is_a_miss_that_names_its_fix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A rootless box whose loginctl hangs (spec 193): doctor's FAIL line is still the linger fix, never a timeout."""
    tmp = tmp_path.resolve()
    _ = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    loginctl = tmp / "bin" / "loginctl"
    _ = loginctl.write_text(
        HUNG_LOGINCTL.format(python=sys.executable), encoding="utf-8"
    )
    monkeypatch.setattr(_doctor_verb, "PROOF_SECONDS", 2.0)

    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert code == 1, said
    assert _checks(lines).get("linger", ("", ""))[0] == "MISS", said
    assert lines[-1].startswith("FAIL linger: "), said
    assert LINGER_FIX in lines[-1], said
    assert "timed out" not in lines[-1], said


def test_a_user_whose_name_is_not_ascii_holds_the_subids_its_files_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Both subid files name a UTF-8 user (spec 193): doctor reads that range as the user's, not another user's."""
    tmp = tmp_path.resolve()
    _ = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    named = "kit-usér"
    monkeypatch.setenv("USER", named)
    monkeypatch.setenv("LOGNAME", named)
    for name in ("subuid", "subgid"):
        _ = (tmp / "rootless" / name).write_bytes(f"{named}:100000:65536\n".encode())

    _, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    held = f"{named} holds 65536 subordinate uids and gids"
    assert _checks(lines).get("subids") == ("ok", held), said
    assert "usermod" not in said, said


def test_a_seats_proof_goes_through_the_door_like_every_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = _box(
        tmp,
        monkeypatch,
        f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\nDEEPSEEK_API_KEY={DEEPSEEK_KEY}\n",
    )
    # Claude's seat and DeepSeek's both run the claude CLI; a call is told apart by the model it names.
    _fake(tmp, "claude", *[OK] * ANSWERS)
    _quiet(capsys, monkeypatch, "init", "--yes")
    count = conf.state_dir() / "quota" / "deepseek.day.json"

    # No yes: DeepSeek is not started, its line is ok and waits for a yes, and it is no second family.
    code, lines, said = _doctor(capsys, monkeypatch)
    checks = _checks(lines)
    assert _model_calls(tmp, "claude", "deepseek") == [], said
    assert [p.strip() for p in _model_calls(tmp, "claude", "claude")] == [PROMPT], said
    word, text = checks.get("seat-deepseek", ("", ""))
    assert word == "ok" and "it waits for your yes" in text, said
    assert checks.get("families", ("", ""))[0] == "MISS", said
    assert code == 1, said
    assert not count.exists(), said

    # A yes and one call a day: the first doctor spends it, the second does not call and says the day is used.
    walk.write_private(
        conf.mine_path(), "[seats.deepseek]\nuse = true\ncalls_day = 1\n"
    )
    _fake(tmp, "claude", *[OK] * ANSWERS)
    code, lines, said = _doctor(capsys, monkeypatch)
    checks = _checks(lines)
    assert [p.strip() for p in _model_calls(tmp, "claude", "deepseek")] == [PROMPT], (
        said
    )
    assert json.loads(count.read_text(encoding="utf-8"))["count"] == 1, said
    assert checks.get("seat-deepseek", ("", ""))[0] == "ok", said
    assert checks.get("families", ("", ""))[0] == "ok", said

    _fake(tmp, "claude", *[OK] * ANSWERS)
    code, lines, said = _doctor(capsys, monkeypatch)
    _, text = _checks(lines).get("seat-deepseek", ("", ""))
    assert _model_calls(tmp, "claude", "deepseek") == [], said
    assert re.search(r"the day's (\d+ )?calls are used", text), said
    assert json.loads(count.read_text(encoding="utf-8"))["count"] == 1, said

    # A seat whose call answers that its limit is hit is spent, not missing: doctor pauses it as the loop would and
    # passes its line (spec 343). A reset that has already come leaves no pause; words that name none, a dated weekly
    # reset among them, pause it for quota's own wait, and the next doctor does not call it.
    _fake(tmp, "claude", 'echo "usage limit reached, retry-after: 0" >&2; exit 1')
    code, lines, said = _doctor(capsys, monkeypatch)
    assert _checks(lines).get("seat-claude") == ("ok", "spent, its reset has come"), (
        said
    )
    assert "claude" not in quota.paused(time.time()), said
    _fake(
        tmp,
        "claude",
        'echo "You\'ve hit your weekly limit · resets Dec 3, 4am (UTC)" >&2; exit 1',
    )
    wait, before = quota.PAUSE_FOR["quota"], time.time()
    code, lines, said = _doctor(capsys, monkeypatch)
    word, text = _checks(lines).get("seat-claude", ("", ""))
    assert word == "ok" and text.startswith("spent, paused until"), said
    until = quota.paused(time.time())["claude"][0]
    assert before + wait <= until <= time.time() + wait, said
    _fake(tmp, "claude", *[OK] * ANSWERS)
    code, lines, said = _doctor(capsys, monkeypatch)
    word, text = _checks(lines).get("seat-claude", ("", ""))
    assert word == "ok" and text.startswith("paused until"), said
    assert _model_calls(tmp, "claude", "claude") == [], said


def test_doctor_runs_the_sandbox_proof_once_more_when_its_first_start_is_cold(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # A fresh podman's first container after the image build is slow and says nothing (spec 139): a proof that
    # times out is run once more with the same bound; one that exits non-zero is not.
    tmp = tmp_path.resolve()
    _ = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    walk.write_private(
        Path(os.environ["HOME"]) / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    bound = f"{_doctor_verb.PROOF_SECONDS:g} s"

    # The stand-in sandbox.run: each start takes the next scripted exit and writes a line to its log.
    exits: list[int] = []
    runs: list[tuple[list[str], str, float]] = []

    def stand_in(
        cmd: list[str], tree: Path, kind: str, *, timeout: float, log: Path, **_: object
    ) -> int:
        runs.append((list(cmd), kind, timeout))
        with open(log, "a", encoding="utf-8") as out:
            _ = out.write(f"kit-sandbox: start {len(runs)}\n")
        return exits.pop(0)

    monkeypatch.setattr(sandbox, "run", stand_in)

    # Times out once, then exits 0: ok, with the cold first start named, and PASS.
    exits[:] = [sandbox.TIMED_OUT, 0]
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, text = _checks(lines).get("sandbox", ("", ""))
    assert len(runs) == 2, (runs, said)
    assert all(run == (["true"], "gate", _doctor_verb.PROOF_SECONDS) for run in runs), (
        runs
    )
    assert word == "ok" and "exited 0" in text, said
    assert "cold" in text and "first start" in text and bound in text, said
    assert code == 0 and lines[-1] == "PASS", said

    # Times out twice: FAIL as today, naming both runs; no third start.
    runs.clear()
    exits[:] = [sandbox.TIMED_OUT, sandbox.TIMED_OUT, 0]
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, text = _checks(lines).get("sandbox", ("", ""))
    assert len(runs) == 2, (runs, said)
    assert word == "MISS" and f"did not finish in {bound}" in text, said
    both = text.count("did not finish") == 2 or re.search(
        r"(?i)\b(twice|both|again|second|two)\b", text
    )
    assert both, said
    assert code == 1 and lines[-1] == f"FAIL sandbox: {text}", said

    # Exits 3: FAIL with the exit, run once.
    runs.clear()
    exits[:] = [3, 0]
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, text = _checks(lines).get("sandbox", ("", ""))
    assert len(runs) == 1, (runs, said)
    assert word == "MISS" and "exited 3" in text and "kit-sandbox: start 1" in text, (
        said
    )
    assert "cold" not in text, said
    assert code == 1 and lines[-1] == f"FAIL sandbox: {text}", said


def test_doctor_waits_out_a_cold_first_sandbox_and_names_both_runs_of_one_that_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Spec 139, the walk anew: a proof that times out is run once more with the same bound. A second that exits 0
    # is ok naming the cold first start; a second that times out, or that the runtime cannot start, is the FAIL
    # naming both runs; a proof that exits non-zero is not run again.
    tmp = tmp_path.resolve()
    _ = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    walk.write_private(
        Path(os.environ["HOME"]) / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    took = f"did not finish in {_doctor_verb.PROOF_SECONDS:g} s"
    cannot = "kit-runtime: cannot start kit-gate: the storage is still being set up"

    # The stand-in sandbox.run: each start writes a line to its log, then takes the next scripted exit or raises it.
    script: list[int | Exception] = []
    runs: list[tuple[list[str], str, float]] = []

    def stand_in(
        cmd: list[str], tree: Path, kind: str, *, timeout: float, log: Path, **_: object
    ) -> int:
        runs.append((list(cmd), kind, timeout))
        with open(log, "a", encoding="utf-8") as out:
            _ = out.write(f"kit-sandbox: start {len(runs)}\n")
        step = script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    monkeypatch.setattr(sandbox, "run", stand_in)

    def sandbox_line(*steps: int | Exception) -> tuple[int, str, str, list[str], str]:
        runs.clear()
        script[:] = list(steps)
        code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
        word, text = _checks(lines).get("sandbox", ("", ""))
        return code, word, text, lines, said

    # Times out once, then exits 0: ok, the cold first start named, both starts the same proof, and PASS.
    code, word, text, lines, said = sandbox_line(sandbox.TIMED_OUT, 0)
    assert runs == [(["true"], "gate", _doctor_verb.PROOF_SECONDS)] * 2, (runs, said)
    assert word == "ok" and "exited 0" in text, said
    assert "first start" in text and "cold" in text, said
    assert f"{_doctor_verb.PROOF_SECONDS:g} s" in text, said
    assert code == 0 and lines[-1] == "PASS", said

    # Times out twice: the FAIL as today, naming both runs; no third start.
    code, word, text, lines, said = sandbox_line(
        sandbox.TIMED_OUT, sandbox.TIMED_OUT, 0
    )
    assert len(runs) == 2, (runs, said)
    assert word == "MISS" and took in text, said
    both = text.count("did not finish") == 2 or re.search(
        r"(?i)\b(twice|both|again|second|two)\b", text
    )
    assert both, said
    assert code == 1 and lines[-1] == f"FAIL sandbox: {text}", said

    # Times out, then the runtime cannot start the second: FAIL naming the first run's timeout and the second's error.
    code, word, text, lines, said = sandbox_line(
        sandbox.TIMED_OUT, sandbox.Cannot(cannot), 0
    )
    assert len(runs) == 2, (runs, said)
    assert word == "MISS" and cannot in text, said
    assert re.search(r"(?i)did not finish|took over|timed? ?out", text), said
    assert f"{_doctor_verb.PROOF_SECONDS:g} s" in text, said
    assert "cold" not in text, said
    assert code == 1 and lines[-1] == f"FAIL sandbox: {text}", said

    # Exits 3: FAIL with the exit and what it said, run once.
    code, word, text, lines, said = sandbox_line(3, 0)
    assert len(runs) == 1, (runs, said)
    assert word == "MISS" and "exited 3" in text and "kit-sandbox: start 1" in text, (
        said
    )
    assert "cold" not in text, said
    assert code == 1 and lines[-1] == f"FAIL sandbox: {text}", said


def test_doctor_prepares_the_image_for_the_user_once_per_image_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Spec 142: a podman without idmapped mounts copies the image for the user on its first --userns=keep-id
    # container, minutes and silent. The image step runs that first container itself, once per image ID, with its
    # own bound, so the sandbox proof's 2 s starts never meet it.
    tmp = tmp_path.resolve()
    podman = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    walk.write_private(
        Path(os.environ["HOME"]) / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    monkeypatch.setattr(_doctor_verb, "PROOF_SECONDS", 2)
    first, calls = podman / "run-first-sleeps", podman / "calls.jsonl"

    def doctor() -> tuple[int, list[str], str, list[list[str]]]:
        """`rudnik doctor --no-calls`, and the `run`s of the fake podman it made."""
        seen = len(calls.read_text().splitlines()) if calls.exists() else 0
        code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
        argvs: list[list[str]] = [
            json.loads(line) for line in calls.read_text().splitlines()[seen:]
        ]
        return code, lines, said, [argv for argv in argvs if argv[:1] == ["run"]]

    def prepared_as_built() -> None:
        """found.toml's `prepared` is the ID the runtime gives the image's tag now, not its name."""
        ids: dict[str, str] = json.loads((podman / "images.json").read_text())
        found = conf.found()
        prepared = found.get("prepared")
        assert prepared and prepared == ids.get(str(found.get("image"))), (found, ids)

    # A first container that copies for 4 s: the image step prepares it, then the proof's start is quick.
    _ = first.write_text("4")
    code, lines, said, runs = doctor()
    checks = _checks(lines)
    assert PREPARING in said, said
    assert checks.get("image", ("", ""))[0] == "ok", said
    word, text = checks.get("sandbox", ("", ""))
    assert word == "ok" and "exited 0" in text and "cold" not in text, said
    assert code == 0 and lines[-1] == "PASS", said
    # The preparing run, then the proof's: two containers of `true`, the copy done.
    assert len(runs) == 2 and all(argv[-1] == "true" for argv in runs), (runs, said)
    assert not first.exists(), said
    prepared_as_built()

    # The same image: nothing is prepared, the proof is the one container.
    code, lines, said, runs = doctor()
    assert PREPARING not in said and "preparing" not in said, said
    assert len(runs) == 1 and runs[0][-1] == "true", (runs, said)
    assert code == 0 and lines[-1] == "PASS", said

    # The runtime's images removed: the same tag is built again with a new ID, so it is prepared again.
    (podman / "images.json").unlink()
    _ = first.write_text("4")
    code, lines, said, runs = doctor()
    word, text = _checks(lines).get("sandbox", ("", ""))
    assert PREPARING in said, said
    assert len(runs) == 2, (runs, said)
    assert word == "ok" and "cold" not in text, said
    assert code == 0 and lines[-1] == "PASS", said
    prepared_as_built()

    # A new ID whose preparation the runtime cannot start: the image is the MISS naming the preparation with the
    # exit and what it said; no sandbox proof runs, and nothing is recorded, so the next doctor prepares it.
    (podman / "images.json").unlink()
    _ = (podman / "run-fails").write_text(PODMAN_WORDS, encoding="utf-8")
    code, lines, said, runs = doctor()
    checks = _checks(lines)
    word, text = checks.get("image", ("", ""))
    assert PREPARING in said, said
    assert word == "MISS" and "prepar" in text.lower(), said
    assert "exited 125" in text and PODMAN_WORDS in text, said
    assert "sandbox" not in checks and len(runs) == 1, (runs, said)
    assert code == 1 and lines[-1] == f"FAIL image: {text}", said
    (podman / "run-fails").unlink()
    code, lines, said, runs = doctor()
    assert PREPARING in said and len(runs) == 2, (runs, said)
    assert code == 0 and lines[-1] == "PASS", said
    prepared_as_built()


def test_doctor_fails_a_vendor_that_names_no_hosts_and_names_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Spec 212: every shipped vendor names the hosts its calls reach, and doctor's `hosts` check, one `report`
    knows, is ok on a box whose vendors all do and a miss naming the one vendor that names none."""
    shipped = vendors.load()
    for name, row in shipped.items():
        hosts = row.get("hosts")
        assert isinstance(hosts, list) and hosts, f"vendor {name} names no hosts"
        named = cast("list[object]", hosts)
        assert all(isinstance(h, str) and h for h in named), (name, hosts)
    assert "hosts" in report.CHECKS, report.CHECKS

    tmp = tmp_path.resolve()
    _ = _box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")
    _answer_ok(tmp)
    _quiet(capsys, monkeypatch, "init", "--yes")
    _, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    assert _checks(lines).get("hosts", ("no hosts line", ""))[0] == "ok", said

    # A vendor whose hosts are laid over with none: doctor exits 1, its hosts line a miss naming that vendor alone.
    bare = "deepseek"
    assert bare in shipped
    mine = conf.mine_path()
    kept = mine.read_text(encoding="utf-8") if mine.exists() else ""
    conf.write_atomic(mine, f"{kept}\n[vendors.{bare}]\nhosts = []\n")
    code, lines, said = _doctor(capsys, monkeypatch, "--no-calls")
    word, text = _checks(lines).get("hosts", ("no hosts line", ""))
    assert code == 1 and word == "MISS", said
    assert bare in text, said
    assert not any(name in text for name in shipped if name != bare), said
