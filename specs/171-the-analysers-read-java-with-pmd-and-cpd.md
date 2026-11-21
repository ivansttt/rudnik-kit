# The analysers read Java with PMD and CPD, and only a new unused local, field or private method blocks

## What
19 Nov 2026, the parity audit (S8, the JVM half), reproduced the same day on main 0e9ae89 in a temp HOME: a branch that adds
`int unused = 1;` to a Java method gets `judge` -> `([], [])` from the analysers plug-in. `_tables()` names only ruff, shellcheck
and basedpyright, so nothing reads a Java change, and the review is not told that either. A team's code is Java and
C# first.

The private kit runs five Java analysers (share/gate.toml.d/1248-java-code-is-analysed.toml). Three of them, Error Prone, Infer
and SpotBugs, run through the project's own Maven or Gradle build (share/agent-jvm/analyse). That runs the project's build
scripts and plugins. Spec 90 runs a tool "on the box, on code it reads and never executes", outside the gate's sandbox, so those
three cannot come here (see Out of scope). PMD and CPD read the source files they are given, with no build. They port as they
are, with the kit's commands, which every kafka replay ran (14 Nov 2026: PMD 7 takes its files after `-d`).

The plug-in already handles a tool that is missing from the box correctly, and that stays: `_run` turns `FileNotFoundError` into
`analyser <tool> could not run: <tool> is not on PATH`, a note that never blocks. A tool runs only when the branch changed a file
its globs match, so a Python project never sees a Java tool's note.

CPD finds a copy only among the files it reads. If it reads only the changed files, code copied from an unchanged file into a new
one gives no note. So cpd runs `whole`, as basedpyright does: it reads every `*.java` file at head and at base, and keeps findings
only on changed files. PMD's rules read one file at a time, so pmd stays on the changed files.

PMD 7's CPD XML puts its elements in a namespace (`<pmd-cpd xmlns="https://pmd-code.org/schema/cpd-report" ...>`). A reader that
looks for the bare names `duplication` and `file` finds nothing in real output and does not fail. So the reader matches elements
by local name and ignores the namespace, which also reads PMD 6's bare names. The stand-in writes the namespace.

The change:
- `rudnik_analysers/__init__.py` gains two readers in `READERS`:
  - `sarif`: SARIF 2.1.0's `runs[].results[]`. The rule is `ruleId`, the message `message.text`, and the line
    `locations[0].physicalLocation.region.startLine`. The file is `artifactLocation.uri`, read as a path when it is a `file:` URI
    (PMD writes absolute ones) and kept as it is otherwise.
  - `cpd_xml`: CPD's `--format xml`, its elements matched by local name whatever their namespace. Each `duplication` gives one
    finding per `file`, rule `CPD`, at that file's `path` and `line`. Its message is
    `<lines> lines (<tokens> tokens) also at <path>:<line>, ...`, naming the other copies, as the kit's `findings.copies` does.
  - Both raise `CouldNotRunError` on output they cannot read, as the three readers there do now. For `cpd_xml` that includes a
    root element that is not `pmd-cpd`.
- `tools.toml` gains `[pmd]` and `[cpd]`, files `*.java`, exits `[0]`:
  - pmd: `pmd check --no-progress --no-fail-on-violation --format sarif --rulesets rulesets/java/quickstart.xml -d {files}`,
    reader `sarif`. It blocks `UnusedLocalVariable`, `UnusedPrivateField` and `UnusedPrivateMethod`: the Java names of ruff's
    F841 and F401, which name a flaw by definition (spec 90's rule, 9 Nov 2026). Its other rules are notes.
  - cpd: `pmd cpd --no-fail-on-violation --language java --minimum-tokens 100 --format xml -d {files}`, reader `cpd_xml`,
    `whole = true`, so a copy of an unchanged file is seen. It blocks nothing: a copy is a note for the reviewer.
- The module docstring's tool list and tools.toml's header comment name the two tools. They also say why the analysers that run
  the build stay out, and why cpd is whole.

## Acceptance
- [x] Test first: extend `test_only_a_finding_the_branch_added_blocks` in `tests/test_analysers.py`.
  - `ANALYSERS` gains `pmd`, so `_path_without_analysers` hides a real one.
  - The walk's `bin/` gets a stand-in `pmd`. It answers `check` with SARIF for each `// <Rule>` marker in the files after `-d`,
    with the file as a `file:` URI. It answers `cpd` with CPD XML whose root is
    `<pmd-cpd xmlns="https://pmd-code.org/schema/cpd-report">`. Every two lines across the files after `-d` that carry the same
    `// CPD <name>` marker become one `duplication`.
  - The walk's repo gains `App.java` and `Lib.java`. The base `App.java` holds an old `// UnusedLocalVariable` line. `Lib.java`
    holds a `// CPD shared` line and is the same at base and head. The head `App.java` moves the old line down two lines and adds
    these new lines: a `// UnusedPrivateField` line, a `// SystemPrintln` line, two `// CPD inner` lines and a
    `// CPD shared` line.
  - `blocking` gains exactly the new UnusedPrivateField line, as `App.java:<line> ANALYSER pmd UnusedPrivateField ...`. The
    moved UnusedLocalVariable line stays old.
  - `notes` gains the SystemPrintln line and the two `inner` CPD lines, each naming the other copy. It also gains the `shared`
    line in `App.java`, naming `Lib.java`. No note is at `Lib.java`, which the branch did not change.
  - With the stand-in `pmd` unlinked, nothing new blocks. The notes hold `analyser pmd could not run: pmd is not on PATH` and
    the same note for cpd.
  - On main today the Java lines are missing from both lists.
- [x] `uv run pytest tests/test_analysers.py` passes.
- [x] Bounded growth: `git diff --stat main -- rudnik/` is empty, so the core stays at its 10004-line cap.
  `rudnik_analysers/__init__.py` grows by at most 40 lines and tools.toml by at most 20.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Size
~100 lines

## Out of scope
- Error Prone with NullAway, Infer and SpotBugs. They need the project's build, and a build run on the box executes the branch's
  code outside the sandbox. They belong in the project's own check, in its image, where `gate.check` (spec 93) already runs. A
  plug-in that compares their findings at base and head there is a later spec, once a Java repository shows what they catch.
- A Java symbol for pairing. `SYMBOL_STARTS` reads Python's `def` and `class`, so a Java finding pairs by its folded line text
  alone. That is enough for the walk. A wider symbol rule waits until a real repo shows a mispairing.
