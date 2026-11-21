## `rudnik.ticks`: work once a tick

The entry point resolves to a module or object with `tick(project_name: str) -> None`. After the core's own
ticks (`rudnik.ticks`) have run, `loop.tick` calls every plug-in tick once per project, sorted by package
then entry point name; the return value is ignored. One that fails to load or raises is one stderr line,
`rudnik: <project>: tick <package> <entry name>: <error>`, and the tick goes on. A plug-in never makes
the core skip a tick.[^c5]

[^c5]: rudnik/loop.py "tick {cli.package(entry)} {entry.name}: {cli.fault(err)}"
