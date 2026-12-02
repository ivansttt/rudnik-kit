import calendar
import json
import os
import re
import stat
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from rudnik import (
    children,
    cli,
    conf,
    feature,
    gate,
    mounts,
    project,
    sandbox,
    stops,
    sweep,
    take,
)
from rudnik.verbs import version

DAY, LOG_DAYS, LEDGER_DAYS, LOG_MAX_BYTES = 86400, 14, 90, 50 * 1024 * 1024
OURS = re.compile(r"(?:localhost/)?(rudnik:[0-9a-f]+)", re.ASCII)
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)", re.ASCII)
# What a killed step leaves in its feature's folder (spec 328): gate.py's and review.py's scratch clones, a review call's
# throwaway home and a home creds.py set aside.
LEFT = ("gate-*", "review-*", "homes/review-*", "homes/stuck-*")
# rudnik's verbs that may run the analysers' judge (spec 336).
JUDGES = re.compile(r"(?:^|[/ ])rudnik (?:night run|push)(?: |$)")


def tick(name: str) -> None:
    """Once a day, old logs, ledger rows, unrecorded images, dead mount links and stale temporary trees go (specs 192,
    317, 328); then stamp, naming what could not go (spec 329)."""
    state, now = conf.state_dir() / name, time.time()
    stamp, ledger = state / "tidy", state / feature.LEDGER
    if now - _at(stamp.read_bytes() if stamp.is_file() else b"", 0) < DAY:
        return
    for log in (f for f in state.rglob("*.log") if f.is_file() and not f.is_symlink()):
        if now - log.stat().st_mtime > LOG_DAYS * DAY:
            log.unlink()
        elif log.stat().st_size > LOG_MAX_BYTES:  # emptied: a child appending frees it
            os.truncate(log, 0)
    with conf.locked(ledger):  # other lines, a torn last one too, stay byte for byte
        *whole, tail = ledger.read_bytes().split(b"\n") if ledger.is_file() else [b""]
        kept = [x + b"\n" for x in whole if _at(x, now) >= now - LEDGER_DAYS * DAY]
        if len(kept) < len(whole):
            with tempfile.NamedTemporaryFile(dir=state, delete=False) as handle:
                _ = handle.write(b"".join(kept) + tail)
            os.replace(handle.name, ledger)
    _images(name)
    _links(now)
    moment, was = time.strftime(stops.ISO_Z, time.gmtime(now)), left(name)
    stuck = {str(p): was.get(str(p), moment) for p in _temps(name, now, was)}
    # One named before and not tried today (its child runs, no listing) stays named while it is there.
    stuck |= {p: s for p, s in was.items() if os.path.lexists(p)}
    for path, since in stuck.items():
        take.say(name, f"tidy: cannot remove {path}, left since {since}")
    _ = stamp.write_text(json.dumps({"at": moment, "left": stuck}), encoding="utf-8")


def left(name: str) -> dict[str, str]:
    """Spec 329: what the last tidy of name could not remove, each with the moment a tidy first could not."""
    try:
        row = json.loads((conf.state_dir() / name / "tidy").read_bytes())
    except (OSError, ValueError, RecursionError):
        return {}
    found = row.get("left") if conf.is_table(row) else None
    pairs = found.items() if conf.is_table(found) else []
    return {str(k): v for k, v in pairs if isinstance(v, str)}


def _at(line: bytes, otherwise: float) -> float:
    try:
        at = row.get("at") if conf.is_table(row := json.loads(line)) else None
        if not isinstance(at, str) or stops.ISO_Z_SHAPE.fullmatch(at) is None:
            return otherwise
        return calendar.timegm(time.strptime(at, stops.ISO_Z))
    except (ValueError, RecursionError):  # no JSON object with an ISO-Z `at`
        return otherwise


def _images(name: str) -> None:
    found, ask = conf.found(), sweep.ask
    try:
        runtime = sandbox.machine_runtime("")
        out = ask(runtime, "images", "--format", "{{.Repository}}:{{.Tag}}")
    except (cli.Refused, sweep.Cannot):
        return  # no runtime: no image is touched
    tables = images.values() if conf.is_table(images := found.get("images")) else []
    tags = [found.get("image"), *(t.get("tag") for t in tables if conf.is_table(t))]
    kept = {m[1] for t in tags if isinstance(t, str) and (m := OURS.fullmatch(t))}
    names = out.stdout.split() if out.returncode == 0 else []
    gone = [n for n in names if (m := OURS.fullmatch(n)) and m[1] not in kept]
    if gone and (removed := ask(runtime, "rmi", *gone)).returncode != 0:
        take.say(name, f"tidy: {runtime} rmi: {removed.stderr.strip()}")


