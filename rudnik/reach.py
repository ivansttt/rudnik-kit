"""A call's reach (spec 211): an internal network of its own, whose proxy alone has a route out and passes its hosts.

It imports no sandbox, so the core still imports one way: the sandbox wires it into its wrapper and its lines.
"""

import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

from rudnik import cli, conf
from rudnik.mounts import (
    _image,  # pyright: ignore[reportPrivateUsage]
    _mount,  # pyright: ignore[reportPrivateUsage]
    _project,  # pyright: ignore[reportPrivateUsage]
)
from rudnik.sweep import (
    OWNER_LABEL,
    Cannot,
    _ask,  # pyright: ignore[reportPrivateUsage]
    _end,  # pyright: ignore[reportPrivateUsage]
    _me,  # pyright: ignore[reportPrivateUsage]
)

EGRESS_SCRIPT = Path(__file__).resolve().parent / "egress.py"
EGRESS_TARGET = "/rudnik-egress.py"
EGRESS_PORT = 3128
PROCESS_LIMIT = 1024
# The network a container joins when none is named: the proxy's one route out.
DEFAULT_NETWORKS = {"podman": "podman", "docker": "bridge"}
REGISTRIES = (
    "pypi.org",
    "files.pythonhosted.org",
    "registry.npmjs.org",
    "proxy.golang.org",
    "repo.maven.apache.org",
    "api.nuget.org",
)
WHOLE_NETWORK = "*"
# A host name is 253 characters at most, its labels joined by dots (RFC 1123).
HOST_NAME_MAX = 253
# One label: 1 to 63 ASCII letters, digits and hyphens, neither end a hyphen; ASCII so (?i) matches no Kelvin sign.
HOST_LABEL = re.compile(r"(?ai)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# egress.py takes at least one host; with none to pass it is given one that never resolves (RFC 6761), passing nothing.
NO_HOST = "invalid"
# Every name a client reads its proxy from; the kit sets each, so a caller's env cannot point a call past its proxy.
PROXY_VARIABLES = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")


class Refused(cli.Refused, Cannot):
    """config.toml asks for a reach the kit refuses: the call is refused, and its sandbox cannot start."""


def hosts(table: conf.Table, seat: str) -> list[str]:
    """The hosts the seat's vendor row names, an empty list when it names none (`rudnik doctor` fails that)."""
    given = row.get("hosts") if conf.is_table(row := table.get(seat)) else None
    return _host_names(cast("list[object]", given) if isinstance(given, list) else [])


@contextmanager
def ending(end: Callable[[], None], what: str) -> Iterator[None]:
    """Run end however the block is left; an exception that left it is raised again, noted when end failed too."""
    try:
        yield
    except BaseException as err:
        try:
            end()
        except Cannot as cannot:
            err.add_note(f"and the sandbox could not end {what}: {cannot}")
        raise
    end()


@contextmanager
def egress(
    runtime: str, tree: Path, call: str, allowed_hosts: list[str] | None
) -> Iterator[tuple[list[str], dict[str, str]]]:
    """Hold the call's internal network and its proxy passing allowed_hosts; leaving ends the proxy, then the network.

    It yields the options putting a container on the network alone, the proxy named at its address, and the variables
    naming the proxy; with allowed_hosts None (no hosts given, or the whole network) it holds and yields nothing. A
    step that fails on the way in ends what was made and raises Cannot naming the step, before the block runs.
    """
    if allowed_hosts is None:
        yield [], {}
        return
    network, proxy = _names(call)
    owner = f"{OWNER_LABEL}={_me()}"
    # podman's own DNS on an internal network answers outside names NXDOMAIN, so the proxy keeps the box's resolvers.
    no_dns = ["--disable-dns"] if runtime == "podman" else []
    _asked(runtime, f"create network {network}", "network", "create", "--internal", *no_dns, "--label", owner, network)  # fmt: skip
    with ending(lambda: _close(runtime, proxy, network), "its proxy and network"):
        _asked(
            runtime, f"run the proxy {proxy}",
            "run", "--detach", "--rm", "--name", proxy, "--label", owner,
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", str(PROCESS_LIMIT),
            "--network", DEFAULT_NETWORKS[runtime],
            "--mount", _mount(runtime, EGRESS_SCRIPT, EGRESS_TARGET, read_only=True),
            _image(conf.load(), _project(tree)), "python3", "-I", EGRESS_TARGET, str(EGRESS_PORT), *(allowed_hosts or [NO_HOST]),
        )  # fmt: skip
        _asked(runtime, f"connect {proxy} to {network}", "network", "connect", network, proxy)  # fmt: skip
        host = f"{proxy}:{_address(runtime, proxy, network)}"
        yield ["--network", network, "--add-host", host], dict.fromkeys(PROXY_VARIABLES, f"http://{proxy}:{EGRESS_PORT}")  # fmt: skip


def allowed(hosts: list[str]) -> list[str] | None:
    """The hosts a call's proxy passes, no git host among them: hosts and [network] allow; None for ["*"]."""
    network = conf.load().get("network", {})
    allow = network.get("allow", list(REGISTRIES)) if conf.is_table(network) else None
    given = cast("list[object]", allow) if isinstance(allow, list) else [None]
    names = [host for host in given if host != WHOLE_NETWORK]
    if len(listed := _host_names(names)) != len(names):
        raise Refused(f'{conf.mine_path()}: [network] allow must be a list of host names, or ["*"]')  # fmt: skip
    return None if WHOLE_NETWORK in given else list(dict.fromkeys([*hosts, *listed]))


def _host_names(given: list[object]) -> list[str]:
    """The entries of given that are host names."""
    return [host for host in given if isinstance(host, str) and _is_host_name(host)]


def _is_host_name(host: str) -> bool:
    """Whether host is a host name: every label a label, and the last not all digits, so no address is one."""
    labels = host.split(".")
    return (
        len(host) <= HOST_NAME_MAX
        and all(HOST_LABEL.fullmatch(label) for label in labels)
        and not labels[-1].isdigit()
    )


def _names(call: str) -> tuple[str, str]:
    """The call's internal network and its proxy container."""
    return f"rudnik-egress-{call}", f"{call}-egress"


def _asked(runtime: str, step: str, *args: str) -> None:
    """Ask the runtime args; a failure raises Cannot naming the step and the runtime's stderr."""
    answer = _ask(runtime, *args)
    if answer.returncode != 0:
        raise Cannot(f"{runtime} could not {step}: {answer.stderr.strip()}")


def _address(runtime: str, proxy: str, network: str) -> str:
    """The proxy's address on the network, read by inspect; none read raises Cannot naming what was read instead."""
    answer = _ask(runtime, "inspect", "--format", "json", proxy)
    if answer.returncode != 0:
        raise Cannot(f"{runtime} could not read the address of {proxy} on {network}: {answer.stderr.strip()}")  # fmt: skip
    read = answer.stdout.strip()
    try:
        address = json.loads(read)[0]["NetworkSettings"]["Networks"][network]["IPAddress"]  # fmt: skip
    except (ValueError, LookupError, TypeError):
        address = None
    if not isinstance(address, str) or not address.strip():
        raise Cannot(f"{runtime} could not read the address of {proxy} on {network}: {read}")  # fmt: skip
    return address.strip()


def _close(runtime: str, proxy: str, network: str) -> None:
    """End the call's proxy, then remove its network, the network even when the proxy would not end."""
    try:
        _end(runtime, proxy)
    finally:
        _asked(runtime, f"remove network {network}", "network", "rm", network)
