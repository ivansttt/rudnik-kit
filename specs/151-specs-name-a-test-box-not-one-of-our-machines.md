# Specs name a test box, not one of our machines

## What
19 Nov 2026, the publish audit: `specs/` ships, and 15 of its specs name one of the private boxes they were measured on, the
board's host, the build seat by the fleet's name for it, or the fleet they were measured beside. A stranger reads machine names they cannot use, and
`tools/privacy.py` flags them once the owner's private list is in place (docs/ready.md §4, step 2). `docs/` holds none of the box
names. The lines, from `git grep -nE 'okn[o]-|[Š]ef|buldoze[r]|fleet.s sea[t]|private flee[t]' -- specs ':!specs/ORDER.md'`:

- `specs/72-the-real-run-ends-its-containers-and-honours-named-checks.md:6`
- `specs/74-end-removes-a-podman-container-at-once.md:6`
- `specs/79-end-removes-the-logins-a-killed-call-left.md:6`
- `specs/80-the-rehearsal-box-has-what-the-readme-asks.md:6`
- `specs/83-the-rehearsal-box-runs-rootless-podman.md:6`
- `specs/84-the-rehearsal-box-builds-images.md:6` and `:12`
- `specs/85-the-codex-seat-defaults-to-a-model-a-chatgpt-login-runs.md:6`
- `specs/86-the-rehearsal-runs-each-system-in-a-vm.md:6` and `:61`
- `specs/87-fedora-and-arch-install-from-the-readme.md:6` and `:36`
- `specs/88-a-rehearsal-fails-on-the-readme-not-on-its-own-checks.md:4`
- `specs/123-a-rehearsal-without-the-sessions-logins-stops-before-any-vm.md:10` (the board's host) and `:52`
- `specs/127-loop-gives-taking-a-spec-a-module.md:30`, `specs/129-sandbox-gives-the-sweep-a-module.md:40`,
  `specs/131-plan-gives-its-answer-check-a-module.md:29` (the build seat)
- `specs/143-a-seat-switched-off-is-never-read-probed-or-renewed.md:5` (the fleet it was measured beside)

The change: each line names the machine as "a test box" (its system and runtime stay where the line gives them: "a test box (Arch,
rootless podman, /dev/kvm)"), the build seat as "the build seat", and the fleet it was measured beside becomes "a test box". Nothing
else in those specs changes: the dates, commits, numbers and quotes stay.

`specs/ORDER.md` is not a spec: the kit writes it (which seat took which spec) and rewrites it while this build runs, so the
check leaves it out and the builder never edits it.

## The tests commit
The kit locks every box on a test that fails on the code as it is; `tests/test_privacy.py` passes on main wherever the owner's
private list is absent (the gate's container), so it cannot be the lock. The lock is one new file, `tests/test_privacy_specs.py`,
with one top-level test, `test_the_specs_name_no_box_of_ours`, a walk through `tools/privacy.py` as the publish step runs it:
- it writes a private list into `tmp_path` holding the five entries of the grep above, each on its own line, in their bracketed
  form (`okn[o]-`, `[Š]ef`, `buldoze[r]`, `fleet.s sea[t]`, `private flee[t]`), so the file passes the check it drives, as
  `tests/test_privacy.py` joins its planted strings;
- it runs `python3 tools/privacy.py` from the repository root with `RUDNIK_PRIVATE_WORDS` naming that list, its arguments every
  file `git ls-files 'specs/*.md'` lists except `specs/ORDER.md`;
- it asserts exit 0 and no line on stdout, the output in the assertion's message.
On the code as it is it fails with the 19 `private-list` hits listed above (measured 19 Nov 2026 on main); after the rewording it
passes. The tests commit is the branch's first commit after `B`, holds only that file, and its Acceptance-Tests trailer names
`tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours` for every box. The kit's rule holds: one tests commit on the
branch, amended (its message, as the kit asks) after a refusal, never a second. The rewording goes in the commits after it.

## Acceptance
- [ ] `git grep -nE 'okn[o]-|[Š]ef|buldoze[r]|fleet.s sea[t]|private flee[t]' -- specs ':!specs/ORDER.md'` prints nothing and exits 1.
- [ ] With `B` the commit the build started from (the HEAD the builder found before its first edit, the kit's "takes a spec"
  commit), `git diff --stat B -- specs ':!specs/ORDER.md'` lists only the 15 files above, and
  `git diff --numstat B -- specs ':!specs/ORDER.md'` shows as many lines added as removed in each. The baseline is `B`, not
  `main`: the sandbox's `main` and `origin/main` can lag the kit's commits and already differ across `specs/`.
- [ ] `tests/test_privacy_specs.py::test_the_specs_name_no_box_of_ours` fails on the code as it is and passes after the rewording;
  `tests/test_privacy.py` passes, and no existing test or rule of `tools/privacy.py` changes.

## Files
- specs/72-the-real-run-ends-its-containers-and-honours-named-checks.md
- specs/74-end-removes-a-podman-container-at-once.md
- specs/79-end-removes-the-logins-a-killed-call-left.md
- specs/80-the-rehearsal-box-has-what-the-readme-asks.md
- specs/83-the-rehearsal-box-runs-rootless-podman.md
- specs/84-the-rehearsal-box-builds-images.md
- specs/85-the-codex-seat-defaults-to-a-model-a-chatgpt-login-runs.md
- specs/86-the-rehearsal-runs-each-system-in-a-vm.md
- specs/87-fedora-and-arch-install-from-the-readme.md
- specs/88-a-rehearsal-fails-on-the-readme-not-on-its-own-checks.md
- specs/123-a-rehearsal-without-the-sessions-logins-stops-before-any-vm.md
- specs/127-loop-gives-taking-a-spec-a-module.md
- specs/129-sandbox-gives-the-sweep-a-module.md
- specs/131-plan-gives-its-answer-check-a-module.md
- specs/143-a-seat-switched-off-is-never-read-probed-or-renewed.md
- tests/test_privacy_specs.py

## Size
19 lines reworded, none added, in specs/; one new test file of ~35 lines

## Out of scope
`.claude/` names the same machines; it leaves the public tree at publish time (docs/ready.md §4, step 1). `specs/ORDER.md` is the
kit's own record of which seat took which spec; what it names at publish time is the kit's, not this spec's. The fleet wording in
`docs/` is spec 160. `tools/privacy.py` and `tests/test_privacy.py` do not change; the one new test only drives the check as it is.
