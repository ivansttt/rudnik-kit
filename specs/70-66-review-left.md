# 66-readme-is-enough's review, after it landed

## What
66-readme-is-enough landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | README.md:44 | The new plan-push instructions omit pulling the initialization commit that `rudnik add` just pushed, so a first-time user's push is rejected. | A user has an up-to-date local checkout of a repository without .rudnik.toml or specs/ORDER.md, runs `rudnik add <url>`, and accepts initialization; add pushes those files to remote main from its separate state checkout. Following lines 39–44 in the user's checkout creates a commit on the old main, so `git push origin main` fails as non-fast-forward and the feature never reaches the remote plan. | cites: "specs/66-readme-is-enough.md, ## What: "a stranger with the repository's address can install Rudnik and land a feature with nothing but the README."" (id 600ce55dfa96)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_readme.py:1 ruff INP001: File `tests/test_readme.py` is part of an implicit namespace package. Add an `__init__.py`. (id 291ccb361a43)
tests/test_readme.py:20 ruff E402: Module level import not at top of file (id 2c4239d20d15)
tests/test_readme.py:41 ruff S101: Use of `assert` detected (id 1f9c532d6a94)
tests/test_readme.py:51 ruff PLR2004: Magic value used in comparison, consider replacing `120` with a constant variable (id ed4fa0780212)
tests/test_readme.py:79 ruff PT018: Assertion should be broken down into multiple parts (id aeb30f9f8aa7)
tests/test_readme.py:87 ruff S603: `subprocess` call: check for execution of untrusted input (id 4591f3642c90)
tests/test_readme.py:87 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 210ac30d0c17)
tests/test_readme.py:48 ruff S101: Use of `assert` detected (id eba89a009be4)
tests/test_readme.py:51 ruff S101: Use of `assert` detected (id adc5eb153941)
tests/test_readme.py:53 ruff S101: Use of `assert` detected (id 902967de07a5)
tests/test_readme.py:57 ruff S101: Use of `assert` detected (id 4213e6507b41)
tests/test_readme.py:62 ruff S101: Use of `assert` detected (id 4a09b56b2456)
tests/test_readme.py:65 ruff S101: Use of `assert` detected (id 725a2a045b9e)
tests/test_readme.py:69 ruff S101: Use of `assert` detected (id e3132f9a6d78)
tests/test_readme.py:74 ruff S101: Use of `assert` detected (id d7216fd35fcc)
tests/test_readme.py:77 ruff S101: Use of `assert` detected (id 410f60f7397f)
tests/test_readme.py:79 ruff S101: Use of `assert` detected (id 8a9388a79940)
tests/test_readme.py:80 ruff S101: Use of `assert` detected (id e78080b27f6d)
tests/test_readme.py:85 ruff S101: Use of `assert` detected (id 6abc7e39fab3)
tests/test_readme.py:95 ruff S101: Use of `assert` detected (id 89c93fb78eac)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 66-readme-is-enough

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- README.md
- tests/test_readme.py
