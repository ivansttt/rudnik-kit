# 378 — init keeps the local model's memory out of the build limits

## What
`detect.limits` (rudnik/detect.py) derives the slots, the gate's memory and each build's memory from the box's `ram_gb` alone, and
`_found_table` in rudnik/verbs/init.py writes them to found.toml. A box whose only other family is a model server (spec 249, the seat
`local`) reviews on that server, so the model stays in memory while builds and the gate run beside it, and the limits never count it.
The seat's `verifier` (spec 334, rudnik/review.py `_verified`) is a second model that the same server loads when the reviewer reports
blocking findings, so it is held too.

The HP mini-PC rehearsal (2 Dec 2026: a fresh minimal Arch VM, 12 threads, no GPU, ollama with `qwen2.5-coder:14b` as
`[seats.local]`) measured: the 14b model is 8.4 GB in /api/tags and held 12.5 GB resident (llama-server RSS) while it reviewed; a
27B Qwen at Q4_K_M is 16.3 GB there and held 21.7 GB. The HP box has 32 GB, which `detect.machine` reads as `ram_gb = 31`, with
`cores = 12`. With one writer, `limits` gives 2 slots, a 7 GB gate and 8 GB builds: 23 GB of caps, plus 12.5 GB for the 14b model,
is 35.5 GB on a 31 GB box. The out-of-memory killer, not the sandbox's caps, would end a build there.

After this change:
- `local.held_gb(row)` asks ollama's `/api/tags`, beside the row's `/v1` url, once, and sums over the distinct names among the row's
  `model` and `verifier`: each listed one with a whole `size` gives its size in whole GB, rounded up, plus `local.HELD_GB` (5); a name
  not listed gives 0. It gives 0 when the server or the list cannot be had. A verifier that is the model itself counts once.
- `detect.limits(found, build_seats, kept_gb)` subtracts `kept_gb` from `ram_gb` before it derives anything. Its floors (one slot,
  a 2 GB gate, a 2 GB build) stay. `detect.LEAST_GB` (6: 2 GB for the box, the 2 GB gate and one 2 GB build) is the least memory
  those floors need.
- `_found_table` passes `local.held_gb` of the seat `local` as routing sees it (`_as_set`: config.toml's model and verifier win over
  the ones found), or 0 when that seat says `use = false`.
- When the held models leave the box less than `detect.LEAST_GB`, the floors would overcommit it, so doctor's `seat-local` check
  MISSes before its call, as free disk under 20 GB fails `disk`: its line names the GB held, the box's `ram_gb` (from found.toml's
  [machine]) and the 6 GB, and says to name a smaller model or verifier in [seats.local], or set `use = false` there. The kit does
  not pick a model for the user; a seat with `use = false` is not checked for memory.

For the HP box with the 14b model: 14 GB kept, 1 slot, a 4 GB gate and an 8 GB build, so 12 GB of caps plus 12.5 GB held. With the
27B model: 22 GB kept, 1 slot, a 2 GB gate and a 5 GB build. With the 27B model and the 14b as its verifier: 36 GB kept, more than
the box has, so doctor misses. A `[limits]` table in config.toml still wins over every number (conf.mine).
docs/design/product.md says it under the limits table: with a local seat, `M` is the memory left once its model and its verifier
are held (each its size in ollama's `/api/tags`, rounded up, plus 5 GB), and a box left under 6 GB fails `doctor`.

## Acceptance
- [x] `detect.limits(found, build_seats, kept_gb)` subtracts `kept_gb` from `ram_gb`; `detect.LEAST_GB`, `local.held_gb` and
  `local.HELD_GB` exist; `_found_table` passes the local seat's held memory, its verifier's included; doctor's `seat-local` misses when
  the held models leave under `detect.LEAST_GB`. Its proof extends
  `test_a_model_server_init_finds_is_the_second_family_that_reviews_claudes_branch` in tests/test_local_seat.py. Its server answers
  `/api/tags` with each model's size (kit-small 8 GB and 1 byte, kit-big 17 GB), and `detect.machine` reads 12 cores and 31 GB.
  `init --yes` with no server writes `(slots, gate mem_gb, build mem_gb)` of `(2, 7, 8)`; with the server, `(1, 4, 8)`; with
  config.toml's [seats.local] naming `model` kit-big, `(1, 2, 5)`; naming `model` kit-big and `verifier` kit-small, `(1, 2, 2)`, and
  doctor's `seat-local` check is MISS, its line naming 36 GB. With the test alone on main, it fails.
- [x] tests/grants/378-init-keeps-the-local-models-memory-out-of-the-build-limits.txt grants `rudnik +<n>`, n the lines the change adds
  under rudnik/, counted after `just fmt`.
- [x] `just check` is green.

## Files
- rudnik/detect.py
- rudnik/local.py
- rudnik/verbs/init.py
- rudnik/verbs/doctor.py
- docs/design/product.md
- tests/test_local_seat.py
- tests/grants/378-init-keeps-the-local-models-memory-out-of-the-build-limits.txt
