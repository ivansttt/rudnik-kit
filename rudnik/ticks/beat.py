"""Once a tick, after the takes: beat while this home holds a feature, and free the claims whose box went silent (spec 033).

A home beats to `refs/rudnik/beat/<box>-<id>` alone, the id made once in its state folder, so two boxes that share
a hostname never write one ref. Silence is judged claim by claim; a claim no beat names is
freed once this home first saw it unnamed five minutes ago, its first sightings kept in `unnamed.json`."""

import json
import math
import secrets
import sys
import time
from pathlib import Path

from rudnik import conf, feature, order, project, stops

BEATS = "refs/rudnik/beat/"
ID_FILE = "beat-id"
LAST_FILE = "beat.json"
BEAT_EVERY_SECONDS = 60
SILENT_AFTER_SECONDS = 300
AHEAD_SECONDS = 60


def tick(name: str) -> None:
    """Beat, judge the other beats, then write last-tick and free the silent claims; none after sleep (specs 198, 204)."""
    held, last = _held(name), conf.state_dir() / name / "last-tick"
    try:
        last_seen = float(last.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        last_seen = math.nan
    if held:
        _beat(name, held)
    silent = _silent(name, _beats(name), last_seen) - held
    with conf.locked(last):
        conf.write_atomic(last, f"{time.time()}\n")
    _free(name, silent)


def _home_id() -> str:
    """This home's beat id, made once and kept in its state folder; under its lock, so two ticks make one id."""
    path = conf.state_dir() / ID_FILE
    with conf.locked(path):
        if path.is_file():
            kept = path.read_text(encoding="utf-8").strip()
            if kept:
                return kept
        made = secrets.token_hex(4)
        conf.write_atomic(path, made + "\n")
    return made


def _held(name: str) -> set[str]:
    """The claims of this home's features, each from its newest take record."""
    specs = {f.spec for f in feature.features(name)}
    claims: dict[str, str] = {}
    for record in feature.records(name):
        claim = record.get("claim")
        if (
            record["kind"] == "take"
            and record["spec"] in specs
            and isinstance(claim, str)
        ):
            claims[str(record["spec"])] = claim
    return set(claims.values())


def _beat(name: str, claims: set[str]) -> None:
    """Force-push this home's beat when its claims changed or its last beat is a minute old; under the last beat's
    lock, so two ticks of one home judge and push one after the other."""
    last_path = conf.state_dir() / name / LAST_FILE
    with conf.locked(last_path):
        _beat_if_due(name, claims, last_path)


def _beat_if_due(name: str, claims: set[str], last_path: Path) -> None:
    now = time.time()
    last = (
        _parsed(last_path.read_text(encoding="utf-8")) if last_path.is_file() else None
    )
    at = None if last is None else last.get("at")
    if (
        last is not None
        and _claims(last) == claims
        and isinstance(at, (int, float))
        and now - at < BEAT_EVERY_SECONDS
    ):
        return
    made = _home_id()
    message = json.dumps(
        {"box": stops.BOX, "id": made, "at": int(now), "claims": sorted(claims)}
    )
    sha = project.out(
        project.main(name),
        "commit-tree",
        "origin/main^{tree}",
        "-m",
        message,
        env=project.IDENTITY,
    )
    _ = project.out(
        project.main(name),
        "push",
        "-q",
        "--force",
        "origin",
        f"{sha}:{BEATS}{stops.BOX}-{made}",
        env=project.env(name),
    )
    conf.write_atomic(last_path, message + "\n")


def _beats(name: str) -> list[conf.Table]:
    """Every beat on the remote, a message that is not one skipped; a beat ahead of this clock says so."""
    _ = project.out(
        project.main(name),
        "fetch",
        "-q",
        "--prune",
        "origin",
        f"+{BEATS}*:{BEATS}*",
        env=project.env(name),
    )
    listed = project.out(
        project.main(name), "for-each-ref", "--format=%(contents:subject)", BEATS
    )
    now = time.time()
    found: list[conf.Table] = []
    for line in listed.splitlines():
        loaded = _parsed(line)
        if loaded is None:
            continue
        at = loaded.get("at")
        if isinstance(at, (int, float)) and at - now > AHEAD_SECONDS:
            ahead = int(at - now)
            said = f"beat: {loaded.get('box')} is {ahead}s ahead of this clock; boxes need one time to within a minute"
            print(f"rudnik: {name}: {said}", file=sys.stderr)
        found.append(loaded)
    return found


def _parsed(text: str) -> conf.Table | None:
    """A beat message's JSON object, or None when text is not one."""
    try:
        loaded: object = json.loads(text)  # pyright: ignore[reportAny]
    except json.JSONDecodeError:
        return None
    return loaded if conf.is_table(loaded) else None


def _claims(beat: conf.Table) -> set[str]:
    named = beat.get("claims")
    if not isinstance(named, list):
        return set()
    return {claim for claim in named if isinstance(claim, str)}  # pyright: ignore[reportUnknownVariableType]


def _silent(name: str, beats: list[conf.Table], last_seen: float) -> set[str]:
    """The claims on moving lines whose box's newest beat naming the claim is five minutes old, or that no beat names."""
    now = time.time()
    awake = math.isfinite(last_seen) and now - last_seen <= SILENT_AFTER_SECONDS
    silent: set[str] = set()
    unnamed: set[str] = set()
    for words in order.read(project.main(name)).specs().values():
        if not order.moving(words):
            continue
        box, claim = words[0], words[2]
        times = [
            at
            for beat in beats
            if beat.get("box") == box
            and claim in _claims(beat)
            and isinstance(at := beat.get("at"), (int, float))
        ]
        if times and now - max(times) > SILENT_AFTER_SECONDS:
            silent.add(claim)
        if not any(claim in _claims(beat) for beat in beats):
            unnamed.add(claim)
    return (silent if awake else set[str]()) | _unnamed_long(name, unnamed, now, awake)


def _unnamed_long(name: str, unnamed: set[str], now: float, awake: bool) -> set[str]:
    """The unnamed claims first seen five minutes ago; under its lock, the sightings pruned to unnamed, or all now if not awake."""
    path = conf.state_dir() / name / "unnamed.json"
    with conf.locked(path):
        old = _parsed(path.read_text(encoding="utf-8") if path.is_file() else "") or {}
        seen = {c: t for c, t in old.items() if isinstance(t, int | float) and awake}
        first = {c: t if math.isfinite(t := seen.get(c, now)) else now for c in unnamed}
        conf.write_atomic(path, json.dumps(first) + "\n")
    return {claim for claim, at in first.items() if now - at >= SILENT_AFTER_SECONDS}


def _free(name: str, claims: set[str]) -> None:
    """The silent claims back to ready in one order change, and one `freed` record a line."""
    if not claims:
        return
    freed: dict[str, list[str]] = {}

    def apply(lines: order.Order) -> None:
        freed.clear()
        freed.update(lines.free(claims, counted=True))

    if not order.change(project.main(name), apply, f"{stops.BOX} frees silent claims"):
        return
    for spec, words in freed.items():
        feature.log(name, spec, "freed", holder=words[0], claim=words[2])
