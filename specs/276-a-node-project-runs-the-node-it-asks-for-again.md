# A Node project runs the Node it asks for: its engines.node or .nvmrc puts that major in its own image, built at the start of each step that runs a sandbox

## What
The default image installs Debian's `nodejs npm` (rudnik/image.py `DISTRIBUTION`; Node 20 on Debian stable today). A project
whose `package.json` says `"engines": {"node": ">=22"}`, or whose `.nvmrc` says `24`, runs its gate on that Node 20 anyway, and
a test that needs the newer Node fails in the gate alone. Core already gives a project its own image (spec 55): a `from` in
`.rudnik.toml` makes `rudnik image <project>` build from that base and record `[images.<project>]` in found.toml, and the
sandbox (`mounts._image`) runs that record's tag only while it matches what main asks for. This spec makes the project's Node
one more thing that record is built from, and has a feature's building or gated step build a missing record (for a `from`
project as for a Node one: one function for both) first thing, from a main that step fetches, before any of its sandboxes
(the give, the builder, the gate, the review) starts, so the image matches the main the builder is handed and the gate
judges, and the first gate of such a project runs on its Node with nobody running a command.

The Node is chosen by its major: the first run of digits of `engines.node` in `package.json` (a range such as
`>=24.14.0 <25 || >=26 <27` gives `24`), else of the first line of `.nvmrc` (`v22.11.0` gives `22`); a declaration with no
digits (`lts/*`, `node`) names none, and the project keeps the default image. The image installs the newest release of that
major from `https://nodejs.org/dist/latest-v<major>.x/`, the tarball's sha256 checked against that folder's `SHASUMS256.txt`,
unpacked into `/usr/local` (ahead of Debian's `/usr/bin` on PATH). A trial build of that RUN line on `debian:stable-slim`
printed `v20.19.2` before it and `v22.23.5` (npm 10.9.9, `/usr/local/bin/node`) after it, the sum `OK`.

In rudnik/mounts.py:
- `import json` and `import re` join the imports; a constant directly below `DEFAULT_BASE`:
  `NODE_MAJOR = re.compile(r"\d+")  # the Node a project asks for, by its major (spec 276)`.
- a new function directly before `gives_gpu`:
```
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
    """An image build that failed (spec 276); its words name that build's own log."""
```
- a constant directly above `TAG_HEX`, with the comment line
  `# A project's Node (spec 276): the newest release of its major from nodejs.org, its sum checked, ahead of Debian's on PATH.`:
```
NODE = (
    # The sed turns Debian's name for each architecture into the one Node's tarballs use (arm64 and s390x are the same).
    "RUN url=https://nodejs.org/dist/latest-v{major}.x && arch=$(dpkg --print-architecture | sed 's/amd64/x64/;s/armhf/armv7l/;s/ppc64el/ppc64le/')"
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
    """The project's own image, from its `from` and its Node (spec 276), built and recorded unless it has none."""
    base, node = sandbox.base_of(name), sandbox.node_of(name)
    if conf.load().get("sandbox") != "none" and (base is not None or node is not None):
        _ = ensure(base, name, node)
```
  `ensure` builds only when the runtime lacks the tag (`identity`), so a call with the image in place costs one
  `image inspect` and rewrites the same record.

rudnik/verbs/image.py: `base, node = (sandbox.base_of(name), sandbox.node_of(name)) if name else (None, None)`, then
`image.containerfile(seats.found(), base, node)` and `image.ensure(base, name, node)`.

Where the step builds: once, in rudnik/verbs/step.py, before the step's own work, so no sandbox of the step (give's, the
builder's, the gate's, or the review that `steps.judge` runs beside the gate) starts while its image is being built, and
no build failure meets `steps._answer`'s table:
- `image` and `project` join `from rudnik import build, cli, conf, land, loop, steps`.
- a new function directly above `main`:
```
def _image(f: Feature, step: str) -> str | None:
    """The answer of a step whose project's image, built from the main it fetched first, failed (spec 276); else None."""
    if step == "landing":  # the landing runs no sandbox and builds nothing
        return None
    project.fetch(f.project)
    try:
        image.for_project(f.project)
    except image.Failed as err:
        return f"{'raised' if step == 'gated' else 'failed'} {err}"
    return None
```
- `answer = cli.one_line(run(f))` becomes `answer = cli.one_line(_image(f, str(step)) or run(f))`: a build that fails is
  the building step's `failed <its words>` (a `no-commit` turn) or the gated step's `raised <its words>` (a `no-verdict`
  turn, as `loop.FAILURES` counts it), the log's path in it, and the step's work does not run. Only `image.Failed` is
  caught; a fetch that is refused raises as give's fetch raises today.
- rudnik/gate.py, rudnik/handover.py, rudnik/review.py and rudnik/steps.py do not change: their own fetches stay, and
  each finds the image this step built in place.
- A main that a later fetch brings (give's, the gate's, the review's `_base`, or another feature's step fetching into the
  shared project repo) that changes the project's `from` or Node after this step's build is refused by `mounts._image` at
  that sandbox's start, naming `rudnik image <project>`, as spec 55's moved base is refused today. That is one failure turn
  of the step, never a stop by itself: in give it raises out of the step (`failed the step died`, `no-commit`, as any
  refusal of give today); in the gate it is `raised` (`no-verdict`); in the review it is the review's `failed`
  (`no-review`) when the gate passed. The step stays where it was, and the next turn's step-start fetch builds the image.
  Nothing else retries.

