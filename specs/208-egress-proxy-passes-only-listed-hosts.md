# rudnik/egress.py: a stdlib proxy that passes HTTPS to listed hosts and refuses all else

## What
Split from 180-a-sandbox-reaches-only-the-hosts-its-call-needs, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/180-a-sandbox-reaches-only-the-hosts-its-call-needs on GitHub: reuse what holds.

One module, rudnik/egress.py, using the standard library alone (no new dependency). It is an HTTP proxy that runs for the length of one call: it starts on a given address and port with a list of allowed hosts and ends when its caller ends it. A CONNECT to an allowed host on port 443 opens a tunnel to the upstream and passes bytes both ways until either side closes. A CONNECT to a host not on the list gets 403. So does a CONNECT to an allowed host on any port other than 443, because the git host and every other host are reached over HTTPS only. A plain HTTP request (for example `GET http://api.anthropic.com/`) gets 403. Host names are compared case-insensitively. If the upstream connect to an allowed host fails (the name does not resolve, the connection is refused, or it is not made within 30 seconds), the client gets `502 Bad Gateway` and its connection is closed. The proxy keeps serving the next request. The upstream connect can be pointed elsewhere so a test reaches no internet. It runs as `python -m rudnik.egress PORT HOST...` (for example `python -m rudnik.egress 3128 api.anthropic.com github.com`), which is how the sandbox's `<name>-egress` container starts it. The stopped work's module (archive/180-a-sandbox-reaches-only-the-hosts-its-call-needs:rudnik/egress.py, 122 lines) already has the 403, the 502 with its 30-second connect bound, and the two-way pipe. Reuse it, and add the port-443 rule and the PORT argument.

rudnik/ is at 10,546 counted lines on main, exactly the bound in tests/test_module_budget.py (RUDNIK_LINES_BEFORE_143 = 10526, plus 20). This spec raises that bound by its measured ## Size: RUDNIK_LINES_BEFORE_143 goes from 10526 to 10656, with one comment line above it in the file's own form: `# spec 208's ## Size, 20 Nov 2026, a call's egress proxy, 122 lines in the 180 archive (208): +130.` Nothing else in tests/test_module_budget.py changes.

## Size: ~130 lines
Bounded growth: rudnik/ grows by at most 130 lines, all of them rudnik/egress.py. Measured from the stopped work's module (122 lines), plus the port-443 rule and the PORT argument.

## Acceptance
- [x] Test first: tests/test_egress.py runs `egress` in-process on a local port with the list ["api.anthropic.com"], its upstream connect pointed at a local listener, and no test reaches the internet. A CONNECT to `api.anthropic.com:443` is passed and bytes go through both ways. A CONNECT to `example.com:443` gets 403, a CONNECT to `api.anthropic.com:22` gets 403, and a plain `GET http://api.anthropic.com/` gets 403. With the upstream connect pointed at a local port where nothing listens, a CONNECT to `api.anthropic.com:443` gets 502 and its connection is closed, and the next CONNECT, with the upstream pointed back at the listener, is passed. Ending the proxy closes its listening port.
- [x] The proxy is the standard library alone (no new dependency) and one module, `rudnik/egress.py`, runnable as `python -m rudnik.egress PORT HOST...`. It lives and ends with its call.
- [x] tests/test_module_budget.py sets RUDNIK_LINES_BEFORE_143 to 10656 with the comment line `# spec 208's ## Size, 20 Nov 2026, a call's egress proxy, 122 lines in the 180 archive (208): +130.` directly above it, and no other line of that file changes.
- [x] `pytest tests/test_egress.py tests/test_module_budget.py -x` passes.

## Files
- rudnik/egress.py
- tests/test_egress.py
- tests/test_module_budget.py

## Depends on
-

## Out of scope
Starting the proxy in a container, the per-call internal network, the proxy variables on the build line, the vendors' `hosts` and the doctor check: all of these are 209-sandbox-joins-only-its-calls-egress-network. Looking inside TLS, any request other than CONNECT, and a host list read from settings are not part of this spec.
