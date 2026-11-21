# A verb run before init says to run init first

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd: on a box with podman and no `found.toml`, `rudnik image`
prints the Containerfile and then refuses with "no container runtime to build the image: machine.runtime is None; install podman or
docker". Podman is installed (`rudnik machine` prints `runtime = "podman"`); what is missing is `rudnik init`, which writes
`found.toml`. `rudnik/image.py`'s `_runtime` reads `machine.runtime` from the configuration and takes "not set" for "not
installed". `rudnik/sandbox.py` has its own `_runtime` reading the same key, with the same wrong advice ("no container runtime:
machine.runtime is None; install podman or docker, or set sandbox = \"none\""), met by `rudnik run` and the gate before init. The
kit's other verbs already name the step: `doctor` says "no <found.toml>: run `rudnik init`", and `mounts.py` "no sandbox image is
set: run `rudnik init`".

The change:
- `rudnik/sandbox.py`: one function reads `machine.runtime` for both. With no `found.toml` (`conf.found_path()` missing) it refuses
  "no <found.toml>: run `rudnik init` first"; with one, it refuses as now when the runtime is not podman or docker, or not on PATH.
- `rudnik/image.py`'s `_runtime` calls it and keeps only the path lookup it needs; `sandbox._runtime` calls it after its `sandbox =
  "none"` check, which still needs no init.

## Acceptance
- [x] Test first: extend `test_the_image_text_follows_the_seats_and_is_built_once` in `tests/test_image.py`. With `found.toml` moved
  aside, `cli.main(["image"])` returns `cli.EXIT_REFUSED`, its stderr is one line naming `rudnik init`, and the fake runtime records
  no call; with `found.toml` back, the walk goes on as now. On the kit as it is, the refusal says "install podman or docker".
- [x] `rg -n 'machine.get\("runtime"\)' rudnik/image.py rudnik/sandbox.py` prints one line (today two).
- [x] `tests/test_image.py` and `tests/test_sandbox.py` pass.
- [x] Bounded growth: `rudnik/image.py` and `rudnik/sandbox.py` together grow by no more than 4 lines.

## Files
- rudnik/sandbox.py
- rudnik/image.py
- tests/test_image.py

## Size
~10 lines moved into one function, ~4 net; ~8 in tests/test_image.py

## Out of scope
Detecting the runtime when `found.toml` is missing: `init` is the one place that asks the user and writes what it found, and a verb
that guessed would build with what the user has not agreed to.
