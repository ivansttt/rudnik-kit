"""The update plug-in switches a proved release in the loop and puts back a bad one (spec 115).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's pass is
the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a process whose sys.argv is `rudnik run`.
`uv tool install` writes the stand-in rudnik into UV_TOOL_BIN_DIR, a folder of the test's own; a decoy `rudnik` that records
its runs is first on PATH. os.execv and os._exit are stubbed to record their calls (with the log's last result at that moment)
and return. The stamp is moved back an hour between the loop's passes.

Spec 194: the walk opens on an origin with no tag above v0.1.0, then makes v0.2.0 again with a CHANGELOG.md, whose section
`rudnik update` prints under the proved line. It ends on the kit's own CHANGELOG.md, which has a section for
pyproject.toml's version."""

import importlib
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    EXTRA,
    PROVED,
    RED_LINE,
    Box,
    mentioned,
)

from rudnik import cli
from rudnik import project as rudnik_project

PROJECT = "demo"
FEATURE = "7-busy"

_DECOY = """#!/bin/sh
printf '%s\\n' "$0 $* $RUDNIK_STATE" >> {runs}
exit 0
"""


def _path(call: dict[str, object], arg: str) -> Path:
    text = arg.split(" @ ")[-1].removeprefix("file://")
    return Path(str(call["cwd"]), text).resolve()


def withs(call: dict[str, object]) -> set[Path]:
    """The paths a uv call passes with --with (`--with P` or `--with=P`), resolved in its cwd."""
    argv = [str(arg) for arg in call["argv"]]  # pyright: ignore[reportGeneralTypeIssues]
    found: set[Path] = set()
    for at, arg in enumerate(argv):
        if arg == "--with" and at + 1 < len(argv):
            found.add(_path(call, argv[at + 1]))
        elif arg.startswith("--with="):
            found.add(_path(call, arg.removeprefix("--with=")))
    return found