def _links(now: float) -> None:
    """Spec 317: a mount link whose folder is gone goes a day after a run was last given it, under the links' lock."""
    try:
        links = mounts.links_folder()
    except sweep.Cannot:
        return
    with conf.locked(links / mounts.MOUNT_LINKS_LOCK):
        for link in links.iterdir():
            with suppress(FileNotFoundError):  # gone in between
                if not link.exists() and now - link.lstat().st_mtime > DAY:
                    link.unlink()


def _temps(name: str, now: float, was: dict[str, str]) -> list[Path]:
    """Spec 328: a temporary folder of the kit's a day untouched goes, none a running child may use; one that cannot be
    removed stays and is returned, and is tried again the next day whatever its age (spec 329)."""
    found = _kits(conf.state_dir() / "update")
    # No listing: no child is told from an ended one, so no feature's or plan's tree goes.
    with suppress(children.Cannot):
        found += _idle(name, listing := children.ps_listing())
        found += _plugins(name, listing)
    stuck: list[Path] = []
    for path in found:
        try:
            at = path.lstat()
            if stat.S_ISDIR(at.st_mode) and (
                str(path) in was or now - at.st_mtime > DAY
            ):
                gate._remove(path)  # pyright: ignore[reportPrivateUsage]
        except FileNotFoundError:  # gone in between
            continue
        except OSError:  # files a container's mapped user owns: it stays, named
            stuck.append(path)
    return stuck


def _idle(name: str, listing: children.Listing) -> list[Path]:
    """The LEFT trees of each feature of the project whose step child does not run, and plan.py's scratch under
    <state>/<project>/plan when no step child and no cut of the project runs: either may ask the plan role."""
    found: list[Path] = []
    quiet = not any(
        command.endswith(f" plan {name}") and not state.startswith(children.ZOMBIE)
        for state, _, command in listing.values()
    )
    for f in feature.features(name):
        live = _runs(f, listing)
        quiet = quiet and not live
        found += [] if live else [path for glob in LEFT for path in f.folder.glob(glob)]
    return [*found, *(conf.state_dir() / name / "plan").glob("*")] if quiet else found


def _runs(f: feature.Feature, listing: children.Listing) -> bool:
    try:
        return children.live(f, f.status.get("child"), listing) is not None
    except (OSError, ValueError, TypeError):  # gone or unread: it may still run
        return True


def _plugins(name: str, listing: children.Listing) -> list[Path]:
    """Spec 336: the night's revert-* clones when no `night run <project>` child runs, and the analysers' .rudnik-*
    unpacking when no step child of any project's feature and no rudnik `night run` or `push` runs."""
    state, alive = (
        conf.state_dir(),
        [c for s, _, c in listing.values() if not s.startswith(children.ZOMBIE)],
    )
    found = (
        []
        if any(f" night run {name} " in c for c in alive)
        else [*(state / name / "night").glob("revert-*")]
    )
    if any(JUDGES.search(c) for c in alive) or any(
        _runs(f, listing) for p in project.projects() for f in feature.features(p)
    ):
        return found
    return [*found, *state.glob("analysers-tools/*/.rudnik-*")]


def _kits(update: Path) -> list[Path]:
    """The update plug-in's <state>/update/v<release> entries below the running kit's, but the one it last switched
    from; none while its log cannot be read."""
    running, previous = RELEASE.fullmatch(f"v{version.declared_version()}"), ""
    try:
        lines = (update / "log.jsonl").read_bytes().splitlines()
    except FileNotFoundError:
        lines = []
    except OSError:
        return []  # unread, the release `rudnik update --back` puts back is not known
    for line in lines:
        with suppress(ValueError, RecursionError):
            if (
                conf.is_table(row := json.loads(line))
                and row.get("result") == "switched"
            ):
                previous = f"v{row.get('from')}"
    if running is None:
        return []
    top = tuple(map(int, running.groups()))
    return [
        path
        for path in update.glob("v*")
        if (found := RELEASE.fullmatch(path.name))
        and tuple(map(int, found.groups())) < top
        and path.name != previous
    ]
