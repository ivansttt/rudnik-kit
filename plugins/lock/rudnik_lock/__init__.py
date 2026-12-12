"""List the specs whose tests the lock holds or has locked; `lock <spec> --again` lifts its refusals.

Spec 98. A spec whose ## Files names a test path is held until a session of its own wrote its tests, code proved each red alone on
main, and the tests were locked on the remote as `refs/rudnik/lock/<spec>`; its build then starts from that lock."""

import ast
import hashlib
import json
import shutil
import sys
import time
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from rudnik import build, cli, conf, creds, gate, order, project, role, spec, stops
from rudnik.verbs import retry

NOT_LOCKED = "its tests are not locked yet"
UNPROVED = "the lock has not proved its check yet"
LOCK = "refs/rudnik/lock/"
LOCKING = "refs/rudnik/locking/"
CLAIM_SECONDS = 60 * 60
MOST_TESTS = 2
FILE_CAP_BYTES = 256 * 1024
REFUSALS_TO_STOP = 3
REFUSED = "refused"
PROBE = "def test_rudnik_lock_probe():\n    pass\n"
# A probe that fails, at a path of its own beside the spec's first test path: a check that runs it green runs no file
# named alone, so a lock would prove nothing, and the lock steps aside for the project while its check is that one.
FAILING = "def test_rudnik_lock_probe():\n    assert False\n"
FAILING_NAME = "test_rudnik_lock_probe.py"
PROBED = "probed"
ASIDE = "aside"
STEPS_ASIDE = (
    "the lock steps aside: the check runs no test file that RUDNIK_ONLY names alone"
)
OUT_OF_TIME = "red out of time"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
# Bytes that are not UTF-8 survive a decode and an encode unchanged, so a spec's hash is of its exact bytes.
EXACT = "surrogateescape"


class _Wait(Exception):
    """The lock could not be written or proved this tick: nothing is counted."""


class _Refusal(Exception):
    """The writer's tests are refused, for the line it carries."""


class _Aside(Exception):
    """The project's check ran a failing probe it was named alone green: no lock can be proved."""


def hold(name: str, each: str) -> str | None:
    """Why a spec with a test path may not be taken yet; None when it has no test path, the lock steps aside, or its
    lock is valid for a check the lock has proved."""
    text = _tested(name, each)
    if text is None or _aside(name):
        return None
    held = _held(name, each, text, _locks(name))
    return UNPROVED if held is None and _probed(name) is None else held


def start(name: str, each: str) -> str | None:
    """The lock's ref while it is valid: the build starts from the locked tests."""
    text = _tested(name, each)
    valid = (
        text is not None
        and not _aside(name)
        and _valid(name, _locks(name).get(each), text)
    )
    return f"{LOCK}{each}" if valid else None


def tick(name: str) -> None:
    """Lock at most one spec: the first ready one held for want of a lock whose ## Depends on have all landed. A check
    not proved yet while a ready spec's lock stands is proved first: no writer is asked for a locked spec."""
    if _aside(name):
        return
    lines = order.read(project.main(name)).specs()
    locks = _locks(name)
    for each, words in lines.items():
        text = _tested(name, each) if words == ["ready"] else None
        if text is None:
            continue
        reprove = _probed(name) is None and _valid(name, locks.get(each), text)
        if not reprove and (
            _held(name, each, text, locks) != NOT_LOCKED
            or any(lines.get(dep, [""])[0] != "landed" for dep in spec.depends(text))
        ):
            continue
        try:
            if reprove:
                _reprove(name, each, text)
            else:
                _lock(name, each, text, locks.get(each))
        except _Wait as why:
            _say(name, f"lock {each} waits: {why}")
        return


