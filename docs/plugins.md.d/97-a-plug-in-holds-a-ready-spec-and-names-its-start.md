## `rudnik.holds` and `rudnik.starts`: holding a ready spec and naming its start

A hold keeps a ready spec from being taken on this box, as a spec that needs a GPU on a box without one. Its
entry point in `rudnik.holds` resolves to a module or object with `hold(project_name: str, spec: str) -> str |
None`: a reason this box must not take the spec now, or None.[^h1] A start names where a feature's branch begins,
as a spec whose build starts from its locked tests. Its entry point in `rudnik.starts` resolves to one with
`start(project_name: str, spec: str) -> str | None`: a ref on the project's remote, or None.[^h2]

Both are asked as the tick picks the first ready spec, only for a spec that is free to take, and never while the
order's commit is made.[^h3] Each group is asked in order of package, then entry point name, as plug-in ticks
are.[^h4] A spec any hold holds is passed over.[^h5] For a spec no hold held, the one start that answers has its
ref fetched into the kit's clone and peeled to a commit, and the feature's branch, and its status's `base`, starts
at that commit; when no start answers, it starts at origin/main as before.[^h6][^h7]

A start that cannot be used is a hold for that tick: two or more starts answering for one spec, a ref that cannot
be fetched (its fetch fails, times out or cannot even be run), or one that is no commit (a tag on a blob or a
tree) pass over the spec with one stderr line.[^h8][^h9][^h12]
A plug-in that fails to load, raises, or answers anything but a string or None holds the spec too, with the line
`rudnik: <project>: hold <package> <entry name>: <error>` (or `start ...`), so a broken plug-in never lets through
a spec it was meant to hold.[^h10] A spec passed over takes no slot: the same tick goes on to the next ready spec,
and asks nothing about the passed one again until the next tick, so each line is written once per tick.[^h11] A
held or passed spec is no stop and writes nothing: it stays `ready` on the order for another box or a later tick.

[^h1]: rudnik/cli.py "PLUGIN_HOLDS = "rudnik.holds""
[^h2]: rudnik/cli.py "PLUGIN_STARTS = "rudnik.starts""
[^h3]: rudnik/take.py "if w[:2] not in order.READY or each in passed or not _free(each, lines, read):"
[^h4]: rudnik/cli.py "return sorted(asked, key=lambda entry: (package(entry), entry.name))"
[^h5]: rudnik/take.py "if held(name, each) is None:"
[^h6]: rudnik/take.py "name, "rev-parse", "--verify", "-q", f"{here}^{{commit}}""
[^h7]: rudnik/take.py "return "origin/main""
[^h8]: rudnik/take.py "two or more starts for {each}"
[^h9]: rudnik/take.py "raise _Pass(f"{who} is no commit: {done.stderr.strip()}")"
[^h10]: rudnik/take.py "raise _Pass(f"{who}: {cli.fault(err)}") from err"
[^h11]: rudnik/take.py "a spec passed over joins passed and is not asked about again this tick."
[^h12]: rudnik/take.py "raise _Pass(f"{who}: {err}") from err"
