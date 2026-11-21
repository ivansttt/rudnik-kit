# A render node alone is not a gpu

## Depends on
- 193-doctor-proves-a-headless-rootless-box-and-prints-the-one-fix-for-each-miss

## What
The owner set this rule in spec 193's ask (20 Nov 2026): the word gpu means an NVIDIA or CDI device only. On a team's Arch
boxes, an Intel iGPU's `/dev/dri/renderD*` counts as a GPU today. So a spec whose `## Needs` holds `- gpu` lands on a box that
cannot run it. After this change, `gives_gpu()` (spec 108's one seam) is true only for a found NVIDIA `gpu` with a CDI
spec naming `nvidia.com/gpu`, or for a WSL box's `dev/dxg`. A render node alone gives false. The seam lives in
`rudnik/mounts.py`; `rudnik/sandbox.py` only re-exports it as `sandbox.gives_gpu`, and the plug-in still calls it that way.
This replaces spec 108's render-node clause and nothing else of it. The `## Needs` parser does not change: a line of two
words (`- gpu wsl`) still holds on every box, an unknown word (`- tpu`) still holds, and `- wsl` is still taken on a WSL box.
`_gpu` still mounts `/dev/dri` into a gate or build where the box has one, so a spec that can use an iGPU still sees it.
`[devices] gpu = false` still gives none, and the hold and the container still read the same devices.

## Acceptance
- [x] Test first: change `test_a_spec_that_needs_a_gpu_waits_for_a_box_that_has_one` in `tests/test_gpu.py`. With only `dev/dri/renderD128` under the root (found `gpu` is `render`, no CDI file, no `[devices] gpu = false`), the `- gpu` spec stays `ready` and is not taken, and the options `mounts._gpu("podman", conf.load())` gives on that box still hold `--device=/dev/dri`. A found NVIDIA `gpu` with a CDI file under the root (`etc/cdi/nvidia.yaml`, its text naming `nvidia.com/gpu`) takes the `- gpu` spec. A WSL machine whose found `gpu` is `"none"` with `dev/dxg` under the root still takes a `- gpu` spec. The existing WSL-with-render-node step stands unchanged: the `- wsl` spec is taken, and the `- tpu` and `- gpu wsl` specs stay `ready`. On the kit as it is, the render-only box takes the `- gpu` spec.

## Files
- rudnik/mounts.py
- tests/test_gpu.py
- README.md

## Size
~25 lines: mounts.py about 6 (gives_gpu asks for the WSL and NVIDIA parts of `_gpu`, not its render line, and its docstring
says so); test_gpu.py about 15; the README's `plugins/gpu` line about 2.