def main(args: list[str]) -> int:
    if args:
        if args[1:] != ["--again"]:
            raise cli.Refused("lock takes nothing, or <spec> --again")
        name, each = retry.named(args[0])
        (_folder(name, each) / REFUSED).unlink(missing_ok=True)
        return 0
    for name in project.projects():
        if _aside(name):
            print(f"{name}: {STEPS_ASIDE}")
            continue
        locks = _locks(name)
        for each, words in order.read(project.main(name)).specs().items():
            text = _tested(name, each)
            if text is not None and _valid(name, locks.get(each), text):
                print(f"{name} {each} locked")
            elif text is not None and words == ["ready"]:
                count, line = _refusals(name, each)
                print(
                    f"{name} {each} {f'refused {count}: {line}' if count else 'waiting'}"
                )
    return 0


def _tested(name: str, each: str) -> str | None:
    """The spec's text at origin/main when its ## Files names a test path; None otherwise. Read as git's bytes
    with no newline translation, so _sha256 of it is the hash of the spec's bytes (CRLF included)."""
    shown = f"origin/main:specs/{each}.md"
    done = project.raw(project.main(name), "show", shown, env=project.env(name))
    if done.returncode != 0:
        return None
    text = done.stdout.decode("utf-8", errors=EXACT)
    return text if _test_paths(text) else None


def _test_paths(text: str) -> list[str]:
    # spec 98 names the core's own rule for a test path
    return [path for path in spec.files(text) if build._is_test(path)]  # pyright: ignore[reportPrivateUsage]


def _probed(name: str) -> str | None:
    """What the failing probe proved of the project's check as it is now (ASIDE or "runs"); None when not yet proved."""
    path = conf.state_dir() / name / "lock" / PROBED
    if not path.is_file():
        return None
    said, _, check = path.read_text(encoding="utf-8").partition("\n")
    return said if check == str(project.settings(name)["check"]) else None


def _aside(name: str) -> bool:
    return _probed(name) == ASIDE


def _prove(name: str, clone: Path, main_commit: str, paths: list[str]) -> None:
    """Once for each check: a failing probe beside the first test path, the check named it alone; green is _Aside."""
    path = (PurePosixPath(paths[0]).parent / FAILING_NAME).as_posix()
    probe = _probe(name, clone, main_commit, path, FAILING)
    said = ASIDE if _green(name, clone, probe, main_commit, path) else "runs"
    _ = _run(name, clone, "checkout", "-q", "--detach", main_commit)
    check = str(project.settings(name)["check"])
    conf.write_atomic(conf.state_dir() / name / "lock" / PROBED, f"{said}\n{check}")
    if said == ASIDE:
        raise _Aside(STEPS_ASIDE)


def _folder(name: str, each: str) -> Path:
    return conf.state_dir() / name / "lock" / each


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors=EXACT)).hexdigest()


def _held(name: str, each: str, text: str, locks: dict[str, str]) -> str | None:
    if _valid(name, locks.get(each), text):
        return None
    count, line = _refusals(name, each)
    if count >= REFUSALS_TO_STOP:
        return f"lock refused three times: {line}; rudnik lock {name}/{each} --again"
    return NOT_LOCKED


def _locks(name: str) -> dict[str, str]:
    """Spec to lock commit as the remote holds them now, fetched into the project's clone."""
    repo = project.main(name)
    with conf.locked(repo):
        _ = _run(name, repo, "fetch", "-q", "--prune", "origin", f"+{LOCK}*:{LOCK}*")
    format_ = "--format=%(refname:lstrip=3) %(objectname)"
    listed = _run(name, repo, "for-each-ref", format_, LOCK)
    return dict(line.split(" ", 1) for line in listed.splitlines())


def _valid(name: str, commit: str | None, text: str) -> bool:
    """Whether the lock was written for the spec's text as it is."""
    if commit is None:
        return False
    format_ = "--format=%(trailers:key=Spec-Sha256,valueonly)"
    return _run(name, project.main(name), "log", "-1", format_, commit) == _sha256(text)


def _refusals(name: str, each: str) -> tuple[int, str]:
    """How many times the spec's tests were refused, and the last line."""
    path = _folder(name, each) / REFUSED
    if not path.is_file():
        return 0, ""
    count, _, line = path.read_text(encoding="utf-8").partition("\n")
    return int(count), line


