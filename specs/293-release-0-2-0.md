# Release 0.2.0: pyproject.toml says 0.2.0 and CHANGELOG.md says what it brings

## What
The README's clone URL serves the release repository at v0.1.0, which lacks every landing since: a new user installs a kit
without the model-server seat, the words to the loop, the mends, the board's buttons, or the proxy fix that every model call on
podman 5.8 and newer needs. `tools/release.py` publishes `v<version>` from pyproject.toml, and the update plug-in prints the
tag's CHANGELOG.md section (`rudnik_update._notes`) when it proves the release. This spec makes the version 0.2.0 and writes
its section, so the next `tools/release.py --words FILE` cuts v0.2.0.

1. pyproject.toml: `version = "0.1.0"` becomes `version = "0.2.0"` (the kit's own; the plug-ins' pyproject.toml files keep theirs).
2. CHANGELOG.md: directly below its first line `# Changelog` and the blank line after it, above `## 0.1.0 — 20 Nov 2026`, this
   section, each line without its first four spaces, followed by one blank line:

    ## 0.2.0 — 23 Nov 2026

    - A second family without a second subscription: a model server on your own machine (ollama, llama.cpp, vLLM) is a seat and
      family of its own, `local`, that reviews; `rudnik init` finds an ollama, `rudnik doctor` proves it. Gemini CLI is a seat too.
    - A word to the loop: `rudnik note` tells a building feature something, `rudnik reject` sends a landing back with a note,
      `rudnik withdraw` drops a spec nobody wants, `rudnik hold` stops a project taking new work, `rudnik pause` does it for one box,
      and `rudnik remove` takes a project off a box.
    - The loop mends its own stops: a third red or findings round, and a build that made no commit, go to the planner once; the last
      round's leftover findings land as a spec of their own; a spec stopped three times is split; a broken npm cache is rebuilt.
    - Fewer wasted rounds: another family reads each spec before its build (`[review] spec = false` turns it off); opt-in, a third
      family confirms a blocking finding (`[review] confirm`) and judges a red the reruns leave (`[review] red`); the lock plug-in
      hears a builder's dispute of a locked test once.
    - Sessions: `rudnik add` also installs a `rudnik-plan` skill that turns an idea into PLAN.md lines, and `rudnik push` takes a
      hand-written commit through the gate to `main`.
    - The board page acts from a phone: answer the planner, note, withdraw, reject, retry, stop and hold; it installs as a web app,
      says which box is unfit, lists the `**you:**` boxes to judge with their screenshots, and shows each feature's ledger.
    - The gate fits the project: a Node project runs the Node its package.json or .nvmrc asks for; gitleaks and osv-scanner block a
      secret or a vulnerable package the branch added; doctor names only the analysers a project needs; opt-in, a gate runs the units
      a branch's files reach first (`[workers] reach`), and a spec that names a bench gets it measured (`plugins/bench`).
    - Many boxes: one box tries a new release first and the others follow its card; a kit that cannot start is put back; each card
      carries its tools' versions; `plugins/settings` keeps `~/.claude` the same on each box; a Mac runs `rudnik service` as launchd
      agents, and a WSL box without systemd is told the switch.
    - Fixes: a call's proxy on podman 5.8 and newer, the README's pmd and uninstall, the lock on a project whose check runs no named
      file alone, and many smaller ones.

3. tests/test_update_switch.py, `test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one`: its last part pins
   the kit's own version to 0.1.0, so every release would have to edit a walk. The comment
   `# The kit's own release: CHANGELOG.md has one 0.1.0 section, pyproject.toml says 0.1.0, and tools/privacy.py passes it.`
   and the three asserting lines after it become
   ```
   # The kit's own release: CHANGELOG.md has one section for the version pyproject.toml says, and tools/privacy.py passes it.
   notes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
   with open(ROOT / "pyproject.toml", "rb") as pyproject:
       version = tomllib.load(pyproject)["project"]["version"]
   heading = rf"^## {re.escape(version)}(\s|$)"
   assert len(re.findall(heading, notes, re.MULTILINE)) == 1, (version, notes)
   ```
   and the module docstring's last sentence `It ends on the kit's own CHANGELOG.md, which opens at 0.1.0.` becomes
   `It ends on the kit's own CHANGELOG.md, which has a section for pyproject.toml's version.` The privacy run after it is unchanged.

## Acceptance
- [x] `python3 -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"` prints `0.2.0`.
- [x] CHANGELOG.md's third line is `## 0.2.0 — 23 Nov 2026`, the section is exactly the text of step 2, and `## 0.1.0 — 20 Nov 2026`
      with its lines follows it unchanged.
- [x] `rudnik_update._notes(Path("."), "v0.2.0")` (plugins/update/rudnik_update) returns the section's nine bullets' lines,
      the first starting `- A second family without a second subscription`.
- [x] `test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one` passes; on main with only steps 1 and 2 it
      fails (`'0.2.0' == '0.1.0'`).
- [x] `python3 tools/privacy.py CHANGELOG.md` passes, and `just check` passes.

## Inputs
- what: this repository's pyproject.toml and CHANGELOG.md
- from: the tree

## Files
- pyproject.toml
- CHANGELOG.md
- tests/test_update_switch.py

## Depends on
-

## Size
0 lines under rudnik/ and tools/; +31 -5 in the three files. A trial of exactly this change on main at 47afb40c: `just check`
passed (485 tests).

## Out of scope
- Running tools/release.py and the release repository itself: done by hand after this lands.
- The plug-ins' own versions.
- README changes: the README already names the release repository's clone URL.
