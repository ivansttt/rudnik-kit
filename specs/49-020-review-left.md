# 020-the-builders-tree-is-given-set-up-and-taken-as-bundles's review, after it landed

## What
020-the-builders-tree-is-given-set-up-and-taken-as-bundles landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/build.py:172 | The new lstat call lets PermissionError escape, crashing take instead of returning None and logging the refusal. | After give, the builder leaves an existing .rudnik/out.bundle and removes execute permission from the tree directory (chmod 000). With a container sandbox, the gate run fails and feature.handed returns None, but _not_handed then raises PermissionError while resolving tree/.rudnik; no refusal line reaches work/take.log. | cites: "specs/020-the-builders-tree-is-given-set-up-and-taken-as-bundles.md: “Every None for a bundle that was there appends one line to work/take.log saying which, so an oversized or refused bundle is never silent.”" (id d74fa742483d)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_tree.py:26 basedpyright reportImplicitRelativeImport: Import from `kit` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.kit` instead or specify the full module path: `tests.kit` (id 0e8a25a3046d)
tests/test_tree.py:173 basedpyright reportMissingTypeArgument: Expected type arguments for generic class "Popen" (id 243266ffbc66)
tests/test_tree.py:184 basedpyright reportArgumentType: Argument of type "object" cannot be assigned to parameter "iterable" of type "Iterable[_T@list]" in function "__init__" "object" is incompatible with protocol "Iterable[_T@list]" "__iter__" is not present (id 5c29009caad8)
tests/test_tree.py:416 basedpyright reportCallIssue: No overloads for "__init__" match the provided arguments (id 430ae4a22ed8)
tests/test_tree.py:346 lizard CCN: test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container has cyclomatic complexity 24, over 15 (id 0504c6921beb)
rudnik/build.py:67 ruff TRY003: Avoid specifying long messages outside the exception class (id 400becaed3af)
rudnik/build.py:131 ruff S603: `subprocess` call: check for execution of untrusted input (id af07fbe4116c)
rudnik/build.py:132 ruff S607: Starting a process with a partial executable path (id 7ec38848fb22)
tests/test_tree.py:1 ruff INP001: File `tests/test_tree.py` is part of an implicit namespace package. Add an `__init__.py`. (id 5141eaab66a9)
tests/test_tree.py:26 ruff E402: Module level import not at top of file (id ed729355ce80)
tests/test_tree.py:41 ruff S105: Possible hardcoded password assigned to: "SECRET" (id 3108aab1a987)
tests/test_tree.py:63 ruff S101: Use of `assert` detected (id 0da9c9c853dd)
tests/test_tree.py:143 ruff SLF001: Private member accessed: `_spawn` (id 7c6013d6c587)
tests/test_tree.py:174 ruff ANN002: Missing type annotation for `*rest` (id f01a9c92d9fd)
tests/test_tree.py:174 ruff ANN003: Missing type annotation for `**options` (id 5203fb1e4e4f)
tests/test_tree.py:411 ruff PT018: Assertion should be broken down into multiple parts (id 9cff8b02bd01)
tests/test_tree.py:481 ruff PLR2004: Magic value used in comparison, consider replacing `20` with a constant variable (id 27df9e0727b3)
tests/test_tree.py:191 basedpyright reportArgumentType: Argument of type "object" cannot be assigned to parameter "filename" of type "StrOrBytesPath" in function "fsdecode" Type "object" is not assignable to type "StrOrBytesPath" "object" is not assignable to "str" "object" is not assignable to "bytes" "object" is incompatible with protocol "PathLike[str]" "__fspath__" is not present "object" is incompatible with protocol "PathLike[bytes]" "__fspath__" is not present (id 2d5c50db1c08)
tests/test_tree.py:399 basedpyright reportArgumentType: Argument of type "object" cannot be assigned to parameter "iterable" of type "Iterable[_T1@__new__]" in function "__new__" "object" is incompatible with protocol "Iterable[_T1@__new__]" "__iter__" is not present
tests/test_tree.py:399 basedpyright reportArgumentType: Argument of type "object" cannot be assigned to parameter "iterable" of type "Iterable[_T1@__new__]" in function "__new__" "object" is incompatible with protocol "Iterable[object]" "__iter__" is not present (id 09c1befa9f63)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

### An empty podman listing is no containers (planner, 13 Nov 2026, replaces the earlier FAKE_RUNTIME mend)
Spec 46 landed after spec 020's tests (6735816): `sandbox.run` and `sandbox.wrapper` now sweep first,
and the sweep json-parses `podman ps --all --filter label=rudnik.owner --format json`. The fake podman
in `tests/test_tree.py` (`FAKE_RUNTIME`) prints nothing for `ps`, so `sandbox._owners("podman", "")`
raises `Cannot` (a `JSONDecodeError` underneath) and every test of that file that runs the fake fails
on main. The earlier mend asked the builder to edit `FAKE_RUNTIME`; `tests/test_tree.py` is locked and
the kit reverts any edit to it, so that path is closed. Do not edit `tests/test_tree.py`.

The fix goes in the sweep instead. Spec 46 never says an empty listing raises, and its docker branch
already reads an empty listing as no containers; podman's branch is the one that does not.
- In `rudnik/sandbox.py`, `_owners("podman", listing)` returns `[]` when `listing.strip()` is empty,
  the same as docker's branch does. That is the only change to `rudnik/sandbox.py`.
- Everything else stays strict: a podman listing that is not empty and does not parse, is not a JSON
  list, or holds an entry that is not an object still raises `Cannot` ("cannot read"), and a `ps`
  that fails or times out still raises. An empty listing ends nothing, so it can never end a live
  owner's container.
- `_owners`'s docstring says so ("an empty listing is no containers; any other listing that does not
  parse raises").
- A new test file, `tests/test_sandbox_sweep_empty.py`, shows it: `_owners("podman", "")` and
  `_owners("podman", " \n")` are `[]`; `"{"`, `"{}"` and `"[1]"` still raise `Cannot` matching
  "cannot read". It fails on main before the fix.
- The locked test `test_a_tree_the_host_may_not_search_is_a_refusal_in_take_log_not_a_crash` uses
  `FAKE_RUNTIME` as it is on main.

## Depends on
- 020-the-builders-tree-is-given-set-up-and-taken-as-bundles
- 46-a-container-ends-with-what-started-it

## Size
~80 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix:
  `test_a_tree_the_host_may_not_search_is_a_refusal_in_take_log_not_a_crash` (a tree the host may
  not search makes `take` return None and append one refusal line to work/take.log, no exception),
  and every other case of the flaw (an `OSError` other than `FileNotFoundError` from any lstat/stat
  on the hand-off path in `rudnik/build.py`) is a refusal line, not a crash.
- [x] `sandbox._owners("podman", ...)` reads an empty or whitespace-only listing as no containers
  and still raises `Cannot` for any other listing it cannot read, shown by
  `tests/test_sandbox_sweep_empty.py`. `tests/test_sandbox_sweep.py` and
  `tests/test_sandbox_sweep_unjudged.py` still pass unchanged.
- [x] `tests/test_tree.py` passes whole and unedited, including
  `test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container`.

## Files
- rudnik/build.py
- rudnik/sandbox.py
- tests/test_sandbox_sweep_empty.py
