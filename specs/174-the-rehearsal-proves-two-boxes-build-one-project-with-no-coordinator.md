# The rehearsal proves two boxes build one project with no coordinator

## What
19 Nov 2026: the first outside use of rudnik is about ten office boxes (24 to 32 GB, Arch minimal, headless) building the same
repositories. The README's **More boxes** line says to install on a second box, then `rudnik add <git url>` and `rudnik run`, and that
"the remote refuses the second pusher, so two boxes never take the same spec". `just rehearse` proves the README on three distributions,
one box each, one after another (`tools/rehearse.py` runs each system's session in turn). Nothing has ever run two boxes against one
remote at the same time. The claim, the beat and the freeing of a silent box are tested in process (`tests/test_beat.py`), never on two
machines with two clocks and two networks.

The change:
- `tools/rehearse.py`: `just rehearse --pair` boots two Arch VMs (the Arch system the harness already has; each VM's hostname is its own
  `vm.box`, so the two boxes' words differ) and runs their two sessions at the same time, one thread each, under the one deadline. Setup,
  the stop window and the cleanup of each VM are the ones `_rehearse` already has. The plain run stays sequential.
- `tools/rehearse_stage.py`: the shared remote. The harness builds one bare repository in its container from the demo's files
  (`rudnik/verbs/demo.py` FILES) with two changes: PLAN.md's one line is already cut and ticked, and `specs/` holds two specs written by
  the harness, `words-top` (## Files `words.py`, `tests/test_words.py`) and `words-lines` (## Files `lines.py`, `tests/test_lines.py`),
  neither with a ## Depends on, both `ready` in specs/ORDER.md. Their Files are disjoint and neither waits on the other, so both are free
  to take at once under `rudnik/take.py`'s `_free`. The harness serves it with `git daemon --enable=receive-pack` from its container,
  reached by both guests at qemu's user-network host address; nothing listens beyond the container. No tracked file writes that address
  as one literal (the privacy walk reads any 10.x address as ours): the code and the test join it from parts, as tests/test_privacy.py
  joins its planted strings.
- Each VM's session gets the README and one task: "install rudnik, then add <the shared url> and build it".
- `tools/rehearse_judge.py`: the evidence is the shared remote after both sessions end and each home's state. Attribution is read from
  each spec's take commit on main (subject `<box> takes <spec>`, made by `order.commit` in `rudnik/take.py`), whose specs/ORDER.md line
  is `<spec> <box> building <claim>`; the landed line (`<spec> landed <sha>`) carries no box and is not read for it. A pair passes when:
  - each of the two specs has exactly one `Land <spec>` commit on main and exactly one take commit;
  - the two take commits name two different box words, one per VM hostname;
  - some commit on main's first-parent history has an ORDER.md in which both specs are `building` under the two different boxes (the
    two builds overlapped; two sessions run one after the other never leave such a commit);
  - each home's ledger holds a `take` record whose claim is the claim its box's take commit names.
  The report gains one "pair" row with each spec's box, claim and Land commit, or the first condition that failed.
- The plain `just rehearse` is unchanged.
- `tests/test_module_budget.py`, two lines and nothing else of spec 150's lock:
  - its tools bound, `sum(...) <= 1637`, becomes `<= 1747`: this spec's measured +110 (## Size), with a comment that names spec 174
    and the +110 and carries no date;
  - its comment `# owner 19 Nov 2026: parity, ...` (spec 164's) loses its dated lead-in and keeps its words, e.g.
    `# The owner's parity, a hand given on any box reaches the holder (164): +34.` The privacy walk refuses a dated note outside
    specs/, and that one line is why tests/test_privacy.py::test_this_repository_passes_its_own_check is red on main today.

19 Nov 2026, after the build stopped at e2db681: the build is right (tests/test_rehearse.py and tests/test_rehearse_plea_judged.py
pass, tools/ at +109). Its red is two numbers outside its old Files: main's own privacy walk (the dated comment above) and spec 150's
tools bound, which this spec's +110 had to raise. Both are decided here, no owner question. Build on from the branch: merge origin/main,
then the two lines in tests/test_module_budget.py, and check that no file the branch adds names a 10.x address, a dated lead-in or a
four-digit spec number outside specs/. A unit that fails the same way on main is not this build's.

## Acceptance
- [ ] Test first: extend `test_rehearse_uses_only_the_readme_on_three_fresh_systems` in `tests/test_rehearse.py`: with the harness's fake
  runtime, `--pair` boots two Arch guests with distinct hostnames, gives both the same remote url, and starts the second session before
  the first ends; the staged remote's ORDER.md lets `take` claim both specs one after the other (each still free once the other is
  building). The judge, given git evidence built in the test, passes two boxes that each took and landed one spec with an ORDER revision
  showing both building; and fails, naming its reason, (a) one box that took and landed both, (b) one spec landed twice, (c) two boxes
  that each landed one spec but no ORDER revision shows both building. On the kit as it is, `--pair` is refused.
- [ ] Bounded growth: `tools/` grows by no more than 110 lines, and no module passes the module ceiling: tests/test_module_budget.py
  passes with its tools bound at 1747 and no other number of it changed.
- [ ] The privacy walk: tests/test_privacy.py::test_this_repository_passes_its_own_check passes on the branch (it is red on main for
  tests/test_module_budget.py's dated comment alone).

## Files
- tools/rehearse.py
- tools/rehearse_vm.py
- tools/rehearse_stage.py
- tools/rehearse_judge.py
- tests/test_rehearse.py
- tests/test_module_budget.py

## Size
Measured against HEAD (rehearse.py 244, rehearse_vm.py 373, rehearse_stage.py 316, rehearse_judge.py 301 lines, ceiling 400; tools/*.*
1636 of spec 150's 1637): ~25 lines in rehearse.py (the flag, two threads, the pair row), ~10 in rehearse_vm.py (the guest's remote
url), ~35 in rehearse_stage.py (the fixture remote and git daemon), ~35 in rehearse_judge.py (take commits, overlap, ledger claims);
~105 in tools (the build measured +109), every module under 400, so the tools bound moves to 1637 + 110 = 1747. ~60 in the test; two
changed lines in tests/test_module_budget.py.

## Out of scope
- Running it in `just check` (it needs KVM, the network and two model accounts, as `just rehearse` does).
- An unattended Arch install image for the office boxes: that is rollout tooling outside the product.
- Freeing a silent box across two machines: the pair proves two takes and two landings, not the beat's timeout.
- Any other number of tests/test_module_budget.py (the rudnik/ line bound, the module ceilings).
