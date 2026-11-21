# The README is enough

## Size: ~120 lines of README, one test

## What
After this, a stranger with the repository's address can install Rudnik and land a feature with
nothing but the README. The ready bar tests exactly this. Why the README says "two model families"
before the first command: with one, the kit installs, plans nothing and lands nothing, by design.
A stranger must learn that before the install, not after an evening.

`README.md`, at most 120 lines, in this order:
1. What it is, in the two sentences of the product design (docs/design/product.md).
2. **What you need**: a Linux box; podman or docker; model accounts of two families, one of them
   a coding CLI that builds. A key billed by use is enough for the second, and a review costs
   cents. With one family nothing lands.
3. Install: `git clone https://github.com/ivansttt/rudnik-core`, then `./install.sh` (spec
   041-one-command-installs-it-and-the-readme-is-enough): what it checks, that it never runs
   sudo, and what to do with its `not on PATH` line.
4. Your first feature: `rudnik demo` or `rudnik add <url>`; one line in `PLAN.md`; `rudnik run`;
   `rudnik status`.
5. How it works: the five steps, one line each.
6. Seats and families: for each vendor of `rudnik/vendors.toml.d/*.toml`, its `login.make` (the
   one login the kit uses and how it is made); where a token or key goes (`keys.env`); that a
   reviewer is always of a family that never wrote the branch.
7. What it does to your repository (order commits and `Land` commits on `main`) and to your
   accounts (the reserve; a metered key only after a yes, up to its calls a day).
8. The boundary: what a sandbox can reach (the network, one seat's login for one call) and what
   it cannot (your home, your push credential, another seat's login).
9. When it stops: `rudnik retry` and `rudnik stop`. More boxes. Running as a service
   (`rudnik service install`). Update (`git pull`, then `./install.sh` again) and uninstall
   (`uv tool uninstall rudnik` or `pipx uninstall rudnik`).
10. The licence (MIT, `Copyright (c) 2026 ivansttt`), and that there is no promise of support.

## Inputs
- what: `README.md`; the verbs `rudnik help` prints (the first word of each of its lines); the
  vendor tables `rudnik.vendors.load()` reads from `rudnik/vendors.toml.d/*.toml`.
- from: this repository.
- outputs: a page a stranger reads.

## Acceptance
- [x] `tests/test_readme.py::test_every_command_the_readme_shows_is_one_the_kit_has`: each line of
  a fenced code block in `README.md` that starts with `rudnik ` names, as its second word, a verb
  that `rudnik help` lists (the first word of each line it prints); the words "two" and "families"
  stand above the first fenced code block; each vendor's `login.make` string from
  `rudnik/vendors.toml.d/*.toml` (read with `rudnik.vendors.load()`) is in the README verbatim;
  `./install.sh` and `ivansttt` are in it; it is at most 120 lines; `python3 tools/privacy.py
  README.md` exits 0.
- [ ] **you:** the README, read top to bottom: could you install it from this page alone?
- [x] `just check` is green.

## Files
- README.md
- tests/test_readme.py

## Depends on
- 69-install-proves-the-box-and-shows-the-path
- 038-demo-makes-a-project-with-one-feature-to-land
- 039-rudnik-runs-as-a-user-service
- 040-the-real-path-is-proven-in-real-containers

## Out of scope
- `install.sh` and its behaviour: spec 041-one-command-installs-it-and-the-readme-is-enough.
- A new verb: the README shows only verbs the kit has (no `rudnik update`, no `rudnik uninstall`).
