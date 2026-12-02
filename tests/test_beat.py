"""A second box joins, and a silent one loses its claims (spec 033): two homes of the test kit share one remote and
tick it as boxes `a` and `b`, each `rudnik run --once` a new process, with no sandbox, a fake `claude` that builds
and a fake `codex` that reviews clean.

A box's name is its short hostname, and both homes run on this one machine; so each home's `rudnik` (the tick and
every step child the loop starts by that name) answers `socket.gethostname()` with its own box name before the
package is imported. Nothing else is told which box it is."""

import contextlib
import json
import os
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    CLAUDE,
    CLEAN,
    CODEX,
    JUSTFILE,
    MARK,
    SLEEP_SECONDS,
    _end_ours,
    _git,
    _ours,
    _script,
    _spec,
    _until,
    _vendor,
)
from test_steps import VENDOR_PREFIXES  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import conf, feature, loop, order, stops
from rudnik.ticks import beat

FIRST = "001-the-first-feature"
SECOND = "002-the-second-feature"
THIRD = "003-a-box-that-never-beat"
FOURTH = "004-a-claim-the-stale-beat-does-not-name"
NEVER_BEAT = "c"
NEVER_BEAT_CLAIM = "c0ffee03"
UNNAMED_CLAIM = "a0ffee04"
BEAT = "refs/rudnik/beat/"
STALE_SECONDS = 600
TICK_SECONDS = 45
LAND_SECONDS = 40

# The installed `rudnik` of one home: this box's name as its hostname, then the CLI.
RUDNIK = """#!/bin/sh
exec {python} -c 'import socket, sys
socket.gethostname = lambda: "{box}"
from rudnik import cli
sys.exit(cli.main(sys.argv[1:]))' "$@"
"""


