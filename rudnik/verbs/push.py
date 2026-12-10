"""Land work done by hand: `rudnik push [project] <file.md>...` numbers specs; with no file, the commit checked out here, gated."""

import os
import subprocess
import sys
from pathlib import Path

from rudnik import cli, conf, gate, order, plan, plancheck, project, spec
from rudnik.verbs import add
from rudnik.verbs.plan import chosen

ORIGIN = "remote.origin.url"
# a repository's own config files, as --show-scope names them
CLONE_SCOPES = {"local", "worktree"}
HELD = "refs/rudnik/push"  # a commit pushed by hand, held in the kit's clone (spec 250)
# What a git step leaves open in a clone, by its `rev-parse --git-path` (spec 362): HEAD is then not the work.
OPEN = {
    "rebase-merge": "rebase",
    "rebase-apply": "rebase",
    "MERGE_HEAD": "merge",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
}


def _planned(path: Path) -> dict[str, object]:
    """A file as a planner's spec: its name the slug and id, its `## Depends on` the needs the kit writes again."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise cli.Refused(f"cannot read {path}: {err}") from err
    if path.stem[:1].isdigit():
        raise cli.Refused(f"{path} is already numbered: name it by its slug")
    kept, inside = list[str](), False
    for line in text.splitlines():  # a heading read as spec.depends reads it
        if heading := spec.headings(line):
            inside = heading == ["Depends on"]
        kept += [] if inside else [line]
    needs, body = spec.depends(text), "\n".join(kept) + "\n"
    return {"id": path.stem, "slug": path.stem, "needs": needs, "text": body}


def _landing(name: str, sha: str, mine: set[str], base: str, main: str) -> str:
    """sha, or sha merged with main when what main gained since base touches none of mine, sha's paths."""
    if main == base:
        return sha
    merged = project.git(name, "merge-tree", "--write-tree", main, sha)
    if merged.returncode or mine & set(_paths(name, base, main)):
        raise cli.Refused(f"{name}: main moved onto a file {sha[:12]} changes: pull")
    tree, message = merged.stdout.split("\n", 1)[0], f"Merge main into {sha[:12]}"
    return project.out(
        project.main(name),
        "commit-tree",
        tree,
        "-p",
        main,
        "-p",
        sha,
        "-m",
        message,
        env=project.IDENTITY,
    )


def _paths(name: str, base: str, sha: str) -> list[str]:
    return gate.changed(project.main(name), base, sha).splitlines()


def _open(here: Path) -> str:
    """The git step left open in the clone here, by OPEN's word; "" when none or no clone (spec 362)."""
    for mark, word in OPEN.items():
        # one path a run, read as bytes: a git folder whose path holds a newline is read whole
        done = project.raw(here, "rev-parse", "--git-path", mark)
        if done.returncode != 0:
            return ""
        if (here / os.fsdecode(done.stdout.removesuffix(b"\n"))).exists():
            return word
    return ""


def _commit(name: str, here: Path) -> int:
    """Here's HEAD onto main, one push of a project at a time: they share HELD and the gate's folder."""
    folder = conf.state_dir() / name / "push"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        # mid-rebase HEAD is main's tip: "held already" would hide the work (spec 362)
        if step := _open(here):
            raise cli.Refused(f"{here} has a {step} open: finish or abort it")
        with conf.locked(folder):
            return _land(name, here, folder)
    except subprocess.TimeoutExpired as err:  # a stalled git: refused, no trace
        raise cli.Refused(f"{name}: {cli.one_line(str(err))}") from err