def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    installed = tools / "rudnik"
    decoy_runs = box.tmp / "decoy-runs"
    decoy = Path(box.env["PATH"].split(os.pathsep)[0]) / "rudnik"
    _ = decoy.write_text(_DECOY.format(runs=decoy_runs), encoding="utf-8")
    decoy.chmod(0o755)

    execs: list[tuple[str, list[str], object]] = []
    exits: list[tuple[int, object]] = []

    def last_result() -> object:
        log = box.log()
        return log[-1]["result"] if log else None

    def execv(path: str, args: list[str]) -> None:
        execs.append((str(path), [str(arg) for arg in args], last_result()))

    def exit_(code: int) -> None:
        exits.append((code, last_result()))

    monkeypatch.setattr(os, "execv", execv)
    monkeypatch.setattr(os, "_exit", exit_)
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def project(busy: bool) -> None:
        """Project demo on this box (a clone under the state folder) with one feature, a child in its status when busy."""
        main = box.state / PROJECT / "main"
        if not (main / ".git").exists():
            main.mkdir(parents=True)
            _ = box.git(main, "init", "-q")
        work = box.state / PROJECT / "features" / FEATURE / "work"
        work.mkdir(parents=True, exist_ok=True)
        status: dict[str, object] = {"spec": FEATURE}
        if busy:
            status["child"] = {"pid": os.getpid(), "starting": 1}
        _ = (work / "status.json").write_text(json.dumps(status), encoding="utf-8")

    def age() -> None:
        """The stamp moved back an hour (and a minute), when there is one."""
        stamp = box.updates / "stamp"
        if stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))

    def tick() -> str:
        """One loop pass: the plug-in's `update` tick, as the loop ticks it; what it printed."""
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    def tool_installs(since: int) -> list[dict[str, object]]:
        return [
            call
            for call in stand.uv_calls()[since:]
            if call["argv"][:2] == ["tool", "install"]  # pyright: ignore[reportIndexIssue]
        ]

    def proofs(since: int) -> list[dict[str, object]]:
        return [
            call
            for call in stand.uv_calls()[since:]
            if call["argv"][:1] == ["venv"]  # pyright: ignore[reportIndexIssue]
            or call["argv"][:2] == ["pip", "install"]  # pyright: ignore[reportIndexIssue]
        ]

    def installs_tree(call: dict[str, object], tag: str) -> None:
        tree = (box.updates / tag / "tree").resolve()
        assert "--force" in call["argv"], call  # pyright: ignore[reportOperatorIssue]
        assert tree in mentioned(call), (tag, call)
        assert withs(call) == {tree / EXTRA}, (tag, call)

    def put_back(call: dict[str, object]) -> None:
        installs_tree(call, "v0.1.0")
        version = box.updates / "v0.1.0" / "tree" / "pyproject.toml"
        assert 'version = "0.1.0"' in version.read_text(encoding="utf-8")

    def kept() -> None:
        assert (box.updates / "v0.2.0" / "proved").is_file()
        assert "v0.2.0" not in box.rejected(), box.rejected()

    def installed_doctors(since: int) -> list[list[str]]:
        runs = [run.split() for run in stand.doctor_runs()[since:]]
        return [run for run in runs if Path(run[0]).resolve() == installed]

    # v0.2.0 deleted from origin, the checkout and the work clone: origin carries no tag above v0.1.0. With the box idle,
    # `rudnik update` and a loop tick each log `none` and switch nothing: no uv call, no doctor run, no execv or _exit.
    _ = box.git(box.origin, "tag", "-d", "v0.2.0")
    for clone in (box.checkout, box.work):
        if box.git(clone, "tag", "-l", "v0.2.0"):
            _ = box.git(clone, "tag", "-d", "v0.2.0")
    assert "v0.2.0" not in box.git(box.checkout, "ls-remote", "--tags", "origin")

    # Spec 384: with no project under the state folder, `rudnik run --once` still starts the update pass: its stamp exists.
    stamp = box.updates / "stamp"
    assert not stamp.exists()
    _ = capsys.readouterr()
    with box.use():
        assert rudnik_project.projects() == []
        code = cli.main(["run", "--once"])
    said = capsys.readouterr()
    assert code == 0, said
    assert stamp.exists(), f"no update pass without a project: {said.out + said.err}"
    assert execs == [] and exits == [], said

    project(busy=False)
    code, said = box.update(capsys)
    assert code == 0, said
    assert "v0.1.0 is the newest" in said, said
    assert (box.log()[-1]["result"], box.log()[-1]["to"]) == ("none", None), box.log()
    age()
    lines = len(box.log())
    said = tick()
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "none", said
    assert stand.uv_calls() == [] and stand.doctor_runs() == [], said
    assert execs == [] and exits == [], said

    # v0.2.0 made again on the work clone, its tree with a CHANGELOG.md, and pushed. By hand it is proved, and the proved
    # line is followed by its version's section, blank lines dropped, each line indented two spaces, the next section not.
    _ = (box.work / "CHANGELOG.md").write_text(
        "# Changelog\n\n## 0.2.0 — 20 Nov 2026\n\n- the walk's own line\n\n"
        "## 0.1.0 — 20 Nov 2026\n\n- the first release's line\n",
        encoding="utf-8",
    )
    box.release("v0.2.0")
    code, said = box.update(capsys)
    assert code == 0, said
    proved = PROVED.format(tag="v0.2.0")
    assert f"{proved}\n  - the walk's own line\n" in said, said
    assert "the first release's line" not in said, said
    kept()

    # A further `rudnik update` on the proved tag, the box idle, runs no `uv tool install`.
    code, said = box.update(capsys)
    assert code == 0, said
    assert box.log()[-1]["result"] == "waiting", box.log()
    assert tool_installs(0) == [] and execs == [] and exits == [], stand.uv_calls()

    # A feature with a child holds the switch: result waiting, the proof kept, nothing installed or proved again.
    project(busy=True)
    age()
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    assert len(box.log()) == lines + 1, box.log()
    assert (box.log()[-1]["result"], box.log()[-1]["to"]) == ("waiting", "v0.2.0")
    assert tool_installs(calls) == [] and proofs(calls) == [], stand.uv_calls()
    assert stand.doctor_runs()[runs:] == [] and execs == [] and exits == []
    kept()
    assert (box.updates / "stamp").exists()

    # A tick within the hour of the last pass does nothing, idle box or not.
    project(busy=False)
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    assert len(box.log()) == lines, box.log()
    assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == [], said
    assert execs == [] and exits == []

    # The next pass, the box idle, switches with no second proof. Every `uv tool install` exits 1: no installed doctor runs,
    # the put-back on the v0.1.0 tree fails too, and the loop ends with os._exit(1) once the result is logged.
    stand.fail("tool", "install")
    age()
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    switch, back = tool_installs(calls)
    installs_tree(switch, "v0.2.0")
    put_back(back)
    assert proofs(calls) == [] and stand.doctor_runs()[runs:] == [], said
    assert "update: put back failed:" in said, said
    assert exits == [(1, "not-yet")], exits
    assert execs == []
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "not-yet"
    kept()
    (stand.folder / "fails").unlink()
    exits.clear()

    # An installed doctor that cannot start puts back the same way; the loop goes on and v0.2.0 is not yet.
    stand.doctor("dead")
    age()
    calls, lines = len(stand.uv_calls()), len(box.log())
    said = tick()
    switch, back = tool_installs(calls)
    installs_tree(switch, "v0.2.0")
    put_back(back)
    assert proofs(calls) == [], stand.uv_calls()[calls:]
    assert "update: v0.2.0 not yet:" in said, said
    assert exits == [] and execs == []
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "not-yet"
    kept()

    # A red installed doctor puts back the same way and rejects v0.2.0.
    stand.doctor("red")
    age()
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    switch, back = tool_installs(calls)
    installs_tree(switch, "v0.2.0")
    put_back(back)
    assert installed_doctors(runs) == [[str(installed), "doctor"]], stand.doctor_runs()[
        runs:
    ]
    assert f"update: v0.2.0 rejected: {RED_LINE}" in said, said
    assert "v0.2.0" in box.rejected(), box.rejected()
    assert exits == [] and execs == []
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "rejected"

    # It is never proved or switched again.
    stand.doctor("green")
    age()
    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
    said = tick()
    assert tool_installs(calls) == [] and proofs(calls) == [], stand.uv_calls()[calls:]
    assert stand.doctor_runs()[runs:] == [] and execs == [] and exits == [], said
    assert box.log()[-1]["result"] == "none", box.log()

    # Spec 367: in a fresh state folder the loop owes v0.2.0 a proof. Its tick proves nothing in the loop's own process (no
    # uv call, no doctor run, no log line) but starts `rudnik update`, the rudnik first on PATH, and goes on.
    box.state = box.tmp / "fresh-state"
    box.updates = box.state / "update"
    # Relative, read against the test's cwd: the child, started in <state>/update, is given it absolute.
    box.env["RUDNIK_STATE"] = "fresh-state"
    monkeypatch.chdir(box.tmp)
    box.state.mkdir()
    project(busy=False)
    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
    said = tick()
    assert "update: v0.2.0 is proved by a child" in said, said
    assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == [], said
    assert box.log() == [] and execs == [] and exits == [], said
    deadline = time.monotonic() + 30
    # The stand-in's shell makes the file before it writes its line.
    while time.monotonic() < deadline:
        if decoy_runs.exists() and decoy_runs.read_text().endswith("\n"):
            break
        time.sleep(0.05)
    child = [line.split()[1:] for line in decoy_runs.read_text().splitlines()]
    assert child == [["update", str(box.state.resolve())]], child
    # That child's pass (here `rudnik update` by hand) proves it; the loop's next tick, with no hour between, switches with
    # a green installed doctor: the switch logged, then os.execv of <UV_TOOL_BIN_DIR>/rudnik with the same arguments.
    code, said = box.update(capsys)
    assert code == 0, said
    assert PROVED.format(tag="v0.2.0") in said, said
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    (switch,) = tool_installs(calls)
    installs_tree(switch, "v0.2.0")
    assert proofs(calls) == [], stand.uv_calls()[calls:]
    assert installed_doctors(runs) == [[str(installed), "doctor"]], stand.doctor_runs()[
        runs:
    ]
    assert "-> v0.2.0" in said, said
    assert len(execs) == 1, execs
    path, args, logged = execs[0]
    assert Path(path) == installed, execs
    assert args[1:] == ["run"], execs
    assert logged == "switched", execs
    assert exits == []
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "switched"
    assert len(decoy_runs.read_text(encoding="utf-8").splitlines()) == 1
    assert not any(
        box.checkout / EXTRA in mentioned(call) for call in stand.uv_calls()
    ), stand.uv_calls()

    # The kit's own release: CHANGELOG.md has one section for the version pyproject.toml says, and tools/privacy.py passes it.
    notes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    with open(ROOT / "pyproject.toml", "rb") as pyproject:
        version = tomllib.load(pyproject)["project"]["version"]
    heading = rf"^## {re.escape(version)}(\s|$)"
    assert len(re.findall(heading, notes, re.MULTILINE)) == 1, (version, notes)
    privacy = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "privacy.py"), "CHANGELOG.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert privacy.returncode == 0, privacy.stdout + privacy.stderr


