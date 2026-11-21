# The README names the plug-ins and how to install them

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd: `plugins/` ships eight packages (alerts, analysers, board,
gpu, lock, night, update, workers), and nothing a stranger reads names them. The README never says "plug-in", `install.sh`
installs the checkout alone (`uv tool install --force "$checkout"`, or `pipx install --force`), and `docs/plugins.md` is four lines
saying the page is the fragments in `docs/plugins.md.d/`, printed by `just plugins-md`. Those fragments say how a plug-in hooks in
(verbs, ticks, what happened, judges, holds), not what each of the eight packages does. The README's **Update** line, `./install.sh`
again, also takes away any plug-in installed beside the kit: `--force` reinstalls the tool with nothing else.

Verified the same day in a throwaway uv tool folder: from the checkout,
`uv tool install --force . --with ./plugins/board --with ./plugins/night` installs the kit with both, and `rudnik help` lists
`board` and `night` with `(rudnik-board)` and `(rudnik-night)` after them.

The change, README.md only:
- A `## Plug-ins` section before `## Developing` (spec 154): one sentence (each folder in `plugins/` is a package that adds verbs,
  ticks or judges; the kit runs without any of them; `just plugins-md` prints how one hooks in), one line per plug-in with its
  folder and what it adds, taken from its `pyproject.toml` description (the README line is where what each one does is written),
  and one fenced line:
  `uv tool install --force . --with ./plugins/board --with ./plugins/night   # the kit with two plug-ins`.
- The **Update** line says to run that install line, with the same plug-ins, after `./install.sh`.

## Acceptance
- [x] Test first: extend `test_every_command_the_readme_shows_is_one_the_kit_has` in `tests/test_readme.py`. The README's
  `## Plug-ins` section names every folder of `plugins/` as `plugins/<name>`, and names no folder that is not there; every
  `./plugins/<name>` in a fenced line is a folder holding a `pyproject.toml`; the **Update** line names `--with`. On the kit as it is,
  the README has no `## Plug-ins` section.
- [x] `tests/test_readme.py` and `tests/test_plugins.py` pass.
- [x] Bounded growth: README.md grows by no more than 13 lines; `README_MAX_LINES` grows by this change's lines, its comment saying so.

## Files
- README.md
- tests/test_readme.py

## Size
~13 lines in README.md, ~10 in tests/test_readme.py

## Depends on
- 154-a-developer-gets-the-gates-tools-with-one-command-and-every-push-runs-the-gate (the `## Developing` section this one sits before, and the dated README bounds it takes out)

## Out of scope
`install.sh` installing plug-ins, or keeping the ones a box has across an update: a flag for it is a new mechanism, and the README
line does it. A pipx line: `install.sh` prefers uv, and pipx's `inject` was not tried. Generating `docs/plugins.md` from its
fragments into the tree: the fragments are there so two features never edit one file. A per-package page in `docs/plugins.md.d/`:
each package's one line in the README, from its `pyproject.toml` description, is what it does.
