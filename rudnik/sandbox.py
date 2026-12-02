"""The sandbox: every command the kit runs for a model or a project runs in a container that sees one folder.

The container is the permission, so no push credential and no real home ever enter it. A container is ended by
its name, never by its client alone: a client that was killed may leave its container running.
"""

import os
import secrets
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from rudnik import call, cli, conf, mounts, reach
from rudnik.mounts import mount
from rudnik.sweep import (
    OWNER_LABEL,
    Cannot,
    end_all,
    end_named,
    executable,
    me,
    sweep_dead,
)

# kind: (network on, tree and deps read-only, the limits table it takes)
KINDS: dict[str, tuple[bool, bool, str]] = {
    "build": (True, False, "build"),
    "read": (True, True, "build"),
    "setup": (True, False, "gate"),
    "gate": (False, False, "gate"),
}
NO_HOME_KINDS = ("setup", "gate")
RUNTIMES = ("podman", "docker")
# What the runtime's client needs from the host; none of it reaches the container unless env names it.
CLIENT_HOST_VARIABLES = ("PATH", "HOME", "XDG_RUNTIME_DIR")
WORK = "/work"
DEPS = "/deps"
CONTAINER_HOME = "/home/rudnik"
DEFAULT_PATH = "/usr/local/bin:/usr/bin:/bin"
PROCESS_LIMIT = 1024
TIMED_OUT = 124
# Past every exit status (0-255) and every signal code: a step whose log stops growing is named hung (spec 191).
HUNG = 256
SILENT_SECONDS = 600
POLL_SECONDS = 0.5
EXITED = os.WEXITED | os.WNOHANG | os.WNOWAIT
HUNG_LINE = b"\nrudnik: no output for 10 minutes, killed as hung\n"
RUNTIME_FAILED = range(125, 128)
# With deps, the venv VIRTUAL_ENV names is made before the command runs, so `pip install` lands in it and a later
# container finds it; an image without python3 has no venv to make.
VENV_FIRST = (
    '[ -e "$VIRTUAL_ENV/bin/python" ] || ! command -v python3 >/dev/null'
    ' || python3 -m venv "$VIRTUAL_ENV" || exit'
)
NO_SANDBOX = 'rudnik: no sandbox is in use (sandbox = "none"): this command runs on this machine as you'

Wrap = Callable[[list[str], dict[str, str]], list[str]]


def command(
    cmd: list[str],
    tree: Path,
    kind: str,
    *,
    env: dict[str, str] | None = None,
    home: Path | None = None,
    deps: Path | None = None,
) -> list[str]:
    """The command line that runs cmd in a container of kind that sees tree and nothing else of the box."""
    tree, home, deps = _checked(tree, kind, home, deps)
    runtime = _runtime()
    if runtime is None:
        _say_no_sandbox()
        return _bare_command(cmd, tree, env or {}, deps)
    return _container(runtime, cmd, tree, kind, env or {}, home, deps, _name(kind))


def run(
    cmd: list[str],
    tree: Path,
    kind: str,
    *,
    timeout: float,
    log: Path,
    env: dict[str, str] | None = None,
    home: Path | None = None,
    deps: Path | None = None,
    project: str | None = None,
    tools: Path | None = None,
) -> int:
    """Run cmd in its container with output appended to log, and return its exit; 124 at timeout, HUNG when silent.

    The container runs project's image when project is given, else the image of the project tree lies under, tools too.

    However it is left, the client's process group is killed and waited for first, then the container is
    ended by its name, so the client cannot create the container after it was ended.
    """
    tree, home, deps = _checked(tree, kind, home, deps)
    env = {**(env or {}), "PYTHONUNBUFFERED": "1"}
    runtime = _runtime()
    if runtime is None:
        _say_no_sandbox()
        bare_env = {**env, **_deps_env(deps, env.get("PATH"))}
        return spawn(_bare_line(cmd, tree, deps), tree, bare_env, timeout, log)
    name = _name(kind)
    line = _container(runtime, cmd, tree, kind, env, home, deps, name, project)
    line[2:2] = mounts.tools_args(runtime, tools)  # options after `run`
    _ = sweep_dead(runtime)
    try:
        code = spawn(line, None, client_env(env), timeout, log)
    finally:
        end_named(runtime, name)
    if code in RUNTIME_FAILED:
        raise Cannot(f"{runtime} could not run {name}: {_last_line(log)}")
    return code