FAMILIES = """## 0.5.0 — 12 Dec 2026

- A project names the only model families its code may reach: `families = ["anthropic", "local"]` in `.rudnik.toml` keeps
  every build, review and plan call of that project on seats of those families, and a list that leaves one family holds
  the project and says so. Unset, nothing changes.
- A build round is told its clock: each prompt says the minutes the round is cut at, so a builder commits before the cut.
- `rudnik retry` says what it did: retried on this box, or written on the spec's line for the box that holds it.
- A spec that names several specs on one `## Depends on` line, with commas between, waits for each of them; before, it
  waited for ever or was taken early.
- A fault spec the kit writes asks for an existing walk to go on, a new test only where none reaches the fault.
- The release's private list hits whole words only, so a short entry no longer refuses a harmless longer word.
- docs/design/people.md says what a later version must do for several people on one fleet. It is a design; none of it is built.
"""

UBUNTU = """## 0.4.4 — 11 Dec 2026

- The lock counts only the tests its writer wrote: a spec that names a test file main already holds tests in is locked, where
  the file's own tests were counted against the two a spec may have and proved red with them.
- The README's **A company box** gives Ubuntu's line beside Arch's for a model server, the reviewer's build tools and an
  emulator's libraries.
"""

VERIFIER = """## 0.4.3 — 10 Dec 2026

- A local model's finding that its verifier does not confirm no longer stops the feature: the verifier is told the answer for
  no finding, where a small model answered `{}` and the review counted as none.
"""

