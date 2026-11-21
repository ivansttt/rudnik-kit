# A sandbox joins only an internal network whose proxy names its call's hosts

## What
Split from 180-a-sandbox-reaches-only-the-hosts-its-call-needs. Its work so far is the tag archive/180-a-sandbox-reaches-only-the-hosts-its-call-needs: reuse what holds (its `_egress`, `_ending`, `_asked`, `_close_egress`, `_allowed` and `_url_host` in rudnik/sandbox.py, its vendor `hosts` rows and its doctor `_hosts` check). Leave out its `sandbox.run` setup change and its `_swept` network sweep (see Out of scope).

Each `sandbox.wrapper(tree, kind, home, deps, hosts=[...])` block of a kind with network draws one call name `<name>` (as `_name(kind)` draws a container's) and holds, for the length of the block:
- an internal network `rudnik-egress-<name>`, created with `network create --internal` and the owner label;
- a proxy container `<name>-egress`, started with `run --detach --rm` and the owner label on the runtime's default network (`podman` for podman, `bridge` for docker), so the proxy alone has a route out, then joined to `rudnik-egress-<name>` with `network connect`. It mounts rudnik/egress.py (spec 208's stdlib-only proxy) read-only and runs it on the project's image as `python3 -I <mounted path> 3128 HOST...`.

The proxy's HOST list is, without repeats: the `hosts` the wrapper was given (the seat's vendor hosts), the host of the project's git origin (an https URL or a scp-like `user@host:path`; none for a local path), and `[network] allow` from config.toml, which defaults to the registries pypi.org, files.pythonhosted.org, registry.npmjs.org, proxy.golang.org, repo.maven.apache.org and api.nuget.org. A given `allow` replaces the registries; a value that is not a list of host names is refused, naming config.toml. With `allow = ["*"]` the block holds no network and no proxy.

Every container the block wraps carries `--network rudnik-egress-<name>` and no other network, and `HTTPS_PROXY` and `HTTP_PROXY` set to `http://<name>-egress:3128`. Leaving the block, however it is left, ends its containers, then the proxy, then removes the network; an exception that left the block is raised again with a note when an end failed too. With `["*"]` a build line has no `--network` of the kit's own and no proxy variable. A kind without network (the gate's check sandbox) keeps `--network none` and gets no proxy.

rudnik/creds.py passes the seat's vendor `hosts` into the wrapper. A vendor row with no `hosts` gives an empty list there (the proxy then passes the git host and the registries only); `rudnik doctor` is what fails it.

Each vendor in rudnik/vendors.toml.d names its `hosts` (claude: api.anthropic.com; codex: chatgpt.com, auth.openai.com, api.openai.com; kimi: api.moonshot.ai; deepseek: api.deepseek.com; any other vendor there, its API host), with one comment line saying what `hosts` is. `rudnik doctor` (rudnik/verbs/doctor.py) gains a check `hosts` that fails, naming each vendor whose row has no non-empty `hosts` list, and passes naming how many vendors it read; `hosts` joins the CHECKS of rudnik/verbs/report.py after `git`.

