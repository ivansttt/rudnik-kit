# A second box joins, and a silent one loses its claims

## Size: ~110 lines

## What
After this, a second machine that runs `rudnik add <url>` and `rudnik run` builds the same project
beside the first, and a box that dies does not hold its specs forever. Nothing names the other box
anywhere. Why it is this small: the take is already a push the remote arbitrates (spec 016), so
two boxes need only one more thing, a way to see that the other is alive.

**One home, one ref.** A box's name on an order line is its short hostname (spec 026), and two
machines can share one. So a beat is not stored under the name alone. Each home makes a random
id once and keeps it in a file in its state folder (`conf.state_dir()`). The home beats to
`refs/rudnik/beat/<box>-<id>` and to no other ref, so there is one writer to a ref even when two
boxes share a hostname, and a force-push never overwrites another home's beat.

`ticks/beat.py`, the loop's part (spec 026), runs once a tick for each project, after that
tick's takes:
1. **Beat.** While this home holds a feature, it force-pushes its ref with one commit whose
   message is a JSON object with `box`, `id`, `at` (this clock, epoch seconds) and `claims`. The
   claims are those of its features, taken from their take records. It pushes when that set
   differs from the set in its last beat, or when its last beat is a minute old, and not
   otherwise. A claim taken this tick is therefore in a beat this tick. A home that holds no
   feature pushes nothing.
2. **Watch.** It fetches `refs/rudnik/beat/*`. Silence is judged claim by claim, never box by box.
   A line `<box> building <claim>` is silent when the newest beat whose `box` is `<box>` and whose
   `claims` include `<claim>` has an `at` more than five minutes behind this clock. A line that no
   beat names with its own claim is not judged: unknown is not dead. That covers a box that never
   beat, and a claim taken after the box's last beat. The user frees such a line by changing it to
   `ready` on `main`. A fresh beat from another home with the same box name frees nothing and
   protects nothing, because it names other claims.
3. **Free.** The silent claims go back to `ready` in one `order.change`
   (`Order.free(claims)`, spec 016), and the ledger gets one `freed` record a line, with the box
   and the claim. `Order.free` matches the claim word, so a line the box has given up and taken
   again carries a new claim and is left alone.

**The box that comes back** holds a feature whose claim is on no order line, and it can write
nothing in that claim's name. The loop ends the feature at the next tick and touches no order line
(spec 026). A landing or a stop that got there first is refused for the lost claim (specs 025,
027). The box that took the spec starts it from `main`. v1 does not carry a dead box's half-built
branch over.

**Clocks.** The beat's `at` is the pushing box's clock, and the watcher compares it with its own,
so boxes need the same time to within a minute. The watcher says so where the user sees it. When
a fetched beat's `at` is more than a minute ahead of this clock, the tick logs one line,
`beat: <box> is <n>s ahead of this clock; boxes need one time to within a minute`.

## Acceptance
- [x] `test_a_second_box_takes_its_own_spec_and_frees_a_silent_boxs` starts with one remote that
  holds two ready specs. Two homes of the test kit stand for boxes `a` and `b`, with slots 1 each,
  no sandbox, and fakes that build and review:
  - after one tick each, the order reads one spec `a building <claim>` and the other `b building
    <claim>`;
  - the remote holds one beat ref for each home, named `refs/rudnik/beat/<box>-<id>` with the id
    from that home's state folder, and each message names its box and its claim;
  - a second tick within a minute pushes no new beat;
  - with `a`'s beat rewritten to ten minutes ago and `a` not ticking, `b`'s next tick sets `a`'s
    spec to `ready` and writes a `freed` record with `a`'s claim;
  - in that same tick, a `c building <claim>` line with no beat at all is left as it is, and so is
    an `a building <other claim>` line whose claim `a`'s stale beat does not name.
- [x] `test_a_box_that_comes_back_cannot_write_over_the_new_holder` continues from the first walk.
  `b` takes the freed spec under a new claim, and `a` wakes with its feature green, reviewed and
  at `landing`:
  - `a`'s landing child, run before any tick, answers `lost`. The remote's `main` holds no `Land`
    commit of `a`'s, and the line still reads `b building` with `b`'s claim;
  - `a`'s next tick ends its child, removes its feature folder and pushes nothing;
  - `b` builds the spec from `main` and lands it.
- [x] `just check` is green.

## Files
- rudnik/ticks/beat.py
- tests/test_beat.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
