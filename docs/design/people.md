# Several people on one fleet (v2, not built)

Status: design only. Nothing on this page is built. Each numbered part below is one or more specs of its own, in this
order; none is useful half-done, and until part 1 lands the kit has one owner a box, as `product.md` says.

The aim: each person who uses a shared fleet sees it as if it were only theirs. Their own accounts and keys do their
work, their board shows their work, the boxes' slots are shared fairly without anyone setting a number, and nobody can
stop, retry or withdraw what is not theirs.

## What exists today, and stays

- One config folder a box account holds every seat's login; any project's call may use any of them.
- The order on a project's `main` is the only state. A line names a box and a claim, never a person.
- Any box that added a project takes any of its ready specs. Slots are a box's, counted by hardware.
- The board shows every project of the box to whoever has paired a phone with it. `[seats.<name>] account` only shares a
  pause between boxes.

## 1. A person, and whose a spec is

A person is a name the box's owner adds (`rudnik person add <name>`), with a folder of their own under the config folder.
A project has one or more people; a spec has exactly one, written on its order line when the spec is pushed or planned
(`rudnik push` writes the person who ran it; a planned spec takes the person whose `PLAN.md` line it came from). A line
with no person is the owner's, so every order written before v2 reads as it does today. This part changes nothing else,
and everything below reads it.

## 2. A person's own accounts and keys

Each person's seats are found in their own folder (their logins, their `keys.env`), by the rules seats are found by today.
The owner may mark a seat of their own as shared, for every person; nothing is shared unless they do. A call that
carries a person's spec routes over that person's own seats and the seats marked shared, and no others: it never starts
on, moves to or waits for another person's seat that is not marked shared, and no sandbox ever holds the credentials of
another person's seat that is not marked shared. Pauses, reserves and metered caps are kept a person (a shared seat's
stay its owner's, seen by everyone who uses it). A person whose own and shared seats hold one family is held as a box
with one family is held today, and told so in the same words.

## 3. A fair share of the slots

Hardware is the fleet's, not a person's, and nobody sets a quota. When a slot is free it goes to the ready spec of the
person who holds the fewest slots on the whole fleet right now (builds and gates counted alike, read from the order's
building lines), the oldest ready spec of that person first; a tie goes to whoever waited longest. A person alone on
the fleet gets every slot. Nothing is kept idle for someone who has no work, and nothing running is stopped to make
room: the share is met at each take. Tests spread over idle boxes count for the person whose gate they belong to.

## 4. Act only on your own work

`retry`, `stop`, `note`, `withdraw` and their board buttons are refused on a spec of another person, naming whose it is.
The box's owner keeps every verb, and uses it by name (`--as-owner`), so it is never by accident. A fault of the kit
itself stays the owner's.

## 5. The board, cut a person

A phone pairs as a person (`rudnik board --pair <name>`). Their page shows their projects, their specs and their seats in
full; of the rest of the fleet it shows only what they need in order to wait well: how many slots are busy, and their
place in the line. Another person's spec names, stop reasons, seat names and usage never reach their page or the JSON
behind it. Alerts go to each person's own channel, for their own stops and questions only.

## What v2 must not do

- No shared key, and no spending on a person's account for another person's spec, unless that seat is marked shared.
- No setting that gives a person a fixed number of slots: a number somebody must tune is a fleet that sits idle.
- No second state beside the order: who owns a spec is read from its line, on every box, with nothing to sync.
- No person on a box with one user: unset, every rule above reads as today's kit.

## Open, for the owner

- Is a person one Unix account on each box, or a name inside one account? This page assumes a name inside one account.
- May a person plan (spend plan calls) for a project they share, or only push specs?
- Does a reviewer's seat have to be the same person's, or may the review use any shared seat of another family?