def _lock(name: str, each: str, text: str, old: str | None) -> None:
    """Claim the spec, have its tests written and proved, then publish the lock or count the refusal."""
    folder = _folder(name, each)
    folder.mkdir(parents=True, exist_ok=True)
    main_commit = _run(name, project.main(name), "rev-parse", "origin/main")
    url = _run(name, project.main(name), "config", "--get", "remote.origin.url")
    clone = folder / "clone"
    try:
        gate.clone(project.main(name), main_commit, clone)
        _ = _run(name, clone, "remote", "set-url", "origin", url)
        claim = _claim(name, each, clone)
        if claim is None:
            return
        lease, drop = f"--force-with-lease={LOCKING}{each}:{claim}", f":{LOCKING}{each}"
        try:
            made = _written(name, each, text, main_commit, clone)
        except _Refusal as why:
            if _push(name, clone, lease, drop):
                _refuse(name, each, str(why))
            return
        except _Aside as why:
            _ = _push(name, clone, lease, drop)
            _unlocked(name, each, why)
            return
        except Exception:
            _ = _push(name, clone, lease, drop)
            raise
        old_lease = f"--force-with-lease={LOCK}{each}:{old or ''}"
        if _push(
            name, clone, "--atomic", lease, old_lease, f"{made}:{LOCK}{each}", drop
        ):
            (folder / REFUSED).unlink(missing_ok=True)
    finally:
        for scratch in (clone, folder / "tree"):
            shutil.rmtree(scratch, ignore_errors=True)


def _reprove(name: str, each: str, text: str) -> None:
    """Prove the project's check, as it is now, with the paths of a spec whose lock stands; no claim, no writer."""
    folder = _folder(name, each)
    folder.mkdir(parents=True, exist_ok=True)
    main_commit = _run(name, project.main(name), "rev-parse", "origin/main")
    clone = folder / "clone"
    try:
        gate.clone(project.main(name), main_commit, clone)
        _prove(name, clone, main_commit, _test_paths(text))
    except _Aside as why:
        _unlocked(name, each, why)
    finally:
        shutil.rmtree(clone, ignore_errors=True)


def _unlocked(name: str, each: str, why: _Aside) -> None:
    _say(name, f"{why}; {each} builds unlocked, as every spec of it will")


def _claim(name: str, each: str, clone: Path) -> str | None:
    """The claim this box pushed for the spec; None when another box's claim is under an hour old."""
    empty = _run(name, clone, "hash-object", "-w", "-t", "tree", "--stdin", stdin="")
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    said = json.dumps({"box": stops.BOX, "started": started})
    claim, ref = _run(name, clone, "commit-tree", empty, "-m", said), f"{LOCKING}{each}"
    if _push(name, clone, f"--force-with-lease={ref}:", f"{claim}:{ref}"):
        return claim
    if (
        project.run(
            clone, "fetch", "-q", "--no-tags", "origin", ref, env=project.env(name)
        ).returncode
        != 0
    ):
        return None
    other = _run(name, clone, "rev-parse", "FETCH_HEAD")
    # A claim is a commit made as it was pushed, so its commit time is when it started.
    made = int(_run(name, clone, "log", "-1", "--format=%ct", other))
    if time.time() - made <= CLAIM_SECONDS:
        return None
    taken = _push(name, clone, f"--force-with-lease={ref}:{other}", f"{claim}:{ref}")
    return claim if taken else None


