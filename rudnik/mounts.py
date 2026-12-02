"""What a container is given, its mounts and its image, out of sandbox.py (spec 130), with the paths it reads them under."""

import glob
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import tomllib
from contextlib import suppress
from pathlib import Path

from rudnik import cli, conf, project
from rudnik.sweep import Cannot

# `--mount` is one CSV record for both runtimes: a field holding one of these is quoted, its quotes doubled.
CSV_SPECIAL = (",", '"', "\n", "\r")
# A mount's source is the kit's own link to the folder, named by hex alone: a folder's name is text the runtime's
# parser would read (docker refuses a value that ends in a space), so it never reaches the runtime.
MOUNT_LINKS = "rudnik-mounts-{uid}"
MOUNT_LINKS_LOCK = "links"  # held to give a run a link and to take one, so the tidy never takes a link just given
TOOLS = (
    "/opt/rudnik-tools"  # where a run sees the kit's tools folder, read-only (spec 309)
)
MOUNT_LINK_HEX = 32
CONTAINER_FILE_TYPE = "container_file_t"
PRIVATE_MODE_BITS = 0o077
CDI_FOLDERS = ("etc/cdi", "var/run/cdi")
WSL_LIBRARIES = "/usr/lib/wsl:/usr/lib/wsl:ro"
# The base the default image is built from: a project with no `from` of its own runs that image.
DEFAULT_BASE = "debian:stable-slim"
NODE_MAJOR = re.compile(r"\d+")  # the Node a project asks for, by its major (spec 276)
# Where the links go when neither the temporary folder nor $XDG_RUNTIME_DIR is outside the state.
FIXED_TEMPS = ("/tmp", "/var/tmp")
# SELinux is on when its filesystem holds `enforce`. Podman relabels a mount's source, the kit's link, not the folder
# behind it, so on such a box the kit gives the folder itself the container type before podman runs.
SELINUX_FS = Path("/sys/fs/selinux")
DEVICE_ROOT = Path("/")
RENDER_NODE = "--device=/dev/dri"
NVIDIA_GPU = {"podman": "--device=nvidia.com/gpu=all", "docker": "--gpus=all"}


def image(table: conf.Table, name: str | None) -> str:
    """The tag project name runs: its own, built from the base its main names, else the default; never another."""
    base, node = (base_of(name), node_of(name)) if name else (None, None)
    if name and (base is not None or node is not None):
        images = table.get("images")
        record = images.get(name) if conf.is_table(images) else None
        built = record if conf.is_table(record) else {}
        tag = built.get("tag")
        if (
            (built.get("from"), built.get("node")) != (base, node)
            or not isinstance(tag, str)
            or not tag
        ):
            with_node = f" with Node {node}" if node else ""
            raise cli.Refused(
                f"{name}: no image built from its base {base or DEFAULT_BASE}{with_node}: run `rudnik image {name}`"
            )
        return tag
    image = table.get("image")
    if not isinstance(image, str) or not image:
        raise cli.Refused("no sandbox image is set: run `rudnik init`")
    if table.get("image_from") != DEFAULT_BASE:
        raise cli.Refused("the default image has no recorded base: run `rudnik image`")
    return image


def project_of(tree: Path) -> str | None:
    """The project of a tree under <state>/<project>/features/, else None."""
    match tree.relative_to(conf.state_dir().resolve()).parts:
        case (name, "features", _, *_):
            return name
        case _:
            return None


def base_of(name: str) -> str | None:
    """The `from` in the project's settings at origin/main; a missing file or key is none."""
    text = project.show(name, project.SETTINGS)
    if text is None:
        return None
    try:
        base = tomllib.loads(text).get("from")
    except tomllib.TOMLDecodeError as err:
        raise cli.Refused(f"{name}: {project.SETTINGS} at origin/main: {err}") from err
    if base is not None and not isinstance(base, str):
        raise cli.Refused(f"{name}: `from` in {project.SETTINGS} must be a string")
    return base


def node_of(name: str) -> str | None:
    """The Node major the project asks for at origin/main (spec 276): the first number of package.json's engines.node,
    else of .nvmrc's first line; None when neither names one (`lts/*` names none)."""
    try:
        loaded: object = json.loads(project.show(name, "package.json") or "{}")
    except ValueError:
        loaded = None
    engines = loaded.get("engines") if conf.is_table(loaded) else None
    asked = engines.get("node") if conf.is_table(engines) else None
    nvmrc = (project.show(name, ".nvmrc") or "").partition("\n")[0]
    found = NODE_MAJOR.search(asked if isinstance(asked, str) else "")
    found = found or NODE_MAJOR.search(nvmrc)
    return found[0] if found else None


def gives_gpu() -> bool:
    """Whether a gate or build gets an NVIDIA GPU or WSL's dxg from gpu: a render node alone is no GPU (spec 197)."""
    return any(option != RENDER_NODE for option in gpu("podman", conf.load()))


