# The real path is proven in real containers

## Size: ~210 lines of tests (the real suite ~170, the gate's lock ~40), a recipe

## What
After this, `just real` proves the three things no fake can: that the demo lands in the image a
stranger gets, that a call which ends leaves no container running and no login behind, and that
what a project's setup installs with the network is there for a check that has none, and nothing
more than that.
Why a suite of its own: every other test runs with `sandbox = "none"` or a fake runtime,
so that the kit's own gate, which has no network and no containers inside it, can run them. That
is how a demo that needed pytest, in an image without it, once passed every test. Something has to
run the real thing.

- `just real` runs `python3 -m pytest tests/real/` with a real podman or docker and the network. A box with no
  runtime **fails** it; it does not skip.
- **The real suite is this spec's product, not its lock.** The gate has no network and no runtime, so it
  cannot run `tests/real/`; `just real` does, and its green is the owner's **you:** box
  after the landing. The spec's lock is one test the gate runs, `tests/test_real_recipes.py`, which walks the
  recipes. No acceptance box names a test under `tests/real/` as a locked test.
- **`just check` leaves the real suite to `just real`, and FLEET_ONLY is the floor.** With no unit named,
  `check` runs the whole of `tests/` but `tests/real/` (it passes `--ignore=tests/real`), so the night and a
  builder's own run never need a runtime. A unit that `FLEET_ONLY` or `RUDNIK_ONLY` names is run as named,
  with no `--ignore`: the project's picker may add tests, never drop one. Its bound stays
  `FLEET_UNIT_SECONDS` 60.
- **The real suite's time bound.** `tests/conftest.py` fails any test over `FLEET_UNIT_SECONDS`;
  the `real` recipe states its own number, as the conftest says a project does:
  `FLEET_UNIT_SECONDS=1800`, thirty minutes a test, which holds a cold image build, the ten-minute
  landing and the two stall cases. No other
  recipe and no other test changes its bound.
- No GitHub workflow (owner, 14 Nov 2026: the lane's token may not push one; GitHub refused every push of 040 for 9 hours).
  `just real` runs on a box with a runtime; a red run blocks a release: the ready bar asks nobody while it is red (spec 042).
- **The models are scripted, the rest is real.** `tests/real/kit.py` adds two vendors to the test
  home's `config.toml`, of two families, each with an `install` line that writes a fixed script
  into the image as its CLI (spec 013). `one` answers the plan role with one spec for the demo's
  line and builds it with a fixed change and its `unittest` test; `two` reviews and finds
  nothing. A prompt that holds the word `stall` makes `one` append a line to `/work/alive` every
  second, for ever. `kit.py` imports without a runtime, so the suite collects anywhere.
- **`one` logs in with a file.** Its vendor table has `login = {kind = "file", path =
  "~/.one/login.json"}` (spec 014). The kit writes a synthetic login at that path in the scratch
  home, JSON with a `tokens.refresh_token` and a field `seen` holding a random word the test keeps.
  `one`'s script reads `$HOME/.one/login.json` inside its container on every call: it exits
  non-zero when the file is missing, its fixed change's test file carries the comment
  `# seen <word>` with the word it read, and each `alive` line is that word. So a call that ran
  proves the login reached the running container. `two` logs in with a token.
  The image, the sandboxes, the credentials' homes, git and the loop are the shipped ones.

## Acceptance
- [ ] `test_just_real_runs_the_real_suite_and_check_leaves_it_out` in `tests/test_real_recipes.py` (the
  lock; the gate runs it), with a stub `python3` first on `PATH` that records its arguments and its
  `FLEET_UNIT_SECONDS` and exits 0:
  - `just real` calls pytest on `tests/real` with `FLEET_UNIT_SECONDS=1800`;
  - `just check` with no unit named calls pytest with `--ignore=tests/real` and leaves
    `FLEET_UNIT_SECONDS` unset (60);
  - `just check` with `FLEET_ONLY=tests/real/test_real.py` calls pytest with that unit and no `--ignore`,
    and with `RUDNIK_ONLY=tests/test_spec.py` with that unit alone;
  - the real `python3 -m pytest --collect-only -q tests/real/test_real.py` lists exactly the two walks below,
    with no runtime on the box;
- [ ] `tests/real/test_real.py` holds
  `test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call`, which under
  `just real`, in a scratch home with `init --yes`, walks:
  - `rudnik image` builds the default image; `rudnik doctor` prints `PASS`;
  - `rudnik demo`, then `run --once` until the plan line is ticked, ten minutes at most: the demo's
    `main` holds a `Land` commit built by `one` and reviewed by `two`, and `words.py --top`;
  - the landed test file holds `# seen <word>` with the kit's word: the file login was in `one`'s
    home inside its container;
  - `work/gate.log` of the run, kept by the test, holds unittest's `OK`: the demo's own check ran
    in the default image, in a container the runtime reports as having no network;
  - the image holds no `pytest`, and the demo did not need it;
  - after the landing no container of the kit is left running, and no file at `.one/login.json`
    (nor any other path a vendor names as a login) is under any home of the state folder; the
    scratch home's own `~/.one/login.json` is still there, byte for byte;
  - `call.attempt` of seat `one` with the prompt `stall`, a clock of five seconds and
    `creds.box` on a `build` tree is `timeout`. At the moment it returns, the runtime lists no
    container of the kit; `alive` has lines and each is the kit's word, and it has no more of them
    three seconds later; the call's home holds no `.one/login.json`;
  - a feature whose spec holds the word `stall`, so that its builder never answers, its child
    started by a tick. Before `loop.end(f)` the test waits, three minutes at most, until the
    runtime lists a running container of the kit for that feature and the tree's `alive` is
    nonempty and has grown between two reads a second apart; the test fails if that never comes.
    When `loop.end(f)` returns, the runtime lists no container of the kit; `alive`'s line count at
    that moment and three seconds later is the same; the feature's `homes` hold no
    `.one/login.json`.
- [ ] `tests/real/test_real.py` holds
  `test_npm_and_python_dependencies_installed_with_the_network_are_there_for_a_check_without`, which
  under `just real`, on a project with a `package.json` and its lock file naming one small package of the
  public npm registry, a `requirements.txt` naming one of PyPI, `setup = "npm ci && pip install -r
  requirements.txt"`, and a check that requires both packages and exits 1 if it can open a
  connection to either registry, walks:
  - `gate.run` on a feature with an empty commit answers `green`;
  - the same project with its `setup` line removed answers `red`: the packages are not in the
    image by accident;
  - after `build.setup` on the builder's tree, a `build` sandbox imports both packages, and
    `deps/build` and `deps/gate` are two folders with no file in common;
  - after `main` drops the PyPI package's line from `requirements.txt` and the check still
    imports it, the next `gate.run` answers `red`: what the first gate installed is not there.
    With the line back it is `green` again, and `deps/gate/pip` still holds the first download.
- [ ] **you:** `just real` on your own box: green?
- [ ] `just check` is green.

## Files
- justfile
- tests/real/kit.py
- tests/real/test_real.py
- tests/test_real_recipes.py

## Depends on
- 031-doctor-proves-the-box
- 036-the-loop-cuts-the-plan-and-ticks-a-line-whose-specs-landed
- 038-demo-makes-a-project-with-one-feature-to-land
