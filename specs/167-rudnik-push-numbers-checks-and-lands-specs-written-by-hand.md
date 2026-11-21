# Rudnik push numbers, checks and lands specs written by hand

## What
19 Nov 2026, the parity audit (S4), checked the same day on main 53fb5a3: the core has no way to land a spec someone wrote
by hand. To add one today, the owner picks the number from the `next N` line of `specs/ORDER.md`, renames the file, adds the
`ready` line and raises `next`, then runs `git push`. Nothing checks the spec against the bar a planner's spec meets. When
`rudnik plan` or a take moved main in the meantime, the push is refused, or two specs take one number. The kit's `fleet push-main` does
these steps for the owner. The core already has every part:
- `plancheck.check` judges a planner's answer: the sections, at most two tests, a test file, at most three files, 120 lines, no
  file an open spec names, and needs that resolve;
- `plancheck.named` numbers each spec from the order's counter, adds its `ready` line and writes its `## Depends on`;
- `order.commit` fetches, applies, pushes and retries when main moved.

`rudnik/plan.py` already uses all three together, in `_Run.land`.

The change:
- New `rudnik/verbs/push.py`: `rudnik push [project] <file.md>...`. An argument that ends in `.md` is always a file. At most one
  argument does not end in `.md`; it must come first and is the project. With none, the box's one project is used, the same choice
  `rudnik plan` makes (so a project whose own name ends in `.md` is pushed to only as the box's one project). No file, or two
  non-`.md` arguments, is refused.
- Each file is read as UTF-8 before anything is fetched. A file that cannot be read (missing, a directory, unreadable, not UTF-8)
  is refused with `cli.Refused`, one line naming the file and the reason, and nothing is pushed: the `OSError` or
  `UnicodeDecodeError` never escapes `cli.main`.
- Each file's name, without `.md`, is its slug and id; a name that begins with a number is refused as already numbered. Its
  `## Depends on` bullets become its needs: other slugs of this push, or open specs of the order. The rest of the text is the
  spec's text. Together the files make one planner answer.
- Inside one `order.commit` on the project's clone, with `project.env`, the answer is judged on the main being pushed to:
  `plancheck.check` with the order and the files open specs name. A fault refuses the whole push, one line per fault, and nothing is
  pushed. Otherwise `plancheck.named` gives the files and the order. A main that moved is fetched again and judged again by the retry
  `order.commit` already does.
- It prints one line per spec: `<project>: specs/<n>-<slug>.md ready`.
- `rudnik/plan.py`'s `_taken` becomes public as `taken`, the one reader of the files open specs name.
- `rudnik/verbs/plan.py`'s choice of project (one name, or the box's one project) becomes a function that both verbs call.
- `tests/test_module_budget.py`'s comment above `RUDNIK_LINES_BEFORE_143` carries no date: the line 164 left there
  (`owner 19 Nov 2026: ...`) breaks `tools/privacy.py`'s dated-note rule, which refuses a date outside `specs/`. It becomes
  `# owner, parity: a hand given on any box reaches the holder (164): +34.`

## Acceptance
- [x] Test first: extend `test_rudnik_plan_cuts_the_one_project_and_says_so_in_one_line` in `tests/test_plan_verb.py`. After the
  cut, main has `001-alpha-part`. Two files are written in tmp_path: `beta-part.md`, whose `## Depends on` names `001-alpha-part`,
  and `gamma-part.md`, which has no `## Acceptance`.
  - `cli.main(["push", <gamma>, <beta>])` returns `cli.EXIT_REFUSED`. Its stderr names `gamma-part` and `## Acceptance`, and the
    remote's main is the commit it was before.
  - `cli.main(["push", <tmp_path / "missing.md">])` returns `cli.EXIT_REFUSED`, its stderr names `missing.md`, and the remote's
    main is unchanged.
  - `cli.main(["push", <beta>])` returns 0 and prints exactly `notes: specs/002-beta-part.md ready\n`. Main's `specs/ORDER.md`
    holds `002-beta-part ready` and `next 3`, and main's `specs/002-beta-part.md` ends `## Depends on\n- 001-alpha-part\n`.
  - On the kit as it is, `push` is no verb.
- [x] `tests/test_plan_verb.py`, `tests/test_plan.py`, `tests/test_module_budget.py` and `tests/test_privacy.py` pass.
- [x] Bounded growth: `rudnik/` grows by no more than 45 lines. Every file under `rudnik/` is already counted at the cap
  (`RUDNIK_LINES_BEFORE_143` + 20 on 53fb5a3). So `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` rises by exactly this
  spec's growth in `rudnik/`, with an undated comment: `# owner, parity: the workflow lands hand-written specs (167): +N.`
  (N the growth). `python tools/privacy.py tests/test_module_budget.py` prints no fault. `rg -n 'order\.commit' rudnik/verbs/push.py`
  prints one line.

## Files
- rudnik/verbs/push.py
- rudnik/verbs/plan.py
- rudnik/plan.py
- tests/test_plan_verb.py
- tests/test_module_budget.py

## Depends on
- 164-a-retry-or-a-stop-given-on-any-box-reaches-the-box-that-holds-the-feature (both raise the budget in tests/test_module_budget.py)

## Size
~45 lines in rudnik/ (a new verb of ~38 with the file reading and its refusal, the shared project choice), ~30 in
tests/test_plan_verb.py, 3 in tests/test_module_budget.py

## Out of scope
- Running the project's check on code the owner pushes. The audit's S4 asked for this; it is dropped. On rudnik-core, 154's CI
  already runs `just check` on every push. On a team's project, code reaches main as specs the kit gates. A check before a plain
  `git push` would be a second gate on work already judged.
- Tagging a release on land.
- Pushing straight from the owner's checkout: the verb reads the files and pushes through the box's clone and token, so the owner
  pulls afterwards, as they already do after `rudnik add`.
- A way to name a project whose name ends in `.md` when the box holds more than one project.
