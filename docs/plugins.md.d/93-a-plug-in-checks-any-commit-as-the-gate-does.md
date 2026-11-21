## A verdict on any commit

A plug-in that needs a verdict calls `gate.check` with a folder inside its project's state folder; any other folder
answers `cannot` and nothing is cloned or run.[^s93-1][^s93-2] The commit is set up with the network and checked with none, on
the project's own image, and the plug-in gets the gate's one line back.[^s93-3][^s93-4] The check's `RUDNIK_ONLY` is a request a
project's check may honour: it is set only when `only` names units.[^s93-5] The core's own `just check` honours it.[^s93-6]

[^s93-1]: rudnik/gate.py "def check("
[^s93-2]: rudnik/gate.py "cannot {folder} is not inside {home}"
[^s93-3]: rudnik/gate.py "set it up into deps with the network, then run the check in it with none"
[^s93-4]: rudnik/gate.py "project=project_name,"
[^s93-5]: rudnik/gate.py "join(only)} if only else {}"
[^s93-6]: justfile "units=(${RUDNIK_ONLY:-${FLEET_ONLY:-}})"