COMPANY = """## 0.4.2 — 10 Dec 2026

- A box with no project yet still takes releases: the loop runs the update pass before the first `rudnik add`.
- `rudnik seat add` writes only the seat, so a box with a second seat still gets the role ranks a later release ships.
- The README's **A company box** says in order what a box on a company network needs, from the token to the board.
- `rudnik status` says when main is red and the newest green gate carried it.
- A push made by hand to main is judged as a feature's is.
- A power loss no longer leaves an empty git file in the kit's clones.
"""

FIXES = """## 0.4.1 — 2 Dec 2026

- A box proves the next release: the tree names no word its own privacy test refuses, so `rudnik update` no longer
  rejects every release cut after 0.4.0, and a box on 0.4.0 takes this one through `rudnik update`.
- `rudnik init` counts a local model's memory out of the build limits, so builds and the gate fit beside the model on a
  32 GB box.
- A seat turned off with `use = false` leaves its CLI to the other seats that run through it.
"""

NETWORK = """## 0.4.0 — 2 Dec 2026

- The board serves https on a company network behind a login: `[board] listen` adds an https listener beside the
  loopback one, with the company's cert (`[board] cert` and `key`) or a leaf the kit makes and renews from the company's
  CA (`[board] ca_cert` and `ca_key`). A phone logs in once with the code `rudnik board --pair` prints, `rudnik board
  --forget` logs every phone out, and `rudnik doctor` checks the listener's cert. The README's board row gives three ways in.
- Cursor's CLI is two seats of two families on one Cursor key, `cursor-claude` and `cursor-gpt`.
- `tools/release.py --if-new` releases the version main names only when it has no tag, so a timer can release on its own.
"""

