# `rudnik push` with no spec file lands the commit checked out here, through the gate, only while main takes it

## What
`rudnik push [project] <file.md>...` lands specs written by hand (spec 167). A commit of hand-written CODE has no gated way
to main: the user can only `git push` it past the gate, and the next feature's gate is the first to find it red. The gate
can already judge any commit for a caller (spec 93, docs/plugins.md "A verdict on any commit": `gate.check` with a folder
inside the project's state folder). This spec lets `rudnik push` take the commit checked out in the current directory
through that gate and push it to main only on green.

Behaviour of `rudnik push [project]` with no argument ending `.md` (today refused "push takes [project] <file.md>..."):
- The project is `chosen("push", names)` as today. One such push of a project runs at a time: the whole of it holds
  `conf.locked(conf.state_dir() / name / "push")` (the flock on `push.lock` beside the gate's folder), because two pushes
  share the ref `refs/rudnik/push` and the gate's folder `<state>/<project>/push`; a second push waits for the first, then
  runs on its own HEAD. Nothing else takes that lock.
- The kit's clone fetches (`project.fetch`), then fetches the current directory's `HEAD` into the ref `refs/rudnik/push`
  (forced): that commit is `sha`. A directory git cannot fetch from is refused with git's words; a `HEAD` that shares no
  history with origin/main is refused `<project>: <dir> holds no clone of <project>`.
- A git that gives no answer in its time (`subprocess.TimeoutExpired` from `project.git`, `project.fetch` or the gate's own
  git) is refused `<project>: <the exception's words, on one line>`, never a traceback. A push that timed out may or may not
  have moved main: the next `rudnik push` says `main holds <sha12> already` when it did.
- `base` = merge-base of origin/main and sha. When a path sha changes since base starts `specs/` (or `"specs/`, git's
  quoting) it is refused `<sha12> changes specs/: push a spec as <file.md>`: specs and the order go through
  `rudnik push <file.md>` and its checks.
- When sha is already on main (an ancestor of origin/main, so also when it IS main): prints `<project>: main holds <sha12>
  already`, exit 0, nothing gated or pushed.
- What lands: sha when main is still at base; else the merge of main and sha (`git merge-tree --write-tree`, then
  `commit-tree -p main -p sha -m "Merge main into <sha12>"` as `rudnik <rudnik@localhost>`), allowed only when the paths main
  changed since base share none with the paths sha changed since base and the merge has no conflict; otherwise refused
  `<project>: main moved onto a file <sha12> changes: pull`. The kit's own order commits touch only specs/, so a busy
  loop never blocks a push.
- The gate runs ONCE, on the first commit that would land, with `gate.check(name, project.main(name), landing, main,
  conf.state_dir() / name / "push")`. Not green: stderr gets `rudnik: <project>: the gate on <sha12>: <the gate's line>`
  and it is refused `<project>: not green on <sha12>; nothing pushed`; main does not move.
- Green: `git push --porcelain origin <landing>:refs/heads/main` (never forced). Pushed: `refs/remotes/origin/main` is set
  to it, stdout gets `<project>: main is now at <landing sha>`, exit 0. Refused as moved (`order.MOVED` in its stdout): fetch,
  and the landing is made again on the new main by the same rule, pushed with no second gate (what main gained touches no
  path of sha, and was gated by its own feature), at most `order.ATTEMPTS` times, then `order.Busy`. Any other push failure
  is refused with git's words.

The code, as it passed (after `just fmt`). In rudnik/verbs/push.py: the module docstring becomes
`"""Land work done by hand: `rudnik push [project] <file.md>...` numbers specs; with no file, the commit checked out here, gated."""`;
`import subprocess` goes above `import sys`; the import line becomes
`from rudnik import cli, conf, gate, order, plan, plancheck, project, spec`; after
`from rudnik.verbs.plan import chosen`, a blank line and
`HELD = "refs/rudnik/push"  # a commit pushed by hand, held in the kit's clone (spec 250)`; and between `_planned` and
`main`:


    def _out(name: str, *args: str) -> str:
        done = project.git(name, *args)
        if done.returncode != 0:
            raise cli.Refused(f"git {args[0]}: {cli.one_line(done.stderr.strip())}")
        return done.stdout.strip()


    def _landing(name: str, sha: str, mine: set[str], base: str, main: str) -> str:
        """sha, or sha merged with main when what main gained since base touches none of mine, sha's paths."""
        if main == base:
            return sha
        merged = project.git(name, "merge-tree", "--write-tree", main, sha)
        if merged.returncode or mine & set(_paths(name, base, main)):
            raise cli.Refused(f"{name}: main moved onto a file {sha[:12]} changes: pull")
        tree, message = merged.stdout.split("\n", 1)[0], f"Merge main into {sha[:12]}"
        who = ["-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost", "commit-tree"]
        return _out(name, *who, tree, "-p", main, "-p", sha, "-m", message)


    def _paths(name: str, base: str, sha: str) -> list[str]:
        return gate.changed(project.main(name), base, sha).splitlines()


    def _commit(name: str, here: Path) -> int:
        """Here's HEAD onto main, one push of a project at a time: they share HELD and the gate's folder."""
        folder = conf.state_dir() / name / "push"
        folder.mkdir(parents=True, exist_ok=True)
        try:
            with conf.locked(folder):
                return _land(name, here, folder)
        except subprocess.TimeoutExpired as err:  # a stalled git: refused, no trace
            raise cli.Refused(f"{name}: {cli.one_line(str(err))}") from err


    def _land(name: str, here: Path, folder: Path) -> int:
        """Here's HEAD gated once, merged with main, pushed only while main takes it."""
        project.fetch(name)
        _ = _out(name, "fetch", "-q", str(here.resolve()), f"+HEAD:{HELD}")
        sha = _out(name, "rev-parse", HELD)
        done = project.git(name, "merge-base", "origin/main", sha)
        base, line = done.stdout.strip(), ""
        if done.returncode:
            raise cli.Refused(f"{name}: {here} holds no clone of {name}")
        mine = set(_paths(name, base, sha))
        if any(p.startswith(("specs/", '"specs/')) for p in mine):
            raise cli.Refused(f"{sha[:12]} changes specs/: push a spec as <file.md>")
        for _ in range(order.ATTEMPTS):
            main = _out(name, "rev-parse", "origin/main")
            if project.git(name, "merge-base", "--is-ancestor", sha, main).returncode == 0:
                print(f"{name}: main holds {sha[:12]} already")
                return 0
            landing = _landing(name, sha, mine, base, main)
            line = line or gate.check(name, project.main(name), landing, main, folder)
            if line != "green":
                sys.stderr.write(f"rudnik: {name}: the gate on {sha[:12]}: {line}\n")
                raise cli.Refused(f"{name}: not green on {sha[:12]}; nothing pushed")
            to = f"{landing}:refs/heads/main"
            pushed = project.git(name, "push", "--porcelain", "origin", to)
            if pushed.returncode == 0:
                _ = _out(name, "update-ref", "refs/remotes/origin/main", landing)
                print(f"{name}: main is now at {landing}")
                return 0
            if not any(word in pushed.stdout for word in order.MOVED):
                raise cli.Refused(f"git push: {cli.one_line(pushed.stderr.strip())}")
            project.fetch(name)
        raise order.Busy(f"{name}: main moved under each of {order.ATTEMPTS} pushes")

In `main`, the first test `if len(names) == len(args) or args[: len(names)] != names:` becomes two:
```python
    if len(names) == len(args):
        return _commit(chosen("push", names), Path.cwd())
    if args[: len(names)] != names:
```
(its refusal text unchanged).

README.md: the line that ends ``push `.rudnik.toml` holding `check = "<command>"` to main first.`` gets, at its end, the
sentence `` A commit of your own code goes to `main` only through the gate: `rudnik push` in your clone gates its `HEAD`
merged with `main` and pushes it when green.`` (same line: tests/test_creds.py holds README.md at its line count).

tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by 73 (push.py, after `just fmt`: 46 lines become 119), and the
line `# `rudnik push` lands a hand commit through the gate (250): +73.` goes below the last grant line under the constant.
Raise whatever value main holds when you build by 73.

## Acceptance
- [ ] A new walk `test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_takes_it` in
  tests/test_push_commit.py, on tests/test_gate.py's helpers (`from test_gate import JUSTFILE, Hands, _git, _project,
  _settings`; `import kit`; the `SOURCES` / `_read_sources` / autouse `_sources_opened` pattern of tests/test_plan_verb.py
  with `SOURCES = ("rudnik/verbs/push.py", "rudnik/gate.py")`). The remote holds `justfile` `JUSTFILE`, `.rudnik.toml`
  `_settings("! test -f fails.txt")`, `specs/ORDER.md` `"next 1\n"` and `line.txt`; `env, remote, name = _project(...)`;
  `conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')`; `monkeypatch.setattr(sandbox, "VENV_FIRST", ":")`;
  `hands = Hands(env, remote, tmp_path, tmp_path / "unused")` (its `main()` moves the remote's main);
  `mine = kit.clone(remote, tmp_path / "mine", env)` and `monkeypatch.chdir(mine)`. A local `commit(changes, reset=False)`
  writes the files (resetting `HEAD~1` first when `reset`), `git add -A`, commits, returns the sha; a local `push(*args)`
  returns `cli.main(["push", *args])`'s code, stdout, and stderr without the rows holding `no sandbox` (the `sandbox = "none"`
  warning). In order:
  1. `commit({"code.txt": "mine\n"})`: `push(name) == (0, f"{name}: main is now at {sha}\n", "")`, the remote's main is sha;
     then `push() == (0, f"{name}: main holds {sha[:12]} already\n", "")`.
  2. `commit({"fails.txt": "fails\n"})`: exit `cli.EXIT_REFUSED`, stdout empty, stderr holds `the gate on`, `: red` and
     `nothing pushed`; main unchanged.
  3. `commit({"specs/001-by-hand.md": "# by hand\n"}, reset=True)`: refused, stderr holds `changes specs/` and `<file.md>`;
     main unchanged.
  4. `theirs = hands.main({"other.txt": "theirs\n"})`, `sha = commit({"code.txt": "mine again\n"}, reset=True)`: exit 0,
     stdout `f"{name}: main is now at {<the remote's main>}\n"`, and `main^1 main^2` are `[theirs, sha]`.
  5. `git pull -q --no-rebase origin main` in mine; `gate.check` monkeypatched to a wrapper that records its third argument,
     calls the real one, then moves main with `hands.main({"during.txt": "during\n"})` (kept as `moved`) and returns the real
     line; `sha = commit({"code.txt": "third\n"})`: exit 0, the wrapper ran exactly once and on sha (main had not moved, so
     the landing was sha itself), and the remote's `main^1 main^2` are `[moved[0], sha]`. The real `gate.check` is put back.
  6. `hands.main({"code.txt": "theirs\n"})`, then `commit({"code.txt": "fourth\n"})`: refused, stderr holds
     `main moved onto a file` and `pull`; main unchanged.
  7. `monkeypatch.chdir` to a new empty `tmp_path / "nowhere"`: refused; main unchanged and
     `project.show(name, "code.txt") == "theirs\n"`.
- [ ] rudnik/verbs/push.py holds `conf.locked(folder)` around `_land` and `except subprocess.TimeoutExpired` in `_commit`,
  as in the code above (the lock and the timeout are read, not walked: the walk stays one process and git answers).
- [ ] `test_rudnik_push_reads_a_spaced_depends_heading_and_says_each_fault_on_its_line` (tests/test_plan_verb.py) passes
  unchanged: spec files push as before.
- [ ] `grep -c '' README.md` prints what main holds before this spec; README.md holds `rudnik push` in your clone gates.
- [ ] `just check` passes.

## Files
- rudnik/verbs/push.py
- tests/test_push_commit.py
- README.md
- tests/test_module_budget.py

## Size
~220 lines: +73 rudnik/verbs/push.py (measured after `just fmt`), +1 sentence README.md, +145 tests/test_push_commit.py

## Out of scope
- A commit that changes specs/ alone or with code: refused here; `rudnik push <file.md>` lands specs.
- Gating again after main moved during the gate: main's new commits touch none of the commit's paths and were gated by
  their own features (the live kit's rule). A shared path is refused, and the user rebases.
- Uncommitted changes in the clone: only `HEAD` is pushed. A clone in the middle of a rebase pushes its `HEAD` as it is.
- A plug-in runner of the gate (`rudnik.runners`): `gate.check` is the built-in check, as spec 93 offers it to plug-ins.
- Pushing a branch other than main, or several projects at once.
- A test of two pushes at once or of a stalled git: the lock is the kit's `conf.locked` (its own walks hold it) and the
  timeout is `project.GIT_TIMEOUT_SECONDS`; a walk of either would need a second process or a stalled remote.
