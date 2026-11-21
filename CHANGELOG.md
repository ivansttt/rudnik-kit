# Changelog

## 0.1.0 — 20 Nov 2026

- The loop: a plan cut into specs, each built in a sandbox, gated with `just check`, reviewed by another model family and landed.
- The seats: the work runs on the model seats a developer already has, on the hardware `rudnik doctor` detects.
- The plug-ins in `plugins/`: alerts, analysers, board, gpu, lock, night, update and workers, each a package of its own.
- `rudnik update`: proves the newest release tag on origin beside the running kit, switches to it when the box is idle and puts
  the running release back when the new one fails.