def _written(name: str, each: str, text: str, main_commit: str, clone: Path) -> str:
    """The lock commit of the writer's tests, each proved red alone on main; _Refusal or _Wait otherwise."""
    folder, paths = _folder(name, each), _test_paths(text)
    if _probed(name) is None:
        _prove(name, clone, main_commit, paths)
    tree = folder / "tree"
    gate.clone(project.main(name), main_commit, tree)
    (folder / "homes").mkdir(mode=0o700, exist_ok=True)
    got = role.ask(
        "build",
        _prompt(each, text, paths, _refusals(name, each)[1]),
        cwd=tree,
        box=creds.box(tree, "build", folder / "homes", "lock"),
        only=project.families(name),
    )
    miss = _Wait if got.state == "wait" else _Refusal
    if got.state != "ok":
        raise miss(f"the writer answered {got.state}")
    copied = _copy(tree, clone, paths)
    nodes = [node for path in copied for node in _tests_in(clone, path)]
    nodes = _unkept(name, clone, main_commit, copied, nodes)
    if not nodes:
        raise _Refusal("no test was written")
    if len(nodes) > MOST_TESTS:
        raise _Refusal(f"{len(nodes)} tests; at most two")
    locked = "".join(f"\nLocked: {path}" for path in copied)
    message = f"Lock {each}\n\nSpec-Sha256: {_sha256(text)}{locked}"
    made = _commit(name, clone, copied, message)
    for path in copied:
        probe = _probe(name, clone, main_commit, path)
        if not _green(name, clone, probe, main_commit, path):
            raise _Refusal(f"{path}: the check does not run this path alone")
    for node in nodes:
        if _green(name, clone, made, main_commit, node):
            raise _Refusal(f"{node}: the test passes on the code as it is")
    return made


def _prompt(each: str, text: str, paths: list[str], refused: str) -> str:
    rules = [
        f"Write only the tests of spec {each}, below: at most two, each a top-level `def test_...` function",
        "with no parametrize and no test class, each a walk through the code path the spec changes.",
        "Bind each test's name once in its file and import no name with `*`.",
        f"Write them at the test paths its ## Files names ({', '.join(paths)}) and write no other file.",
        "A test a file already holds stays as it is and is not counted.",
        "Each test must fail on the code as it is.",
    ]
    if refused:
        rules.append(f"Your last tests were refused: {refused}")
    readable = text.encode("utf-8", errors=EXACT).decode("utf-8", errors="replace")
    return "\n".join(rules) + f"\n\n{readable}"


def _copy(tree: Path, clone: Path, patterns: list[str]) -> list[str]:
    """The writer's regular files at the spec's test paths, copied as bytes into the clone; their paths, sorted."""
    root = tree.resolve()
    found: set[str] = set()
    for path in (match for pattern in patterns for match in tree.glob(pattern)):
        relative = path.relative_to(tree)
        if not path.resolve().is_relative_to(root) or {".git", ".."} & set(
            relative.parts
        ):
            continue
        regular = path.is_file() and not path.is_symlink()
        if regular and path.stat().st_size <= FILE_CAP_BYTES:
            found.add(relative.as_posix())
    for each in found:
        _place(clone, each, (tree / each).read_bytes())
    return sorted(found)


def _kept(name: str, clone: Path, main_commit: str, path: str) -> set[str]:
    """The nodes of the clone's top-level functions at path that main's file there holds as they are: the project's."""
    shown = project.raw(clone, "show", f"{main_commit}:{path}", env=project.env(name))
    if shown.returncode != 0:
        return set()
    try:
        main = ast.parse(shown.stdout, filename=path)
        ours = ast.parse((clone / path).read_bytes(), filename=path)
    except (SyntaxError, ValueError, RecursionError):
        return set()
    held = {ast.dump(fn) for fn in main.body if isinstance(fn, FUNCTIONS)}
    return {
        f"{path}::{fn.name}"
        for fn in ours.body
        if isinstance(fn, FUNCTIONS) and ast.dump(fn) in held
    }


def _unkept(
    name: str, clone: Path, main_commit: str, copied: list[str], nodes: list[str]
) -> list[str]:
    """nodes without the ones main's file at a copied path holds as they are: the writer's tests."""
    kept = {node for path in copied for node in _kept(name, clone, main_commit, path)}
    return [node for node in nodes if node not in kept]


