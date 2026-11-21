# 012-the-sandbox-is-a-container-that-sees-one-folder's review, after it landed

## What
012-the-sandbox-is-a-container-that-sees-one-folder landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/sandbox.py:353 | Using a host temporary directory inside the state directory prevents every container command from running on otherwise valid trees. | Set RUDNIK_STATE=/srv/rudnik and TMPDIR=/srv/rudnik/tmp before starting the kit, with both directories writable and a valid tree at /srv/rudnik/trees/project. sandbox.command(["true"], tree, "gate") raises sandbox.Cannot because the generated mount-link directory lies inside the state directory; the command never runs. | cites: "specs/012-the-sandbox-is-a-container-that-sees-one-folder.md: "the tree at `/work` as the working folder"; "every command the kit runs for a model or a project runs in a container"." | box 1 (id af90cff0c253)

## The rule for the mount links (planner, 13 Nov 2026)
The fix is NOT to drop the inside-the-state refusal: a links folder inside the state can lie inside a tree a container writes, and that container could then repoint the kit's mount links. The fix is to pick a place that is safe instead of only the first one:
- `_links_folder()` tries, in order, `tempfile.gettempdir()`, `$XDG_RUNTIME_DIR` (when set), `/tmp`, `/var/tmp`; each resolved (links followed) before use.
- A candidate whose resolved path lies inside, or is, the resolved state folder is skipped, and so is one that does not exist or is not a writable folder. The check is made BEFORE `mkdir`, so the kit never creates a links folder inside the state.
- On the first candidate left, the links folder `rudnik-mounts-{uid}` is made 0700 as now, and the ownership and permission checks stay as they are: a links folder that exists but is not a folder, not the user's, or open to group/other raises `sandbox.Cannot` (it is not skipped to the next candidate).
- When no candidate is left, `sandbox.Cannot` is raised naming the state and saying the mount links need a temporary folder outside it; nothing runs.
- The chosen folder may be cached for the process, but a cache must not outlive a change of the state folder or of `TMPDIR` within one test.

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_sandbox.py:18 basedpyright reportImplicitRelativeImport: Import from `kit` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.kit` instead or specify the full module path: `tests.kit` (id 0f73d054aad7)
tests/test_sandbox.py:324 basedpyright reportArgumentType: Argument of type "Generator[tuple[str, ...], None, None]" cannot be assigned to parameter "iterable" of type "Iterable[list[bytes]]" in function "__init__" "Generator[tuple[str, ...], None, None]" is not assignable to "Iterable[list[bytes]]" Type parameter "_T_co@Iterable" is covariant, but "tuple[str, ...]" is not a subtype of "list[bytes]" "tuple[str, ...]" is not assignable to "list[bytes]" (id 58423268bae2)
tests/test_sandbox.py:324 basedpyright reportCallIssue: No overloads for "__init__" match the provided arguments (id e90060bdd6cc)
tests/test_sandbox.py:403 basedpyright reportOptionalMemberAccess: "command" is not a known attribute of "None" (id bc265d164e0e)
tests/test_sandbox.py:385 lizard CCN: test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits has cyclomatic complexity 24, over 15 (id d6790f1b3702)
rudnik/sandbox.py:114 ruff TRY003: Avoid specifying long messages outside the exception class (id acc2da311406)
rudnik/sandbox.py:370 ruff S603: `subprocess` call: check for execution of untrusted input (id 0940a95be1ac)
tests/test_sandbox.py:1 ruff INP001: File `tests/test_sandbox.py` is part of an implicit namespace package. Add an `__init__.py`. (id ff2ca80b5305)
tests/test_sandbox.py:18 ruff E402: Module level import not at top of file (id 8e4234347dc0)
tests/test_sandbox.py:344 ruff S101: Use of `assert` detected (id 0f2d7fc5105b)
tests/test_sandbox.py:437 ruff PT011: `pytest.raises(ValueError)` is too broad, set the `match` parameter or use a more specific exception
tests/test_sandbox.py:450 ruff PT018: Assertion should be broken down into multiple parts (id c88edcfaaed7)
tests/test_sandbox.py:506 ruff PLR2004: Magic value used in comparison, consider replacing `124` with a constant variable (id 73955db4ba39)
tests/test_sandbox.py:538 ruff PT012: `pytest.raises()` block should contain a single simple statement (id 2a4c13da14f9)
rudnik/sandbox.py:370 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id a73a5e627a4f)
tests/test_sandbox.py:325 basedpyright reportArgumentType: Argument of type "Literal['type']" cannot be assigned to parameter "key" of type "bytes" in function "get" "Literal['type']" is not assignable to "bytes" (id 0cbf6a9267d2)
tests/test_sandbox.py:327 basedpyright reportArgumentType: Argument of type "Literal['source']" cannot be assigned to parameter "key" of type "bytes" in function "get" "Literal['source']" is not assignable to "bytes"
tests/test_sandbox.py:327 basedpyright reportArgumentType: Argument of type "Literal['src']" cannot be assigned to parameter "key" of type "bytes" in function "get" "Literal['src']" is not assignable to "bytes" (id aaf774f535bf)
tests/test_sandbox.py:329 basedpyright reportArgumentType: Argument of type "Literal['destination']" cannot be assigned to parameter "key" of type "bytes" in function "get" "Literal['destination']" is not assignable to "bytes"
tests/test_sandbox.py:329 basedpyright reportArgumentType: Argument of type "Literal['dst']" cannot be assigned to parameter "key" of type "bytes" in function "get" "Literal['dst']" is not assignable to "bytes"
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 012-the-sandbox-is-a-container-that-sees-one-folder

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.
- [x] With the state at `<tmp>/state` and `TMPDIR=<tmp>/state/tmp` (both writable, a valid tree in the state), `sandbox.command(["true"], tree, "gate")` returns a container line, and every mount source in it is a link whose resolved parent lies outside the state; no `rudnik-mounts-*` folder exists anywhere under the state afterwards.
- [x] With every candidate folder inside the state (the candidates set by the test, e.g. `TMPDIR` and `XDG_RUNTIME_DIR` inside the state and the fixed fallbacks patched to it), `sandbox.command` raises `sandbox.Cannot`, the runtime is never called, and nothing is created under the state.
- [x] A links folder that exists but is not the user's alone (mode 0755) still raises `sandbox.Cannot`, and is not silently passed over for another candidate.

## Files
- rudnik/sandbox.py
- tests/test_sandbox.py
