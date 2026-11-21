## `rudnik.runners`: a plug-in runs the gate's check

One installed runner may run a feature's gate check its own way, for instance spread over other boxes, and the core
still judges its answer as a gate's line.[^r103-1] Its entry point resolves to a module or object with `run(project_name:
str, spec: str, merge: str, base: str, check: Callable[[Sequence[str]], str]) -> str`.[^r103-2] `check(units)` is the
core's own `gate.check` of this merge on this box, with `only` set to the given units; no units means the whole
check.[^r103-3] With no runner installed the gate runs the check itself, and with two or more it answers `cannot` and runs
nothing.[^r103-4] The runner's string is stripped of the whitespace around it, and its first word ends at the first
whitespace character of any kind.[^r103-5] A line whose first word is not `green`, `red` or `cannot`, and is not a wait the gate's check gave, a `green` with more
after it, a non-string result, or a runner that fails to load or raises answers `raised runner <package> <entry name>: <error>`. That is a
gate that gave no verdict, never green.[^r103-6][^r103-7] A wait stands only when it is, stripped, a line the runner's own
`check` returned in this run: a runner that invents a kill or a clock, or turns its check's line into another, answers `raised`.[^r103-9] The verdict the gate records is the line's first word by the same
rule, whoever wrote the line; the gate's own wait records its code (`killed`, `out-of-time`).[^r103-8]

[^r103-1]: specs/103-a-plug-in-runs-the-gates-check.md "After this, one installed plug-in may run a feature's gate check its own way, for instance spread over other boxes"
[^r103-2]: specs/103-a-plug-in-runs-the-gates-check.md "run(project_name: str, spec: str, merge: str, base: str, check: Callable[[Sequence[str]], str]) -> str"
[^r103-3]: rudnik/gate.py "check(f.project, f.repo, merge, main, scratch, units)"
[^r103-4]: rudnik/gate.py "cannot two gate runners are installed: {names}"
[^r103-5]: rudnik/gate.py "first = line.split(maxsplit=1)[0] if line else"
[^r103-6]: rudnik/gate.py "raised runner {cli.package(entry)} {entry.name}: {cli.one_line(cli.fault(err))}"
[^r103-7]: rudnik/loop.py "no-verdict"
[^r103-8]: rudnik/gate.py "verdict = line.split()[2] if line.startswith(WAITING) else line.split()[0]"
[^r103-9]: rudnik/gate.py "or line in map(str.strip, gave)"
