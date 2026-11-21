# The README names the report, and the package reads the README

## Size: ~10 lines
Bounded growth: README.md grows by at most 4 lines; pyproject.toml and docs/design/product.md change one line each.

## What
Owner, 17 Nov 2026: "did we build all other things ... so it can all be published?" docs/design/product.md, "The ready bar":
"Each gets the repository address and nothing else" and "Each run leaves `rudnik report` ... as `docs/ready/<n>.md`".
docs/ready.md, step 3: "the tester runs `rudnik report` in any folder". README.md, the only page a tester holds, never
names `rudnik report`, so a tester cannot leave the evidence without asking, and a question asked is a spent attempt.
And `pyproject.toml` has `readme = "docs/design/product.md"`, whose first line says "Status: design. Nothing here is built
yet": the package's own description says the opposite of what ships.

After this:
- README.md's "When it stops" block lists `rudnik report` with one line: it writes `rudnik-report.md` in the folder it is
  run in, numbers and the kit's own words only, for the user to read and send by hand; nothing is ever sent by the kit.
- `pyproject.toml` has `readme = "README.md"`.
- docs/design/product.md's status line says what is true: v1 and the v2 plug-ins are built by the specs in `specs/`, and
  the ready bar is what stands before the repository goes public.

## Acceptance
- [x] Test first: `tests/test_readme_report.py::test_the_readme_names_the_report_and_the_package_reads_it`. README.md
  holds `rudnik report` and `rudnik-report.md`; `tomllib` reads `pyproject.toml`'s `project.readme` as `README.md`; the
  first 5 lines of docs/design/product.md do not hold `Nothing here is built`. On the code as it is the test fails.
- [x] `just check` is green.

## Files
- README.md
- pyproject.toml
- docs/design/product.md
- tests/test_readme_report.py

## Depends on
-
