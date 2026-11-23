# Doctor names an analyser this box cannot run

## What
23 Nov 2026, on fresh Arch VMs joined with every plug-in (`./install.sh --yes --join <url>`): the analysers judge runs each
table of plugins/analysers/rudnik_analysers/tools.toml (ruff, shellcheck, basedpyright, pmd, cpd, semgrep) on the box's PATH.
A tool that is not there only becomes `analyser <name> could not run: <word> is not on PATH` in the notes the reviewer reads
(`_run` turns FileNotFoundError into CouldNotRunError, `judge` adds it to the notes). The owner never sees it: `rudnik doctor`
said PASS with every line ok on a box where pmd could not be installed the README's way (the AUR's pmd fails to build), so that box
would have reviewed every Java change without PMD or CPD, silently. doctor reads `unset()` only from tick plug-ins (spec 219), and
the analysers plug-in is a judge (entry point group `rudnik.judges`) with no `unset`.

After this spec doctor reads `unset()` from judge plug-ins too, and the analysers plug-in's `unset()` names each table's first
command word that `shutil.which` does not find, once each, sorted: `ok plugin-analysers: not on PATH, so never run: pmd, semgrep;
the README's analysers line says how to get each`. It is an ok line, a fact like a seat not set up, so `./install.sh --join` never
stops on it; with every tool found there is no line. Proved by hand on the VM with this diff dropped into the installed kit: pmd
moved off PATH gave exactly `ok plugin-analysers: not on PATH, so never run: pmd; the README's analysers line says how to get
each` and `PASS`; pmd back, no line.

1. rudnik/verbs/doctor.py `_plugins`: its docstring's first words become `Each tick or judge plug-in's \`unset()\` line` and
   `(spec 219, 272)`; the loop reads
   ```
   ticks = cli.plugins(cli.PLUGIN_TICKS)
   named = {entry.name for entry in ticks}
   judges = [e for e in cli.plugins(cli.PLUGIN_JUDGES) if e.name not in named]
   for entry in [*ticks, *judges]:
   ```
   with the body as it is (a plug-in that is both a tick and a judge under one name gives one line).
2. plugins/analysers/rudnik_analysers/__init__.py: `import shutil`, and before `_tables`
   ```
   def unset() -> str | None:
       """The analysers this box cannot run, for doctor (spec 272): each table's first command word not on PATH, named once;
       None when every one is found. A judge with a missing tool only notes it to the reviewer, so the owner learns it here."""
       words: set[str] = set()
       for table in _tables().values():
           try:
               first = _words(table, "command")[0] if conf.is_table(table) else None
           except CouldNotRunError:
               continue  # the judge names a broken table itself, as a note
           if first is not None and shutil.which(first) is None:
               words.add(first)
       if not words:
           return None
       return f"not on PATH, so never run: {', '.join(sorted(words))}; the README's analysers line says how to get each"
   ```
3. tests/grants/272-doctor-names-an-analyser-this-box-cannot-run.txt, one line:
   `rudnik +3 doctor reads the judge plug-ins' unset lines` (doctor.py grows by 3 after `just fmt`).

## Acceptance
- [x] Test first: a new walk at the end of tests/test_doctor_misses.py (it needs `import tomllib`, already imported), exactly:
  ```
  
  
  def test_an_analyser_this_box_cannot_run_is_named_by_doctor_and_nothing_once_each_is_found(
      tmp_path: Path,
      monkeypatch: pytest.MonkeyPatch,
      capsys: pytest.CaptureFixture[str],
  ) -> None:
      """Spec 272: the analysers judge only notes a tool it cannot find to the reviewer, so doctor names each one not on PATH as
      an ok line `plugin-analysers`; once every table's command is found the line is gone."""
      tmp = tmp_path.resolve()
      _ = box._box(tmp, monkeypatch, KEYS)
      box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
      box._quiet(capsys, monkeypatch, "init", "--yes")
      (tmp / "site").mkdir()
      assert box.kit.plugin("analysers", tmp / "site", monkeypatch) == "rudnik_analysers"
      shipped = tomllib.loads(
          (box.ROOT / "plugins/analysers/rudnik_analysers/tools.toml").read_text("utf-8")
      )
      here = tmp / "bin" / "analyser-here"
      _ = here.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
      here.chmod(0o755)
      mine = conf.mine_path()
      before = mine.read_text(encoding="utf-8") if mine.exists() else ""
  
      def tables(pmd: str) -> str:
          rows = [(name, "analyser-here") for name in shipped if name != "pmd"]
          return "".join(
              f'[analysers.{name}]\ncommand = ["{word}", "{{files}}"]\n'
              for name, word in [*rows, ("pmd", pmd)]
          )
  
      _ = mine.write_text(before + tables("analyser-not-here"), encoding="utf-8")
      _, lines, said = box._doctor(capsys, monkeypatch, "--no-calls")
      word, line = box._checks(lines).get("plugin-analysers", ("", ""))
      assert word == "ok", said
      assert line == (
          "not on PATH, so never run: analyser-not-here; the README's analysers line says how to get each"
      ), said
      _ = mine.write_text(before + tables("analyser-here"), encoding="utf-8")
      assert [c for c in doctor.checks(calls=False) if c[0] == "plugin-analysers"] == []
  ```
  On main it fails at `assert word == "ok"` (no `plugin-analysers` line), with either half of the diff alone too.
- [x] tests/test_doctor_misses.py `test_an_image_that_cannot_be_written_is_a_miss_and_doctor_goes_on` passes unchanged (the
  alerts line still comes, and only once).
- [x] `pytest tests/test_doctor_misses.py tests/test_doctor.py tests/test_module_budget.py -x` passes and `uv run just check`
  is green (a trial of this exact diff on 23 Nov 2026: 463 passed).

## Files
- rudnik/verbs/doctor.py
- plugins/analysers/rudnik_analysers/__init__.py
- tests/test_doctor_misses.py
- tests/grants/272-doctor-names-an-analyser-this-box-cannot-run.txt

## Depends on

## Size
+3 lines in rudnik/ (granted), +17 in the plug-in, +40 in the test.

## Out of scope
- Making a missing analyser a MISS: a box without Java or C# work needs no pmd or semgrep.
- Installing the tools: the README's analysers line says how (spec 268 fixes its pmd words).
- The service's PATH (copied from the shell that ran `rudnik service install`): doctor in that same shell reads the same PATH.
