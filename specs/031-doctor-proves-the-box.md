# `doctor` proves the box

## Size: ~110 lines

## What
After this, one command says whether this box can build and land, before the first feature finds
out the hard way. Why real proofs: a box that looks installed and fails at its first gate costs a
stranger an evening. Every check here does the real thing once, small.

`rudnik doctor [--no-calls]` runs these in order and prints one line each, `ok <code>: <what>` or
`MISS <code>: <the one line that fixes it>`. The code is the check's fixed name; the text after it
is for the user and may quote a tool.

| code | the proof |
|---|---|
| `python`, `git` | Python is 3.11 or newer; git is 2.38 or newer (the gate's merge needs it). |
| `found` | `found.toml` exists (else `rudnik init`). |
| `image` | A container runtime was found, and its image builds (`image.ensure`, spec 013). The first build takes minutes and says so before it starts. |
| `sandbox` | A `gate` sandbox runs `true` (spec 012): the runtime, the image, the limits and the mounts work together on this box. The fix line carries the runtime's own last words. |
| `disk` | The state folder's disk has 20 GB free. |
| `seat-<vendor>` | One line a seat, below. |
| `families` | Two families are usable, and one of them builds: `route.choices` gives a builder and, against its family, a reviewer (spec 009). A miss prints the line of `route.why_none`, with the cheapest second account. |
| `push` | Each project's remote accepts a new branch from here, the way a feature's branch is pushed (spec 020): with prompts off, `origin/main`'s commit is pushed to a scratch branch `rudnik-doctor-<random hex>`, which is then deleted. A refusal at either push (a missing credential, a hook, a protected remote) is a miss that names the two fixes of spec 018; a probe branch the delete left behind is named in the line. The proof covers a new branch only; a rule on `main` alone is not seen here. |

**A seat's proof** is one call through the kit's one door: `call.attempt` in a `read` sandbox on
an empty scratch tree, with `creds.box` (spec 014) and the prompt "Answer with the single word
ok." So every rule at the door holds here as anywhere:
- a metered key with no yes is not called: `ok seat-<vendor>: not called, it waits for your yes`;
- a metered key with a yes spends one of its day's calls, and one that has none left is not
  called (spec 030);
- a login near its end is renewed first, and one that ended is named with its command (spec 015);
- a paused seat is not called: `ok seat-<vendor>: paused until ...`;
- any other state but `ok` is a miss that names the state and the seat's `need`.

`--no-calls` skips the seats' proofs and says that it did.

`doctor.checks(calls=True)` returns the same as a list of `(code, ok, text)`, for `report` (spec
042), which takes the codes and never the text. It ends with `PASS`, or with the first miss's fix
line again, and exits 0 or 1.

What it changes is only this: the image and `found.toml`'s `image` line; what a call through the
door writes as any call would (a metered seat's day count under `<state>/quota/`, a renewed login
file, a pause the call met); and the probe branch, pushed and deleted. Nothing else on the box or
the remote, and no home of a proof is left.

## Acceptance
- [x] `test_doctor_passes_a_box_that_can_build_and_names_the_first_miss_of_one_that_cannot`, under
  the kit's home with fakes for `podman`, `claude` and `codex`, a `found.toml` from `init --yes`
  and one project:
  - with everything in place the lines are all `ok` and the last line is `PASS`, exit 0; each fake
    model got the one-word prompt once, no home of a proof is left, and the remote holds no
    `rudnik-doctor-` branch;
  - `--no-calls` calls no model and says so;
  - with the fake `podman` answering `image inspect` and `build` as before but exiting 125 with its
    own words on `run`, `image` is `ok`, `sandbox` is a `MISS` holding the fake's words, exit 1,
    and the last line repeats that fix;
  - a Claude that answers "not logged in" is a `MISS` naming `login` and `claude setup-token`;
  - with the `codex` seat removed, `families` is a `MISS` that names a second family and a
    DeepSeek key, and the exit is 1;
  - with the project's remote given a `pre-receive` hook that exits 1 (it refuses every update,
    as root too), `push` is a `MISS` naming both fixes, and the remote's refs are as they were;
  - with no `found.toml`, the only miss names `rudnik init`.
- [x] `test_a_seats_proof_goes_through_the_door_like_every_call`, with a DeepSeek key beside Claude:
  - with no yes, DeepSeek's fake is not started, its line is `ok` and says it waits for a yes,
    and `families` is a `MISS`: a key that may not be used is no second family;
  - with a yes and `calls_day = 1`, the first `doctor` calls it once and the day's count is 1;
    the second `doctor` does not call it, and its line says the day's calls are used.
- [x] `just check` is green.

## Files
- rudnik/verbs/doctor.py
- tests/test_doctor.py

## Depends on
- 013-the-image-holds-the-seats-clis
- 015-a-login-that-ends-is-renewed-or-named
- 018-add-brings-a-project-in
- 030-a-metered-key-waits-for-a-yes-and-stops-at-its-calls-a-day
