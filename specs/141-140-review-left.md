# 140-init-says-each-seats-answer-as-routing-uses-it's review, after it landed

## What
140-init-says-each-seats-answer-as-routing-uses-it landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/verbs/init.py:62 | The subscription on/off check disagrees with routing when use is present but is neither boolean true nor boolean false. | With a detected ready Claude subscription and config.toml containing [seats.claude] use = "true", init prints 'claude: off (config.toml)' while route._on returns True because subscription routing only excludes boolean false. | cites: "specs/140-init-says-each-seats-answer-as-routing-uses-it.md: "init ends with one line a seat, the answer routing will use"" (id d526b597f21d)
BUG | rudnik/verbs/init.py:60 | The output omits config.toml attribution when that file supplies the displayed daily call limit without supplying use. | A ready DeepSeek seat has use = true and calls_day = 50 carried from found.toml, while config.toml contains only [seats.deepseek] calls_day = 12; init prints 'deepseek: on, billed by use, up to 12 calls a day' without naming config.toml. | cites: "specs/140-init-says-each-seats-answer-as-routing-uses-it.md: "The source of the answer is named when it is config.toml."" (id 39f958db7955)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_init_config.py:25 jscpd duplicate: 8 lines (50 tokens) also at tests/test_init_config.py:72 (id 74db9221429d)
tests/test_init_config.py:66 ruff S101: Use of `assert` detected (id bde0c27ecaff)
tests/test_init_config.py:98 ruff PT018: Assertion should be broken down into multiple parts (id 0aa36798cbf1)
tests/test_module_budget.py:150 ruff PLR2004: Magic value used in comparison, consider replacing `25` with a constant variable (id 4ebc79d8a1c5)
tests/test_init_config.py:47 jscpd duplicate: 7 lines (59 tokens) also at tests/test_init_config.py:90 (id 938f2fea2bca)
tests/test_init_config.py:71 jscpd duplicate: 8 lines (51 tokens) also at tests/test_init.py:61 (id 10c91b921300)
tests/test_init_config.py:72 jscpd duplicate: 8 lines (50 tokens) also at tests/test_init_config.py:25 (id 906bbf581fdb)
tests/test_init_config.py:90 jscpd duplicate: 7 lines (59 tokens) also at tests/test_init_config.py:47 (id 0f3fabde196f)
tests/test_init_config.py:67 ruff S101: Use of `assert` detected (id bd214f28ec8d)
tests/test_init_config.py:95 ruff S101: Use of `assert` detected (id cfce265b870f)
tests/test_init_config.py:98 ruff S101: Use of `assert` detected (id a3013a6e69e5)
tests/test_init_config.py:100 ruff S101: Use of `assert` detected (id 359a251706f0)
tests/test_init_config.py:106 ruff PT018: Assertion should be broken down into multiple parts (id db6fc36de75a)
tests/test_init_config.py:106 ruff S101: Use of `assert` detected (id 921551f06d9b)
tests/test_init_config.py:107 ruff S101: Use of `assert` detected (id 91d66c177a8a)
tests/test_init_config.py:108 ruff S101: Use of `assert` detected (id c87d9266febe)
tests/test_init_config.py:109 ruff S101: Use of `assert` detected (id d72247efd130)
tests/test_init_config.py:110 ruff S101: Use of `assert` detected (id 38e64ef24a68)
tests/test_init_config.py:111 ruff S101: Use of `assert` detected (id 16b61209fb35)
tests/test_init_config.py:112 ruff S101: Use of `assert` detected
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 140-init-says-each-seats-answer-as-routing-uses-it

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- rudnik/verbs/init.py
- tests/test_init.py
- tests/test_init_config.py
- tests/test_module_budget.py
