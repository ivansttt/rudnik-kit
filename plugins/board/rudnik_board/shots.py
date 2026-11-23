"""The shots the looks judge kept on this box (spec 292): beside a landed spec's **you:** boxes on the board, and served.

The looks plug-in keeps a spec's shots in `<state>/<project>/looks/<spec>/.rudnik-looks/` on the box that built it; a board
on another box has none to show. The files were written by the branch's own run, so only a regular PNG file directly in
that folder is ever named or served, never a link and never a name that leaves it.
"""

from pathlib import Path

from rudnik import conf, project

SHOTS = ".rudnik-looks"


def shots(name: str, each: str) -> list[str]:
    """The kept PNG shots of the spec on this box, by file name; none when this box kept none."""
    folder = _folder(name, each)
    if folder is None or folder.is_symlink() or not folder.is_dir():
        return []
    return sorted(
        p.name
        for p in folder.iterdir()
        if p.suffix == ".png" and p.is_file() and not p.is_symlink()
    )


def shot(name: str, each: str, file: str) -> bytes | None:
    """One kept shot's bytes, or None unless the project is on this box and the file is one of `shots`."""
    folder = _folder(name, each)
    if (
        folder is None
        or name not in project.projects()
        or file not in shots(name, each)
    ):
        return None
    return (folder / file).read_bytes()


def _folder(name: str, each: str) -> Path | None:
    """The spec's shots folder; None when a name could leave the state folder."""
    if any(
        part in ("", ".", "..") or "/" in part or "\0" in part for part in (name, each)
    ):
        return None
    return conf.state_dir() / name / "looks" / each / SHOTS
