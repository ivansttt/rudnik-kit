## Sending a landed spec back

The one exception to "a plug-in never writes the core's files": a plug-in may send a landed spec back to
`ready` with `order.change(repo, lambda lines: lines.reopen(spec, sha), message)`, and never edits the
order's text itself.[^c94a] The spec's one line must read `landed <sha>` with that very sha; it then reads
`<spec> ready` and moves just above the first ready line, so it is built again before newer work.[^c94b]
No line for the spec, two lines for it, or another landing changes nothing, and the change returns False
with nothing pushed.[^c94c][^c94d]

[^c94a]: rudnik/order.py "def reopen(self, spec: str, sha: str) -> None:"
[^c94b]: rudnik/order.py "Spec's one line, landed at sha, back to ready just above the first ready line; Lost on anything else."
[^c94c]: rudnik/order.py "if len(named) != 1 or found[named[0]] != (spec,"
[^c94d]: rudnik/order.py "False, with nothing pushed, when apply finds the spec taken or the claim lost."
