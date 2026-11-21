## `rudnik.verbs`: a verb

The entry point's name is the verb, used exactly as written. It resolves (`ep.load()`) to a module or any
object with `main(args: list[str]) -> int`, the same as a core verb module: `main` gets the words after the
verb and its return value is the exit code. The first line of its `__doc__` is its line in `rudnik help`,
which lists the core's verbs first, then each plug-in verb as `<verb>  <first doc line>  (<package>)`.[^c1] A
`cli.Refused` it raises is one line on stderr and exit 2, as for a core verb.

`rudnik <verb>` looks in the core first. A plug-in verb with a core verb's name is never run and is left out
of `help`: no core verb is ever replaced.[^c2]

The package is the entry point's distribution name, or its module path when it has no distribution.[^c3]

**Two packages with one verb.** When two or more packages register a verb that is not a core verb,
`rudnik <verb>` runs neither: it prints `rudnik: verb '<verb>' is in more than one package: <a>, <b>; uninstall one`
(packages sorted) and exits 2. Discovery order never picks one.[^c4] `help` lists the verb once for each package.

A verb whose import raises, or that has no `main`, gives `rudnik: verb '<verb>' from <package>: <error>`
and exit 2.

[^c1]: rudnik/cli.py "{one_line(_plugin_doc(entry))}  ({owner})"
[^c2]: rudnik/cli.py "(verb, package, entry) of every plug-in verb no core verb shadows, sorted by verb then package."
[^c3]: rudnik/cli.py "return entry.dist.name if entry.dist is not None else entry.module"
[^c4]: rudnik/cli.py "is in more than one package: {owners}; uninstall one"