## Acceptance
- [x] A new walk `test_a_node_project_runs_the_node_it_asks_for` in tests/test_image.py, built on that file's `box`,
  `builds`, `calls`, `GIT` and the fake runtime, `walk.fake_cli` (claude 2.1.0) and `kit.remote`/`kit.clone`, with the found
  limits `{"gate": {"mem_gb": 2, "cpus": 1}}` as the first walk sets them, after `tag = image.ensure()`. Four projects are
  cloned under the state folder, each with `.rudnik.toml` `check = "npm test"` and a tree `<state>/<name>/features/one`:
  `c` with `package.json` `{"engines": {"node": ">=22.11 <23"}}`, `d` with `.nvmrc` `v24.1.0\n`, `e` with `package.json`
  `{"engines": {"node": "lts/*"}}`, `f` with nothing more. `[sandbox.node_of(n) for n in "cdef"]` equals
  `["22", "24", None, None]`.
- [x] Same walk: `rudnik image c` exits 0; its stdout starts `FROM debian:stable-slim\n`, holds
  `https://nodejs.org/dist/latest-v22.x`, `sha256sum -c` and `sed 's/amd64/x64/;s/armhf/armv7l/;s/ppc64el/ppc64le/'`
  (Node's tarball names for Debian's amd64, armhf and ppc64el), with `nodejs npm` before `latest-v22.x`; found.toml's `images`
  equals `{"c": {"node": "22", "tag": c_tag}}` where `c_tag = image.tag(image.containerfile(seats.found(env), None, "22"))`;
  `sandbox.command(["true"], <c's tree>, "gate")` holds `c_tag`.
- [x] Same walk: `sandbox.command` for d's tree raises `cli.Refused` holding `with Node 24` and `rudnik image d`;
  `image.for_project("d")` called twice adds exactly one build to the fake runtime's calls; d's recorded tag differs from the
  default's and c's, and d's sandbox command holds it.
- [x] Same walk: `image.for_project("e")` and `image.for_project("f")` build nothing, found.toml's `images` keys are
  `["c", "d"]`, and the sandbox commands of e's and f's trees hold the default `tag`.
- [x] Same walk: c's clone commits and pushes `package.json` `{"engines": {"node": "^24.2"}}` to its remote's main and
  `project.fetch("c")` runs; c's sandbox command then raises `cli.Refused` holding `with Node 24`; after
  `image.for_project("c")` its record equals `{"node": "24", "tag": <d's tag>}` (the same text, so the same tag, already
  built) and c's sandbox command holds that tag.
- [x] Same walk: after its builds, no `image-build-*.log` is left in the state folder (a build that exits 0 removes its own
  log), and no `image-build.log` is written.
- [x] rudnik/verbs/step.py's `_image` fetches the project and calls `image.for_project(f.project)` before `run(f)` at the
  building and gated steps alone, catching `image.Failed` alone, as ## What gives it; rudnik/gate.py, rudnik/handover.py,
  rudnik/review.py and rudnik/steps.py are not changed.
- [x] `test_the_image_text_follows_the_seats_and_is_built_once` (spec 55's walk) passes unchanged: a `from` project's record
  is still `{"from": <base>, "tag": <tag>}` and its moved base is still refused naming `rudnik image a`.
- [x] The lines this spec adds under rudnik/ (after `just fmt`) are granted by one new file `tests/grants/276-a-node-project-runs-the-node-it-asks-for-again.txt` (spec
  262) holding the one line `rudnik +<n> a Node project runs the Node it asks for`, n exactly that growth (the build of this
  text as spec 252 grew rudnik/ by 60: image.py +28, mounts.py +23, sandbox.py +1, verbs/image.py +2, verbs/step.py +4,
  gate.py +1, handover.py +1; this text moves the build into verbs/step.py's `_image`, about +12 there and none in gate.py
  or handover.py, so about +66; at most 72). tests/test_module_budget.py is
  not edited, and `RUDNIK_LINES_BEFORE_143` does not change. The core still imports one way (image imports neither gate nor
  handover).
- [x] tests/test_image.py, tests/test_image_edges.py, tests/test_sandbox.py, tests/test_sandbox_edges.py, tests/test_gate.py,
  tests/test_build.py, tests/test_tree.py, tests/test_tree_give.py, tests/test_loop.py, tests/test_loop_in_process.py,
  tests/test_steps.py, tests/test_stops.py,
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
- tests/test_image.py
- tests/grants/276-a-node-project-runs-the-node-it-asks-for-again.txt

## Depends on
262-a-specs-line-grant-is-a-file-of-its-own
# 262 makes tests/grants/: this spec's grant is a file there, so no landing meets a merge of the budget file.

## Size
About +66 lines under rudnik/ (at most 72): this text was built as spec 252 (trial +52, `just check` passed: 451 tests;
+60 after its one review finding was fixed), lost its landing to the budget file's merge, and was rewritten here with its
grant in a file of its own; the build moved from give and the gate's fetch into one step-start `_image` (+12 in
verbs/step.py, -2 in gate.py and handover.py). +100 in the walk. The diff only grows: a Node the project names, where the
image had one fixed Node.

## Out of scope
- An exact patch version (`.nvmrc` `22.11.0` runs the newest 22.x), `.node-version`, `.tool-versions` and `mise.toml`: a
  later spec if a project needs them.
- Choosing among the alternatives of a range (`>=20 <21 || >=22` runs 20, its first number).
- A Node installed on the host (the live kit's nvm/fnm/mise trees): the gate runs in the image, never on the host.
- Other callers of the sandbox (doctor's proof, the rehearsal): they keep `mounts._image`'s refusal and its `rudnik image`
  advice; only a feature's building or gated step builds a missing image, at its start.
- Sweeping old failed build logs from the state folder: each is small and named by the answer that failed on it.