MINOR = """## 0.3.0 — 2 Dec 2026

- Seats are read before they are tried: a Claude seat from its rate-limit headers first, a Codex seat is held until it is
  read, Kimi is the Kimi Code plan, a seat read as spent is paused until its window resets, one is tried only with its
  reserve left, and a 429 holds its seat until its Retry-After; `rudnik doctor` pauses a spent seat and passes its line.
- Every analyser runs in a sandbox, none over the branch's tree on the host, its pinned downloads too; new are actionlint,
  hadolint, biome, sqlfluff, squawk and trivy, notes on import cycles, dead code and complexity, a block on a live secret and
  a note on copied code; semgrep's registry rules are gone.
- Releases: a release is proved only when its own tests pass in the sandbox, a switched kit whose loop faults within the
  hour is put back, `rudnik update --back` puts the last release back by hand, `rudnik update --again <tag>` takes a tag out
  of rejected, a release whose doctor misses only seats waits rather than being rejected, and each kit it installs restarts
  a running board.
- The board answers the names `[board] names` lists, serves a service worker and keeps a phone's push subscription;
  `rudnik answer` answers the planner's question and `rudnik health` says whether each box is fit to build.
- Each alert also reaches the phone by standard Web Push: the board page's **phone alerts** button subscribes, the kit
  makes its VAPID key on first need, and ntfy still goes alongside; the board plug-in installs `cryptography` for it.
- A kit stop becomes a fault spec the fleet can take, one for each known fault, and a full box still takes one.
- Upkeep: the daily tidy takes dead mount links, the kit's day-old temporary trees and the night's and analysers' temps, and
  shows what it cannot remove; the tools that update themselves are upgraded once a day; `rudnik service` keeps the local
  seat's ollama running; `./install.sh --join` turns lingering on before it installs the service.
- Fixes: a cut waits on an open spec's file only when it needs that spec; a hand-written spec's bare file lines keep two
  builds apart; a local reviewer's finding blocks only when its verifier confirms it; `just check` sizes its workers by the
  cgroup's CPU limit; a push refuses an open rebase, and a landing removes a read-only cache; the default image has ps.
"""

NEXT = """## 0.2.2 — 27 Nov 2026

- `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
- The README says what `rudnik add` and `rudnik push` push to your `main`, that only the `plugins/analysers` plug-in runs the
  analysers, and how to get them on Ubuntu and Fedora as well as Arch; Developing names Ubuntu's `python3-venv`.
- The suite passes on a host with SELinux on, such as a stock Fedora.
- The ready bar's last step goes public by the release repository, which ships the tree whole.
"""

PATCH = """## 0.2.1 — 25 Nov 2026

- Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
  fetches, pushes and ref updates there now wait for the clone's lock.
- A release is proved by the gate's own landing of its commit (`Land <spec>`), not by a GitHub check run.
"""

RELEASE = """## 0.2.0 — 23 Nov 2026

- A second family without a second subscription: a model server on your own machine (ollama, llama.cpp, vLLM) is a seat and
  family of its own, `local`, that reviews; `rudnik init` finds an ollama, `rudnik doctor` proves it. Gemini CLI is a seat too.
- A word to the loop: `rudnik note` tells a building feature something, `rudnik reject` sends a landing back with a note,
  `rudnik withdraw` drops a spec nobody wants, `rudnik hold` stops a project taking new work, `rudnik pause` does it for one box,
  and `rudnik remove` takes a project off a box.
- The loop mends its own stops: a third red or findings round, and a build that made no commit, go to the planner once; the last
  round's leftover findings land as a spec of their own; a spec stopped three times is split; a broken npm cache is rebuilt.
- Fewer wasted rounds: another family reads each spec before its build (`[review] spec = false` turns it off); opt-in, a third
  family confirms a blocking finding (`[review] confirm`) and judges a red the reruns leave (`[review] red`); the lock plug-in
  hears a builder's dispute of a locked test once.
- Sessions: `rudnik add` also installs a `rudnik-plan` skill that turns an idea into PLAN.md lines, and `rudnik push` takes a
  hand-written commit through the gate to `main`.
- The board page acts from a phone: answer the planner, note, withdraw, reject, retry, stop and hold; it installs as a web app,
  says which box is unfit, lists the `**you:**` boxes to judge with their screenshots, and shows each feature's ledger.
- The gate fits the project: a Node project runs the Node its package.json or .nvmrc asks for; gitleaks and osv-scanner block a
  secret or a vulnerable package the branch added; doctor names only the analysers a project needs; opt-in, a gate runs the units
  a branch's files reach first (`[workers] reach`), and a spec that names a bench gets it measured (`plugins/bench`).
- Many boxes: one box tries a new release first and the others follow its card; a kit that cannot start is put back; each card
  carries its tools' versions; `plugins/settings` keeps `~/.claude` the same on each box; a Mac runs `rudnik service` as launchd
  agents, and a WSL box without systemd is told the switch.
- Fixes: a call's proxy on podman 5.8 and newer, the README's pmd and uninstall, the lock on a project whose check runs no named
  file alone, and many smaller ones.
"""

