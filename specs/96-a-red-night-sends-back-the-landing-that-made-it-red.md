# A red night sends back the landing that made it red

## Size: ~120 lines
Bounded growth: the core does not change; the night plug-in grows by at most 130 lines.

## What
After this, a red night finds the landing that made main red, on evidence, and sends it back: its merge is reverted on main and
its spec is `ready` again, at the front of the order, with the evidence in its text for the next builder. Ported from the
private kit's night. Its proven rules: evidence, never a bisect and never a guess (owner, 27 Oct 2026: the kit had sent back
"seven innocent Lands on their picks"): a landing is convicted only when the check is red on its tree and green on its first
parent; with no previous green night nothing is blamed (bisecting fifty old landings, a whole run each, 27 Oct 2026); no
evidence, nothing is reverted and the fix goes forward (owner, 23 Oct 2026); main is judged again just before the revert, and
a revert that is not green is never pushed.

- **When.** In spec 95's child (`run`), after `_run` gives `red` and before anything is pushed: the blame below runs first,
  and the red verdict goes out in one push with the blame's outcome (see **One push**). With no `refs/rudnik/night/green` the
  record gains `blame: "no green night"`, nothing more is checked, and the verdict is pushed as spec 95 pushes it.
- **The candidates** are the commits on the first-parent line from the green main (not included) to the red main whose message
  starts `Land ` (a core landing), newest first, at most `[night] blame` of them (`.rudnik.toml`, default 8).
- **Evidence.** For each candidate in turn: `gate.check` on the landing's tree, then on its first parent. The search never
  checks a sha it already checked this night, and never checks the red main again: spec 95's two runs on it (the flaky rule)
  are its verdict, red. A first parent equal to the green main counts as green without a check. Red on the landing and green
  on its parent convicts it, and the search ends. A `cannot` on either ends the search with no conviction. No conviction: the
  record gains `blame: "none"` and main stays as it is.
- **Main again.** Just before the revert, read the remote's main. When it is still the red main, its verdict is the night's
  red and it is not checked again. When it moved, `gate.check` it once: green means it was fixed forward, and nothing is sent
  back (`blame: "fixed"`); `cannot` sends nothing back (`blame: "main cannot be checked"`); red goes on, on the new main.
- **Sending back.** In a scratch clone of that main: `git revert -m 1 --no-edit <landing>`; a revert that does not apply
  cleanly sends nothing back (`blame: "revert conflicts"`). The revert also undoes the landing's order line, so `ORDER.md` is
  put back as it is on that main, and only then the line is sent back with `Order(text).reopen(<spec>, <sha>)` (spec 94), where
  `<spec>` is the `Land <spec>` message's and `<sha>` is the convicted landing's own second parent (its `Branch-Commit`) cut to
  the order's 12 characters, never whatever sha the line reads now. `reopen` raising `Lost` (the spec landed again since, or
  its line is not that landing's) sends nothing back (`blame: "landed again"`): a newer landing is never reopened for an older
  one. The spec file `specs/<spec>.md` gains at its end a section `## Sent back by the night of <date>` with the gate's red
  line and the two shas; all of it is one commit, `Night <date>: send back <spec>`, with a body naming the evidence.
  `gate.check` on that commit must be `green`: red sends nothing back (`blame: "revert stays red"`), and so does `cannot`
  (`blame: "revert cannot be checked"`); an unverified commit never reaches main.
- **One push.** The record (verdict red, line, seconds, and `blame`, plus `reverted: <sha>` when sent back) and, when sent
  back, the revert commit go out in one `_push` (`--atomic`): the night's ref leased on the record commit the child took
  (`taken`), and `refs/heads/main` leased on the main the revert was made on. A night taken over (its ref no longer `taken`)
  pushes nothing, neither the record nor the revert, and stops. A push refused while the ref still holds `taken` means main
  moved: **Main again** and **Sending back** run once more on the new main, at most three tries in all; after the third, the
  record goes out alone with `blame: "main kept moving"`. With no revert, the record goes out alone, leased as spec 95 leases
  it. While the blame runs the record has no verdict, so spec 95's `_running` keeps any other night from starting, and a
  takeover after three hours is refused by the lease.

## Acceptance
- [x] Test first: extend `tests/test_night.py::test_one_box_checks_main_once_a_night_and_a_flaky_red_blames_nothing` with a
  green night, then three `Land ...` commits of which the middle one breaks the check, then a red night. The walk checks that
  the middle landing alone is convicted; that main gains one commit whose tree no longer holds that landing's change, whose
  order line reads `<spec> ready` above the other ready lines and whose spec file ends with the night's section; that the
  night's record (with `blame` and `reverted`) and that main commit arrived together; that the blame ran `gate.check` on no sha
  twice and never on the red main; that with no green ref nothing is checked after spec 95's runs on the red main; that a red
  that a later landing already fixed (main moved and green before the revert) pushes nothing to main; and that a revert whose
  check is `cannot` pushes nothing to main. On the code as it is the new cases fail.
- [x] `just check` is green.

## Files
- plugins/night/rudnik_night/__init__.py
- tests/test_night.py

## Depends on
- 94-a-plug-in-sends-a-landed-spec-back
- 95-the-night-plug-in-checks-main-once-a-day
