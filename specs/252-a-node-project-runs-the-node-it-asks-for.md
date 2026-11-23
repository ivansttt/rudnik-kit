# A Node project runs the Node it asks for: its engines.node or .nvmrc puts that major in its own image, built after each fetch a step makes

## What
The default image installs Debian's `nodejs npm` (rudnik/image.py `DISTRIBUTION`; Node 20 on Debian stable today). A project
whose `package.json` says `"engines": {"node": ">=22"}`, or whose `.nvmrc` says `24`, runs its gate on that Node 20 anyway, and
a test that needs the newer Node fails in the gate alone. Core already gives a project its own image (spec 55): a `from` in
`.rudnik.toml` makes `rudnik image <project>` build from that base and record `[images.<project>]` in found.toml, and the
sandbox (`mounts._image`) runs that record's tag only while it matches what main asks for. This spec makes the project's Node
one more thing that record is built from, and has a feature's step build a missing record (for a `from` project as for a Node
one: one function for both) directly after each fetch of main that step makes, so the image matches the very main the
builder is handed and the gate judges, and the first gate of such a project runs on its Node with nobody running a command.

The Node is chosen by its major: the first run of digits of `engines.node` in `package.json` (a range such as
`>=24.14.0 <25 || >=26 <27` gives `24`), else of the first line of `.nvmrc` (`v22.11.0` gives `22`); a declaration with no
digits (`lts/*`, `node`) names none, and the project keeps the default image. The image installs the newest release of that
major from `https://nodejs.org/dist/latest-v<major>.x/`, the tarball's sha256 checked against that folder's `SHASUMS256.txt`,
unpacked into `/usr/local` (ahead of Debian's `/usr/bin` on PATH). A trial build of that RUN line on `debian:stable-slim`
printed `v20.19.2` before it and `v22.23.5` (npm 10.9.9, `/usr/local/bin/node`) after it, the sum `OK`.

In rudnik/mounts.py:
- `import json` and `import re` join the imports; a constant directly below `DEFAULT_BASE`:
  `NODE_MAJOR = re.compile(r"\d+")  # the Node a project asks for, by its major (spec 252)`.
- a new function directly before `gives_gpu`:
```
def node_of(name: str) -> str | None:
    """The Node major the project asks for at origin/main (spec 252): the first number of package.json's engines.node,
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
```
- `_image(table, name)`: its first two lines become
  `base, node = (base_of(name), node_of(name)) if name else (None, None)` and
  `if name and (base is not None or node is not None):`; the record's test becomes
  `if (built.get("from"), built.get("node")) != (base, node) or not isinstance(tag, str) or not tag:` (a record built with no
  `from` holds no `from` key, so `built.get("from")` is None as `base` is), and the refusal becomes
  `f"{name}: no image built from its base {base or DEFAULT_BASE}{with_node}: run `rudnik image {name}`"` with
  `with_node = f" with Node {node}" if node else ""` on the line above it. A project with neither runs the default, as now.

rudnik/sandbox.py: `node_of,  # noqa: F401` joins its `from rudnik.mounts import (...)` list, so `sandbox.node_of` reads it as
`sandbox.base_of` is read.

In rudnik/image.py:
- `import os` joins the imports.
- a class directly below the imports' constants block, above `containerfile`:
```
class Failed(cli.Refused):
    """An image build that failed (spec 252); its words name that build's own log."""
```
- a constant directly above `TAG_HEX`, with the comment line
  `# A project's Node (spec 252): the newest release of its major from nodejs.org, its sum checked, ahead of Debian's on PATH.`:
```
NODE = (
    "RUN url=https://nodejs.org/dist/latest-v{major}.x && arch=$(dpkg --print-architecture | sed s/amd64/x64/)"
    ' && cd /tmp && curl -fsSLO $url/SHASUMS256.txt && file=$(grep -o "node-v[0-9.]*-linux-$arch.tar.gz" SHASUMS256.txt)'
    ' && curl -fsSLO $url/$file && grep " $file\\$" SHASUMS256.txt | sha256sum -c -'
    " && tar -xzf $file -C /usr/local --strip-components=1 && rm $file SHASUMS256.txt"
)
```
- `containerfile(found, base=None, node=None)`: its docstring reads `FROM base, the distribution's tools, the project's Node,
  then one RUN a binary of a ready seat, sorted by binary.`, and the lines are
  `[f"FROM {base or BASE}", DISTRIBUTION, *nodes, *runs]` with `nodes = [NODE.format(major=node)] if node else []`.
- `ensure(base=None, project=None, node=None)`: the ValueError is raised when `(base is not None or node is not None) and
  project is None` (text `f"an image from {base} with Node {node} is recorded under a project; none was given"`); the text is
  `containerfile(seats.found(), base, node)`; the default record is written when `base is None and node is None`, and otherwise
  `records[project or ""]` is `{"from": base, "node": node, "tag": name}` without its None values (so a `from` project's
  record stays `{"from": <base>, "tag": <tag>}` exactly as spec 55's walk asserts).
- `_build`: each build writes its own log, so a build running at the same time in another step can neither truncate nor
  overwrite it: `log = conf.state_dir() / f"image-build-{name.removeprefix('rudnik:')}-{os.getpid()}.log"` (each step is its
  own process, as is `rudnik image`); both refusals raise `Failed` (same words, naming that log); a build that exits 0
  removes its log (`log.unlink(missing_ok=True)` after the exit check), so the logs left in the state folder are the
  failures, each named by the answer that failed on it.
- a new function directly above `ensure`:
```
def for_project(name: str) -> None:
    """The project's own image, from its `from` and its Node (spec 252), built and recorded unless it has none."""
    base, node = sandbox.base_of(name), sandbox.node_of(name)
    if conf.load().get("sandbox") != "none" and (base is not None or node is not None):
        _ = ensure(base, name, node)
```
  `ensure` builds only when the runtime lacks the tag (`identity`), so a call with the image in place costs one
  `image inspect` and rewrites the same record.

rudnik/verbs/image.py: `base, node = (sandbox.base_of(name), sandbox.node_of(name)) if name else (None, None)`, then
`image.containerfile(seats.found(), base, node)` and `image.ensure(base, name, node)`.

Where the step builds: directly after each `project.fetch(f.project)` a feature's step makes before it runs a sandbox, so
the record is checked against the main that fetch brought, the same main `mounts._image` then reads:
- rudnik/handover.py: `image` joins `from rudnik import cli, feature, project, sandbox`, and `give` calls
  `image.for_project(f.project)` on the line directly after its `project.fetch(f.project)` (the builder's tree is handed that
  main; build.round runs give before any sandbox).
- rudnik/gate.py: `image` joins `from rudnik import build, cli, conf, detect, feature, project, sandbox`, and `_fetch_main`
  calls `image.for_project(f.project)` on the line directly after its `project.fetch(f.project)`. The gate fetches nothing
  else before `_set_up_and_check` runs its sandbox, so no change of main between a preparation and the gate's own fetch is
  left unhandled. A build that fails raises out of `gate.run`; `steps._ended` answers it `raised <its last line>`, the
  log's path in it (a `no-verdict` turn, as `loop.FAILURES` counts it).
- rudnik/verbs/step.py: `image` joins `from rudnik import build, cli, conf, land, loop, steps`, and
  `answer = cli.one_line(run(f))` becomes:
```
    try:
        answer = cli.one_line(run(f))
    except image.Failed as err:  # the project's image a step built and could not build (spec 252)
        answer = cli.one_line(f"failed {err}")
```
  so a build that fails in give is the building step's `failed` answer naming its log (a `no-commit` turn), not a step that
  died. Any other refusal raises as now. The landing step runs no sandbox and builds nothing.
- A main another feature's step fetches into the shared project repo in the moment between this step's fetch and its
  sandbox start can still be refused by `mounts._image` naming `rudnik image <project>`: that turn is the step's failure
  (`cannot`/`raised`), and the next turn's fetch builds the image. Nothing else retries.

## Acceptance
- [ ] A new walk `test_a_node_project_runs_the_node_it_asks_for` in tests/test_image.py, built on that file's `box`,
  `builds`, `calls`, `GIT` and the fake runtime, `walk.fake_cli` (claude 2.1.0) and `kit.remote`/`kit.clone`, with the found
  limits `{"gate": {"mem_gb": 2, "cpus": 1}}` as the first walk sets them, after `tag = image.ensure()`. Four projects are
  cloned under the state folder, each with `.rudnik.toml` `check = "npm test"` and a tree `<state>/<name>/features/one`:
  `c` with `package.json` `{"engines": {"node": ">=22.11 <23"}}`, `d` with `.nvmrc` `v24.1.0\n`, `e` with `package.json`
  `{"engines": {"node": "lts/*"}}`, `f` with nothing more. `[sandbox.node_of(n) for n in "cdef"]` equals
  `["22", "24", None, None]`.
- [ ] Same walk: `rudnik image c` exits 0; its stdout starts `FROM debian:stable-slim\n`, holds
  `https://nodejs.org/dist/latest-v22.x` and `sha256sum -c`, with `nodejs npm` before `latest-v22.x`; found.toml's `images`
  equals `{"c": {"node": "22", "tag": c_tag}}` where `c_tag = image.tag(image.containerfile(seats.found(env), None, "22"))`;
  `sandbox.command(["true"], <c's tree>, "gate")` holds `c_tag`.
- [ ] Same walk: `sandbox.command` for d's tree raises `cli.Refused` holding `with Node 24` and `rudnik image d`;
  `image.for_project("d")` called twice adds exactly one build to the fake runtime's calls; d's recorded tag differs from the
  default's and c's, and d's sandbox command holds it.
- [ ] Same walk: `image.for_project("e")` and `image.for_project("f")` build nothing, found.toml's `images` keys are
  `["c", "d"]`, and the sandbox commands of e's and f's trees hold the default `tag`.
- [ ] Same walk: c's clone commits and pushes `package.json` `{"engines": {"node": "^24.2"}}` to its remote's main and
  `project.fetch("c")` runs; c's sandbox command then raises `cli.Refused` holding `with Node 24`; after
  `image.for_project("c")` its record equals `{"node": "24", "tag": <d's tag>}` (the same text, so the same tag, already
  built) and c's sandbox command holds that tag.
- [ ] Same walk: after its builds, no `image-build-*.log` is left in the state folder (a build that exits 0 removes its own
  log), and no `image-build.log` is written.
- [ ] rudnik/gate.py's `_fetch_main` and rudnik/handover.py's `give` each call `image.for_project(f.project)` on the line
  directly after their `project.fetch(f.project)`, and rudnik/verbs/step.py catches `image.Failed` alone around `run(f)`, as
  ## What gives them.
- [ ] `test_the_image_text_follows_the_seats_and_is_built_once` (spec 55's walk) passes unchanged: a `from` project's record
  is still `{"from": <base>, "tag": <tag>}` and its moved base is still refused naming `rudnik image a`.
- [ ] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/ (after
  `just fmt`; measured from the trial's +52 and this mend: image.py about +25, mounts.py +23, sandbox.py +1, verbs/image.py
  +2, verbs/step.py +3, gate.py +1, handover.py +1, about 56; at most 60), and the line
  `# a Node project runs the Node it asks for (252): +<n>.` is added directly below the last grant comment that follows the
  constant on main. No other line of that file changes. The core still imports one way (image imports neither gate nor
  handover).
- [ ] tests/test_image.py, tests/test_image_edges.py, tests/test_sandbox.py, tests/test_sandbox_edges.py, tests/test_gate.py,
  tests/test_build.py, tests/test_tree.py, tests/test_tree_give.py, tests/test_loop.py, tests/test_stops.py,
  tests/test_doctor.py and tests/test_module_budget.py pass.

## Inputs
- what: a project's `package.json` (its `engines.node`, a string) and `.nvmrc` (its first line) at origin/main, and the
  folder listing and `SHASUMS256.txt` of `https://nodejs.org/dist/latest-v<major>.x/` at image build time
- from: the project's remote as fetched (`project.show`); nodejs.org during `podman build`/`docker build`, which has network
  (the gate never does)

## Files
- rudnik/mounts.py
- rudnik/sandbox.py
- rudnik/image.py
- rudnik/verbs/image.py
- rudnik/verbs/step.py
- rudnik/gate.py
- rudnik/handover.py
- tests/test_image.py
- tests/test_module_budget.py

## Depends on
-

## Size
+52 lines under rudnik/ in the trial build (`just check` passed: 451 tests), about +4 more for this mend (the build after
each fetch, `Failed`, a log per build), at most +60; +100 in the walk. The diff only grows: a Node the project names, where
the image had one fixed Node.

## Out of scope
- An exact patch version (`.nvmrc` `22.11.0` runs the newest 22.x), `.node-version`, `.tool-versions` and `mise.toml`: a
  later spec if a project needs them.
- Choosing among the alternatives of a range (`>=20 <21 || >=22` runs 20, its first number).
- A Node installed on the host (the live kit's nvm/fnm/mise trees): the gate runs in the image, never on the host.
- Other callers of the sandbox (doctor's proof, the rehearsal): they keep `mounts._image`'s refusal and its `rudnik image`
  advice; only a feature's step (its give and its gate) builds a missing image.
- Sweeping old failed build logs from the state folder: each is small and named by the answer that failed on it.