FIRST = """## 0.1.0 — 20 Nov 2026

- The loop: a plan cut into specs, each built in a sandbox, gated with `just check`, reviewed by another model family and landed.
- The seats: the work runs on the model seats a developer already has, on the hardware `rudnik doctor` detects.
- The plug-ins in `plugins/`: alerts, analysers, board, gpu, lock, night, update and workers, each a package of its own.
- `rudnik update`: proves the newest release tag on origin beside the running kit, switches to it when the box is idle and puts
  the running release back when the new one fails.
"""


def test_the_kit_says_0_2_0_and_update_prints_its_changelog_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 293: the kit's pyproject.toml says 0.2.0, CHANGELOG.md opens on its section above 0.1.0's unchanged one, the
    update plug-in installed as `uv tool install --with plugins/update` would reads the nine bullets' lines for v0.2.0, and
    tools/privacy.py passes CHANGELOG.md. Spec 295: the kit says 0.2.1, whose section opens CHANGELOG.md above 0.2.0's unchanged one.
    Spec 304: the kit says 0.2.2, whose section opens CHANGELOG.md above 0.2.1's unchanged one. Spec 364: the kit says 0.3.0,
    whose section opens CHANGELOG.md above 0.2.2's unchanged one. Spec 375: the kit says 0.4.0, whose section opens
    CHANGELOG.md above 0.3.0's unchanged one. Spec 379: the kit says 0.4.1, whose section opens CHANGELOG.md above 0.4.0's
    unchanged one. Spec 387: the kit says 0.4.2, whose section opens CHANGELOG.md above 0.4.1's
    unchanged one. Spec 390: the kit says 0.4.3, whose section opens CHANGELOG.md above 0.4.2's
    unchanged one. Spec 393: the kit says 0.4.4, whose section opens CHANGELOG.md above 0.4.3's
    unchanged one. Spec 401: the kit says 0.5.0, whose section opens CHANGELOG.md above 0.4.4's unchanged one."""
    version = subprocess.run(
        [
            sys.executable,
            "-c",
            "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=True,
    ).stdout
    assert version == "0.5.0\n", version

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog.splitlines()[2] == "## 0.5.0 — 12 Dec 2026", changelog
    assert (
        changelog
        == f"# Changelog\n\n{FAMILIES}\n{UBUNTU}\n{VERIFIER}\n{COMPANY}\n{FIXES}\n{NETWORK}\n{MINOR}\n{NEXT}\n{PATCH}\n{RELEASE}\n{FIRST}"
    ), changelog

    update = importlib.import_module(kit.plugin("update", tmp_path, monkeypatch))
    monkeypatch.chdir(ROOT)
    families = [line for line in FAMILIES.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.5.0") == families
    ubuntu = [line for line in UBUNTU.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.4.4") == ubuntu
    network = [line for line in NETWORK.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.4.0") == network
    minor = [line for line in MINOR.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.3.0") == minor
    nexts = [line for line in NEXT.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.2.2") == nexts
    patch = [line for line in PATCH.splitlines()[1:] if line.strip()]
    assert update._notes(Path("."), "v0.2.1") == patch
    notes: list[str] = update._notes(Path("."), "v0.2.0")
    bullets = [line for line in RELEASE.splitlines()[1:] if line.strip()]
    assert notes == bullets, notes
    assert len([line for line in notes if line.startswith("- ")]) == 9, notes
    assert notes[0].startswith("- A second family without a second subscription"), notes
    assert update._notes(Path("."), "v0.1.0") == [
        line for line in FIRST.splitlines()[1:] if line.strip()
    ]

    privacy = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "privacy.py"), "CHANGELOG.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )
    assert privacy.returncode == 0, privacy.stdout + privacy.stderr
