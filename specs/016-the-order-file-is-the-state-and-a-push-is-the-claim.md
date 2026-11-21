# The order file is the state, and a push is the claim

## Size: ~120 lines

## What
After this, a box can take a spec in a way no other box can also take it, with no lock and no
server. `specs/ORDER.md` on the remote's `main` is the one truth of every spec. Why a push: a
remote takes a push only on the current `main`, so the second of two writers is refused, reads what
the first wrote and decides again. That one rule replaces a coordinator.

Why a claim has an id: a box's name does not say which take a line is. A box that went silent,
lost its spec and came back would still read "its" line when the spec was taken again under the
same name, and would land or stop over the new holder. So each take makes a new id, and every
later change to that line must show it.

The file, one line a spec in the order they are built:

```
007-short-name ready
008-other <box> building 5c1d09ae
009-third landed 3fa84340be4b
010-fourth <box> stopped 77aa0b12 the check could not run
011-fifth withdrawn
next 12
```

`order.Order(text)` holds the lines and changes them in place:
- `specs()` gives `{name: [words]}` in file order. A line that is none of the shapes above (a
  comment, an empty line) is kept byte for byte. `held(spec)` gives `(box, state, claim)` or `None`.
- `take(spec, box, claim)` turns `ready` into `<box> building <claim>`, and raises `order.Taken`
  for any other state. `order.claim()` makes the id: eight random hex characters.
- **Every change to a held line names its claim**: `land(spec, sha, claim)`, `stop(spec, why,
  claim)`, `resume(spec, claim)` (stopped back to building) and `release(spec, claim)` (back to
  `ready`). Each raises `order.Lost` when the line no longer carries that claim: the spec was
  freed, taken again, landed or withdrawn by someone else.
- `free(claims)` puts each `building` line whose claim is in `claims` back to `ready`, and leaves
  every other line alone. A caller frees the claims it saw, never "every line of a box".
- `add(slug)` appends `<n>-<slug> ready` with `n` from the `next` line, zero-padded to three, and
  raises the counter. A number is never reused.

`order.commit(repo, make, message)` is the one write to `main`: fetch; `make(read)` returns
`{path: text}` (or `None` for no change) from the files as `origin/main` holds them; commit them on
top with git plumbing, touching no work tree; push. A push refused because `main` moved fetches and
calls `make` again, five times at most, then raises `order.Busy`. So a check made in `make` is
made on the very `main` the push lands on. Any other refusal raises `cli.Refused` with git's words.

`order.change(repo, apply, message)` is `commit` for the order file alone: `apply(Order)`; a raised
`Taken` or `Lost` returns `False` and pushes nothing. `order.read(repo)` is the `Order` at
`origin/main` as last fetched.

Commits carry the repository's configured identity, else the name `rudnik` at `localhost`.

## Acceptance
- [x] `test_two_boxes_take_one_spec_and_the_remote_lets_one_win`, with the kit's remote holding an
  order of two ready specs and a comment line, and two clones `a` and `b` of it. The race is made
  real inside `b`'s own call, since `change` always fetches first: `b`'s `apply` takes `001-x`,
  and on its first call only it runs box `a`'s `change` (taking `001-x` in clone `a`) before it
  returns, so `a`'s push lands between `b`'s fetch and `b`'s push:
  - `a`'s `change` returns `True`;
  - `b`'s push is refused as moved, `b` fetches and calls its `apply` again (two calls in all), the
    second call reads `a`'s line, `take` raises `Taken`, and `b`'s `change` returns `False`;
  - `b` then takes `002-y` and gets it;
  - the remote's file reads `001-x a building <claim>`, `002-y b building <claim>`, two different
    ids, the comment unchanged;
  - `add("new-thing")` on `next 3` gives `003-new-thing ready` and `next 4`;
  - a `commit` whose `make` pushes a new commit to `main` from the other clone each time it is
    called is refused as moved every time, and raises `order.Busy` after five calls of `make`.
- [x] `test_a_change_without_the_lines_claim_is_refused`: box `a` holds `001-x` under claim `c1`:
  - `land`, `stop`, `resume` and `release` with `c1` each give the line shown above;
  - after `free({"c1"})` and a new take by box `a` itself under `c2`, each of the four with `c1`
    raises `order.Lost`, `change` returns `False`, and the remote's line still reads `c2`;
  - `free({"c1"})` now changes nothing; a `stopped` line is not freed.
- [x] `just check` is green.

## Files
- rudnik/order.py
- tests/test_order.py

## Depends on
- 002-the-test-kit-plays-a-remote-and-a-model
