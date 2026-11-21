# Each vendor names its hosts, creds passes them to the sandbox, doctor checks them

## What
Split from 209-sandbox-joins-only-its-calls-egress-network, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/209-sandbox-joins-only-its-calls-egress-network on GitHub: reuse what holds (its `reach.hosts`, its `reach.allowed` without the git host, and doctor's `_hosts`).

This spec builds on 211-209a-sandbox-egress-network. Start only once that spec is on main, because this spec passes `hosts` into the `sandbox.wrapper` keyword and the `rudnik/reach.py` that 211 adds. Until then the spec waits; it does not stop.

Each vendor table in `rudnik/vendors.toml.d` names its `hosts`: the API and login hosts its CLI calls. `reach.hosts(table, seat)` reads them and gives an empty list when a vendor names none. creds reads the seat's hosts and passes them to `sandbox.wrapper(..., hosts=...)`, which turns on the egress network for real calls.

The proxy's host list is the seat's hosts plus what `[network] allow` in config.toml says:
- With no `[network] allow`, the list adds the registries, as 211 has it.
- A finite `[network] allow = ["a.example", ...]` replaces the registries with its entries.
- `["*"]` keeps 211's whole-network path.
- A value that is not a list of non-empty host names is refused (`cli.Refused`) naming config.toml.

The proxy's list holds no git host. The kit hands the tree to the sandbox in bundles (rudnik/handover.py), so a call never needs one.

`rudnik doctor` gets a `hosts` check that fails a vendor with none. README.md says what a sandbox can reach.

## Depends on
- 211-209a-sandbox-egress-network

## Acceptance
- [x] Test first: in tests/test_creds.py, with the fake runtime, a seat's call goes through `sandbox.wrapper` with the hosts its vendor names. The proxy host list the runtime was asked for holds those hosts and the registries. With `[network] allow = ["a.example"]` in config.toml, the list holds the seat's hosts and a.example and no registry. With `[network] allow = [1]`, the call is refused with a message naming config.toml.
- [x] Each vendor in `rudnik/vendors.toml.d` names a non-empty `hosts`. rudnik/verbs/doctor.py's `_checks` yields a `hosts` check that fails a vendor with none, naming the vendor (shown in tests/test_doctor.py). `"hosts"` is in `CHECKS` in rudnik/verbs/report.py.
- [x] README.md says what a build or review sandbox can reach: its seat's vendor hosts and the package registries, through its call's own proxy. It also says that a finite `[network] allow = [...]` in config.toml replaces the registries and that `["*"]` gives the whole network. It names no git host. README.md stays at 152 lines or fewer (tests/test_readme.py's README_MAX_LINES does not change), so the builder makes room by tightening existing lines.
- [x] `rudnik/creds.py` stays at 400 lines or fewer. It is 400 on main, so the builder binds the seat's hosts in one line, keeps the `with sandbox.wrapper(...)` line within the formatter's width, and tightens a comment or docstring in creds.py to make room. No logic moves out of creds.py for this. tests/test_module_budget.py does not change: this growth fits inside the bound 211 raised.
- [x] `pytest tests/test_creds.py tests/test_creds_edges.py tests/test_call_edges.py tests/test_doctor.py tests/test_report.py tests/test_readme.py tests/test_module_budget.py tests/test_sandbox.py -x` passes.

## Files
- rudnik/creds.py
- rudnik/reach.py
- rudnik/vendors.toml.d
- rudnik/verbs/doctor.py
- rudnik/verbs/report.py
- README.md
- tests/test_creds.py
- tests/test_doctor.py
