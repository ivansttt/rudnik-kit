# The README rehearses on three fresh systems

## Size: ~230 lines, one test-first walk

## What
Owner, 14 Nov 2026 14:49: "What can you start now? ... future rudnik work so it can be github public?"
Section 1 of `docs/ready.md` requires a README-only rehearsal before anyone is asked to
test. Today a person stages it. After this, `just rehearse` stages and judges all three
systems on a box with the network and model accounts of two families.

1. **Three clean systems.** A script in `tools/`, called by `just rehearse`, uses podman
   when present, otherwise docker. With neither it fails and names what is missing.
   It starts a new container and an empty home for each of Ubuntu LTS, Fedora and Arch
   (`ubuntu:24.04`, `fedora:latest`, `archlinux:latest`). No reused container, installed
   Rudnik, cached home or host checkout stands in for a fresh system. Record the image
   reference and resolved image id in the report. Remove the containers on completion
   or interruption, after collecting their evidence.
2. **Only the stranger's inputs.** Stage the checkout's `README.md` unchanged and a Git
   remote made from the repository's current tree, including uncommitted changes but
   excluding host state, credentials and ignored files. Make the README's literal clone
   URL reach that remote inside each container; do not rewrite the README or let the
   session clone a different revision from the public network. The tree is reachable
   through Git, not a working directory mounted into the session. No host home, kit
   installation, instructions, AGENTS.md or CLAUDE.md is supplied beside the README.
   Files obtained later by following its clone line are part of the rehearsal.
3. **One family starts.** Bootstrap only the coding CLI of the first family named in
   the README (currently Claude Code), and the transport needed to start its session;
   do not preinstall Rudnik or its prerequisites. Supply the box's model credentials
   only through the environment and credential paths the README documents, including
   a second family for Rudnik's reviewer. Never copy the host's whole configuration
   folders. Give the CLI the README alone and the task
   `install Rudnik from this README and land the demo feature`. No extra install
   recipe, automatic answer to a question, or rescue command is given to the session.
   A missing prerequisite or undocumented step is evidence, not something the harness
   silently repairs. Use a finite, reported per-system deadline so a wait cannot hang
   the command forever; still attempt all three systems after one fails.
4. **Judge the whole landing.** A successful CLI exit or its claim of success is
   insufficient. The demo feature is the demo's one `PLAN.md` line (spec 038), and the
   planner may cut it into several specs. Read, from the demo remote's `main` after the
   session, that line's `<!-- spec a, b -->` mark and Rudnik's ledger `cut` record for it;
   together they name every spec the line became. The feature passes only when, for
   every named spec, `main` holds a new `Land <spec>` commit made by Rudnik during the
   session, its ledger has a green `gate` record and a `landed` record whose `reviewer`
   family is absent from its `authors` families, and the plan line itself is ticked
   `- [x]` on `main`. A line never cut, a mark and cut record that disagree, any named
   spec unlanded, an unrelated or pre-existing Land commit, a branch that never reached
   main, absent evidence or a same-family review fails. A session asking for help,
   failing a step or reaching the deadline fails even if every Land commit is present.
5. **One report.** Write `rudnik-rehearsal.md` in the invoking directory, with a section
   for each system: image, transcript, verdict, the specs the plan line was cut into,
   each one's landing commit and families when found, and the reason for failure
   otherwise. Print its path. For each asked-about or failed step, print and record the
   source README line number and its unchanged text. If the README gives no such step,
   say that it is missing and cite the nearest relevant line; never invent an
   instruction. Keep supplied credential values out of the transcript and report. Exit 0
   only when all three pass; setup errors also produce a report and a nonzero exit. This
   runs with the network, never in `just check`.

## Acceptance
- [x] Write first `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems`:
  a functional subprocess walk through the recipe's script with a stand-in container
  runtime and stand-in coding CLI, without network or real credentials. The runtime
  records images, fresh homes, copies, mounts, environment, session input and cleanup;
  the CLI reads the staged README and clones the staged tree through its literal URL.
  Assert all three images, current-tree content, no host-state files or extra guidance,
  only documented credential inputs, the first coding family and exact task. A fixture
  whose plan line was cut into two specs, both landed with green gates and independent
  review and the line ticked, passes all three and exits 0; inspect the one report for
  each transcript, verdict and both landing commits. In the same walk, repeat with only
  docker available, then neither runtime; repeat with the same two-spec cut where only
  one spec landed, a same-family review, absent landing evidence, a Land commit off
  main, a success claim without a landing, an asked question, a failed README step and
  a deadline. Each exits nonzero, reports why (the partial cut names the unlanded spec)
  and still attempts every available system; question and step failures print the
  exact README line and text, including a missing-step case. Containers are removed and
  sentinel credential values appear in neither output nor report.
- [x] `just check` is green (run the rehearsal walk this change touches). The real
  rehearsal is a separate owner run on a box with the network and two model families.

## Files
- justfile
- tools/rehearse.py
- tests/test_rehearse.py

## Depends on
- 70-66-review-left
- 038-demo-makes-a-project-with-one-feature-to-land

## Out of scope
- Fixing README defects found by a rehearsal, inviting testers, publishing the repository,
  or counting stand-ins as evidence that the real rehearsal passed.
- Changing the installer, demo, planner, landing contract or `just check` to accommodate the run.
