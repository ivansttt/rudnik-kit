import calendar
import json
import os
import re
import tempfile
import time

from rudnik import cli, conf, feature, sandbox, stops, sweep, take

DAY, LOG_DAYS, LEDGER_DAYS, LOG_MAX_BYTES = 86400, 14, 90, 50 * 1024 * 1024
OURS = re.compile(r"(?:localhost/)?(rudnik:[0-9a-f]+)", re.ASCII)


def tick(name: str) -> None:
    """Once a day, old logs, ledger rows and unrecorded images go (spec 192); then stamp."""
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
    moment = time.strftime(stops.ISO_Z, time.gmtime(now))
    _ = stamp.write_text(json.dumps({"at": moment}), encoding="utf-8")


def _at(line: bytes, otherwise: float) -> float:
    try:
        at = row.get("at") if conf.is_table(row := json.loads(line)) else None
        if not isinstance(at, str) or stops.ISO_Z_SHAPE.fullmatch(at) is None:
            return otherwise
        return calendar.timegm(time.strptime(at, stops.ISO_Z))
    except (ValueError, RecursionError):  # no JSON object with an ISO-Z `at`
        return otherwise


def _images(name: str) -> None:
    found, ask = conf.found(), sweep._ask  # pyright: ignore[reportPrivateUsage]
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
