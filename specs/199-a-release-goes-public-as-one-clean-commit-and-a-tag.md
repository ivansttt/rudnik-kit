# 199 — A release goes public as one clean commit and a tag

## What
20 Nov 2026: 194 and 195 leave the publishing steps to the owner by hand: write a private-words file, rewrite the 32 commits that carry a
personal author address, delete the `archive/*` tags, make the repository public and tag `v0.1.0`. The owner: "why do i have to do anything?
cant you?". A history rewrite of this repository would also break every box's clone and every feature branch in flight.

So the public repository is a release repository, as rudnik-review's already is: one commit per release, its tree this repository's tree at
a green main. This repository's history, its authors and its `archive/*` tags never leave it. After this, `tools/release.py --words FILE`:
- Reads the version from pyproject.toml and the release repository from its `[project.urls] Repository`. That URL becomes
  `https://github.com/ivansttt/rudnik-kit`, Issues its `/issues`, and README.md's Install block becomes `git clone
  https://github.com/ivansttt/rudnik-kit`, `cd rudnik-kit`, `./install.sh`. One name serves readers, installs and the tool.
- Refuses before it writes anything when:
  - HEAD is not origin's main;
  - the tree is dirty;
  - the check run `check` (194's CI, read with `gh api repos/<owner>/<name>/commits/<sha>/check-runs`, owner and name from origin's
    URL) on HEAD did not succeed;
  - `privacy.py --words FILE` finds a hit in the release tree (the archive below, ORDER.md as written there), checked before any push;
  - `v<version>` is already a tag on the release repository, except for the resume below.
  Each refusal names its cause in one line and exits 1.
- Clones the release repository and replaces its tree with `git archive HEAD`. In that tree's specs/ORDER.md, the boxes' working rows go:
  a `read-` claim row is dropped, and a row a box claims (`<slug> <box> building`) is written `<slug> ready`. A box's name is the fleet's
  working state, not the plan, and the `--words` check would otherwise refuse every release. It commits `rudnik <version>` as
  `ivansttt <299481760+ivansttt@users.noreply.github.com>`, author and committer both, with the previous release as the parent and none at
  the first. It runs `privacy.py --commits` on that one commit and tags it `v<version>`.
- Publishes in two pushes, in this order:
  1. `git push --atomic` of the release repository's main and `v<version>` together, so the release repository gets both or neither;
  2. this repository's HEAD tagged `v<version>` and that tag pushed to origin, so the update plugin (194) finds the same release on
     either remote.
  A failed push exits 1 naming the remote it failed on.
- Resumes a release whose second push failed: when the release repository's `v<version>` holds exactly the tree this run would commit and
  origin has no `v<version>`, it makes no commit and does only step 2. With `v<version>` on both remotes it is refused as
  `v<version> is already released`; with another tree under the release repository's `v<version>` it is refused naming the tag.

## Supersedes
- 194's "the owner tags `v0.1.0` by hand": the release tags it.
- 195's three by-hand steps: the words file is passed with `--words`, and the public history starts at the release commit, so no history is
  rewritten and no tag deleted. Everything else in 194 and 195 stands.
- 195's tools/ budget, 1767 lines: this tool adds 100 at most, so the bound is 1867 and tests/test_privacy.py's pin of it follows.
- 162's Repository and Issues values (`ivansttt/rudnik-core`, also in its wheel METADATA box): they name `ivansttt/rudnik-kit`, and
  tests/test_conf.py's `REPOSITORY` follows. Everything else in 162 stands.
- 148's "unchanged" Install block, for its clone URL and `cd` line only: they name `rudnik-kit`. Everything else in 148 stands.

## Acceptance
- [x] Test first: a new walk `test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_both` in `tests/test_release.py`,
  with a temp HOME whose git config sends `https://github.com/ivansttt/rudnik-kit` to a bare `release` repository (`url.<path>.insteadOf`),
  a bare `origin`, and a stub `gh` on PATH that answers the check run's conclusion for any path. The steps:
  1. A source repository with two commits by a personal address and an `archive/x` tag releases 0.1.0. The release repository then holds
     exactly one commit, by the no-reply owner, with HEAD's tree, tagged `v0.1.0`. Origin has `v0.1.0`, and neither `archive/x` nor the
     personal address reaches the release repository.
  2. Bumping to 0.1.1 with a `pre-receive` hook on origin that exits 1: the run exits 1 naming origin, and the release repository holds
     0.1.1's commit, whose parent is 0.1.0's, and `v0.1.1`. With the hook gone, the rerun adds no commit to the release repository and
     origin has `v0.1.1`.
  3. Releasing 0.1.1 again is refused, naming the tag.
  4. A failed check run is refused, naming it.
  5. A word from the `--words` file in a tracked file is refused, naming the file and the line but never the word.
     A box's name in an ORDER.md claim row is not a hit: the released ORDER.md has the row as `<slug> ready`.
  6. After any refusal, the release repository is unchanged.
- [x] README.md's Install block reads `git clone https://github.com/ivansttt/rudnik-kit`, `cd rudnik-kit`, `./install.sh`; pyproject.toml's
  `Repository` and `Issues` name `ivansttt/rudnik-kit`; tests/test_conf.py's `REPOSITORY` is `https://github.com/ivansttt/rudnik-kit`
  and `tests/test_conf.py` passes.
- [ ] tests/test_module_budget.py carries `# Spec 199's release tool grows tools/ by +100 at most: 1767 + 100.` above the bound
  `glob("tools/*.*")) <= 1867`; tests/test_privacy.py pins that bound in place of 1767 and keeps its 195 comment check.
  `tests/test_module_budget.py`, `tests/test_privacy.py`, `tests/test_rehearse.py` and `tests/test_readme.py` pass.

## Files
- tools/release.py
- tests/test_release.py
- pyproject.toml
- README.md
- tests/test_conf.py
- tests/test_module_budget.py
- tests/test_privacy.py

## Depends on
- 194-a-release-is-a-tag-ci-proved-and-update-has-something-to-follow
- 195-the-public-tree-carries-no-fleet-or-company-context

## Size
~90 lines in the tool (100 at most, the budget's grant), ~80 in the walk, 5 lines across the three pinned tests

## Out of scope
- Making the release repository and turning it public: done once, by the session that runs the first release.
