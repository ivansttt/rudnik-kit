"""The sandbox's image: the distribution's tools and each ready seat's CLI at the host's version, and no credential.

The default image runs a `just` recipe, an npm script and Python with the standard library or what a project's setup
puts in /deps; it holds no pytest, Rust or Go. A project that needs more names its own base with `from`.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from rudnik import cli, conf, mounts, sandbox, seats, sweep

BASE = mounts.DEFAULT_BASE
# procps is `ps`, which the loop's child listing runs (rudnik/children.py), so the kit's own check passes here (spec 340).
DISTRIBUTION = (
    "RUN apt-get update && apt-get install -y --no-install-recommends"
    " git curl ca-certificates python3 python3-venv python3-pip just nodejs npm procps"
    " && rm -rf /var/lib/apt/lists/*"
)
# A project's Node (spec 276): the newest release of its major from nodejs.org, its sum checked, ahead of Debian's on PATH.
NODE = (
    # The sed turns Debian's name for each architecture into the one Node's tarballs use (arm64 and s390x are the same).
    "RUN url=https://nodejs.org/dist/latest-v{major}.x && arch=$(dpkg --print-architecture | sed 's/amd64/x64/;s/armhf/armv7l/;s/ppc64el/ppc64le/')"
    ' && cd /tmp && curl -fsSLO $url/SHASUMS256.txt && file=$(grep -o "node-v[0-9.]*-linux-$arch.tar.gz" SHASUMS256.txt)'
    ' && curl -fsSLO $url/$file && grep " $file\\$" SHASUMS256.txt | sha256sum -c -'
    " && tar -xzf $file -C /usr/local --strip-components=1 && rm $file SHASUMS256.txt"
)
TAG_HEX = 12
BUILD_SECONDS = 1800.0


class Failed(cli.Refused):
    """An image build that failed (spec 276); its words name that build's own log."""


def containerfile(
    found: Mapping[str, seats.Seat], base: str | None = None, node: str | None = None
) -> str:
    """FROM base, the distribution's tools, the project's Node, then one RUN a binary of a ready seat, sorted by binary."""
    lines = _install_lines(found, seats.table())
    runs = [f"RUN {lines[binary]}" for binary in sorted(lines)]
    nodes = [NODE.format(major=node)] if node else []
    return "\n".join([f"FROM {base or BASE}", DISTRIBUTION, *nodes, *runs]) + "\n"


def tag(text: str) -> str:
    return "rudnik:" + hashlib.sha256(text.encode()).hexdigest()[:TAG_HEX]


def for_project(name: str) -> None:
    """The project's own image, from its `from` and its Node (spec 276), built and recorded unless it has none."""
    base, node = mounts.base_of(name), mounts.node_of(name)
    if conf.load().get("sandbox") != "none" and (base is not None or node is not None):
        _ = ensure(base, name, node)


def ensure(
    base: str | None = None, project: str | None = None, node: str | None = None
) -> str:
    """Build the image of the seats found unless the runtime has its tag, and record it in found.toml.

    A project's own base goes to `images.<project>` alone; the default goes to `image` and `image_from`, and drops
    the project's record left from an earlier base.
    """
    if (base is not None or node is not None) and project is None:
        raise ValueError(
            f"an image from {base} with Node {node} is recorded under a project; none was given"
        )
    text = containerfile(seats.found(), base, node)
    name = tag(text)
    runtime = _runtime()
    if not identity(name, runtime):
        _build(runtime, text, name)
    with conf.locked(conf.found_path()):
        table = conf.found()
        images = table.get("images")
        records = dict(images) if conf.is_table(images) else {}
        if base is None and node is None:
            table["image"], table["image_from"] = name, BASE
            _ = records.pop(project or "", None)
        else:
            record = {"from": base, "node": node, "tag": name}
            records[project or ""] = {k: v for k, v in record.items() if v is not None}
        if records:
            table["images"] = records
        else:
            _ = table.pop("images", None)
        conf.write_found(table)
    return name


def _install_lines(
    found: Mapping[str, seats.Seat], tables: conf.Table
) -> dict[str, str]:
    """binary -> its install line at the version of the first ready seat (by name) that runs it.

    Every ready seat is checked, a binary already seen included: a seat with no version or no line is refused.
    """
    lines: dict[str, str] = {}
    for name, seat in sorted(found.items()):
        binary = _binary(tables.get(name))
        if seat.state != seats.READY or not binary:
            continue
        if seat.version == seats.UNKNOWN_VERSION:
            raise cli.Refused(
                f"seat {name}: `{binary} --version` printed no version, and the image installs the host's version: fix that CLI or log the seat out"
            )
        line = _install(tables.get(name)) or _install(tables.get(binary))
        if not line:
            raise cli.Refused(
                f"seat {name}: no install line for its binary {binary}: set `install` in [vendors.{name}]"
            )
        _ = lines.setdefault(binary, line.replace("{version}", seat.version))
    return lines


def _binary(table: object) -> str:
    command: object = table.get("command") if conf.is_table(table) else None
    # A TOML list is untyped; each word is checked below.
    words: list[object] = list(command) if isinstance(command, list) else []  # pyright: ignore[reportUnknownArgumentType]
    return words[0] if words and isinstance(words[0], str) else ""


def _install(table: object) -> str:
    line = table.get("install") if conf.is_table(table) else None
    return line if isinstance(line, str) else ""


def _runtime() -> str:
    """The runtime's path, as config.toml and found.toml name it."""
    runtime = sandbox.machine_runtime("; install podman or docker")
    if (path := shutil.which(runtime)) is None:
        raise cli.Refused(f"{runtime} is not on PATH: install it to build the image")
    return path


def identity(name: str, runtime: str = "") -> str:
    """The `Id` in the JSON array `image inspect` prints for name; "" when the runtime has no such image."""
    try:
        done = subprocess.run(
            [runtime or _runtime(), "image", "inspect", name],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=sweep.QUERY_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise cli.Refused(f"image inspect {name}: {err}") from err
    return str(json.loads(done.stdout)[0]["Id"]) if done.returncode == 0 else ""


def _build(runtime: str, text: str, name: str) -> None:
    """Build from text in an empty context; a failure is refused with the log's path."""
    log = (
        conf.state_dir()
        / f"image-build-{name.removeprefix('rudnik:')}-{os.getpid()}.log"
    )
    with (
        tempfile.TemporaryDirectory() as context,
        log.open("w", encoding="utf-8") as out,
    ):
        file = Path(context) / "Containerfile"
        _ = file.write_text(text, encoding="utf-8")
        try:
            done = subprocess.run(
                [runtime, "build", "-t", name, "-f", str(file), context],
                stdout=out,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                timeout=BUILD_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as err:
            raise Failed(f"building {name} failed: {err}; the log is {log}") from err
    if done.returncode != 0:
        raise Failed(
            f"building {name} failed (exit {done.returncode}); the log is {log}"
        )
    log.unlink(missing_ok=True)
