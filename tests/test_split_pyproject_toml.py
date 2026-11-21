"""The workers plug-in's entry points are put together from one fragment per feature (spec 110): plugins/workers copied to a
tmp folder, two fragments added, and the assembly walked as the build and the tests' installer each reach it -- hatch_build's
`entry_points`, its metadata hook, and `kit.plugin` installing the copy as `uv tool install --with` would."""

import importlib.metadata
import importlib.util
import shutil
import sys
import tomllib
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

WORKERS = ROOT / "plugins" / "workers"
VERBS = "rudnik.verbs"
TICKS = "rudnik.ticks"
ALPHA = "rudnik_workers:alpha"
BETA = "rudnik_workers:beta"


def _hatch_build(root: Path) -> ModuleType:
    """root/hatch_build.py loaded by its path, as hatchling loads it (hatchling itself need not be installed)."""
    spec = importlib.util.spec_from_file_location(
        "split_pyproject_toml_hatch_build", root / "hatch_build.py"
    )
    assert spec is not None and spec.loader is not None, root
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _copy(to: Path) -> Path:
    """plugins/workers copied to `to`, without the fragments other specs have added: the copy holds only this test's."""

    def theirs(folder: str, names: list[str]) -> list[str]:
        if Path(folder).name != "pyproject.toml.d":
            return []
        return [name for name in names if name.endswith(".toml")]

    shutil.copytree(WORKERS, to, ignore=theirs)
    return to


def test_a_fragment_reaches_the_installed_entry_points(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The plug-in's own pyproject.toml has no entry points table: it names them dynamic and lets its hook assemble them.
    text = (WORKERS / "pyproject.toml").read_text(encoding="utf-8")
    assert "[project.entry-points" not in text, text
    pyproject = tomllib.loads(text)
    project = pyproject["project"]
    assert project["name"] == "rudnik-workers", project
    assert "entry-points" not in project, project
    assert "entry-points" in project.get("dynamic", []), project
    assert "custom" in pyproject["tool"]["hatch"]["metadata"]["hooks"], pyproject
    assert (WORKERS / "pyproject.toml.d" / "README.md").is_file()

    # A copy of it with two fragments, one per feature, each in a group of its own.
    plugins = tmp_path / "plugins"
    copy = _copy(plugins / "workers")
    fragments = copy / "pyproject.toml.d"
    (fragments / "a.toml").write_text(
        f'[project.entry-points."{VERBS}"]\nalpha = "{ALPHA}"\n', encoding="utf-8"
    )
    (fragments / "b.toml").write_text(
        f'[project.entry-points."{TICKS}"]\nbeta = "{BETA}"\n', encoding="utf-8"
    )
    expected = {VERBS: {"alpha": ALPHA}, TICKS: {"beta": BETA}}

    # The assembly returns both; the metadata hook hatchling calls at every build puts both in the built metadata.
    hatch_build = _hatch_build(copy)
    assert hatch_build.entry_points(copy) == expected
    metadata: dict[str, object] = {"name": "rudnik-workers", "version": "0.1.0"}
    hatch_build.CustomMetadataHook.update(SimpleNamespace(root=str(copy)), metadata)
    assert metadata["entry-points"] == expected, metadata

    # Installed from the copy, both are found where rudnik looks for them.
    monkeypatch.setattr(kit, "PLUGINS", plugins)
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("workers", site, monkeypatch) == "rudnik_workers"
    for group, name, value in ((VERBS, "alpha", ALPHA), (TICKS, "beta", BETA)):
        found = [
            entry
            for entry in importlib.metadata.entry_points(group=group)
            if entry.name == name
        ]
        assert [(entry.value, entry.dist and entry.dist.name) for entry in found] == [
            (value, "rudnik-workers")
        ], (group, found)

    # A third fragment giving alpha again in the same group fails the assembly, naming the group, the name and both files.
    (fragments / "c.toml").write_text(
        f'[project.entry-points."{VERBS}"]\nalpha = "rudnik_workers:other"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as raised:
        hatch_build.entry_points(copy)
    said = str(raised.value)
    for needle in ("a.toml", "c.toml", "alpha", VERBS):
        assert needle in said, said
