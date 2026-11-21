# A builder's container runs and commits on a rootless host

## What
A model call in a container gets the runtime client's host variables the way `sandbox.run` gives them (`sandbox._client_env`:
XDG_RUNTIME_DIR, which rootless podman needs), not only PATH, HOME and LANG (Codex audit, 13 Nov 2026: `call._env` dropped it). The
builder's tree is given a git identity of the kit's own (`user.name rudnik`, `user.email rudnik@localhost`, in the tree's config) when it
is made, so a builder's `git commit` works in the container whatever the image holds.

## Depends on

## Size: ~20 lines

## Acceptance
- [x] In the walk `test_no_process_of_a_call_outlives_it_however_it_ended` (tests/test_call_edges.py): a call through `creds.box` with
  XDG_RUNTIME_DIR set on the host hands it to the runtime client; in the walk `test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository` (tests/test_build.py), a scripted builder that
  runs `git commit -qam x` in a tree the kit gave commits, with no GIT_* variable set.
- [x] `just check` is green.

## Files
- rudnik/call.py
- rudnik/build.py
- tests/test_call_edges.py
- tests/test_build.py