def gpu(runtime: str, table: conf.Table) -> list[str]:
    """The options that hand the gate or a build each GPU device found under DEVICE_ROOT, unless [devices] gpu = false."""
    devices, found = table.get("devices"), conf.found().get("machine")
    machine = found if conf.is_table(found) else {}
    if conf.is_table(devices) and devices.get("gpu") is False:
        return []
    line: list[str] = []
    # glob and os.path.exists read an OSError as nothing there: that device is not added.
    if glob.glob("renderD*", root_dir=DEVICE_ROOT / "dev" / "dri"):
        line.append(RENDER_NODE)
    if machine.get("wsl") is True and os.path.exists(DEVICE_ROOT / "dev" / "dxg"):
        line += ["--device=/dev/dxg", f"--volume={WSL_LIBRARIES}"]
    if machine.get("gpu") not in (None, "none", "render") and _cdi_names_nvidia():
        line.append(NVIDIA_GPU[runtime])
    return line


def _cdi_names_nvidia() -> bool:
    """Whether a CDI folder under DEVICE_ROOT holds a readable text file naming the NVIDIA GPU."""
    for folder in (DEVICE_ROOT / cdi for cdi in CDI_FOLDERS):
        for name in glob.glob("*", root_dir=folder, include_hidden=True):
            with suppress(OSError, UnicodeDecodeError):
                if "nvidia.com/gpu" in (folder / name).read_text(encoding="utf-8"):
                    return True
    return False


def tools_args(runtime: str, tools: Path | None) -> list[str]:
    """The options that mount tools, a folder inside the state, read-only at TOOLS and name it by RUDNIK_TOOLS (spec 309);
    none when tools is None. A run with no container (sandbox = "none") is never given tools: gate.check refuses it."""
    if tools is None:
        return []
    real, state = tools.resolve(), conf.state_dir().resolve()
    if real == state or not real.is_relative_to(state):
        raise ValueError(f"{tools}: a sandbox mounts only a folder inside {state}")
    bind = mount(runtime, real, TOOLS, read_only=True)
    return ["--mount", bind, "--env", f"RUDNIK_TOOLS={TOOLS}"]


def mount(runtime: str, folder: Path, target: str, *, read_only: bool) -> str:
    """A bind mount of folder as `--mount` takes it, its source the kit's link to folder, never folder's own name.

    Podman relabels it for SELinux; docker's `--mount` has no such key.
    """
    fields = [("type", "bind"), ("source", str(_link_to(folder))), ("target", target)]
    extra = ["readonly"] if read_only else []
    if runtime == "podman":
        extra.append("relabel=shared")
        _label_for_containers(folder)
    return ",".join([*(_csv_field(f"{key}={value}") for key, value in fields), *extra])


def _label_for_containers(folder: Path) -> None:
    """On an SELinux box, give folder and all it holds the container type; elsewhere do nothing."""
    if not (SELINUX_FS / "enforce").exists():
        return
    chcon = shutil.which("chcon")
    if chcon is None:
        raise Cannot(
            f"{folder}: SELinux is on and no chcon is on PATH to label it for the container"
        )
    labelled = subprocess.run(
        [chcon, "-R", "-t", CONTAINER_FILE_TYPE, "--", str(folder.resolve())],
        capture_output=True,
        text=True,
        check=False,
    )
    if labelled.returncode != 0:
        raise Cannot(
            f"{folder}: chcon could not label it {CONTAINER_FILE_TYPE}: {labelled.stderr.strip()}"
        )


def _link_to(folder: Path) -> Path:
    """The kit's link to folder, named by the hash of its path; the kernel follows it when the bind is made.

    A link kept is stamped now, under the lock the daily tidy takes links under, which takes one a day old (spec 317).
    """
    links = links_folder()
    name = hashlib.sha256(os.fsencode(folder)).hexdigest()[:MOUNT_LINK_HEX]
    link = links / name
    with conf.locked(links / MOUNT_LINKS_LOCK):
        with suppress(FileNotFoundError):
            if link.readlink() == folder:
                os.utime(link, follow_symlinks=False)
                return link
        staged = links / f".{name}.{secrets.token_hex(6)}"
        staged.symlink_to(folder, target_is_directory=True)
        try:
            staged.replace(link)
        except OSError:
            staged.unlink(missing_ok=True)
            raise
    return link


def links_folder() -> Path:
    """The private folder of the kit's mount links, outside the state, so no container sees or changes one."""
    links = _links_place() / MOUNT_LINKS.format(uid=os.getuid())
    with suppress(FileExistsError):
        links.mkdir(mode=0o700)
    found = links.lstat()
    if (
        not stat.S_ISDIR(found.st_mode)
        or found.st_uid != os.getuid()
        or found.st_mode & PRIVATE_MODE_BITS
    ):
        raise Cannot(f"{links}: the mount links need a folder that is yours alone")
    return links


def _links_place() -> Path:
    """The first temporary folder that is a writable folder outside the state: a links folder inside the state
    could lie in a tree a container writes, and that container could repoint the links.
    """
    state = conf.state_dir().resolve()
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    candidates = [
        tempfile.gettempdir(),
        *([runtime_dir] if runtime_dir else []),
        *FIXED_TEMPS,
    ]
    for candidate in candidates:
        place = Path(candidate).resolve()
        if place.is_relative_to(state) or not place.is_dir():
            continue
        if os.access(place, os.W_OK | os.X_OK):
            return place
    tried = ", ".join(candidates)
    raise Cannot(
        f"{state}: the mount links need a temporary folder outside the state; tried {tried}"
    )


def _csv_field(field: str) -> str:
    if any(special in field for special in CSV_SPECIAL):
        return '"' + field.replace('"', '""') + '"'
    return field
