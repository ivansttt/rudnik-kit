# The gpu plug-in holds a spec off a box without one

## Size: ~75 lines
Bounded growth: rudnik/sandbox.py grows by at most 8 lines; the plug-in package is at most 70 lines.

## What
After this, a spec that says it needs a GPU, or Windows through WSL, is built and gated only on a box that has one; every other box
leaves it `ready` for that box. The private kit only refused such a gate on a box without the device and never sent it to one
that had it (its `needs_gpu` had no caller); a far share that could not run went back to the asker. The core does it with a
hold, so the spec waits on the order until the right box takes it.

- **The package.** `plugins/gpu/`, laid out as spec 90 says: distribution `rudnik-gpu`, a `rudnik.holds` entry point `gpu`
  (spec 97).
- **One seam in the core.** `sandbox.gives_gpu() -> bool`: whether a gate or build on this box gets a GPU. It is
  `bool(_gpu("podman", conf.load()))`, the very test `_container` runs (spec 107; the runtime only changes how the NVIDIA option
  is spelled), so the hold and the container can never disagree: `[devices] gpu = false` gives none; a render node under
  `DEVICE_ROOT`, a WSL box's `dev/dxg` (even when its found `gpu` is `"none"`), or a found NVIDIA `gpu` with a CDI spec naming
  `nvidia.com/gpu` gives one; a found NVIDIA `gpu` with no CDI spec gives none. `_gpu` itself does not change. On a
  `sandbox = "none"` box the same answer stands: a GPU the sandbox would not hand over is not counted.
- **What a spec needs** is its `## Needs` section (`spec.section`) of the spec at origin/main (`project.show(project_name,
  f"specs/{spec}.md")`). With no such file or no such section the spec needs nothing and is never held. Blank lines are
  skipped; every other line must be `- <word>`, one word and nothing after it (`line.split()` gives exactly `["-", word]`).
- **What the box has:** `gpu` when `sandbox.gives_gpu()`; `wsl` when the found table's machine (`conf.found()["machine"]`) has
  `wsl` true. A box with no found machine has no `wsl`.
- `hold(project_name, spec)` checks the whole section first, then the box, so a malformed section reads the same everywhere:
  - a line that is not `- <word>` (`- gpu wsl`, `gpu`, `-`) holds on every box: `## Needs line "<line, stripped>" is not one
    word`. A builder must never read part of a line and drop the rest;
  - a word other than `gpu` or `wsl` (case counts: `GPU` is unknown) holds on every box: `needs <word>, which no box is known
    to have`. A typo must not let a GPU spec run where it cannot;
  - otherwise the first word, in order, the box lacks: `needs <word>, which this box has not`; else None.

## Acceptance
- [x] Test first: `tests/test_gpu.py::test_a_spec_that_needs_a_gpu_waits_for_a_box_that_has_one`, the plug-in installed with
  `kit.plugin("gpu", ...)` and the test kit's remote, `sandbox.DEVICE_ROOT` set to a root of the test's own (as
  tests/test_sandbox.py does). On a root with no device files, a tick takes the spec with no `## Needs` and leaves the one that
  needs `gpu` `ready`; with a found NVIDIA `gpu` and no CDI file it stays `ready`; with `dev/dri/renderD128` under the root the
  next tick takes it, unless config.toml says `[devices] gpu = false`; a WSL machine whose found `gpu` is `"none"` with
  `dev/dxg` under the root takes a spec that needs `gpu`; a spec that needs `wsl` stays `ready` on a box whose `wsl` is false;
  specs whose `## Needs` holds `- tpu` or `- gpu wsl` stay `ready` on a WSL box with a render node. On the code as it is the
  walk fails.
- [x] `just check` is green.

## Files
- rudnik/sandbox.py
- plugins/gpu/pyproject.toml
- plugins/gpu/rudnik_gpu/__init__.py
- tests/test_gpu.py

## Depends on
- 107-the-gate-and-the-build-get-the-gpu-the-box-has
- 90-the-analysers-plug-in-blocks-only-new-findings
- 97-a-plug-in-holds-a-ready-spec-and-names-its-start
