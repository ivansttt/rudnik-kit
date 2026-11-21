"""The gpu plug-in holds a spec off a box without what its `## Needs` names (spec 108).

A box made as tests/test_loop.py makes one (the kit's remote added, no sandbox, a fake `claude` and `codex`), the plug-in
installed from plugins/gpu with `kit.plugin`, and `rudnik run --once` called in this process, so the device root the test
gives `mounts.DEVICE_ROOT` and the found machine it writes are the ones the hold reads."""

import sys
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    JUSTFILE,
    _Box,  # pyright: ignore[reportPrivateUsage]
    _claim,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, mounts, order

NVIDIA = "NVIDIA GeForce RTX 4090, 24564 MiB"


def _spec(name: str, needs: list[str] | None) -> str:
    text = f"# {name}\n\n## Size: ~10 lines\n\n## What\n{name}.txt says what it is.\n\n"
    if needs is not None:
        text += "## Needs\n" + "".join(f"{line}\n" for line in needs) + "\n"
    return text + f"## Files\n- {name}.txt\n"


def test_a_spec_that_needs_a_gpu_waits_for_a_box_that_has_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = "001-plain-needs-nothing"
    tpu = "002-needs-a-tpu"
    two = "003-needs-gpu-wsl-on-one-line"
    wsl = "004-needs-wsl"
    gpu = "005-needs-a-gpu"
    gpu_too = "006-needs-a-gpu-too"
    needs: dict[str, list[str] | None] = {
        plain: None,
        tpu: ["- tpu"],
        two: ["- gpu wsl"],
        wsl: ["", "- wsl"],
        gpu: ["- gpu"],
        gpu_too: ["- gpu", ""],
    }
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        **{f"specs/{name}.md": _spec(name, said) for name, said in needs.items()},
        order.ORDER: f"next {len(needs) + 1}\n"
        + "".join(f"{name} withdrawn\n" for name in needs),
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)

    # The plug-in, installed from plugins/gpu: distribution rudnik-gpu, entry point gpu in the holds group.
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("gpu", site, monkeypatch) == "rudnik_gpu"
    found = [e for e in entry_points(group=cli.PLUGIN_HOLDS) if e.name == "gpu"]
    assert [(e.value, e.dist and e.dist.name) for e in found] == [
        ("rudnik_gpu", "rudnik-gpu")
    ]

    def machine(**fields: object) -> None:
        table = conf.found()
        before = table.get("machine")
        kept = before if conf.is_table(before) else {}
        conf.write_found({**table, "machine": {**kept, **fields}})

    def root(name: str, *devices: str) -> None:
        folder = tmp_path / "roots" / name
        folder.mkdir(parents=True)
        for device in devices:
            (folder / device).parent.mkdir(parents=True, exist_ok=True)
            (folder / device).touch()
        monkeypatch.setattr(mounts, "DEVICE_ROOT", folder, raising=False)

    def tick() -> None:
        # A hold is no stop and writes nothing: a hold that broke would say so here, and hold its spec.
        _ = capsys.readouterr()
        assert cli.main(["run", "--once"]) == 0
        err = capsys.readouterr().err
        assert [
            line for line in err.splitlines() if line.startswith("rudnik:")
        ] == [], err

    def taken(spec: str) -> str:
        claim = _claim(box, spec)
        assert len(box.records(spec, "take")) >= 1, spec
        return claim

    def waits(*specs: str) -> None:
        for spec in specs:
            assert box.line(spec) == ["ready"], (spec, box.line(spec))
            assert spec not in box.held(), (spec, box.held())

    # No device files and no GPU found: the spec with no ## Needs is taken, the one that needs gpu stays ready
    # though a slot is free.
    root("bare")
    machine(gpu="none", wsl=False)
    box.set_line({plain: ["ready"], gpu: ["ready"]})
    tick()
    _ = taken(plain)
    waits(gpu)
    assert box.records(gpu, "take") == []

    # A found NVIDIA gpu with no CDI file: the container would get none, so the hold keeps it ready.
    box.set_line({plain: ["withdrawn"]})
    machine(gpu=NVIDIA, wsl=False)
    tick()
    waits(gpu)
    assert box.held() == []

    # A render node under the root, but config.toml says [devices] gpu = false: still ready, on this sandbox-less box too.
    root("render", "dev/dri/renderD128")
    machine(gpu="render", wsl=False)
    mine = conf.mine()
    assert mine.get("sandbox") == "none", mine
    conf.write_atomic(conf.mine_path(), conf.dump({**mine, "devices": {"gpu": False}}))
    tick()
    waits(gpu)

    # Without that line a render node alone is still no gpu (spec 197): the spec stays ready, though the gate and a
    # build still get /dev/dri; a spec that needs wsl, before it on the order, stays ready too.
    conf.write_atomic(conf.mine_path(), conf.dump(mine))
    box.set_line({wsl: ["ready"]})
    tick()
    waits(gpu, wsl)
    assert box.records(gpu, "take") == []
    assert "--device=/dev/dri" in mounts._gpu("podman", conf.load())  # pyright: ignore[reportPrivateUsage]

    # A found NVIDIA gpu with a CDI file naming nvidia.com/gpu under the root: the next tick takes it.
    root("nvidia", "etc/cdi/nvidia.yaml")
    _ = (tmp_path / "roots" / "nvidia" / "etc/cdi/nvidia.yaml").write_text(
        "kind: nvidia.com/gpu\n", encoding="utf-8"
    )
    machine(gpu=NVIDIA, wsl=False)
    tick()
    _ = taken(gpu)
    waits(wsl)

    # A WSL machine whose found gpu is "none", with dev/dxg under the root: it takes a spec that needs gpu.
    box.set_line({gpu: ["withdrawn"], wsl: ["withdrawn"], gpu_too: ["ready"]})
    root("wsl", "dev/dxg")
    machine(gpu="none", wsl=True)
    tick()
    _ = taken(gpu_too)
    assert box.held() == [gpu_too], box.held()

    # A WSL box with a render node: an unknown word and a line of two words hold on every box, while wsl is taken.
    box.set_line(
        {gpu_too: ["withdrawn"], tpu: ["ready"], two: ["ready"], wsl: ["ready"]}
    )
    root("wsl-render", "dev/dxg", "dev/dri/renderD128")
    machine(gpu="render", wsl=True)
    tick()
    _ = taken(wsl)
    waits(tpu, two)
    assert box.held() == [wsl], box.held()
