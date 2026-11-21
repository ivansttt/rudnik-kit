# Semgrep reads C# and Java for the analysers, and its findings reach the review as notes

## What
19 Nov 2026, the parity audit (S8, the .NET half), reproduced the same day on main 0e9ae89 in a temp HOME: a branch that
changes a `.cs` file gets `judge` -> `([], [])`. No tool in tools.toml matches `*.cs`, so C# is read by nothing.

Both of the private kit's C# analysers, Roslyn with its analyser packages and ReSharper's InspectCode
(share/gate.toml.d/1247-csharp-and-unity-code-is-analysed.toml), run through `dotnet restore` and `dotnet build`
(share/agent-dotnet/analyse). That loads NuGet analyser packages and runs the project's MSBuild targets. Spec 90 runs a tool "on
the box, on code it reads and never executes", so neither can come here (see Out of scope).

The kit's one C# reader that needs no build is semgrep (share/gate.toml.d/semgrep.toml, with its csharp and java rule folders). It
reads the files it is given and writes SARIF, which spec 171's `sarif` reader already reads, so this spec adds tool entries and no
code. The kit keeps one config per language (spec 1838, 16 Nov 2026: loading all languages' rules took 103 s a check), so there is
one entry per language here too. Every semgrep finding stays a note: the kit blocks no semgrep rule until a measured precision
pass says one may (specs 1626 and 1670).

The box has the network, which the gate does not, so the rules come from semgrep's registry by name, with metrics off. When that
fetch fails, or semgrep is not on the box, the result is today's `analyser <tool> could not run: ...` note, never a red.

The change:
- tools.toml gains two entries, each with reader `sarif`, exits `[0]` and blocks `[]`:
  - `[semgrep-csharp]`: files `*.cs`, command
    `semgrep scan --sarif --metrics=off --disable-version-check --config p/csharp {files}`.
  - `[semgrep-java]`: files `*.java`, the same command with `--config p/java`.
- tools.toml's header comment says why semgrep blocks nothing yet, and why the build-run C# analysers stay out.

## Acceptance
- [x] Test first: extend `test_only_a_finding_the_branch_added_blocks` in `tests/test_analysers.py`.
  - `ANALYSERS` gains `semgrep`.
  - A stand-in `semgrep` in the walk's `bin/` prints SARIF for each `// rule:<id>` marker in the files it is given, with paths
    as given. It logs each run's `--config`.
  - The walk's repo gains `Program.cs`. The base holds an old `// rule:csharp.a` line. The head moves it down and adds a new
    `// rule:csharp.b` line.
  - Spec 171's `App.java` gains a new `// rule:java.c` line.
  - `notes` gains exactly the new csharp.b and java.c lines, as `<path>:<line> ANALYSER semgrep-<language> <rule> ...`, and
    `blocking` is unchanged.
  - The log shows `p/csharp` run on `Program.cs` alone and `p/java` on `App.java` alone.
  - With the stand-in unlinked, the notes hold one `could not run` line for each entry.
  - On main today the C# and semgrep lines are missing.
- [x] `uv run pytest tests/test_analysers.py` passes.
- [x] Bounded growth: `git diff --stat main -- rudnik/ plugins/analysers/rudnik_analysers/__init__.py` is empty, and tools.toml
  grows by at most 16 lines.

## Files
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers.py

## Depends on
- 171-the-analysers-read-java-with-pmd-and-cpd (the `sarif` reader, and the same table and walk)

## Size
~40 lines

## Out of scope
- Roslyn with its analyser packages, and InspectCode. Both need restore and build, so they belong in the project's own check in
  its image, through `gate.check` (spec 93). They are a later spec, like 171's build-run Java analysers.
- Unity's own checks. The kit still lists them as a gap.
- Semgrep rules that block. That waits for a measured precision pass on a team's repos.
