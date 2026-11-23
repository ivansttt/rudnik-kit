# A joined box is told each plug-in's settings: the README lists them in one table, and `rudnik doctor` names an unset alerts url with the lines to add

## What
21 Nov 2026: `./install.sh --join` installs all eight plug-ins, and nothing tells the user how to set them. `[alerts] url` and `token`,
`[night] at`, `[seats.<name>] account` and the board's port and tunnel are written only in the plug-ins' docstrings. docs/plugins.md is
for plug-in authors. A joined box with no `[alerts] url` sends no alert and never says so. `rudnik alerts --test` knows ("alerts send
nowhere: config.toml has no [alerts] url"), but nobody runs it. The README's `plugins/workers` bullet is also wrong: it says "each feature
adds its entry points as one fragment", which describes the folder, not what the plug-in does.

One rule for every setting this spec writes down, in the README and in doctor's line. A setting is named `[table] key`, as in `[alerts] url`.
Its example is a `key = value` line under a `[table]` header line, such as `url = "https://ntfy.sh/<topic>"` under `[alerts]`. Never write
`[table] key = value` as one line to copy: that is not valid TOML, and a user who pastes it makes config.toml unreadable.

The change:

**1. README.md, `## Plug-ins`.** The eight bullets become one table with three columns: Plug-in | What it adds | Its settings. Each row
names its folder as `plugins/<name>`, as the bullets do now. The fenced `uv tool install ... --with ./plugins/board --with ./plugins/night`
line and the sentence above the table stay. The settings, as the code reads them, written by the rule above:
- alerts: `[alerts] url`, as `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`. `[alerts] token`, as `token = "<name>"`:
  the name of a `keys.env` line sent as a Bearer token (plugins/alerts/rudnik_alerts/__init__.py `_config`, `post`). `RUDNIK_NO_ALERTS`
  mutes it, and `rudnik alerts --test` sends one message.
- analysers: `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml (`_tables`).
- board: `rudnik board --port 8787` (PORT) listens on 127.0.0.1 only, so reach it with `ssh -L 8787:127.0.0.1:8787 <box>`.
  `[seats.<name>] account`, as `account = "<label>"` under `[seats.<name>]` in `config.toml`, marks seats that share one account (account.py).
- night: `[night] at`, as `at = "03:00"` (box time, DEFAULT_AT), and `[night] blame`, as `blame = 8` (DEFAULT_BLAME), under `[night]` in the
  project's `.rudnik.toml`.
- workers: `[workers] units`, as `units = "<glob>"`, and `[workers] parts`, as `parts = 4` (DEFAULT_PARTS), under `[workers]` in
  `.rudnik.toml` (spread.py). Its "what it adds" says a gate's tests are spread over idle boxes.
- gpu, lock, update: "none".

tests/test_readme.py's `README_MAX_LINES` goes from 152 to 154, and its comment gets one line: "152 before spec 219, plus the 2 at most
its settings table gives the Plug-ins section."

**2. A tick plug-in may say what it is missing.** A module behind a `rudnik.ticks` entry point may define `unset() -> str | None`: one
line telling the user what to add to set what the plug-in needs, or None when nothing is missing. In rudnik/verbs/doctor.py a new
`_plugins()` runs after `push` in `_checks` (`yield from _plugins()`). For each entry of `cli.plugins(cli.PLUGIN_TICKS)`, it loads the
entry and calls its `unset` if it has one, the load and the call inside one `try`. A line it returns is the check
`(f"plugin-{entry.name}", True, line)`. It is ok, not a MISS, because a missing setting is a fact like a seat that is not set up (`_seat`,
"not set up, routing skips it", spec 177). A MISS would fail doctor and stop `./install.sh --join` before the service is installed.
An error in the load or in the `unset()` call, `except cli.PLUGIN_FAULTS as err` (Exception and SystemExit), is
`(f"plugin-{entry.name}", False, cli.fault(err))`, a MISS, as a broken install should be; doctor goes on to the next plug-in and its
verdict. No other check changes.

**3. alerts says what it is missing.** plugins/alerts/rudnik_alerts/__init__.py gets `unset()`. It returns None when `_config()` has a
url or when `RUDNIK_NO_ALERTS` is set (muted on purpose). Otherwise it returns, by the rule above,
`no alert is sent: add a line url = "https://ntfy.sh/<topic>" under an [alerts] line in <conf.mine_path()>`. `main`'s `--test` branch
prints that same line in place of "alerts send nowhere: config.toml has no [alerts] url", still with exit 1. tests/test_alerts_stop.py's
size bound for that file (line 362, `<= 170`) becomes `<= 176`. No other plug-in defines `unset`: none of the others needs a setting to
work.

**4. docs/plugins.md.d/02-ticks.md** gets one sentence after the first paragraph: the module may also define `unset() -> str | None`, and
`rudnik doctor` prints a returned line as ok under `plugin-<entry name>`, and an error it raises as a MISS. The sentence has no footnote,
because tests/test_split_plugins_md.py fixes the footnotes at c1-c23. docs/plugins.md is assembled again with `just plugins-md`.

**5. Budget.** rudnik/ has 8 of its 20 spare lines in use. tests/test_module_budget.py raises `RUDNIK_LINES_BEFORE_143` from 10836 to
10856 and adds, directly above it, `# doctor names a plug-in's unset setting (219): +20.` That needs spec 220, which removes the walks
that pin the last grant lines' text.

tests/test_privacy_notes.py pins the budget's value (`assert "RUDNIK_LINES_BEFORE_143 = 10836" in budget`), so every grant breaks it;
the walk's next lines already prove what it means (the privacy check passes the tree with its grant lines). That one assert goes.

## Acceptance
- [ ] tests/test_doctor_misses.py::test_an_image_that_cannot_be_written_is_a_miss_and_doctor_goes_on: before doctor runs, the walk
  installs alerts with `box.kit.plugin("alerts", tmp / "site", monkeypatch)` and unsets `RUDNIK_NO_ALERTS` (tests/conftest.py sets it).
  It asserts `checks["plugin-alerts"]` is `("ok", line)`, where line holds `[alerts]`, `url = "https://ntfy.sh/` and
  `str(conf.mine_path())`, and does not hold `[alerts] url =`. The last line is still `FAIL image: ...`. Then it writes
  `[alerts]\nurl = "https://alerts.example.com/t"\n` to `conf.mine_path()` (after what is there), asserts the file still parses with
  `tomllib`, and asserts no check in `doctor.checks(calls=False)` has the code `plugin-alerts`.
- [ ] tests/test_readme.py::test_every_command_the_readme_shows_is_one_the_kit_has: the Plug-ins section holds a table row (a line starting
  `|`) for each folder of plugins/, the section names `[alerts] url`, `[night] at`, `[seats.<name>] account` and `--port`, and no
  `` `[...] key = `` example (a backticked span holding a `[table]` header and `=` together) is in it.
- [ ] `rudnik alerts --test` with no url prints the same line `unset()` returns and exits 1 (tests/test_alerts_stop.py passes).
- [ ] tests/test_module_budget.py, tests/test_split_plugins_md.py, tests/test_doctor.py, tests/test_privacy.py and tests/test_privacy_notes.py pass.

## Files
- README.md
- tests/test_readme.py
- rudnik/verbs/doctor.py
- plugins/alerts/rudnik_alerts/__init__.py
- tests/test_alerts_stop.py
- docs/plugins.md.d/02-ticks.md
- docs/plugins.md
- tests/test_module_budget.py
- tests/test_doctor_misses.py
- tests/test_privacy_notes.py

## Size
About +37 lines: doctor.py +14 (the `try` round the load and the call), alerts +5, the README table +2, the two walks about +13, the doc
sentence, the bounds and the grant.

## Depends on
- 220-public-files-carry-no-private-kit-wording

## Out of scope
- `unset()` for night, workers, board, analysers, gpu, lock or update: each works on its defaults.
- report.py's word for a `plugin-<name>` code: an unknown code already reads as "other".
- Any change to `./install.sh --join`: doctor's line reaches the user through the doctor run it already makes.
- A walk for an `unset()` that raises: the `try` uses the same `cli.PLUGIN_FAULTS` and `cli.fault` the load fault already uses.
