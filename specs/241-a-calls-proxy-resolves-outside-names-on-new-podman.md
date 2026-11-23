# A call's proxy resolves outside names on a new podman

## What
23 Nov 2026, `just rehearse --pair` on a test box (two fresh Arch VMs, podman 6.2.0 with netavark and aardvark-dns, a Claude
token and a DeepSeek key): both boxes installed, doctor passed every box check, and then every model call failed. doctor said
`MISS seat-claude: failed: API Error: Couldn't connect through your proxy (ERR_PROXY_TUNNEL)` and the same for `seat-deepseek`;
the box that took a spec built it round after round without a landing. The same README on Ubuntu 24.04 (podman 4.9) landed the
demo. On Fedora 43 (podman 5.8) the same layout is used.

Cause, read inside the Arch guest while a call ran: the proxy container `<name>-egress` (rudnik/reach.py `egress`) starts on the
default `podman` network and is then joined to the call's `network create --internal` network. That network runs its own
aardvark-dns, and podman writes it first in the proxy's /etc/resolv.conf (a `nameserver` line holding that network's gateway address, then the box's own resolvers).
The internal network's aardvark-dns does not forward outside names: it answers NXDOMAIN at once, so the resolver never asks the
next server. `socket.getaddrinfo("api.anthropic.com", 443)` in the proxy raised `gaierror(-2, 'Name or service not known')`,
rudnik/egress.py `_reach` failed, and the proxy answered every CONNECT with `502 Bad Gateway` (`UNREACHED`).

Proved by hand in the same guest, with the kit's image and its egress.py: an internal network made with `--disable-dns` leaves
the proxy's /etc/resolv.conf holding the box's resolvers alone, and a client on that network given `--add-host
<proxy>:<the proxy's address on the network>` and `HTTPS_PROXY=http://<proxy>:3128` reached https://api.anthropic.com/ (HTTP
404 from its root) where today's layout gave `CONNECT tunnel failed, response 502`.

In rudnik/reach.py:
- `egress(runtime, tree, call, allowed_hosts)` yields the joins of the block's containers instead of None: `([], {})` when
  `allowed_hosts` is None; otherwise `(["--network", network, "--add-host", f"{proxy}:{address}"], dict.fromkeys(PROXY_VARIABLES,
  f"http://{proxy}:{EGRESS_PORT}"))`. The variables keep naming the proxy by its container name.
- With podman, the `network create` call holds `--disable-dns` right after `--internal`, so the network runs no DNS server of its
  own. With docker the call is unchanged (docker has no such flag).
- After `network connect`, a new `_address(runtime, proxy, network)` asks `_ask(runtime, "inspect", "--format", "json", proxy)`
  and returns `[0]["NetworkSettings"]["Networks"][network]["IPAddress"]`. A failed inspect, an answer that is not that JSON, or a
  blank or absent address raises `Cannot("<runtime> could not read the address of <proxy> on <network>: <stderr or what was
  read>")`; it runs inside the `ending(...)` block, so the proxy is ended and the network removed, as for a failed connect.
- `joins(call)` is removed (rudnik/sandbox.py is its one caller).

In rudnik/sandbox.py `wrapper`: the line `joins = reach.joins(own) if passes is not None else ([], {})` goes, and the `with` takes
`reach.egress(runtime, tree, own, passes) as joins`; `wrap` reads `joins` as today. sandbox.py stays at 400 lines or fewer.

## Acceptance
- [x] Test first: extend `test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits` in tests/test_sandbox.py, in its
  spec 211 part (the `sb.wrapper(..., hosts=["api.anthropic.com"])` block). The fake runtime's `network connect` records an
  address for the container on that network (any fixed made-up address per container and network), and its container `inspect --format json` view carries
  `NetworkSettings.Networks.<network>.IPAddress` for the networks the container joined. The walk asserts: the `network create`
  call holds `--internal` and `--disable-dns`; a container `inspect` of the proxy comes after its `network connect`; the built line
  holds `--network <network>` and `--add-host <proxy>:<the recorded address>`, and its `HTTPS_PROXY` and `HTTP_PROXY` still read
  `http://<proxy>:3128` (the test's `_egress` helper keeps passing). On main the walk fails: no `--disable-dns`, no `--add-host`.
- [x] Same walk, beside its failed `network connect` case (`runtime.control(network_fail="connect")`): the fake runtime answers
  the proxy's `inspect` with no address for the network (a new control key, say `no_address`). Entering the block raises `Cannot`
  whose text holds `could not read the address of`, the body never runs, the proxy is ended and the network removed.
- [x] rudnik/reach.py defines no function named `joins`; `rg -n "reach.joins" rudnik plugins tests` finds nothing.
- [x] rudnik/sandbox.py holds 400 lines or fewer.
- [x] tests/test_module_budget.py raises `RUDNIK_LINES_BEFORE_143` by the lines rudnik/ grows (at most 15), with the comment
  line `# a call's proxy resolves outside names on a new podman (241): +<n>.` placed among the unbroken comment lines above the
  constant and directly above `# doctor names the reboot a kernel upgrade needs (226): +12.`, which stays the line directly above
  the constant (tests/test_doctor.py reads it there); no other line of that file changes.
- [x] `pytest tests/test_sandbox.py tests/test_egress.py tests/test_module_budget.py tests/test_doctor.py tests/test_creds.py tests/test_call_edges.py -x` passes.
- [ ] **you:** after landing, `just rehearse --pair` on a box with /dev/kvm, a Claude token and a second family: does doctor's
  `seat-claude` line read OK on both Arch guests?

## Files
- rudnik/reach.py
- rudnik/sandbox.py
- tests/test_sandbox.py
- tests/test_module_budget.py

## Depends on

## Size
about +12 lines in reach.py (the address read and its failure), -2 in sandbox.py, about +40 in the walk and its fake runtime.

## Out of scope
- docker's network layout: docker has no `--disable-dns`, and no docker box was rehearsed.
- tools/rehearse*.py: the harness is not at fault here.
- rudnik/egress.py: the proxy is right; its resolver was given the wrong server.