Where the code goes. rudnik/sandbox.py is at 395 lines and its ceiling in tests/test_module_budget.py is 400 (no tests/module_ceilings.toml; none is added). rudnik/creds.py is at 400. Neither ceiling moves. The egress work (the registries, the host list, the network and proxy start and end, the runtime query helper) goes in a new module, rudnik/reach.py, which imports conf, project, mounts and sweep and never sandbox, so the core still imports one way. sandbox.py only wires it into `wrapper` and `_container`, and stays at 400 lines or fewer (move its own end-on-exit block into reach's `_ending`, as the archive did, to make room). creds.py's change is net zero lines: a `hosts(table, seat)` in reach reads the row, and creds passes it on the wrapper line, giving back any line the formatter adds (for example by folding a two-line comment).

Other suites' fake runtimes see the new calls. tests/test_call_edges.py, tests/test_creds.py, tests/test_creds_edges.py and tests/test_doctor.py may teach their fakes the proxy's `run --detach`, `network create`, `network connect` and `network rm`, and the stand-in wrappers in test_creds.py and test_creds_edges.py take `hosts` and pass it on, as the archive did. No assertion in those files changes.

rudnik/ grows by this spec's ## Size. tests/test_module_budget.py's `RUDNIK_LINES_BEFORE_143` rises by 180 from the value main holds when this builds (10656 once 208 has landed), with one comment line directly above it in the file's own form: `# spec 209's ## Size, 20 Nov 2026, a call's own internal network and proxy (209): +180.` Nothing else in that file changes.

tests/test_egress.py (spec 208's lock, as 210 left it) pins the bound: `lines.index("RUDNIK_LINES_BEFORE_143 = 10656")` with the 208 grant on the line directly above, so raising the bound breaks it (the gate's last red). This spec changes that closing stanza alone: it finds the one line that starts with `RUDNIK_LINES_BEFORE_143 = ` and asserts the 208 grant line, word for word as today, is one of the unbroken `#` lines directly above it. Its other assertions do not change.

README.md is at 152 lines, the README_MAX_LINES of tests/test_readme.py (the gate's other red). The README change rewrites the sandbox bullet that begins `A sandbox can reach the network` in place, and README.md stays at 152 lines or fewer; README_MAX_LINES does not move.

## Size: ~180 lines
Bounded growth: rudnik/ grows by at most 180 lines. Measured from the 180 archive: sandbox.py +161, of which about 20 (the setup run, the network sweep) are left out here; about 10 lines of overhead for the new module; doctor +18; report +1; creds 0.

## Acceptance
- [ ] Test first: extend `test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits` in `tests/test_sandbox.py`, with the fake runtime it already uses. A build made through `sandbox.wrapper(..., hosts=["api.anthropic.com"])` joins only `rudnik-egress-<name>`. The fake runtime was asked to create that network with `--internal`, to start `<name>-egress` with `--detach` on its default network running rudnik/egress.py with port 3128 and a host list holding api.anthropic.com and the registries, and to connect `<name>-egress` to `rudnik-egress-<name>`. The build's line carries `HTTPS_PROXY` and `HTTP_PROXY` naming `<name>-egress:3128`. Two wrapper blocks open at once get two different networks and two different proxies. Leaving the block ends the proxy and removes the network. With `[network] allow = ["*"]`, the build line has no `--network` of the kit's own and no proxy variable, and the runtime was asked for no network and no proxy. The gate's check sandbox still has `--network none`. The test reads no name after a `with` block that an exception left: whatever it checks after such a block (the two blocks' calls, the proxies asked) is bound before the block opens (for example `pair: list[str] = []`) or checked inside it, so basedpyright reports no reportPossiblyUnboundVariable, nor any other rule the gate blocks on, in tests/test_sandbox.py.
- [ ] The egress work lives in `rudnik/reach.py`, which does not import `rudnik.sandbox`. `rudnik/sandbox.py` and `rudnik/creds.py` stay at 400 lines or fewer, and no tests/module_ceilings.toml is added.
- [ ] Each vendor in `rudnik/vendors.toml.d` names its `hosts`, and creds passes the seat's `hosts` into the wrapper. `rudnik doctor` has a `hosts` check that fails a vendor with none, naming the vendor, and `hosts` is in report.py's CHECKS.
- [ ] README.md says what a sandbox can reach (the seat's vendor hosts, the git host over HTTPS, the registries) and how `[network] allow` widens it, `["*"]` included.
- [ ] Bounded growth: `RUDNIK_LINES_BEFORE_143` in tests/test_module_budget.py rises by 180 from the value main holds, with the comment line above, and no other line of that file changes. tests/test_egress.py finds the bound by its name and the 208 grant among the comment lines above it, and README.md stays at 152 lines or fewer.
- [ ] `pytest tests/test_sandbox.py tests/test_module_budget.py tests/test_creds.py tests/test_creds_edges.py tests/test_call_edges.py tests/test_doctor.py tests/test_report.py tests/test_egress.py tests/test_readme.py -x` passes.

## Files
- rudnik/reach.py
- rudnik/sandbox.py
- rudnik/creds.py
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- rudnik/verbs/doctor.py
- rudnik/verbs/report.py
- README.md
- tests/test_sandbox.py
- tests/test_module_budget.py
- tests/test_call_edges.py
- tests/test_creds.py
- tests/test_creds_edges.py
- tests/test_doctor.py
- tests/test_egress.py

## Depends on
- 208-egress-proxy-passes-only-listed-hosts

## Out of scope
The proxy itself (spec 208). `sandbox.run`'s setup call keeps the network it has today. Removing networks that a killed kit process left behind (the archive's `_swept`) is a later spec.
