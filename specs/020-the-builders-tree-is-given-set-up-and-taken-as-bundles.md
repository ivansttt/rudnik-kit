# The builder's tree is given, set up and taken as bundles

## Size: ~150 lines

## What
After this, the host can hand a feature's branch to the builder's tree, install the project's
dependencies there, and take the builder's commits back, without ever running git in that tree.
Why a bundle: the builder's clone holds a git configuration and hooks that a model can write. Work
crosses as a bundle file the sandbox writes, into a repository the host made.

Why setup is its own step: installing dependencies needs the network, and the check that follows
must have none. They are two containers, so what the first installs has to be somewhere the
second still sees. That place is the tree and the `/deps` folder (spec 012), and nowhere else.

The host and the sandbox exchange files through one folder, `<tree>/.rudnik/` (spec 019). A model
can write that folder, so the host never follows a link in it, reading or writing.

- `build.give(f)`:
  1. **Main first.** `project.fetch(f.project)`, then the project clone's `origin/main` is put into
     `f.repo` as its `main` (forced: it is the remote's, never a builder's). `feature.start` makes
     `f.repo` with the branch only, so this is where `f.repo` gets `main`, at every give. A fetch
     that fails raises `cli.Refused` with git's message, and nothing in `.rudnik/` is written.
  2. The host makes the bundle of the feature's branch and `main` from `f.repo` in a folder of its
     own (`f.work`), never in the tree.
  3. **Published without following a link.** If `<tree>/.rudnik` is anything but a real folder (a
     link, a file), that entry is removed, not followed, and a real folder is made. The folder is
     opened with `O_NOFOLLOW | O_DIRECTORY`; the bundle's bytes go to a new file in it made with
     `O_CREAT | O_EXCL | O_NOFOLLOW` through that folder's descriptor, then renamed over
     `in.bundle` through the same descriptor. A link at `in.bundle` is replaced, never written
     through. Nothing outside `<tree>/.rudnik/` is created or changed.
  4. In a `gate` sandbox (no network, no credential) the tree fetches it as `host/*`. On the first
     round the tree is made there and checked out at the branch, with `.rudnik/` in its
     `.git/info/exclude`. The kit never merges `main` into a building branch.
- `build.setup(f, tree, deps)` returns `None` on success, or a line that is never empty.
  1. **Emptied first.** The host deletes everything in `deps` but its two download caches,
     `pip` and `npm-cache` (spec 012). A setup installs whole, from what the tree declares now,
     and never adds to what an earlier setup left. Else a package whose line a later commit
     deleted is still there, and a check that still imports it passes here and fails on every
     clean box. The caches hold downloads, and nothing is run from them.
  2. A project with no `setup` (spec 018) stops here and starts no container. Else, in a `setup`
     sandbox (network on, no credential, no home) with `deps` at `/deps`: a virtual environment
     is made at `/deps/venv` when the image has `python3`, so a plain `pip install` lands there
     and not in a container that is thrown away.
  3. The project's `setup` runs, `build.SETUP_SECONDS` (900) at most, its output appended to
     `work/setup.log`.
  4. **Its own failure only.** The host notes the log's size before the run and reads only what
     this run appended. Exit 0 returns `None`. A `sandbox.run` result of 124 is the time limit and
     returns `setup ran past 900 s` (the limit in force). Any other exit returns the last non-blank
     line this run wrote, or `setup exited <code> with no output` when it wrote none. A line from
     an earlier setup is never returned.

  The builder's tree uses `deps/build`, set up on its first round, and the gate's scratch tree
  `deps/gate`, set up for every merge it judges (spec 022). What `npm ci` writes stays in the
  tree it ran in; what `pip` and `npm -g` write stays in `/deps`.
- `build.take(f)`: in a `gate` sandbox the tree writes `.rudnik/out.bundle` (its commits since
  `host/main`). The host reads it with `feature.handed(f, "out.bundle", build.BUNDLE_CAP_BYTES)`,
  the cap being 268435456 bytes (256 MiB), writes those bytes to a file of `f.work`, and fetches
  from that file into `f.repo`'s branch without force. It returns the new head, or `None` when the
  bundle is missing, a link, not a regular file, over the cap, is no bundle, holds no commit past
  the branch's head, or holds a head that does not descend from it. Every `None` for a bundle
  that was there appends one line to `work/take.log` saying which, so an oversized or refused
  bundle is never silent.

## Acceptance
- [x] `test_work_goes_in_and_comes_out_as_bundles_and_the_host_runs_no_git_in_the_tree`, with no
  sandbox and a feature started from the kit's remote:
  - `give` makes the tree, checked out at the branch, with `host/main` at the remote's `main`;
  - a commit made in the tree reaches `f.repo`'s branch through `take`, which returns it;
  - `take` again returns `None`; an `out.bundle` that is a link to a file outside returns `None`;
  - with `build.BUNDLE_CAP_BYTES` set to 10, a real bundle of a new commit returns `None`, the
    branch stays where it was, and `work/take.log` has a line for it;
  - after `main` moves on the remote, a second `give` updates `host/main` in the tree and leaves
    the branch unmerged;
  - with `<tree>/.rudnik/in.bundle` replaced by a link to a file outside, `give` leaves that file
    byte for byte as it was and `in.bundle` is a regular file; with `<tree>/.rudnik` replaced by a
    link to a folder outside, `give` leaves that folder's listing as it was and `.rudnik` is a
    real folder;
  - with the remote moved away, `give` raises `cli.Refused` and `in.bundle` is byte for byte the
    last one given;
  - every git command that named the tree went through `sandbox.run` with the kind `gate`: a hook
    planted in the tree's `.git/hooks` never ran outside it.
- [x] `test_setup_runs_with_the_network_and_what_it_installs_outlives_its_container`:
  - with a fake `podman`, a project whose setup is `pip install six`: one container of the kind
    `setup` ran, with no `--network none`, no home, no credential variable, and the deps folder at
    `/deps`; its command makes the virtual environment before the project's line;
  - with no sandbox, a setup of `echo x > "$RUDNIK_DEPS/marker" && echo y > built.txt`: a `gate`
    run on the same tree and deps reads both files;
  - a later setup of `ls -R "$RUDNIK_DEPS" > seen` on the same deps saw no `marker`, and saw a
    file planted in `pip` and one in `npm-cache`; with the `setup` line then removed from the
    project, the next call leaves the folder holding those two files alone;
  - a setup of `echo first; exit 1` returns `first`, and the line is in `work/setup.log`; a next
    setup of `exit 3` on the same log returns a line naming exit 3, not `first`;
  - with `build.SETUP_SECONDS` set to 1, a setup of `sleep 30` returns a line naming the limit;
  - a project with no `setup` starts no container and returns `None`.
- [x] `just check` is green.

## Files
- rudnik/build.py
- tests/test_tree.py

## Depends on
- 012-the-sandbox-is-a-container-that-sees-one-folder
- 019-a-feature-is-one-folder-and-one-status-file