@contextmanager
def wrapper(
    tree: Path,
    kind: str,
    home: Path | None = None,
    deps: Path | None = None,
    hosts: list[str] | None = None,
) -> Iterator[Wrap]:
    """Yield the wrap(cmd, env) a call's box yields; leaving the block ends every container wrap named, then its proxy.

    Given hosts, a kind with network reaches reach.allowed's alone; an exception is raised again, noted if an end failed.
    """
    tree, home, deps = _checked(tree, kind, home, deps)
    runtime = _runtime()
    if runtime is None:
        _say_no_sandbox()
        yield lambda cmd, env: _bare_command(cmd, tree, env, deps, home)
        return
    passes = reach.allowed(hosts) if hosts is not None and KINDS[kind][0] else None
    _ = sweep_dead(runtime)
    names: list[str] = []
    own = _name(kind)

    def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
        name = _name(kind)
        names.append(name)
        return _container(runtime, cmd, tree, kind, env, home, deps, name, None, joins)

    with (
        reach.egress(runtime, tree, own, passes) as joins,
        reach.ending(lambda: end_all(runtime, names), "its containers"),
    ):
        yield wrap


def sweep() -> list[str]:
    """End what a dead kit process left, and return the names of the containers it ended.

    First every runtime client whose owner is dead is killed and waited for, so none can create a container
    after the listing; then every container whose owner is dead is ended. An owner that cannot be judged ends
    nothing and raises Cannot. With sandbox = "none" it does nothing.
    """
    runtime = _runtime()
    if runtime is None:
        return []
    return sweep_dead(runtime)


def end(name: str) -> None:
    """Remove the container by force; return once the runtime no longer lists the name, compared whole."""
    runtime = _runtime()
    if runtime is not None:
        end_named(runtime, name)


def _runtime() -> str | None:
    """The runtime's name, or None when config.toml says sandbox = "none"."""
    if conf.load().get("sandbox") == "none":
        return None
    return machine_runtime('; install podman or docker, or set sandbox = "none"')


def machine_runtime(advice: str) -> str:
    """machine.runtime, podman or docker; refused before `rudnik init` and when it is neither."""
    if not conf.found_path().exists():
        raise cli.Refused(f"no {conf.found_path()}: run `rudnik init` first")
    machine = conf.load().get("machine")
    runtime = machine.get("runtime") if conf.is_table(machine) else None
    if not isinstance(runtime, str) or runtime not in RUNTIMES:
        raise cli.Refused(f"no container runtime: machine.runtime={runtime!r}{advice}")
    return runtime


def _say_no_sandbox() -> None:
    print(NO_SANDBOX, file=sys.stderr)


def _checked(
    tree: Path, kind: str, home: Path | None, deps: Path | None
) -> tuple[Path, Path | None, Path | None]:
    """The tree, home and deps resolved, links followed; each refused unless it is a folder inside the state."""
    if kind not in KINDS:
        raise ValueError(f"no sandbox kind {kind!r}: one of {', '.join(KINDS)}")
    if home is not None and kind in NO_HOME_KINDS:
        raise ValueError(
            f"a {kind} sandbox takes no home: a project's code never sees a credential"
        )
    state = conf.state_dir().resolve()
    refused = (Path.home().resolve(), Path("/"), state)
    resolved: list[Path | None] = []
    for folder in (tree, home, deps):
        real = folder.resolve() if folder is not None else None
        if real is not None and (real in refused or not real.is_relative_to(state)):
            raise ValueError(
                f"{folder}: a sandbox mounts only a folder inside {state}, never the home or /"
            )
        resolved.append(real)
    return tree.resolve(), resolved[1], resolved[2]


def _name(kind: str) -> str:
    return f"rudnik-{kind}-{secrets.token_hex(6)}"


def _deps_env(deps: Path | str | None, path: str | None) -> dict[str, str]:
    """Where what a project installs lives, so a gate without network finds what its setup installed."""
    if deps is None:
        return {}
    root = str(deps)
    return {
        "RUDNIK_DEPS": root,
        "VIRTUAL_ENV": f"{root}/venv",
        "PIP_CACHE_DIR": f"{root}/pip",
        "npm_config_cache": f"{root}/npm-cache",
        "npm_config_prefix": f"{root}/npm",
        "PATH": f"{root}/venv/bin:{root}/npm/bin:{path or DEFAULT_PATH}",
    }


def _bare_command(
    cmd: list[str],
    tree: Path,
    env: dict[str, str],
    deps: Path | None,
    home: Path | None = None,
) -> list[str]:
    """cmd run by `env` with the kit's own variables; a home is a path, never a secret, so it stands in the command."""
    fixed = [
        f"{key}={value}" for key, value in _deps_env(deps, env.get("PATH")).items()
    ]
    if home is not None:
        fixed.append(f"HOME={home}")
    return ["env", *fixed, *_bare_line(cmd, tree, deps)]


