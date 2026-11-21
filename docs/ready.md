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

1. Leave `.claude/` and this file out of the tree first (`git rm -r --cached .claude docs/ready.md` on the public
   branch): the skills and agents are the private kit's copies (`.claude/kit-copies`), written for the owner's own
   boxes and their projects, and the ready bar is the owner's.
   `specs/`, `CLAUDE.md` and `AGENTS.md` ship: they are how the project builds itself.
   Then make one root commit of the tree, authored by `ivansttt` at that account's GitHub no-reply
   address, so no box name of the build history ships:
   with `NOREPLY` set to that address (`<id>+ivansttt@users.noreply.github.com`, as GitHub's email
   settings show it), `git checkout --orphan public && git commit -m "Rudnik" --author="ivansttt <$NOREPLY>"`.
2. Run `tools/privacy.py --commits public` and `tools/privacy.py` on it, with your private list
   in place. Both exit 0.
3. The last read: a model of another family than the one that wrote most of the kit reads every
   file of that commit with one question, does this identify a person, a machine, a network or a
   private project? Fix what it finds in a new root commit and run step 2 again.
4. Read the file list yourself: `git ls-tree -r --name-only public`.
5. Push it as the new repository's `main` (`git push <new remote> public:main`) and make the
   repository public.
