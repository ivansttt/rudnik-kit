# 81-the-readme-gets-a-session-from-a-bare-box-to-the-demo's review, after it landed

## What
81-the-readme-gets-a-session-from-a-bare-box-to-the-demo landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | README.md:24 | The revised prerequisite instructions only require installing Codex CLI, dropping the requirement to install a missing Claude CLI before discovery. | On a box with CLAUDE_CODE_OAUTH_TOKEN and ~/.codex/auth.json supplied but neither CLI installed, following the README installs Codex only; discovery cannot find a usable Claude seat, leaving only one subscription family and preventing the demo from landing. | cites: "specs/81-the-readme-gets-a-session-from-a-bare-box-to-the-demo.md: "Tell the reader to reuse them when present and to install the missing CLI before discovery"; "the README gives the complete ordered path above, with no prompt left before a session with supplied subscriptions reaches the demo."" | box 2 (id bd7137cae5d5)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_rehearse.py:946 ruff S101: Use of `assert` detected (id 878b07869cfc)
tests/test_rehearse.py:950 ruff PT018: Assertion should be broken down into multiple parts (id aa04a2ac8161)
tests/test_rehearse.py:950 ruff S101: Use of `assert` detected (id 39eaea39d826)
tests/test_rehearse.py:956 ruff S101: Use of `assert` detected (id 07f591e19ba5)
tests/test_rehearse.py:962 ruff S101: Use of `assert` detected (id 07582925369b)
tests/test_rehearse.py:963 ruff S101: Use of `assert` detected (id bd00530c6880)
tests/test_rehearse.py:966 ruff PT018: Assertion should be broken down into multiple parts (id 346510e3284a)
tests/test_rehearse.py:966 ruff S101: Use of `assert` detected (id 2eff60635166)
tests/test_rehearse.py:970 ruff S101: Use of `assert` detected (id 021a858cafac)
tests/test_rehearse.py:975 ruff S101: Use of `assert` detected (id 8ed5351553a8)
tests/test_rehearse.py:979 ruff S101: Use of `assert` detected
tests/test_rehearse.py:986 ruff S101: Use of `assert` detected (id 3ad36f604e0f)
tests/test_rehearse.py:1013 ruff S101: Use of `assert` detected (id c3332bfcb99d)
tests/test_rehearse.py:1014 ruff S101: Use of `assert` detected (id 49dc6fbce085)
tests/test_rehearse.py:1018 ruff S101: Use of `assert` detected (id d36bd1f2934b)
tests/test_rehearse.py:1024 ruff PT018: Assertion should be broken down into multiple parts (id c7eb7d97e9ae)
tests/test_rehearse.py:1024 ruff S101: Use of `assert` detected (id dfc4771a3055)
tests/test_rehearse.py:1029 ruff S101: Use of `assert` detected (id 119ee920d403)
tests/test_rehearse.py:1044 ruff PT018: Assertion should be broken down into multiple parts (id 6efc47140b0f)
tests/test_rehearse.py:1044 ruff S101: Use of `assert` detected (id 4d880735ac13)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 81-the-readme-gets-a-session-from-a-bare-box-to-the-demo

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- README.md
- tests/test_rehearse.py
