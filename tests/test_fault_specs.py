"""A kit stop records a fault spec the fleet can take (spec 320).

The box is tests/test_loop.py's `_Box`; its features are taken as the loop takes one, by `take._take_one`, and
stopped as the loop stops one, by `stops.stop`."""

import functools
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
    BOX,
    JUSTFILE,
    _Box,
    _git,
)

from rudnik import conf, order, project, spec, stops, take
from rudnik.feature import Feature

FEATURES = ("001-a-first-feature", "002-a-second-feature", "003-a-third-feature")
WHY = "the sandbox left {n} files in /tmp/rudnik-mounts-1000/{spec}/deps/npm-cache after {s} s"
SIGNATURE = "building:the sandbox left files in deps/npm-cache after s"


def test_a_kit_stop_becomes_one_ready_fault_spec_and_its_shape_again_adds_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        order.ORDER: "next 4\n" + "".join(f"{s} ready\n" for s in FEATURES),
        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in FEATURES},
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    for each in FEATURES:
        take._take_one(box.name, each, "origin/main", BOX)  # pyright: ignore[reportPrivateUsage]

    def faults() -> dict[str, list[str]]:
        text = _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}")
        return {s: w for s, w in order.Order(text).specs().items() if "-fault-" in s}

    # No `[faults] project`: the kit stop stands as before, and no spec is cut.
    first = FEATURES[0]
    stops.stop(Feature(box.name, first), "kit", WHY.format(n=3, spec=first, s=12))
    assert (box.line(first) or [])[1:2] == ["stopped"], box.line(first)
    assert faults() == {}

    # The project named, the stop's ledger append fails: the stop raises and stands, and no spec is cut yet.
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    mine["faults"] = {"project": box.name}
    conf.write_atomic(conf.mine_path(), conf.dump(mine))
    second = FEATURES[1]
    with monkeypatch.context() as broken:

        def full(*_: object) -> None:
            raise OSError("no space left on the ledger")

        broken.setattr(stops, "_log_stop", full)
        with pytest.raises(OSError):
            stops.stop(
                Feature(box.name, second), "kit", WHY.format(n=7, spec=second, s=40)
            )
    assert (box.line(second) or [])[1:2] == ["stopped"], box.line(second)
    assert faults() == {}

    # The next tick finishes the stop as the loop does, by `stops.unfinished`: its record is written, and its fault is
    # one ready spec on main, its Fault: line the stop's signature.
    project.fetch(box.name)
    held = order.read(project.main(box.name)).held(second)
    assert held is not None, second
    f = Feature(box.name, second)
    stops.unfinished(f, held, f.status.get("stopped"), set())
    cut = "004-fault-building-the-sandbox-left-files-in-deps-npm-cache"
    assert faults() == {cut: ["ready"]}, faults()
    project.fetch(box.name)
    read = functools.cache(functools.partial(project.show, box.name))
    text = read(f"specs/{cut}.md") or ""
    assert text.startswith(f"# 004 — fault: {SIGNATURE}\n"), text
    assert f"\nFault: {SIGNATURE}\n" in text and "after 40 s" in text, text
    assert spec.files(text) == [] and spec.depends(text) == [], text
    # Its box asks an existing walk to go on, a new test only where none reaches the fault (spec 398).
    acceptance = text.partition("\n## Acceptance\n")[2].partition("\n## ")[0]
    assert "an existing walk goes on to reproduce the fault" in acceptance, text
    assert "a new test reproduces" not in text, text
    assert take._free(cut, order.read(project.main(box.name)), read)  # pyright: ignore[reportPrivateUsage]

    # The same shape of fault on another feature, other numbers, a decimal among them: its spec stands open, and none
    # is added.
    third = FEATURES[2]
    stops.stop(Feature(box.name, third), "kit", WHY.format(n=2, spec=third, s=9.5))
    assert (box.line(third) or [])[1:2] == ["stopped"], box.line(third)
    assert faults() == {cut: ["ready"]}, faults()


FAULT = (
    "building:the npm cache in tmp/cache held a lock that no later step of the build could take back,"
    " so every install after"
)
LONG = (
    "the npm cache in {path} held a lock that no later step of the build could take back, so every install after it"
    " failed the same way again"
)


MORE = ("004-a-fourth-feature", "005-a-fifth-feature")
DISK = (
    "git: write error: No space left on device while writing objects for {spec}",
    "podman: copying the image layer failed with ENOSPC after {s} s\nits storage was full",
)


def test_an_open_fault_spec_holds_back_its_shape_at_120_characters_from_any_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # An open fault spec whose `Fault:` line, cut at 120 characters with the step, ends its file without a newline.
    taken = (*FEATURES[:2], *MORE)
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        order.ORDER: "next 6\n"
        + "".join(f"{s} ready\n" for s in FEATURES[:2])
        + "003-fault-npm ready\n"
        + "".join(f"{s} ready\n" for s in MORE),
        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in taken},
        "specs/003-fault-npm.md": f"# 003 — fault: {FAULT}\n\n## What\nFault: {FAULT}",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    mine["faults"] = {"project": box.name}
    conf.write_atomic(conf.mine_path(), conf.dump(mine))
    for each in taken:
        take._take_one(box.name, each, "origin/main", BOX)  # pyright: ignore[reportPrivateUsage]

    def faults() -> list[str]:
        text = _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}")
        return [s for s in order.Order(text).specs() if "-fault-" in s]

    # The same cache under a path of two parts and of three: both are that open spec's fault, and none is added.
    for each, path in zip(FEATURES[:2], ("/tmp/cache", "/var/tmp/cache"), strict=True):
        stops.stop(Feature(box.name, each), "kit", LONG.format(path=path))
        assert (box.line(each) or [])[1:2] == ["stopped"], box.line(each)
    assert faults() == ["003-fault-npm"]

    # A known fault in other words on two features (spec 350): one spec, named after it, whatever its words.
    for each, why in zip(MORE, DISK, strict=True):
        stops.stop(Feature(box.name, each), "kit", why.format(spec=each, s=12))
        assert (box.line(each) or [])[1:2] == ["stopped"], box.line(each)
    assert sorted(faults()) == ["003-fault-npm", "006-fault-disk-full"], faults()
    text = _git(
        "--git-dir", str(box.remote), "show", "main:specs/006-fault-disk-full.md"
    )
    assert (
        text.startswith("# 006 — fault: disk-full\n") and "\nFault: disk-full\n" in text
    ), text
    assert (
        "No space left on device while writing objects for 004-a-fourth-feature" in text
    ), text