def _place(clone: Path, path: str, data: bytes) -> None:
    """data at path in the clone, never through a link main holds on the way: each is replaced, as the writer's
    regular file replaced it in its tree, and removing a link never touches what it points at."""
    parts = Path(path).parts
    for depth in range(1, len(parts) + 1):
        if clone.joinpath(*parts[:depth]).is_symlink():
            clone.joinpath(*parts[:depth]).unlink()
    (clone / path).parent.mkdir(parents=True, exist_ok=True)
    _ = (clone / path).write_bytes(data)


def _tests_in(clone: Path, path: str) -> list[str]:
    """The file's tests as nodes, read and never run; _Refusal for none or for one pytest would run unread."""
    try:
        module = ast.parse((clone / path).read_bytes(), filename=path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise _Refusal(f"{path}: no test function in it") from err
    bindings = _module_bindings(module.body)
    _refuse_unread(path, module.body, bindings)
    tests = [
        node
        for node in module.body
        if isinstance(node, FUNCTIONS) and node.name.startswith("test")
    ]
    if not tests:
        raise _Refusal(f"{path}: no test function in it")
    bound = Counter(name for name, _ in bindings) + _declared_bindings(module)
    return [_node(path, test, bound[test.name]) for test in tests]


def _declared_bindings(module: ast.Module) -> Counter[str]:
    """The module bindings def and class bodies make: one for each binding a body makes of a name it declares
    `global`. A declaration alone binds nothing."""
    bound: Counter[str] = Counter()
    for scope in ast.walk(module):
        if not isinstance(scope, (*FUNCTIONS, ast.ClassDef)):
            continue
        declared = {
            name
            for node, _ in _in_scope(scope.body)
            if isinstance(node, ast.Global)
            for name in node.names
        }
        bound.update(
            name for name, _ in _module_bindings(scope.body) if name in declared
        )
    return bound


def _refuse_unread(
    path: str, body: list[ast.stmt], bindings: list[tuple[str, ast.AST]]
) -> None:
    """_Refusal for what pytest would collect besides the file's top-level test functions, or could rebind them."""
    top = {id(statement) for statement in body}
    for name, binder in bindings:
        if name == "*":
            raise _Refusal(
                f"{path}: a star import may rebind a test's name; import each name by itself"
            )
        if isinstance(binder, ast.ClassDef) and name.startswith("Test"):
            raise _Refusal(
                f"{path}: a test class; write each test as a top-level function"
            )
        if (
            isinstance(binder, FUNCTIONS)
            and name.startswith("test")
            and id(binder) not in top
        ):
            raise _Refusal(f"{path}::{name}: write each test as a top-level function")


def _node(
    path: str, test: ast.FunctionDef | ast.AsyncFunctionDef, bindings: int
) -> str:
    """The test's node; _Refusal when its name is bound more than once or it is parametrized."""
    node = f"{path}::{test.name}"
    # pytest runs what a name is bound to last, so a node proves the function read only when it is bound once.
    if bindings > 1:
        raise _Refusal(f"{node}: the name is bound more than once")
    for mark in test.decorator_list:
        if ast.unparse(mark.func if isinstance(mark, ast.Call) else mark).endswith(
            "parametrize"
        ):
            raise _Refusal(f"{node}: a parametrized test is many tests")
    return node


def _module_bindings(body: list[ast.stmt]) -> list[tuple[str, ast.AST]]:
    """(name, binder) for each binding of the scope whose body this is, the module's or a def's or class's, by
    Python's scopes: what a def, lambda, class or comprehension binds inside itself stays there, and only a := in a
    comprehension reaches the scope."""
    found: list[tuple[str, ast.AST]] = []
    for node, in_comprehension in _in_scope(body):
        if isinstance(node, ast.NamedExpr):
            found.append((node.target.id, node))
            continue
        name = None if in_comprehension else _binds(node)
        if name is not None:
            found.append((name, node))
    return found


def _in_scope(body: list[ast.stmt]) -> Iterator[tuple[ast.AST, bool]]:
    """Each node evaluated in the scope whose body this is, and whether a comprehension there holds it."""
    # A stack, not recursion: a long expression parses into a tree deeper than Python's recursion limit.
    pending: list[tuple[ast.AST, bool]] = [(statement, False) for statement in body]
    while pending:
        node, in_comprehension = pending.pop()
        yield node, in_comprehension
        inner = in_comprehension or isinstance(node, COMPREHENSIONS)
        pending.extend((child, inner) for child in _evaluated_here(node))


def _binds(node: ast.AST) -> str | None:
    """The name node binds in the scope it is evaluated in, if it binds one; `*` for a star import."""
    match node:
        case ast.Name(ctx=ast.Store() | ast.Del()):
            return node.id
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
            return node.name
        case ast.alias():
            return (node.asname or node.name).partition(".")[0]
        case ast.ExceptHandler() | ast.MatchAs() | ast.MatchStar():
            return node.name
        case ast.MatchMapping():
            return node.rest
        case _:
            return None


def _evaluated_here(node: ast.AST) -> list[ast.AST]:
    """node's children evaluated in node's own scope: of a def, lambda or class, only what making it evaluates."""
    match node:
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            return [*node.decorator_list, *_defaults(node.args)]
        case ast.Lambda():
            return _defaults(node.args)
        case ast.ClassDef():
            return [*node.decorator_list, *node.bases, *node.keywords]
        case ast.NamedExpr():
            return [node.value]
        case _:
            return list(ast.iter_child_nodes(node))


def _defaults(args: ast.arguments) -> list[ast.AST]:
    """The default values of a def's or lambda's parameters."""
    return [*args.defaults, *(each for each in args.kw_defaults if each is not None)]


def _probe(
    name: str, clone: Path, main_commit: str, path: str, text: str = PROBE
) -> str:
    """A commit on main, never pushed, that adds only path, holding a test that passes (or text)."""
    _ = _run(name, clone, "checkout", "-q", "--detach", main_commit)
    _place(clone, path, text.encode("utf-8"))
    return _commit(name, clone, [path], f"probe {path}")


def _commit(name: str, clone: Path, paths: list[str], message: str) -> str:
    """HEAD after committing paths; a file main already holds as it is makes an empty commit, still proved."""
    _ = _run(name, clone, "add", "--", *paths)
    _ = _run(name, clone, "commit", "-q", "--no-verify", "--allow-empty", "-m", message)
    return _run(name, clone, "rev-parse", "HEAD")


def _green(name: str, clone: Path, commit: str, main_commit: str, unit: str) -> bool:
    """Whether the check ran unit alone green on commit; a red other than out of time is False, anything else waits."""
    # The clone sits in the spec's state folder, where the check makes its own tree.
    line = gate.check(name, clone, commit, main_commit, clone.parent, only=(unit,))
    if line == "green":
        return True
    if line.startswith("red") and not line.startswith(OUT_OF_TIME):
        return False
    raise _Wait(f"{unit}: {line}")


def _refuse(name: str, each: str, line: str) -> None:
    count = _refusals(name, each)[0] + 1
    conf.write_atomic(_folder(name, each) / REFUSED, f"{count}\n{line}")
    _say(name, f"lock {each} refused {count}: {line}")


def _push(name: str, clone: Path, *args: str) -> bool:
    """Whether the push to the remote went through; a lease rejected is False."""
    return (
        project.run(
            clone, "push", "-q", "origin", *args, env=project.env(name)
        ).returncode
        == 0
    )


def _run(name: str, where: Path | None, *args: str, stdin: str | None = None) -> str:
    """Git's output; _Wait when git failed, as a check that could not run."""
    env = project.env(name) | project.IDENTITY
    done = project.run(where, *args, env=env, stdin=stdin)
    if done.returncode != 0:
        raise _Wait(f"git {args[0]} in {where}: {cli.one_line(done.stderr)}")
    return done.stdout.strip()


def _say(name: str, text: str) -> None:
    print(f"rudnik: {name}: {cli.one_line(text)}", file=sys.stderr)
