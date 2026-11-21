# A stopped line whose landing is on main reads landed

## What
20 Nov 2026: a feature can land on main and still stop (the order write after the landing failed). Its order line then stays `<box> stopped <claim> ...` for good, and the spec never reads landed. After this change, a tick finds each stopped feature of this box whose own branch head is on origin/main. It writes that feature's order line `landed <head[:12]>`, the same words rudnik/land.py writes. The feature's own landing step then finishes it.

The commit is the feature's own: the `head` in its status, matched by `loop._on_main` (the landing's `Branch-Commit: <head>` trailer on origin/main's first-parent history). If a spec landed, was reopened and landed again, only the landing of the head the stopped feature holds matches, never an earlier one. A stopped feature whose head is not on main stays stopped and untouched.

The check goes in `_one` in rudnik/loop.py, where a feature whose line still carries its claim is found stopped (`stopped is not None`, after `_unfinished`). It needs one way to move a stopped line to landed. Today `Order.land` holds only a `building` line (rudnik/order.py:137-139 raises ValueError on a stopped one, and `order.change` does not catch it). So `Order.land` takes the states it may land from as optional trailing words: `land(spec, sha, claim, *held)` with `building` alone when none are given. Every caller that exists today keeps its behaviour, and the new pass calls `o.land(spec, head[:12], claim, "stopped")` through `order.change`. The line changes only while it is still this feature's stopped line under its claim. A line that some other box or claim holds is left alone (`order.change` returns False on Lost), and the feature is not touched.

The pass itself never removes the folder, so no landed record is lost. Once `order.change` returns True, the feature's status drops `stopped` and `finishing`. On the next tick its line no longer carries its claim, so the path that exists today runs: `_not_mine`, head on main, then the landing step, then `land.land` finds its landing again, then `land._done`. `_done` writes the claim's one `landed` ledger record only when none is there yet (rounds, authors, reviewer and waits come from the status that is still on disk), then removes the folder. A `git log` that fails is one line said (the `cli.Refused` from `_on_main` reaches `_move`'s `say`), and the feature stays stopped.

## Acceptance
- [ ] Test first: extend `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching` in `tests/test_loop.py`. A second spec lands on main through the walk. Its feature is then put back stopped: folder and status kept with `stopped` set, and its order line rewritten `<box> stopped <claim> cannot-land`. Within the next few ticks its line reads `landed <head[:12]>`, the ledger holds exactly one `landed` record for its claim, and its folder is gone. Meanwhile a stopped feature whose head is not on main still reads stopped and keeps its folder. On the kit as it is, the line stays stopped. The walk asserts no count of rudnik/ lines: the two budget tests below are the only line bars.
- [ ] Bounded growth: `rudnik/` ends no more than 30 lines above the origin/main it merges onto (10,328 lines, counted as the budget tests count them, at Land 205 on 20 Nov 2026). Spec 200 grants those 30 to both cumulative budgets. In `tests/test_module_budget.py`, `RUDNIK_LINES_BEFORE_143` rises by 30 from the value on main (10,308 at Land 205, so 10,338), with a comment line `# spec 200 grants it, 20 Nov 2026, a stopped line on main reads landed (200): +30.` above it. In `tests/test_land_edges.py`, `RUDNIK_LINES_BEFORE_184` rises by 30 from the value on main (10,319 at Land 205, so 10,349), with the same comment line. If main has moved either constant since, add 30 to the value main holds, not to the numbers here. No other assertion in either file changes.

## Files
- rudnik/loop.py
- rudnik/order.py
- tests/test_loop.py
- tests/test_module_budget.py
- tests/test_land_edges.py

## Depends on
192-a-box-stays-the-same-size-for-weeks

## Size
About 15 lines in rudnik/loop.py (one branch in `_one`'s stopped case, reusing `_on_main`, `order.change` and `f.hold`), 2 in rudnik/order.py (`land`'s optional held states), about 25 in the walk, and 2 budget lines in each of the two budget tests.

## Out of scope
Log, ledger and image retention: 192-a-box-stays-the-same-size-for-weeks. Landings whose main commit `land._found_again` does not recognise: they end the way any lost landing ends today.
