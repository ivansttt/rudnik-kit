# The gate and the build get the GPU the box has

## Size: ~50 lines
Bounded growth: rudnik/sandbox.py grows by at most 35 lines.

## What
After this, a box with a GPU hands it to its gate and build containers, so a project whose check or build needs one can run on
that box. It is the seam the gpu plug-in needs: a plug-in cannot add a device to a container, and the private kit hands the
GPU to its gate the same way, detected, never configured by hand (on WSL, `/dev/dxg` with the WSL libraries).
The core already detects the GPU (`detect.machine()["gpu"]`, `wsl`); this spec does not change detection. The device files
the sandbox finds are the proof for the render node and WSL, so a WSL box whose found `gpu` is `"none"` (no render node, no
answer from `nvidia-smi`) still gets `/dev/dxg`.

- In `sandbox._container`, for the kinds `gate` and `build` only, unless config.toml says `[devices] gpu = false`, the
  container gets the box's GPU (the key is `[devices]`, not `[sandbox]`: the top-level `sandbox = "none"` already holds that
  name):
  - a render node (`dev/dri` under the root holds a `renderD*`): `--device /dev/dri`;
  - the found machine's `wsl` is true and `dev/dxg` exists under the root: `--device /dev/dxg` and `/usr/lib/wsl` mounted
    read-only at the same path;
  - an NVIDIA GPU (the found machine `gpu` is neither `"none"` nor `"render"`) and a CDI spec naming `nvidia.com/gpu` in
    `etc/cdi` or `var/run/cdi` under the root: `--device nvidia.com/gpu=all` under podman, `--gpus all` under docker.
  Every one that applies is added; none applies, nothing is added. The paths are read under one root, so a test can give its
  own.
- Reading the devices never stops a container: a missing or unreadable CDI folder, a CDI file that cannot be read or is gone
  by the time it is read (any `OSError`), or one that is not text, counts as naming nothing and the scan goes on to the next
  file; one readable file naming `nvidia.com/gpu` is enough. The same holds for `dev/dri` and `dev/dxg`: an `OSError` there
  means that device is not added.
- `setup`, `read` and every other kind never get a device. No device is added when no runtime is used (the no-sandbox mode runs
  on the box itself).

## Acceptance
- [x] Test first: extend `tests/test_sandbox.py::test_each_kind_of_sandbox_gets_its_network_its_tree_and_its_limits` with a
  root that has `dev/dri/renderD128`: the gate's and the build's container commands hold `--device /dev/dri` and the setup's
  does not; with `[devices] gpu = false` none does; a root with `dev/dxg` and a WSL machine whose found `gpu` is `"none"`
  adds `--device /dev/dxg` and the read-only `/usr/lib/wsl` mount; a root with no device files and a found `gpu` of `"none"`
  adds nothing; a found NVIDIA `gpu` with one CDI file naming `nvidia.com/gpu` beside one that cannot be read adds the NVIDIA
  device for the runtime in use. On the code as it is the new cases fail.
- [ ] `just check` is green.

## Files
- rudnik/sandbox.py
- tests/test_sandbox.py