def _bare_line(cmd: list[str], tree: Path, deps: Path | None) -> list[str]:
    """cmd run in tree by sh, the deps venv made first when deps is given."""
    first = f"{VENV_FIRST}; " if deps is not None else ""
    script = f'cd -- "$0" || exit; {first}exec "$@"'
    return ["sh", "-c", script, str(tree), *cmd]


def client_env(env: dict[str, str]) -> dict[str, str]:
    """The runtime client's environment: env, which it hands over by name, and what the client needs of the host."""
    host = {key: os.environ[key] for key in CLIENT_HOST_VARIABLES if key in os.environ}
    return {**host, **env}


def _container(
    runtime: str,
    cmd: list[str],
    tree: Path,
    kind: str,
    env: dict[str, str],
    home: Path | None,
    deps: Path | None,
    name: str,
    project: str | None = None,
    joins: tuple[list[str], dict[str, str]] = ([], {}),
) -> list[str]:
    network, read_only, which = KINDS[kind]
    table = conf.load()
    image = mounts.image(table, project or mounts.project_of(tree))
    mem, cpus = conf.limit(which, "mem_gb"), conf.limit(which, "cpus")
    user = (
        ["--userns=keep-id"]
        if runtime == "podman"
        else ["--user", f"{os.getuid()}:{os.getgid()}"]
    )
    line = [
        executable(runtime), "run", "--rm", "--interactive", "--name", name,
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", str(PROCESS_LIMIT),
        "--memory", f"{int(mem * 1024)}m", "--cpus", str(cpus), *user,
        "--label", f"{OWNER_LABEL}={me()}",
        "--mount", mount(runtime, tree, WORK, read_only=read_only), "--workdir", WORK,
    ]  # fmt: skip
    line += joins[0] if network else ["--network", "none"]
    if kind in ("gate", "build"):
        line += mounts.gpu(runtime, table)
    fixed = dict(joins[1]) if network else {}
    if home is not None:
        line += ["--mount", mount(runtime, home, CONTAINER_HOME, read_only=False)]
        fixed["HOME"] = CONTAINER_HOME
    if deps is not None:
        line += ["--mount", mount(runtime, deps, DEPS, read_only=read_only)]
        fixed |= _deps_env(DEPS, env.get("PATH"))
    # env goes by name alone, its values through the client's environment; the kit's own, secret-free, by value.
    line += [arg for key in env if key not in fixed for arg in ("--env", key)]
    line += [arg for key, value in fixed.items() for arg in ("--env", f"{key}={value}")]
    if deps is not None and not read_only:
        return [*line, image, "sh", "-c", f'{VENV_FIRST}; exec "$@"', "sh", *cmd]
    return [*line, image, *cmd]


def spawn(
    line: list[str], cwd: Path | None, env: dict[str, str], timeout: float, log: Path
) -> int:
    """Run line with its output appended to log, and return its exit, 124 at timeout, HUNG when log stops growing.

    However it is left, its process group is killed and waited for before this returns or raises.
    """
    try:
        with (
            log.open("ab") as out,
            subprocess.Popen(
                line,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            ) as process,
        ):
            code, size, grew, deadline = None, -1, 0.0, time.monotonic() + timeout
            try:
                # The leader is polled, not reaped, so its pid still names the group when the group is killed.
                while code is None and not os.waitid(os.P_PID, process.pid, EXITED):
                    if size != (size := log.stat().st_size):
                        grew = time.monotonic()
                    if (now := time.monotonic()) >= deadline:
                        code = TIMED_OUT
                    elif now - grew >= SILENT_SECONDS:
                        code = HUNG
                    else:
                        time.sleep(min(POLL_SECONDS, deadline - now))
            finally:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                exit_code, gone = process.wait(), time.monotonic() + call.GRACE_SECONDS
                while call.group_runs(process.pid) and time.monotonic() < gone:
                    time.sleep(POLL_SECONDS / 5)
            # A leader our SIGKILL did not end exited on its own: its exit is the step's, whatever the clock said.
            if code is None or exit_code != -signal.SIGKILL:
                return exit_code
            _ = out.write(HUNG_LINE) if code == HUNG else 0
            return code
    except OSError as err:
        raise Cannot(f"cannot start {line[0]}: {err}") from err


def _last_line(log: Path) -> str:
    lines = [
        line
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    return lines[-1].strip() if lines else "(nothing in the log)"
