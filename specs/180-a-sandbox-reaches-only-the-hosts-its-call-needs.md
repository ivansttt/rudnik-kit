# 180 — A sandbox reaches only the hosts its call needs

## What
20 Nov 2026: a team asks what a build sandbox can reach. Today a build or review sandbox has the whole network (README "What
it does to your repository": "A sandbox can reach the network"). After this, a sandbox with network has no route out except
through its call's own proxy.

Each call that has network (a `sandbox.wrapper` block, and a `sandbox.run` of kind `setup`) gets three things:
1. its own internal network, `<runtime> network create --internal rudnik-egress-<name>`, labelled with `OWNER_LABEL`;
2. its own proxy container, named `<name>-egress`, labelled with `OWNER_LABEL`, from the call's image (it has python3, because
   image.DISTRIBUTION installs it). The proxy is joined to that internal network and to the runtime's default network. It runs
   `rudnik/egress.py`, mounted read-only, with `python3 -I`, and takes the call's allow list as arguments;
3. a sandbox joined to that internal network alone (`--network rudnik-egress-<name>`, never the default network), with
   `HTTPS_PROXY` and `HTTP_PROXY` set to `http://<name>-egress:3128`.

The internal network has no route out, so a client that ignores the proxy variables reaches nothing. Proxy and network belong to
the call. No other call's sandbox is on that network, so a sandbox can reach only its own call's proxy and its own call's list.
Leaving the block or the run ends the proxy and removes the network, and `sandbox.sweep` removes any a dead kit left behind.

The proxy is plain HTTP: it handles CONNECT and nothing else. A CONNECT to a host on the list is passed, both ways. A CONNECT to
any other host, and every request that is not a CONNECT (plain-HTTP absolute-form included), gets 403. The list is:
- the `hosts` of the seat's vendor. `creds.box` knows the seat and passes `seats.table()[seat]["hosts"]` to `sandbox.wrapper` as
  a new keyword `hosts`. A `setup` run has no seat and passes none;
- the host of the project's `remote.origin.url`, read from either an https or an ssh URL. It is reached over HTTPS only;
- `[network] allow` in `config.toml`. It defaults to the package registries pypi.org, files.pythonhosted.org,
  registry.npmjs.org, proxy.golang.org, repo.maven.apache.org and api.nuget.org.

`[network] allow = ["*"]` gives back today's whole network: no internal network, no proxy container and no proxy variables. The
sandbox runs on the runtime's default network, as it does at HEAD. The gate's check (kind `gate`) runs with `--network none`, as
today. With `sandbox = "none"` there is no container, so no proxy.

## Acceptance
- [ ] Test first: extend `test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits` in `tests/test_sandbox.py`,
  with the fake runtime it already uses:
  - A build made through `sandbox.wrapper(..., hosts=["api.anthropic.com"])` joins only `rudnik-egress-<name>`. The fake
    runtime was asked to create that network with `--internal` and to start `<name>-egress` on it. The build's line carries
    `HTTPS_PROXY` and `HTTP_PROXY` naming `<name>-egress:3128`.
  - Two wrapper blocks open at once get two different networks and two different proxies.
  - Leaving the block ends the proxy and removes the network.
  - The walk runs `egress` in-process on a local port with that list, its upstream connect pointed at a local listener, and
    no test reaches the internet. A CONNECT to `api.anthropic.com:443` is passed: bytes go through both ways. A CONNECT to
    `example.com:443` gets 403, and so does a plain `GET http://api.anthropic.com/`.
  - With `[network] allow = ["*"]`, the build line has no `--network` of the kit's own and no proxy variable, and the runtime
    was asked for no network and no proxy.
  - The gate's check sandbox still has `--network none`.
- [ ] Each vendor in `rudnik/vendors.toml.d` names its `hosts`. `rudnik doctor` fails a vendor with none, naming the vendor.
- [ ] README.md says what a sandbox can reach (the seat's vendor hosts, the git host over HTTPS, the registries) and how
  `[network] allow` widens it, `["*"]` included.
- [ ] The proxy is the standard library alone (no new dependency) and one module, `rudnik/egress.py`. It lives and ends with its
  call.

## Files
- rudnik/egress.py
- rudnik/sandbox.py
- rudnik/creds.py
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- rudnik/verbs/doctor.py
- tests/test_sandbox.py
- README.md

## Size
~140 lines in rudnik: ~60 for egress.py, ~60 in sandbox.py for the network and proxy around a call, ~10 in creds.py and
doctor.py. ~40 in the walk.

## Out of scope
- Filtering by path or method inside TLS: the proxy sees only the host name.
- Plain HTTP and SSH out of a sandbox: both are refused unless `allow = ["*"]`. Git reaches the project's host over HTTPS.
- The gate's check: it keeps `--network none`.
