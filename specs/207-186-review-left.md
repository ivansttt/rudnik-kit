# 186-main-moving-under-a-gated-feature-costs-a-turn-and-the-third-takes-the-landing-lease's review, after it landed

## What
186-main-moving-under-a-gated-feature-costs-a-turn-and-the-third-takes-the-landing-lease landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/land.py:89 | A holder whose stale lease was cleared takes a new lease immediately before answering its terminal third moved, leaving the stopped feature holding the remote lease. | f has two moved turns and holds lease A; its third gate lasts over LEASE_HOURS, so g lands and atomically replaces A with free. When f calls land.land, main differs from its gate and seen is free: _turn treats f as a new taker, pushes lease B, and answers moved. settle stops f, leaving B blocking other landings for another three hours. | cites: "specs/186-main-moving-under-a-gated-feature-costs-a-turn-and-the-third-takes-the-landing-lease.md: "Main can still move under the lease: something that is not a Rudnik landing pushes to it, or the lease went stale during a gate longer than LEASE_HOURS and was cleared. That move is the third moved. The holder frees the ref and the settle stops the feature as moved."" | box 2 (id 684b6f8ee226)
BUG | rudnik/land.py:101 | A refused lease acquisition with no competing live lease still answers moved, consuming the second turn and sending the feature to its third gate without protection. | f has one moved turn, main moves again, and a pre-receive hook rejects its lease-taking push while the landing ref remains free. The reread returns no held lease, so _turn drops status.lease and returns moved; settle counts turn two despite no lease having been acquired. | cites: "specs/186-main-moving-under-a-gated-feature-costs-a-turn-and-the-third-takes-the-landing-lease.md: "It first pushes a lease <spec> commit to refs/rudnik/landing, leased on seen, and keeps the value in the status as lease. Then it answers moved."; "Otherwise the refusal goes through today's handling unchanged"." | box 1 (id f07ca0e336b7)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_land_edges.py:247 jscpd duplicate: 8 lines (70 tokens) also at tests/test_land_edges.py:529
tests/test_land_edges.py:231 lizard CCN: test_a_remote_that_never_answers_is_a_wait has cyclomatic complexity 18, over 15 (id 1237af63467c)
rudnik/land.py:86 ruff RUF021: Parenthesize `a and b` expressions when chaining `and` and `or` together, to make the precedence clear (id 2d51cdec4549)
tests/test_land_edges.py:111 ruff S603: `subprocess` call: check for execution of untrusted input (id 0f861e8e008b)
tests/test_land_edges.py:112 ruff S607: Starting a process with a partial executable path (id db392d0bca2f)
tests/test_land_edges.py:147 ruff PT018: Assertion should be broken down into multiple parts (id d1aa7b521577)
tests/test_land_edges.py:311 ruff SLF001: Private member accessed: `_moment` (id 31034aca8080)
rudnik/land.py:30 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id ae4039c411d0)
rudnik/land.py:47 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id 78dcf5673cd0)
rudnik/land.py:55 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id be825035e72f)
rudnik/land.py:72 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 33fd6434f89a)
rudnik/land.py:93 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 4b0d0e373f40)
tests/test_land_edges.py:85 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id cd4571c51d6f)
tests/test_land_edges.py:88 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `"-C"` above, but is reassigned here by transforming `"-C"` directly instead of the derived value `_`, silently discarding the earlier computation.
tests/test_land_edges.py:529 jscpd duplicate: 8 lines (70 tokens) also at tests/test_land_edges.py:247 (id c378c42a5ed9)
tests/test_land_edges.py:294 ruff PT018: Assertion should be broken down into multiple parts (id 1a0d6a249ff7)
tests/test_land_edges.py:301 ruff PT018: Assertion should be broken down into multiple parts
tests/test_land_edges.py:310 ruff PT018: Assertion should be broken down into multiple parts (id 36c0c93b0042)
tests/test_land_edges.py:318 ruff PT018: Assertion should be broken down into multiple parts (id 489f68b7df80)
tests/test_land_edges.py:325 ruff PT018: Assertion should be broken down into multiple parts (id 57f18009e1ae)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 186-main-moving-under-a-gated-feature-costs-a-turn-and-the-third-takes-the-landing-lease

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- rudnik/land.py
- tests/test_land_edges.py
