# The ready bar, run by the owner

The bar: two people outside the house install Rudnik on their own hardware from the README alone,
and it lands a small feature on each. This page is the whole procedure; the why is in
`docs/design/product.md`, "The ready bar".

## 1. Before anyone is asked

Both must pass, on the commit the testers will get. While either is red, nobody is asked.

- `just real` is green on a box with podman or docker and the network (spec 040).
- The rehearsal passes on three fresh systems: Ubuntu LTS, Fedora and Arch, each a new VM or
  container with nothing of the kit on it. On each, a model session that holds only the README (no
  other file, no note from you) installs the kit, runs `rudnik demo` and lands the demo feature.
  A step the session cannot do from the README is a README defect: fix it and start that system
  again. Run it as `just rehearse` from the checkout, on a box with podman, /dev/kvm and the network,
  with `CLAUDE_CODE_OAUTH_TOKEN` in the environment and a second family's login (`~/.codex/auth.json`
  or a documented key); it writes `rudnik-rehearsal.md` in the folder it is called from.

## 2. The run

1. Line up four people, so that a spent attempt has a replacement. Each has two model families
   (say a Claude and a ChatGPT subscription), or is willing to add a key billed by use as the second.
   Between them: one small machine (8 to 16 GB), one larger one, and one person whose second family
   is such a key.
2. Give each the repository's address and nothing else. You may watch; you may not help.
3. Each installs from the README, adds a repository (a small one of their own, or `rudnik demo`),
   writes one feature line in `PLAN.md` and runs the loop.
4. A pass is a `Land` commit on that repository's `main`, made by Rudnik, with its gate green and
   its reviewer of another family than every builder (the `Land` commit and `rudnik status` name
   both), in one sitting and with no hand edit between.
5. A question the tester asks you is a README defect. Fix the README; that attempt is spent and
   does not count, and the next person in line runs the fixed kit.

## 3. The evidence

After each run, pass or not, the tester runs `rudnik report` in any folder. It writes
`rudnik-report.md` there: numbers, yes or no and the kit's own words, no text a tool, a model or
the tester wrote. They read it, then send it to you. Save it as `docs/ready/<n>.md`, `<n>` the
run's number from 1, and commit it; the gate's privacy check reads it like every other file.

## 4. Going public, when two passes stand

The public repository is the release repository, which `tools/release.py` writes (spec 199): one commit a
release, authored by `ivansttt` at that account's GitHub no-reply address, its tree this repository's tree at a
landing the gate passed, so no box name of the build history ships. The tree ships whole: `specs/`, `CLAUDE.md`,
`AGENTS.md`, `.claude/agents/` and this file are how the project builds itself and how it is judged ready.
The copies a building kit writes (`.claude/skills/`, `.claude/kit-copies`) are ignored and in no tree.
Each release's parent is the release before it, so going public publishes every release, not the newest alone.

0. Releasing on its own (spec 371). On the one box that can push to both repositories, with the private list at
   `~/.config/rudnik/private-words` (mode 0600), a user timer runs every 15 minutes in a clean clone of main.
   `~/.config/systemd/user/rudnik-release.service`:

   ```ini
   [Unit]
   Description=Release the version main names, if it has no tag

   [Service]
   Type=oneshot
   WorkingDirectory=<clone>
   ExecStart=/bin/sh -c 'git pull -q --ff-only && python3 tools/release.py --words %h/.config/rudnik/private-words --if-new'
   ```

   `~/.config/systemd/user/rudnik-release.timer`:

   ```ini
   [Unit]
   Description=Check main for a new version every 15 minutes

   [Timer]
   OnCalendar=*:0/15
   Persistent=true

   [Install]
   WantedBy=timers.target
   ```

   Then `systemctl --user enable --now rudnik-release.timer`. A tick releases the version HEAD of main names,
   if that version has no tag on origin; if it has, the tick says `release: v<version> is out` and clones
   nothing. It makes no promise of time. A refusal (privacy, a landing the gate did not pass, a dirty clone) is
   in `journalctl --user -u rudnik-release`, and the version waits until a later tick passes or you act. If main
   raises the version twice between two ticks, the earlier version is never tagged: the timer releases what main
   is, as the hand run does. Steps 1-6 still hold; step 0 replaces only the hand run in step 1.
1. Cut the release from main with your private list in place: `tools/release.py --words <list>`. It runs
   `tools/privacy.py` on the release tree and `tools/privacy.py --commits` on the release commit, and refuses
   on a hit.
2. In a clone of the release repository, check every release with the same list:
   `python3 tools/privacy.py --words <list> --commits main` reads each release commit, and for each tag of
   `git tag -l 'v*'`, `git checkout -q <tag> && python3 tools/privacy.py --words <list>` reads its tree. Each exits 0.
3. The last read: a model of another family than the one that wrote most of the kit reads every file of the
   newest release's tag and every change of the releases before it (`git log -p main`) with one question,
   does this identify a person, a machine, a network or a private project?
4. Read the file lists yourself: `git log --stat main` and `git ls-tree -r --name-only v<version>` in that clone.
5. A finding in step 2, 3 or 4 is not mended by the next release alone, since the releases before it still hold
   it: fix it on main with the version raised, land it, delete the release repository and create it anew,
   empty, and cut the release (on an empty release repository its commit is a root commit); then go back to
   step 2.
6. Make the release repository public. This repository stays private: its history names the boxes that built it.
