# Each project has its own image

## What
`rudnik image <project>` builds that project's image from its own base and records it in found.toml under that project's name, together with the base it was built from. A sandbox of a project runs that project's image; a project with no base of its own runs the default image. A missing or stale record is refused with the command that fixes it, never filled in with another image. (Codex audit, 13 Nov 2026: one global `image` field let building one project's image change the image of every other.)

The rules:
- found.toml layout. The default image is `image = "<tag>"` together with `image_from = "debian:stable-slim"`, the base that built it. A project with its own base gets a table `[images.<project>]` holding `from = "<base>"` and `tag = "<tag>"`.
- `rudnik image <project>` reads `from` from the project's `.rudnik.toml` at origin/main.
  - With a `from`, it builds from that base and writes only `images.<project>`. `image` and `image_from` stay as they were.
  - With no `from`, it builds the default and writes `image` and `image_from`. It also removes any `images.<project>` record left from an earlier base.
  - `rudnik image` with no project builds the default.
- Which project a sandbox belongs to. A sandbox works out its project from its tree. A tree under `<state_dir>/<project>/features/` belongs to `<project>`. Any other tree belongs to no project. sandbox.py reads the project's `from` with `project.show(project, ".rudnik.toml")`: a missing file or a missing key means no `from`, and a file that does not parse is refused.
- A project with `from = B`. Its sandbox runs `images.<project>.tag` only when `images.<project>.from` equals B. When the record is missing, or was built from a different base (the base changed on main), the sandbox refuses with `<project>: no image built from its base B: run \`rudnik image <project>\``. It never builds on its own and never falls back to the default.
- A project with no `from`, or a tree with no project. Its sandbox runs `image` only when `image_from` equals the default base.
- Migration. found.toml files from before this change may hold a custom project's tag in `image`. A `image` with no `image_from` is one of these, so the sandbox refuses it with `the default image has no recorded base: run \`rudnik image\``. One run of `rudnik image` rewrites the record. The existing message `no sandbox image is set: run \`rudnik init\`` stays for a found.toml with no `image`.
- The default base string lives in sandbox.py. image.py's `BASE` refers to it, because image.py already imports sandbox.
- The other suites' found.toml fixtures already hold `"image": "rudnik:test"`. Each gains `"image_from": "debian:stable-slim"` and changes in no other way.

## Depends on

## Size: ~50 lines

## Acceptance
- [x] In the walk `test_the_image_text_follows_the_seats_and_is_built_once` (tests/test_image.py), project `a` has `from` set to a custom base in `.rudnik.toml` at origin/main and project `b` has none. After `rudnik image a` and `rudnik image b`, a sandbox command for a tree of `a` runs a's tag and one for a tree of `b` runs the default tag. Building `b` again leaves `images.a` in found.toml as it was.
- [x] In the same walk, after a's `from` changes on origin/main, a sandbox command for a tree of `a` is refused with a message holding `rudnik image a`. A found.toml holding `image` with no `image_from` makes a sandbox command for a tree of `b` refuse with a message holding `rudnik image`.
- [x] `just check` is green.

## Files
- rudnik/image.py
- rudnik/verbs/image.py
- rudnik/sandbox.py
- tests/test_image.py
- tests/test_tree.py
- tests/test_sandbox_sweep.py
- tests/test_sandbox_edges.py
- tests/test_sandbox.py
- tests/test_gate.py