def _land(name: str, here: Path, folder: Path) -> int:
    """Here's HEAD gated once, merged with main, pushed only while main takes it."""
    project.fetch(name)
    _ = project.out(
        project.main(name),
        "fetch",
        "-q",
        str(here.resolve()),
        f"+HEAD:{HELD}",
        env=project.env(name),
    )
    sha = project.out(project.main(name), "rev-parse", HELD)
    done = project.git(name, "merge-base", "origin/main", sha)
    base = done.stdout.strip()
    if done.returncode:
        raise cli.Refused(f"{name}: {here} holds no clone of {name}")
    mine = set(_paths(name, base, sha))
    if any(p.startswith(("specs/", '"specs/')) for p in mine):
        raise cli.Refused(f"{sha[:12]} changes specs/: push a spec as <file.md>")
    said: list[tuple[str, gate.Record]] = []

    def make(_: object) -> str | None:
        main = project.out(project.main(name), "rev-parse", "origin/main")
        if project.git(name, "merge-base", "--is-ancestor", sha, main).returncode == 0:
            print(f"{name}: main holds {sha[:12]} already")
            return None
        landing = _landing(name, sha, mine, base, main)
        if not said:
            at = (
                folder / "tree",
                folder / "deps",
                folder / "setup.log",
                folder / gate.LOG,
            )
            try:
                said.append(gate.judged(name, project.main(name), main, landing, at))
            finally:
                gate._remove(folder / "tree")  # pyright: ignore[reportPrivateUsage]
        if said[0][0] != "green":
            _ = sys.stderr.write(
                f"rudnik: {name}: the gate on {sha[:12]}: {said[0][0]}\n"
            )
            raise cli.Refused(f"{name}: not green on {sha[:12]}; nothing pushed")
        return landing

    landed = order.commit(project.main(name), make, "", project.env(name))
    if landed is not None:
        units = said[0][1].get("main_red")
        if isinstance(units, list):
            print(f"{name}: {' '.join(map(str, units))} fail on main too")  # pyright: ignore[reportUnknownArgumentType]
        print(f"{name}: main is now at {landed}")
    return 0


def _here(here: Path) -> list[str]:
    """The held project the clone here pushes to, by its origin url's name, when the box holds more than one; else none."""
    held = project.projects()
    try:
        said = project.run(here, "config", "-z", "--show-scope", "--get-all", ORIGIN)
        found = said.stdout.split("\0")
        # -z: each scope and url ends in a NUL, so a newline or tab in a url is the url's own;
        # the clone's own files, with what they include; an origin from global, system or env config is no clone's
        scoped = zip(found[0:-1:2], found[1::2], strict=True)
        urls = [url for scope, url in scoped if scope in CLONE_SCOPES]
        name = add._name(urls[-1]) if urls and len(held) > 1 else ""  # pyright: ignore[reportPrivateUsage]
    # no git, a stalled one (no traceback past _commit's handler), an origin that ends in no name: no such clone
    except (OSError, subprocess.TimeoutExpired, cli.Refused):
        return []
    return [name] if name in held else []


def main(args: list[str]) -> int:
    names = [arg for arg in args if not arg.endswith(".md")]
    if len(names) == len(args):
        return _commit(chosen("push", names or _here(Path.cwd())), Path.cwd())
    if args[: len(names)] != names:
        raise cli.Refused("push takes [project] <file.md>...: the project first")
    name, paths = chosen("push", names), [Path(arg) for arg in args[len(names) :]]
    answer: dict[str, object] = {"specs": [_planned(path) for path in paths]}
    made: list[dict[str, str]] = []  # the last is the one pushed: a retry numbers again

    def make(read: plan.Read) -> dict[str, str]:
        held = plan.order_of(read)
        if faults := plancheck.check(answer, held, plan.taken(read, held)):
            # cli.main folds a refusal to one line: each fault gets its own.
            sys.stderr.writelines(f"rudnik: {name}: {f}\n" for f in faults)
            raise cli.Refused(f"{name}: the faults above; nothing pushed")
        made.append(plancheck.named(answer, held))
        return {**made[-1], order.ORDER: held.text()}

    _ = order.commit(project.main(name), make, "push: specs by hand", project.env(name))
    print("\n".join(f"{name}: {landed} ready" for landed in made[-1]))
    return 0
