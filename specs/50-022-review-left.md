# 022-the-gate-runs-the-projects-check-with-no-network's review, after it landed

## What
022-the-gate-runs-the-projects-check-with-no-network landed on its last build with a green gate. Its review still named one defect (owner, 13 Nov 2026: "ship any feature in max 3 builds"; a defect left over becomes its own spec):

BUG | rudnik/gate.py:162 | Forcing core.quotePath=true makes RUDNIK_CHANGED differ from the specified Git command when the repository disables filename quoting. | box 3 (id 7f0c78b18d35)

The planner settled the contract here (13 Nov 2026). `RUDNIK_CHANGED` is git's listing with quoting forced on. It is not whatever the host's `core.quotePath` gives. 022 built it that way on purpose. 022's locked edge test `test_changed_is_git_s_quoted_listing_one_path_a_line` is already on main and locks it: a repo with `core.quotePath=false` still gets `"odd-\377.txt"`. There are three reasons:
- An environment variable cannot carry a byte that is not UTF-8. With the raw listing, `text=True` decoding raises `UnicodeDecodeError` on such a name.
- The same merge must give the same `RUDNIK_CHANGED` on every host, whatever that host's git config says.
- Every line stays one ASCII line.

So the code's behaviour stays. What the review flagged is the gap between the code and the words around it:
1. Spec 022 step 4 says "exactly `git diff --name-only --no-renames <main> <merge>`". Change that line to "exactly `git -c core.quotePath=true diff --name-only --no-renames <main> <merge>`: git's quoting always on, whatever the host's config says, so a name with a byte that is not UTF-8 or a non-ASCII byte arrives C-quoted (`\"caf\\303\\251.txt\"`)". Change only that line in spec 022. Do not touch its boxes.
2. Fix the docstring of `gate.changed` (rudnik/gate.py:156-159). It says "core.quotePath is on whatever the host's config says", which reads as the opposite of what the code does. It must say that quoting is forced on regardless of the host's config, and why.
3. Fix every other case of the same flaw: a comment, docstring or message in rudnik/gate.py that describes `RUDNIK_CHANGED` as anything other than the forced-quoted listing.

The tests (13 Nov 2026, planner, after the build stopped on a stale lock): every test this spec locks lives in the NEW file tests/test_gate_quoting.py, and it is the only test file this build writes. Each box below names its test there. No box maps to tests/test_gate.py or tests/test_gate_edges.py. A lock that names `tests/test_gate.py::test_changed_quotes_a_non_ascii_name_whatever_the_host_says` is a leftover of 77280f2, which was reverted. It is stale. Redo the lock from this text, and do not add that test to tests/test_gate.py. 022's two gate test files are locked whole by 022 and are not this spec's files. Do not change a single byte of either: no test added, no type-checker note quieted. Any basedpyright notes in them are not red and are out of scope. The new file may copy the small `_git`/`_commit` helpers from tests/test_gate_edges.py rather than import them.

Do not change `changed()`'s output. In the commit message, answer the finding with: `NOTE-WRONG: 7f0c78b18d35: RUDNIK_CHANGED is git's listing with core.quotePath forced on, by design (an env var cannot carry a byte that is not UTF-8; the value must not depend on host config); test_gate_edges locks it; spec 022's line now names the -c flag.`

## Depends on
- 022-the-gate-runs-the-projects-check-with-no-network

## Size
~60 lines

## Acceptance
- [ ] `test_changed_quotes_a_non_ascii_name_whatever_the_host_says` in tests/test_gate_quoting.py: a repo with `core.quotePath=false` and a branch that adds `café.txt` gets `gate.changed(...) == '"caf\\303\\251.txt"'`, the same listing it gets with `core.quotePath=true`. This passes on main too. It pins the contract and does not show a code defect, because there is none.
- [ ] `test_the_words_say_quoting_is_forced` in tests/test_gate_quoting.py: `gate.changed.__doc__` says quoting is forced on regardless of the host's config and does not contain "whatever the host's config says" as a description of what core.quotePath is. The `RUDNIK_CHANGED` line of specs/022-the-gate-runs-the-projects-check-with-no-network.md contains `git -c core.quotePath=true diff --name-only --no-renames`. This test fails on main until the docstring and the spec line are fixed.
- [ ] `git diff --name-only main -- tests` on the branch lists tests/test_gate_quoting.py and nothing else, and every test in tests/test_gate_quoting.py passes.

## Files
- rudnik/gate.py
- tests/test_gate_quoting.py
- specs/022-the-gate-runs-the-projects-check-with-no-network.md
