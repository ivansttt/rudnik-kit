# The analysers read shell and type faults

## Size: ~80 lines
Measured against the plug-in at main (16 Nov 2026): two readers (~30 lines), two `tools.toml` tables and the rewritten exit
comment (~14), `Tool`/`_tool` gaining `exits` and `whole` (~6), `_run` reading the output on a listed exit (~4), and
`_judge_tool`'s whole-tree branch (~12), with the test's two stand-ins and cases (~15). Pairing, notes, `judge` and the
ruff table do not change.

## What
After this, the analysers plug-in also reads shell scripts and Python types, the two tools after ruff that the private kit runs
on every branch. Its rule for a type checker (11 Nov 2026): only an undefined or possibly unbound name blocks, every other
type finding is a note; and a tool that reads the whole project reads base's own files when it runs on base, or a deleted
caller leaves a newly dead helper reading as old.

- `tools.toml` gains `[shellcheck]`: `shellcheck --format=json1 {files}`, files `*.sh` and `*.bash`, reader `shellcheck_json1`
  (the json1 `comments` list: `file`, `line`, `code` an integer read as `SC<code>`, `message`), `exits = [0, 1]`, blocks
  nothing: a shell finding is always a note.
- It gains `[basedpyright]`: `basedpyright --outputjson {files}`, files `*.py` and `*.pyi`, reader `basedpyright_json` (the
  `generalDiagnostics` list: `file` (an absolute path), `range.start.line` plus one, `rule`, `message`; a diagnostic without
  a `rule` is read as rule `error`), `exits = [0, 1]`, `whole = true`, blocks `reportUndefinedVariable` and
  `reportPossiblyUnboundVariable` (the names basedpyright 1.x prints, checked on 16 Nov 2026).
- Exit codes: a table's `exits` (default `[0]`, so ruff is unchanged) lists the statuses after which its reader reads the
  output; any other status, or a signal, stays spec 90's crash. Output that is not the JSON its reader expects is spec 90's
  `could not run` note. The comment in `tools.toml` that says a tool exits 0 is rewritten to say this.
- `whole = true` (default false): the tool is run once on the head tree with the head's files that match its globs
  (`git ls-tree -r head`), and once on the unpacked base with the base's files that match (`git ls-tree -r base`), never
  with the head's list. Findings on both sides outside the diff's changed files are dropped, then spec 90's pairing decides
  what is new. A tool without `whole` is judged as spec 90 does.

## Acceptance
- [x] Test first: extend `tests/test_analysers.py::test_only_a_finding_the_branch_added_blocks` with stand-in `shellcheck` and
  `basedpyright` scripts on PATH that print their JSON shapes for `# <CODE>` markers in the files they are given and exit 1
  when they printed a finding. A new `# reportUndefinedVariable` line blocks; a new `# reportUnknownMemberType` line and a
  new `# SC2086` line in a `.sh` file are notes; an old `# reportPossiblyUnboundVariable` finding that moved down two lines
  blocks nothing; a `# reportUndefinedVariable` line in a `.py` file the branch did not change blocks nothing; the stand-in
  `basedpyright` logs its file arguments, and its base run lists a `.py` file the branch deleted while its head run does
  not. On the code as it is the new cases fail.
- [x] `just check` is green.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
