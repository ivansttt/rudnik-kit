# NN — Short name

## What
One sentence. What a user can do after this exists that they could not before.

## Acceptance
Each line must be checkable by a machine or by looking at a screenshot.
No adjectives. "Clean", "polished", "intuitive" are not acceptance criteria.
Read the boxes together before you hand this over: a planner must be able to satisfy every
one of them at once. "Nothing on stdout", "byte for byte unchanged", "equals" and "reads
only what was appended" are absolutes — say what they exclude (an error after output has
started, a rewrite that keeps the size) or a plan will be blocked on the edge you did not
mean. Every sentence in What that changes behaviour has a box; a sentence without one is a
guess you are handing the planner.

Two kinds of box. A MACHINE box is objective -- a number, a test, a check that passes or fails --
and only machine boxes decide whether a feature lands. A box marked **you:** is yours: it names
what you will be shown (screenshots, a clip, a build to try, a report to read) and asks ONE
question of taste -- feel, look, readability, tone. It never blocks: the fleet saves what it
names, lists it in the feature's note under "Yours to judge", and keeps going; your verdicts
collect at your gate. If a box CAN be measured, it is a machine box -- "yours" is not a place
for what is hard to specify. A visual finding by a model is advisory unless it breaks a machine box.

Everything a box needs made -- a settings key, a capture size, a clip, a fixture -- is made by a file in
this spec's ## Files or by a spec in its ## Depends on. A test case that pins behaviour this spec leaves
unchanged is exempt from "a new case fails at the base", and its name holds the word `unchanged`.

- [ ] GET /thing returns 200 for a signed-in user
- [ ] anonymous request redirects to /signin
- [ ] empty state shows the placeholder, not a blank page
- [ ] no layout shift over 0.1 CLS on the /thing page at 1440px and 375px
- [ ] **you:** screenshots of /thing at 1440px and 375px -- does it read as one calm page?

A box that says "every X" or "each X" says where X is read from, or the order is refused before
anything is planned. A box says every X when it holds the word `every` or `each`,
case-insensitively, followed by a word that is neither a number nor a unit of time (`s`, `second`,
`seconds`, `minute`, `minutes`, `hour`, `hours`, `day`, `days`) -- `every 30 s` is a schedule, not
a promise about a set. It says where X is read from when the SAME box also holds one of exactly
four things: a word containing `/` (a path), a word containing `*` (a glob), a `## <Section>`
reference, or a backticked all-caps environment variable name. Nothing else counts and there is no
escape marker: an author who means it names the source.

A box about a pose or a visual stack names at least one real or fixture clip, never only the rest
pose.

A box that bounds a number which a bought clip, a capture or a committed test already has writes main's
value beside the bound: `(main today: 9.4°, from art/state/bs_balance_walk/metrics.json)`. If today's
value breaks the bound, the box names the ## Files entry that will move it.

Three box markers, spelt exactly and matched case-sensitively: `**you:**` is yours, `**spec:**` is
the spec author's own work after landing, and `**post:**` is post-landing work. A hands-on owner
box is `**you:** (hands-on)` -- the marker is still `**you:**`, the words `(hands-on)` follow it.
Spec 09 makes the gate and the review skip the last two.

a **you:** box never blocks, with one exception: the owner's "no" parks the feature at its next
step and raises a question for the spec session. Parking is not a landing decision — only machine
boxes decide landing

## Inputs
The ONLY inputs this code will ever get, where they come from, and a folder of real samples.
Every reviewer, test writer and checker judges against this list and nothing wider: a finding
about an input outside it is advisory and never blocks. Outside it the code only has to fail
cleanly (exit 2 and a one-line message). Without this section, reviewers invent inputs no
source of yours produces, and a feature goes round review for days (02-mesh-checks, 24 Sep).
- what: GLB files, triangle meshes only, that passed `gltf-transform validate`
- from: Tripo exports, Blender/MPFB exports
- samples: tests/corpus/meshes/ (real files; tests must run on them)
- outputs: report.json, read by spec NN

## Files
The paths this spec is expected to change, one `- ` bullet per line, globs allowed. The
reviewers read them as the footprint the change promised; a branch that reaches further says why
in its commit. `-` means "anywhere".
What a test loads (a capture scene, a stage, a fixture) lives in that test's own folder, beside it.
In Godot that is `godot/test/<feature>/<name>_capture.tscn` next to `test_<name>.gd`.
- src/thing.py
- tests/test_thing.py
## Depends on
- NN-other          # or: -
# Every spec whose OUTPUT a box here needs; this one starts after it lands. A box that needs
# another spec's output does one of three things:
#   name that spec here, or a spec that names it here: the chain is followed;
#   carry a snapshot of what it produces, committed beside this spec and named in ## Inputs,
#     and call it a snapshot in the very sentence that names the other spec;
#   name a stub in the box itself, "until <spec> lands, <what stands in>"; the spec that
#     lands it then says it is replacing that stub.
# Not for a spec that only shares a file with this one: that needs no entry here. A shared file
# is a conflict computed from ## Files, and a dependency nobody needs is a wait nobody asked for.
# Keep these lines as # comments: every other word here is read as a spec's name.
## What wakes you up, and how to avoid it
<!-- jscpd:ignore-start -->

A feature stops for a person only when the spec leaves open a question neither the builder nor
the on-call session can settle. In the second trial every one of five features stopped that way,
and nine owner rulings were needed. Almost all of them were answering a question the spec should
have answered. These are the ones that actually came up; they are worth a minute each.

- **Say what the input may NOT be.** "Reads decimal numbers" did not say whether `inf`, `nan`
  and `0x1p3` are numbers. `strtod` accepts all three, case-insensitively and after a sign, so
  the answer changed the implementation. Name the tokens that must fail.
- **Every sentence in What needs a box, and every box needs to be reachable from Files.**
  "Reads from a file or stdin" had no box, and the only file that could do I/O was outside the
  Files list — so the branch could not satisfy its own What. The reviewers caught it; you
  should not need them to.
- **Decide the empty case explicitly.** Sum of nothing is 0; mean of nothing is an error. If
  two functions in one spec differ like that, say so, or the builder will pick one and be wrong.
- **Say who owns a shared file.** Two specs that both list `main.c` under `## Files` are built
  one after the other, by the order; split the file if they should be built at once.
- **Pin the units and the tolerance.** "Completes in under a second" — CPU or wall clock? "To
  within 1e-9" — is that the whole accuracy requirement or a floor?
- **Do not smuggle in extras.** A spec that asks for a sum should not get a count accessor
  too. Name what is NOT in scope; "Out of scope" below is not decoration.
- **Absolutes need their exceptions written down.** See the note under Acceptance.

If you cannot write a box that could fail, you do not have a feature yet — you have a wish.

<!-- jscpd:ignore-end -->
## Out of scope
Name the adjacent thing this is NOT, and which spec owns it.