class _Home:
    """One box: a kit home under tmp/<box> with its fakes, the shared remote added, slots 1 and no sandbox."""

    def __init__(
        self, tmp: Path, box: str, remote: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.box: str = box
        self.tmp: Path = (tmp / box).resolve()
        self.monkeypatch: pytest.MonkeyPatch = monkeypatch
        env = {
            name: value
            for name, value in kit.home(self.tmp).items()
            if not name.startswith(VENDOR_PREFIXES)
        }
        python_path = os.pathsep.join(
            filter(None, [str(ROOT), os.environ.get("PYTHONPATH")])
        )
        self.env: dict[str, str] = {
            **env,
            "CLAUDE_CODE_OAUTH_TOKEN": "kit-claude-token",
            "PYTHONPATH": python_path,
            MARK: str(tmp.resolve()),
        }
        codex_login = self.tmp / "home" / ".codex" / "auth.json"
        codex_login.parent.mkdir(parents=True, exist_ok=True)
        _ = codex_login.write_text(
            '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
            encoding="utf-8",
        )
        control = self.tmp / "control"
        control.mkdir()
        calls = self.tmp / "model-calls"
        calls.touch()
        quoted = {
            "calls": shlex.quote(str(calls)),
            "control": shlex.quote(str(control)),
        }
        bin_dir = self.tmp / "bin"
        claude, codex = bin_dir / "claude", bin_dir / "codex"
        _script(claude, CLAUDE.format(sleep=SLEEP_SECONDS, **quoted))
        _script(codex, CODEX.format(clean=shlex.quote(CLEAN), **quoted))
        self.rudnik: Path = bin_dir / "rudnik"
        _script(self.rudnik, RUDNIK.format(python=shlex.quote(sys.executable), box=box))
        self.logs: Path = self.tmp / "tick-logs"
        self.logs.mkdir()
        self.ticks: int = 0

        done = self.run("add", str(remote), "--yes")
        assert done.returncode == 0, done.stdout + done.stderr
        self.name: str = remote.name.removesuffix(".git")
        with self.use():
            named: conf.Table = {}
            for vendor, fake in (("claude", claude), ("codex", codex)):
                words = _vendor(vendor, "command")
                assert isinstance(words, list), words
                named[vendor] = {
                    "command": [str(fake), *[str(word) for word in words[1:]]]
                }  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
            config: conf.Table = {
                "sandbox": "none",
                "limits": {"slots": 1},
                "vendors": named,
            }
            conf.write_atomic(conf.mine_path(), conf.dump(config))

    @contextlib.contextmanager
    def use(self) -> Iterator[None]:
        """This home as the test process's environment, for what the test reads of it here."""
        with self.monkeypatch.context() as patch:
            for name in list(os.environ):
                if name.startswith(("GIT_", "XDG_", "RUDNIK_", *VENDOR_PREFIXES)):
                    patch.delenv(name)
            for name, value in self.env.items():
                patch.setenv(name, value)
            yield

    def run(
        self, *args: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """This home's `rudnik <args>`, a new process."""
        return subprocess.run(
            [str(self.rudnik), *args],
            env=self.env,
            cwd=cwd or self.tmp,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TICK_SECONDS,
            start_new_session=True,
            check=False,
        )

    def tick(self) -> str:
        """One `rudnik run --once` of this box; its stderr."""
        self.ticks += 1
        err = self.logs / f"{self.ticks}.err"
        with err.open("wb") as err_file:
            done = subprocess.run(
                [str(self.rudnik), "run", "--once"],
                env=self.env,
                cwd=self.tmp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_file,
                timeout=TICK_SECONDS,
                start_new_session=True,
                check=False,
            )
        said = err.read_text(encoding="utf-8", errors="replace")
        assert done.returncode == 0, (self.box, self.ticks, done.returncode, said)
        return said

    def state(self) -> Path:
        return Path(self.env["RUDNIK_STATE"])

    def feature(self, spec: str) -> feature.Feature:
        with self.use():
            return feature.Feature(self.name, spec)

    def records(self, kind: str) -> list[dict[str, object]]:
        with self.use():
            return [r for r in feature.records(self.name) if r["kind"] == kind]


class _World:
    """The one remote both boxes tick, and the user's hand on it."""

    def __init__(self, tmp: Path) -> None:
        self.tmp: Path = tmp.resolve()
        files = {
            "justfile": JUSTFILE,
            ".rudnik.toml": 'check = "true"\n',
            f"specs/{FIRST}.md": _spec("The first feature", ["first.txt"]),
            f"specs/{SECOND}.md": _spec("The second feature", ["second.txt"]),
            order.ORDER: (
                "next 5\n"
                f"{FIRST} ready\n"
                f"{SECOND} ready\n"
                f"{THIRD} {NEVER_BEAT} building {NEVER_BEAT_CLAIM}\n"
                f"{FOURTH} a building {UNNAMED_CLAIM}\n"
            ),
        }
        self.remote: Path = Path(kit.remote(self.tmp, files))
        self.env: dict[str, str] = kit.home(self.tmp / "user")
        self.clones: int = 0

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "--git-dir", str(self.remote), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, (args, done.stdout, done.stderr)
        return done.stdout.strip()

    def line(self, spec: str) -> list[str] | None:
        return order.Order(self.git("show", f"main:{order.ORDER}")).specs().get(spec)

    def main(self) -> str:
        return self.git("rev-parse", "refs/heads/main")

    def refs(self) -> dict[str, str]:
        """Every ref the remote holds, to its commit."""
        listed = self.git("for-each-ref", "--format=%(refname) %(objectname)")
        return dict(line.split(" ", 1) for line in listed.splitlines())  # pyright: ignore[reportReturnType]

    def beats(self) -> dict[str, str]:
        return {ref: sha for ref, sha in self.refs().items() if ref.startswith(BEAT)}

    def message(self, ref: str) -> dict[str, object]:
        loaded: object = json.loads(self.git("log", "-1", "--format=%B", ref))  # pyright: ignore[reportAny]
        assert isinstance(loaded, dict), loaded
        return {str(k): v for k, v in loaded.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]

    def set_line(self, spec: str, words: list[str]) -> None:
        """The user changes spec's order line on main from a clone of their own."""
        self.clones += 1
        clone = kit.clone(
            self.remote, self.tmp / "user" / f"clone-{self.clones}", self.env
        )
        path = clone / order.ORDER
        lines = path.read_text(encoding="utf-8").split("\n")
        lines = [
            " ".join([spec, *words]) if each.split(" ")[0] == spec else each
            for each in lines
        ]
        _ = path.write_text("\n".join(lines), encoding="utf-8")
        for args in (
            ("commit", "-q", "-am", f"the user moves {spec}"),
            ("push", "-q", "origin", "HEAD:main"),
        ):
            done = subprocess.run(
                ["git", "-C", str(clone), *args],
                env=self.env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert done.returncode == 0, (args, done.stderr)


def _claim(world: _World, spec: str, box: str, *count: str) -> str:
    """The claim of box's building line for spec, the line carrying count after the claim (spec 187)."""
    words = world.line(spec)
    assert words is not None and len(words) == 3 + len(count), words
    assert words[:2] == [box, "building"] and words[3:] == list(count), words
    return words[2]


def _home_id(home: _Home, beats: dict[str, str]) -> str:
    """The id in home's one beat ref, which a small file of home's state folder holds."""
    mine = [ref for ref in beats if ref.startswith(f"{BEAT}{home.box}-")]
    assert len(mine) == 1, (home.box, sorted(beats))
    made = mine[0].removeprefix(f"{BEAT}{home.box}-")
    assert made, mine
    kept = [
        path
        for path in (*home.state().iterdir(), *home.state().glob("*/*"))
        if path.is_file()
        and path.stat().st_size < 4096
        and made in path.read_text(encoding="utf-8", errors="replace")
    ]
    assert kept, (home.box, made, sorted(p.name for p in home.state().iterdir()))
    return made


def _two_boxes_and_a_silent_one(
    tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[_World, _Home, _Home, str, str]:
    """Spec 033's first walk, to b's tick that frees a's claim: the world, a, b, a's claim and b's claim."""
    world = _World(tmp)
    a = _Home(world.tmp, "a", world.remote, monkeypatch)
    b = _Home(world.tmp, "b", world.remote, monkeypatch)
    started = time.time()

    # One tick each: a takes the first ready spec and b the other, each under a claim of its own.
    _ = a.tick()
    _ = b.tick()
    a_claim = _claim(world, FIRST, "a")
    b_claim = _claim(world, SECOND, "b")
    assert a_claim != b_claim

    # One beat ref for each home, `<box>-<id>` with the id its state folder keeps; each message names its box and claim.
    beats = world.beats()
    assert len(beats) == 2, sorted(beats)
    a_id, b_id = _home_id(a, beats), _home_id(b, beats)
    assert a_id != b_id
    for box, made, claim in (("a", a_id, a_claim), ("b", b_id, b_claim)):
        said = world.message(f"{BEAT}{box}-{made}")
        assert said.get("box") == box and said.get("id") == made, said
        assert said.get("claims") == [claim], said
        at = said.get("at")
        assert isinstance(at, (int, float)) and started - 5 <= at <= time.time() + 5, (
            said
        )

    # A second tick within a minute, the claims the same: no new beat.
    _ = a.tick()
    _ = b.tick()
    assert time.time() - started < 60
    assert world.beats() == beats

    # a goes silent: its beat rewritten to ten minutes ago, and a ticks no more.
    a_ref = f"{BEAT}a-{a_id}"
    old = world.message(a_ref) | {"at": int(time.time()) - STALE_SECONDS}
    stale = world.git("commit-tree", f"{beats[a_ref]}^{{tree}}", "-m", json.dumps(old))
    _ = world.git("update-ref", a_ref, stale)

    # b's next tick frees a's claim, the one a's stale beat names, and nothing else; spec 187: the line counts the free.
    _ = b.tick()
    assert world.line(FIRST) == ["ready", "freed", "1"]
    assert world.line(SECOND) == ["b", "building", b_claim]
    assert world.line(THIRD) == [NEVER_BEAT, "building", NEVER_BEAT_CLAIM]
    assert world.line(FOURTH) == ["a", "building", UNNAMED_CLAIM]
    freed = b.records("freed")
    assert [(r["spec"], r.get("claim")) for r in freed] == [(FIRST, a_claim)], freed
    assert a.records("freed") == []
    return world, a, b, a_claim, b_claim


def test_a_second_box_takes_its_own_spec_and_frees_a_silent_boxs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        world, _, b, a_claim, b_claim = _two_boxes_and_a_silent_one(
            tmp_path, monkeypatch
        )

        # Spec 187: a take of a freed line keeps its count. The user withdraws b's spec, and b's next tick takes FIRST.
        world.set_line(SECOND, ["withdrawn"])
        _ = b.tick()
        new_claim = _claim(world, FIRST, "b", "freed", "1")
        assert new_claim not in (a_claim, b_claim)

        # A line freed once is held by silent a again, and the never-beat line was freed twice: b's next tick frees
        # the first to `ready freed 2` and stops the other at its third free, on the dead box's name.
        world.set_line(SECOND, ["a", "building", a_claim, "freed", "1"])
        world.set_line(THIRD, [NEVER_BEAT, "building", NEVER_BEAT_CLAIM, "freed", "2"])

        # Spec 173: the owner retries the claim a's beats never named; b first saw both unnamed claims five minutes
        # ago, its unnamed.json aged the way a's beat was, and b's next tick frees them both.
        world.set_line(FOURTH, ["a", "retry", UNNAMED_CLAIM, "again"])
        unnamed = b.state() / b.name / "unnamed.json"
        seen: object = json.loads(unnamed.read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
        assert isinstance(seen, dict), seen
        assert set(seen) == {NEVER_BEAT_CLAIM, UNNAMED_CLAIM}, seen  # pyright: ignore[reportUnknownArgumentType]
        aged = {claim: time.time() - STALE_SECONDS for claim in seen}  # pyright: ignore[reportUnknownVariableType]
        _ = unnamed.write_text(json.dumps(aged), encoding="utf-8")
        _ = b.tick()
        assert world.line(SECOND) == ["ready", "freed", "2"]
        stopped = [NEVER_BEAT, "stopped", NEVER_BEAT_CLAIM, "freed", "3"]
        assert world.line(THIRD) == stopped
        assert world.line(FOURTH) == ["ready", "freed", "1"]
        assert (world.line(FIRST) or [""])[0] in ("b", "landed"), world.line(FIRST)
        freed = [(r["spec"], r.get("claim")) for r in b.records("freed")]
        assert freed[:1] == [(FIRST, a_claim)], freed
        assert sorted(freed[1:]) == [
            (SECOND, a_claim),
            (THIRD, NEVER_BEAT_CLAIM),
            (FOURTH, UNNAMED_CLAIM),
        ], freed

        # Spec 198: b sleeps. The user hands SECOND back to silent a and FOURTH to a claim no beat names; a's beat,
        # b's last-tick and b's sighting are ten minutes old, and b's remote is a missing path: b's tick refuses.
        world.set_line(SECOND, ["a", "building", a_claim, "freed", "1"])
        world.set_line(FOURTH, ["a", "building", UNNAMED_CLAIM, "freed", "1"])
        a_ref = next(ref for ref in world.beats() if ref.startswith(f"{BEAT}a-"))
        old = world.message(a_ref) | {"at": int(time.time()) - STALE_SECONDS}
        stale = world.git("commit-tree", f"{a_ref}^{{tree}}", "-m", json.dumps(old))
        _ = world.git("update-ref", a_ref, stale)
        last = b.state() / b.name / "last-tick"
        _ = last.write_text(f"{time.time() - STALE_SECONDS}\n", encoding="utf-8")
        _ = unnamed.write_text(
            json.dumps({UNNAMED_CLAIM: time.time() - STALE_SECONDS}), encoding="utf-8"
        )
        clone = str(b.state() / b.name / "main")
        url = _git("-C", clone, "remote", "get-url", "origin")
        _ = _git("-C", clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
        slept = (last.read_text(encoding="utf-8"), unnamed.read_text(encoding="utf-8"))
        assert "tick beat: git " in b.tick()
        assert (
            last.read_text(encoding="utf-8"),
            unnamed.read_text(encoding="utf-8"),
        ) == slept

        # Back on the network, b's first tick that reaches the remote frees nothing; its sightings and last-tick read now.
        _ = _git("-C", clone, "remote", "set-url", "origin", url)
        held = {SECOND: world.line(SECOND), FOURTH: world.line(FOURTH)}
        freed_before, woke = b.records("freed"), time.time()
        _ = b.tick()
        assert {SECOND: world.line(SECOND), FOURTH: world.line(FOURTH)} == held
        assert b.records("freed") == freed_before
        sightings: object = json.loads(unnamed.read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
        assert isinstance(sightings, dict) and UNNAMED_CLAIM in sightings, sightings
        for at in [*sightings.values(), float(last.read_text(encoding="utf-8"))]:  # pyright: ignore[reportUnknownVariableType]
            assert isinstance(at, (int, float)) and woke - 1 <= at <= time.time() + 1, (
                at
            )

        # The tick after that judges as before: a's stale beat frees SECOND, and FOURTH's new sighting is seconds old.
        _ = b.tick()
        assert world.line(SECOND) == ["ready", "freed", "2"]
        assert world.line(FOURTH) == held[FOURTH]
        woken = b.records("freed")[len(freed_before) :]
        assert [(r["spec"], r.get("claim")) for r in woken] == [(SECOND, a_claim)], (
            woken
        )
    finally:
        _end_ours(tmp_path.resolve())


def test_a_first_sighting_that_is_not_a_finite_time_reads_as_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        world, _, b, _, _ = _two_boxes_and_a_silent_one(tmp_path, monkeypatch)

        # A NaN or infinite sighting in unnamed.json is bad JSON: b's tick sets it to now, so five minutes later it frees.
        unnamed = b.state() / b.name / "unnamed.json"
        bad = f'{{"{NEVER_BEAT_CLAIM}": NaN, "{UNNAMED_CLAIM}": Infinity}}'
        _ = unnamed.write_text(bad, encoding="utf-8")
        _ = b.tick()
        assert world.line(THIRD) == [NEVER_BEAT, "building", NEVER_BEAT_CLAIM]
        written = unnamed.read_text(encoding="utf-8")
        assert "NaN" not in written and "Infinity" not in written, written
        stale = time.time() - STALE_SECONDS
        aged = json.dumps({NEVER_BEAT_CLAIM: stale, UNNAMED_CLAIM: stale})
        _ = unnamed.write_text(aged, encoding="utf-8")
        _ = b.tick()
        assert world.line(THIRD) == ["ready", "freed", "1"]
        assert world.line(FOURTH) == ["ready", "freed", "1"]
    finally:
        _end_ours(tmp_path.resolve())


def test_a_tick_that_overlaps_the_first_after_sleep_frees_no_unnamed_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        world, _, b, _, _ = _two_boxes_and_a_silent_one(tmp_path, monkeypatch)

        # 204: b slept; its last-tick and both unnamed sightings are ten minutes old. Tick A, b's first back, pauses
        # right after it writes last-tick, and tick B of the same home runs whole in that gap, reading A's fresh one.
        last = b.state() / b.name / "last-tick"
        unnamed = b.state() / b.name / "unnamed.json"
        slept = time.time() - STALE_SECONDS
        _ = last.write_text(f"{slept}\n", encoding="utf-8")
        aged = {NEVER_BEAT_CLAIM: slept, UNNAMED_CLAIM: slept}
        _ = unnamed.write_text(json.dumps(aged), encoding="utf-8")
        held = {THIRD: world.line(THIRD), FOURTH: world.line(FOURTH)}
        freed_before, woke = b.records("freed"), time.time()

        write, locked = conf.write_atomic, conf.locked
        failed: list[BaseException] = []
        wrote: list[Path] = []
        tick_bs: list[threading.Thread] = []

        def tick_b() -> None:
            try:
                beat.tick(b.name)
            except BaseException as error:  # noqa: BLE001
                failed.append(error)

        def writing(path: Path, text: str) -> None:
            write(path, text)
            if (
                path.name == "last-tick"
                and threading.current_thread() is threading.main_thread()
            ):
                wrote.append(path)

        @contextlib.contextmanager
        def pausing(path: Path) -> Iterator[None]:
            with locked(path):
                yield
            if wrote and not tick_bs:
                tick_bs.append(threading.Thread(target=tick_b))
                tick_bs[0].start()
                # A tick B that waits on a lock tick A still holds runs once A is done.
                tick_bs[0].join(timeout=8)

        with b.use():
            monkeypatch.setattr(stops, "BOX", b.box)
            monkeypatch.setattr(conf, "write_atomic", writing)
            monkeypatch.setattr(conf, "locked", pausing)
            beat.tick(b.name)
            assert tick_bs, "tick A wrote no last-tick under a lock"
            tick_bs[0].join(timeout=TICK_SECONDS)
            monkeypatch.setattr(conf, "write_atomic", write)
            monkeypatch.setattr(conf, "locked", locked)
        assert not tick_bs[0].is_alive()
        assert failed == []

        # Neither tick frees an unnamed claim: each sighting starts again at now, and so does last-tick.
        assert {THIRD: world.line(THIRD), FOURTH: world.line(FOURTH)} == held
        assert b.records("freed") == freed_before
        sightings: object = json.loads(unnamed.read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
        assert isinstance(sightings, dict), sightings
        assert set(sightings) == {NEVER_BEAT_CLAIM, UNNAMED_CLAIM}, sightings  # pyright: ignore[reportUnknownArgumentType]
        for at in [*sightings.values(), float(last.read_text(encoding="utf-8"))]:  # pyright: ignore[reportUnknownVariableType]
            assert isinstance(at, (int, float)), at
            assert woke - 1 <= at <= time.time() + 1, at

        # Five minutes after the new sighting, b's tick frees both.
        stale = time.time() - STALE_SECONDS
        _ = unnamed.write_text(
            json.dumps({NEVER_BEAT_CLAIM: stale, UNNAMED_CLAIM: stale}),
            encoding="utf-8",
        )
        _ = b.tick()
        assert world.line(THIRD) == ["ready", "freed", "1"]
        assert world.line(FOURTH) == ["ready", "freed", "1"]
    finally:
        _end_ours(tmp_path.resolve())


def test_a_tick_of_another_process_in_that_gap_frees_no_unnamed_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        world, _, b, _, _ = _two_boxes_and_a_silent_one(tmp_path, monkeypatch)

        # 204: as above, but tick B is a whole `rudnik run --once` of b, run as soon as tick A lets go of last-tick.
        last = b.state() / b.name / "last-tick"
        unnamed = b.state() / b.name / "unnamed.json"
        slept = time.time() - STALE_SECONDS
        _ = last.write_text(f"{slept}\n", encoding="utf-8")
        _ = unnamed.write_text(
            json.dumps({NEVER_BEAT_CLAIM: slept, UNNAMED_CLAIM: slept}),
            encoding="utf-8",
        )
        held = {THIRD: world.line(THIRD), FOURTH: world.line(FOURTH)}
        freed_before, locked = b.records("freed"), conf.locked
        said: list[str] = []

        @contextlib.contextmanager
        def pausing(path: Path) -> Iterator[None]:
            with locked(path):
                yield
            if path.name == "last-tick" and not said:
                said.append(b.tick())

        with b.use():
            monkeypatch.setattr(stops, "BOX", b.box)
            monkeypatch.setattr(conf, "locked", pausing)
            beat.tick(b.name)
            monkeypatch.setattr(conf, "locked", locked)
        assert len(said) == 1

        assert {THIRD: world.line(THIRD), FOURTH: world.line(FOURTH)} == held
        assert b.records("freed") == freed_before
        # The sightings started again at now, not at the ten-minute-old time b slept with.
        now = time.time()
        assert json.loads(unnamed.read_text(encoding="utf-8")) == pytest.approx(
            {NEVER_BEAT_CLAIM: now, UNNAMED_CLAIM: now}, abs=TICK_SECONDS
        )
    finally:
        _end_ours(tmp_path.resolve())


def test_a_box_that_comes_back_cannot_write_over_the_new_holder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        _the_box_that_comes_back(tmp_path, monkeypatch)
    finally:
        _end_ours(tmp_path.resolve())


def _the_box_that_comes_back(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, a, b, a_claim, _ = _two_boxes_and_a_silent_one(tmp, monkeypatch)

    # b takes the freed spec under a new claim: the user withdraws b's other spec, and b's next tick takes it.
    world.set_line(SECOND, ["withdrawn"])
    taken_on = world.main()
    _ = b.tick()
    new_claim = _claim(world, FIRST, "b", "freed", "1")
    assert new_claim != a_claim
    held = b.feature(FIRST)
    assert held.status.get("base") == taken_on, held.status

    # a wakes with its feature green, reviewed and at landing: its build child of a's second tick has ended.
    mine = a.feature(FIRST)
    assert _until((mine.work / loop.RESULT).exists), mine.status
    head = _git("-C", str(mine.repo), "rev-parse", f"refs/heads/{FIRST}")
    assert head != mine.status.get("base"), "a's builder committed nothing"
    main_now = world.main()
    # As a's gate left it: the main it judged is the feature repo's main.
    _ = world.git(
        "push", "-q", "--force", str(mine.repo), f"{main_now}:refs/heads/main"
    )
    with a.use(), mine.hold() as status:
        authors = status.get("authors")
        status.update(
            step="landing",
            head=head,
            gated={"main": main_now, "verdict": "green", "head": head, "merge": head},
            reviewed={"head": head, "family": "openai", "model": "kit-reviewer"},
            authors=authors if isinstance(authors, list) and authors else ["anthropic"],
        )
        _ = status.pop("child", None)
    (mine.work / loop.RESULT).unlink()

    # Its landing child, run before any tick, answers lost and writes nothing in a's lost claim's name.
    done = a.run("step", a.name, FIRST, cwd=mine.folder)
    assert done.returncode == 0, done.stdout + done.stderr
    said = (mine.work / loop.RESULT).read_text(encoding="utf-8")
    assert said.split()[:1] == ["lost"], said
    subjects = world.git("log", "--format=%s", "main").splitlines()
    assert f"Land {FIRST}" not in subjects, subjects
    assert world.line(FIRST) == ["b", "building", new_claim, "freed", "1"]

    # a's next tick ends its child, removes its feature folder and pushes nothing.
    before = world.refs()
    _ = a.tick()
    assert not mine.folder.exists()
    assert _ours(tmp.resolve(), within=mine.folder) == []
    assert world.refs() == before
    assert world.line(FIRST) == ["b", "building", new_claim, "freed", "1"]

    # b builds the spec from main and lands it; nothing of a's branch is carried over.
    deadline = time.monotonic() + LAND_SECONDS
    while (world.line(FIRST) or [""])[0] != "landed" or held.folder.exists():
        assert time.monotonic() < deadline, (world.line(FIRST), b.ticks)
        _ = b.tick()
        time.sleep(0.2)
    lands = [r for r in b.records("landed") if r["spec"] == FIRST]
    assert [r.get("claim") for r in lands] == [new_claim], lands
    land = str(lands[0].get("commit"))
    assert world.git("log", "-1", "--format=%s", land) == f"Land {FIRST}"
    built = world.git("rev-parse", f"{land}^2")
    assert world.line(FIRST) == ["landed", built[:12]]
    _ = world.git("merge-base", "--is-ancestor", taken_on, built)
    assert world.git("show", "main:first.txt") == f"the {FIRST} feature"
    shown = subprocess.run(
        ["git", "--git-dir", str(world.remote), "cat-file", "-e", head],
        capture_output=True,
        check=False,
    )
    assert shown.returncode != 0, "a's branch reached the remote"


def test_a_line_held_by_a_box_named_ready_is_not_ready() -> None:
    """Spec 187: a ready line reads `ready` or `ready freed <n>`; a box named `ready` holds its line, the third free's
    stop included, and a reopened spec goes above the first ready line, a counted one too."""
    sha = "a" * 40
    lines = order.Order(
        "\n".join(
            [
                "001-a ready freed 1",
                "002-b ready stopped aaaaaaaa freed 3",
                "003-c ready building bbbbbbbb freed 1",
                f"004-d landed {sha}",
            ]
        )
    )
    for held in ("002-b", "003-c"):
        with pytest.raises(order.Taken, match=rf"^{held} is not ready: \[.ready., "):
            lines.take(held, "b", "cccccccc")
    lines.reopen("004-d", sha)
    lines.take("001-a", "b", "dddddddd")
    assert lines.text().split("\n") == [
        "004-d ready",
        "001-a b building dddddddd freed 1",
        "002-b ready stopped aaaaaaaa freed 3",
        "003-c ready building bbbbbbbb freed 1",
    ]
