# The demo project is named rudnik-demo

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd: `rudnik demo` makes its bare remote as
`<folder>/origin.git` (`BARE = "origin.git"` in `rudnik/verbs/demo.py`), and a project takes its name from the last part of its
remote's path, so the demo project is called `origin`. `rudnik demo` prints "origin: ..." and `rudnik status` shows "origin: 0
landed"; its state is `~/.local/state/rudnik/origin/`, and the gate runs `git rev-parse origin/main` in a project named `origin`. A
stranger's first project carries the name of git's default remote, and every line about it reads like a line about a remote.

The change: `BARE = "rudnik-demo.git"`, so the project is `rudnik-demo`. The demo's README line ("Its remote is `origin.git` here")
names the new folder. Nothing else in the demo changes; `origin` as git's remote (`origin/main`) stays.

The rehearsal reads the demo where the guest leaves it, so it follows: `DEMO_REMOTE` in `tools/rehearse.py` (line 59) becomes
`"rudnik-demo/rudnik-demo.git"`, or a real rehearsal of a demo that landed finds no demo remote (`tools/rehearse_judge.py`
`_judge_landing`). The local name the evidence is copied to (`{evidence}/origin.git`, rehearse.py:86 and rehearse_judge.py:274)
is the harness's own and stays. The fake guest in `tests/test_rehearse.py` leaves what the real demo now leaves: its docstring
(lines 39-40) names `~/rudnik-demo/rudnik-demo.git` and `~/.local/state/rudnik/rudnik-demo/ledger.jsonl`, `demo()` makes
`home / "rudnik-demo" / "rudnik-demo.git"` (line 2081), and its ledger rows and folder (lines 2125, 2133) name `rudnik-demo`.
The `origin` remote added at line 2581 is git's remote and stays.

## Acceptance
- [x] Test first: extend `test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line` in `tests/test_demo.py`. The bare
  remote is `<folder>/rudnik-demo.git`, `"rudnik-demo"` is in `project.projects()` and `"origin"` is not, and the feature it starts
  is `feature.start("rudnik-demo", ...)`. The paths in `test_demo_needs_no_git_identity...` follow. On the kit as it is, the
  project is `origin`.
- [x] `tests/real/test_real.py` reads the demo remote and its state at `rudnik-demo.git` and `rudnik-demo/` (lines 206, 212, 320);
  `git grep -n 'origin\.git' rudnik tests` prints nothing and exits 1.
- [x] `tools/rehearse.py` fetches the demo remote from `rudnik-demo/rudnik-demo.git`; `tests/test_rehearse.py`'s fake guest leaves
  it there, and `pytest tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems -x` passes.
- [x] `tests/test_demo.py` passes.
- [x] Bounded growth: no file grows by more than 1 line.

## Files
- rudnik/verbs/demo.py
- tests/test_demo.py
- tests/real/test_real.py
- tools/rehearse.py
- tests/test_rehearse.py

## Size
~2 lines in rudnik/verbs/demo.py, ~8 changed in tests/test_demo.py, 3 in tests/real/test_real.py, 1 in tools/rehearse.py, ~5 changed
in tests/test_rehearse.py (lines 39, 40, 2081, 2125, 2133)

## Out of scope
Specs 038 and later name `origin.git` as the demo was on their day; specs keep their history. A demo named after its folder: the
folder may be any path, and a fixed name is the one `rudnik status` and the README can point at. The name the rehearsal gives its
local copy of the evidence (`origin.git` under its temporary folder) and `tools/rehearse_judge.py`, which reads that copy.
