Each feature adds its own `<spec>.toml` here: one or more `[project.entry-points."<group>"]` tables of `name = "module:attr"` lines, and nothing else.
The build (../hatch_build.py) reads every `*.toml` here in file-name order and puts them together as the plug-in's entry points.
A name given twice in one group, or anything outside `project.entry-points`, fails the build.
