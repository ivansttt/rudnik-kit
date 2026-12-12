# Rudnik, the public kit: product design

Status: v1 and the v2 plug-ins are built by the specs in `specs/`; the ready bar stands before the repository goes public. The owner's
five decisions are recorded in `questions.md`, and the answers to the two outside reviews in
`review-answers.md`.

## The goal

Rudnik turns a written plan into reviewed code on `main`, on hardware you already own, with the
model accounts you already pay for. One command installs it; it detects the machine and the accounts
itself, and from then on a feature goes plan, build, gate, review and land with no person in the loop.

## Who it is for

- A developer or a small team with one Linux PC, a Git repository with a test command, and model
  accounts of **two families**: one coding-agent CLI that builds, and any second family to review.
  A key billed by use is enough for the second.
- People who want the work to run at home, on their own accounts, and to read every rule that runs it.

It is not for teams that want a hosted service, for repositories that only take pull requests on
`main`, for a Windows or macOS host, or for someone with one model family and no wish for a second
(see "Out").

## Scope

### v1: the core

One Python package, standard library only, one command (`rudnik`), one box.

| Step | What happens |
|---|---|
| plan | A model cuts each unticked line of `PLAN.md` into small specs under `specs/`, or asks one question. Code checks the specs' bounds and references. |
| build | A builder writes the code and the spec's few tests in a container, one session a feature. |
| gate | The project's own check runs on the branch merged with `main`, in a container with no network. |
| review | A model of a family that never wrote the branch reads the diff beside the gate and names defects only. |
| land | The reviewed merge is pushed to `main`. A refused push fetches and goes again. |

Around the loop: `init` (detect), `doctor` (prove), `add` (bring a project in), `run`, `status`,
`retry` and `stop`. A stop names its cause and the one command that resumes it. A wait (an account
out, the remote down) is nobody's job: the feature stays at its step and goes on by itself.

More boxes join with no extra setup. The order file on the remote's `main` is the only state, and a
push is the only claim: the remote refuses the second pusher. A second box runs the same two commands
(`rudnik add <url>`, `rudnik run`) and takes its own specs. A box that goes silent for five minutes
loses its claims to the others, and can write nothing in their name when it comes back.

### v2: the fleet plug-ins

These come after two strangers have installed the core. Each is its own package. It adds verbs and
ticks and reads the core's ledger; the core does not change for it (spec 037 is the seam).

| Plug-in | Job |
|---|---|
| board | A controller page: the plan with live progress, every box, every seat. |
| alerts | A phone message for a stop that needs the owner, and for nothing else. |
| night | The whole suite on `main` once a day; a landing that made it red is sent back on evidence. |
| workers | A gate's tests spread over idle boxes; several seats of one vendor swapped as they run out. |
| gpu | A GPU or Windows (WSL) box that takes the gates and jobs that need one. |
| analysers | Static analysis before the review, where only new findings block. This is rudnik-review: it is published as its own repository once its measurement passes, and plugs in here. The core runs without it. |
| lock | A spec's tests written first by a session of their own and frozen before the build. |
| update | A box follows the kit's newest release and puts the old one back when its self-check is red. |
| people | Several people on one fleet, each seeing it as their own: designed in people.md, not built. |

Specs 89 to 108 build them, each a port of a rule the private kit already runs; a plug-in that needs a seam
the core lacks has that seam's spec first.

**One codebase.** The public core is upstream. The owner's own boxes move onto it once the plug-ins
cover what the private kit does, and is each plug-in's first user. Until then the private kit runs
as it is, and a rule proven there is typed into the public core by a spec.

### Out

- Windows and macOS hosts. WSL counts as Linux and is detected.
- Landing through pull requests. v1 pushes to `main`; `doctor` says so when the remote refuses.
- Landing with one model family. Nothing lands without a reviewer of another family; there is no
  switch for it.
- Everything about games, film, GPUs for rendering, paid asset tools and visual checks.
- Machine provisioning: no sudo, no VPN, no metrics stack, no kernel care. Rudnik installs into the
  user's home and never asks for root.
- Telemetry. There is none. `rudnik report` writes a file that the user sends by hand.

## How a stranger installs it

```
git clone <repository> && rudnik/install.sh
rudnik add <git url of your project>
rudnik run
```

The repository lives under the owner's personal GitHub account, `ivansttt`.

**What you need**, said in the README before the first command: a Linux box, podman or docker, and
two model families.

`install.sh` checks for Python 3.11, git 2.38 and podman or docker. For a missing one it prints the
distribution's install line and stops; it never runs sudo. Then it installs the package with `uv`
(or `pipx`) and runs `rudnik init` and `rudnik doctor`.

**What `init` detects.** The machine: distribution, kernel, WSL, CPU cores (the cgroup's share),
memory, free disk, GPU, container runtime. The seats: each known CLI on `PATH` with its version and
whether it holds the one login the kit supports, and each known API key in the environment or in
`keys.env`.

**What `init` asks.** Two things, and nothing else:
1. "Use this configuration? [Y/n]", after it prints what it found and the limits it derived.
2. For each metered API key: "Use it, up to N calls a day? [y/N]". Spending money needs a yes.

It never asks for a hardware list, and no key or token is typed into it. For a CLI with no usable
login it prints the command that makes one and the file its token goes in. With one family it says
that nothing will land, and names the cheapest second account.

**Two files.** `found.toml` holds what was detected and is rewritten at every `init`. `config.toml`
holds the user's overrides and is never rewritten. A value in `config.toml` wins.

**What `doctor` proves.** A container starts with no network. Each seat answers one word, through
the same door as every other call, so a metered key with no yes is not called. Two families are
here, one of which builds. A push to each project's remote would be accepted. It prints `PASS`, or
the one line that fixes the first miss.

## The seat-aware runtime

A **seat** is one account this machine can use: a CLI login or an API key. A **family** is whose
model it is (Anthropic, OpenAI, Moonshot, DeepSeek). A **role** is a job: `plan`, `build`,
`review`. Independence is by family, never by account: one vendor's model reached through another
vendor's plan is still the first vendor's family.

**Detection.** `vendors.toml` ships one table a vendor: its family, the one login the kit supports
and the command that makes it, its command line, its model for each role, the words it uses for
"throttled", "out of quota", "logged out" and "model refused", and how its CLI is installed in the
sandbox image. A new vendor is a table in the user's `config.toml`, not code. v1 ships the vendors
whose commands and whose login's whole life this design could write down: Claude Code, Codex, Kimi
and DeepSeek. Gemini and Muse each follow as one table, once a probe on a box that has the CLI
proves the command and the login (spec 006).

**A login's life.** Each supported login is found, handed to one call, and renewed or named when it
ends (specs 006, 014, 015). Any other login a box holds is refused on the first screen with the
command that makes the supported one.

| Vendor | The login the kit supports | Into the sandbox as | When it ends |
|---|---|---|---|
| Claude | a setup token (`claude setup-token`) in `keys.env` | one environment variable | after a year; the call says so, and the seat names the command |
| Codex | the ChatGPT sign-in (`codex login`) | a copy of the login file with no refresh token | the kit asks the host's own CLI to renew it three days ahead |
| Kimi, DeepSeek | an API key | one environment variable | when the user revokes it |

A Claude interactive login and a Codex API-key login are not used. A container holds one seat's
credential for one call, in a home no other seat's call ever had, and the file is removed when the
call ends.

**What a call can end in.** Seven states, never two: `ok`, `throttled` (transient), `quota` (plan
spent, with the reset time read from the vendor's own words), `login`, `refused`, `timeout`,
`failed`. An empty answer is `failed`. A review is checked whole: one finding the kit cannot read
fails the review, and nothing is dropped or turned into a note. A rate limit or a malformed answer
read as "no findings" would turn the review into a rubber stamp; these rules exist to prevent that.

**Quota probes.** Before routing, Rudnik reads what each seat has left, where the vendor's own CLI
or a documented API says it: Codex through its app-server (no model call), Kimi and DeepSeek
through their usage and balance endpoints with the user's key. A seat no probe can read is
`unknown`, not out: it is used until it says it is out, and then it is paused until the reset time
it named. Claude subscription seats are `unknown` in v1: the owner decided that no subscription
login is used outside its vendor's own CLI.

**Routing rules**, in order:
1. Usable seats: logged in, not paused, and able to do the role (a builder must be a CLI that edits
   files). A metered key counts only after the user's yes, and stops at its calls a day. Both are
   enforced where a call starts, so no caller passes them by.
2. A review goes only to a family that never had write access to the branch. Every family is
   recorded before its build attempt starts, and stays recorded through waits, failures and
   fallbacks.
3. A build goes only to a seat that leaves the branch a reviewer.
4. The role's ranked list in `roles.toml` picks the first usable seat. The list starts from the
   measurements from the owner's own boxes and is the user's to reorder.
5. A subscription seat under its reserve (20 % of its window, kept for the user's own sessions)
   is taken only when no other seat is usable.
6. A fallback is for an outage: throttled, out of quota, logged out, refused or silent past its
   clock. It is never for a bad answer. The builder moves only when its seat is out of quota,
   logged out or refused, never when it is slow, because a branch half written by two models is
   worse than one that waits.
7. Every call is recorded with the model that actually ran.

**When only one family exists, the work holds.** Nothing is built and nothing lands until a seat
of a second family is here. `init`, `doctor` and `status` say so and name the cheapest second
account: a key billed by use, where a review costs cents. When the second family is only out for a
while, the review waits for it. The landing checks the rule once more: a reviewer whose family is
among the branch's authors is no reviewer.

| Seats found | Builder | Reviewer |
|---|---|---|
| Claude only | held | held; the cheapest second account is named |
| Claude and Codex | Claude | Codex |
| Claude and a DeepSeek key (yes given) | Claude | DeepSeek |
| Codex and Kimi | Codex | Kimi |
| Claude and Codex, Claude out of quota before the build | Codex | Claude, when its plan resets |
| Claude and Codex, Claude out of quota in the middle of the build | waits for Claude | Codex |
| Claude, Codex and Kimi, Claude out of quota in the middle | Codex goes on | Kimi: Claude and Codex both wrote |

## Hardware self-detection

`init` reads the machine and derives every limit. With `C` cores and `M` GB of memory:

| Limit | Rule | 4 cores, 8 GB | 16 cores, 64 GB | 32 cores, 128 GB |
|---|---|---|---|---|
| slots (builds at once) | `max(1, min(C // 4, (M - 4) // 8))`, at most 2 a build seat | 1 | 4 | 8 |
| gate memory | `M / 4`, between 2 and 16 GB | 2 GB | 16 GB | 16 GB |
| gate cores | `max(1, C // 2)` | 2 | 8 | 16 |
| build memory, each | `(M - 2 - gate) / slots`, between 2 and 8 GB | 4 GB | 8 GB | 8 GB |
| build cores, each | `min(4, C)` | 4 | 4 | 4 |

The slot column shows the hardware bound; one build seat caps it at 2. One gate runs at a time on a
box: an earlier kit learned that gates sharing cores run each other out of their clocks. A build
round has 30 minutes and a gate 60. Free disk under 20 GB fails `doctor`. With a local seat, `M` is
the memory left once its model and its verifier are held (each its size in ollama's `/api/tags`,
rounded up, plus 5 GB), and a box left under 6 GB fails `doctor`. The GPU is recorded for
the v2 plug-in and not used by the core. Every number is a line in `found.toml` that the user can
override in `config.toml`.

**Dependencies.** A project's `setup` runs with the network; its `check` runs without. They are
two containers, so what setup installs must outlive the first: it survives in the tree and in a
`/deps` folder, where a Python virtual environment and npm's cache and prefix live. The builder
and the gate each have their own `/deps`, so a builder never writes what the gate runs with. A
setup starts from an emptied `/deps` that keeps only its download caches, and the gate sets up
for every merge it judges: no check passes on a package an earlier merge installed. The default
image runs just, npm and Python checks, and `add` proposes only those.

## The rules that hold it together

Each is one invariant, enforced in one place and tested there.

| Rule | Where |
|---|---|
| A landing needs a review by a family that never had write access to the branch. | 009, 021, 023, 025 |
| A review answer is valid whole, or it is no review. | 010, 023, 027 |
| A container holds one seat's credential, for one call, in a home of its own, and is gone when the call returns or its owner dies. | 007, 012, 014, 026 |
| A supported login is found, handed over, and renewed or named at its end; any other is refused with its remedy. | 006, 014, 015 |
| A claim has an id, and every change to a claimed order line needs it. | 016, 025, 026, 027, 029, 033, 035 |
| Every model call goes through one door: the yes, and the day's calls, counted under a lock. | 007, 030, 031 |
| The status is changed only in a hold; side-by-side tasks return, and one parent saves. | 019, 022, 023, 024 |
| A gate that gave no verdict is never green and never a review's failure. | 024, 027 |
| Setup has the network and the check has none; the tree and `/deps` carry the install across, and every judged merge is installed anew. | 012, 020, 022, 040 |
| A report holds numbers and the kit's own words, and no text anyone else wrote. | 027, 031, 042 |
| What a report says of a landing is in the ledger before the feature's folder goes. | 025, 026, 027, 029, 037, 042 |
| The planner names its dependencies by id; code checks that they point somewhere, again on the `main` its specs land on. | 034, 035 |

## From the private kit: lifted, rewritten, left behind

The private kit is about 26,000 lines of Python and 27,000 of tests. The public core aims at about
**4,000 lines of code, no module over 400**: a guideline, not a gate (in the owner's words, "loc was always
a guideline, important thing is that code is tight robust nonslop patch and like written by an extremely
capable principal engineer"). The 400-line module ceiling is checked; the total is not. What is held is the
code itself: each function one job, no duplicated logic, no special case where a rule fits, no patch over
a cause, nothing a reader has to decode. A spec that grows the code deletes first.

"Lifted" means the rule is kept and typed new. No file is copied (see the privacy rule).

| Private module | Lines | Public | What happens |
|---|---|---|---|
| the private kit's one-file command | 1,032 | `cli.py`, `verbs/` | Rewritten: one file a verb. The review measurements stay behind. |
| `loop.py` | 1,928 | `loop.py`, `ticks/` | Lifted: the tick that never waits, one step a feature, stop and wait as two things, the claim as a commit. New: the claim's id. Left: night, warm, roll, reboot and far-gate ticks. |
| `steps.py` | 1,196 | `steps.py`, `build.py`, `gate.py`, `review.py` | Lifted: each step is a child that answers one line; the review runs beside the gate. New: one parent saves both results. Left: analysers, bench, spreading. |
| `cut.py` | 836 | `plan.py` | Lifted: small disjoint specs or one question, the owner's words never rewritten. New: temporary ids. Left: chain splitting, the planner for stops. |
| `build.py` | 803 | `build.py` | Lifted: one session a feature, work crosses out as a bundle, BLOCKED, the size bound. New: every family let write is an author. Left: dissect, guides, format commits. |
| `gate.py`, `gaterun.py`, `tests.py` | 2,224 | `gate.py`, `sandbox.py` | Rewritten: the project's check in a container with no network, setup before it with one. Left: load records, picking, caches, GPU. |
| `land.py` | 553 | `land.py` | Lifted: merge onto `main` as fetched, the remote as arbiter, the landing found again after a crash. Left: lane tokens, the train. |
| `role.py`, `agentrole.py` | 1,337 | `call.py`, `role.py`, `route.py` | Lifted: the outcome states, the vendor words, fallback for outages only, the builder's families excluded. Rewritten: configuration as TOML in the user's home. Left: the last resort, by the owner's decision. |
| `quota.py`, `reset_in` | 275 | `quota.py` | Lifted: one pause file a seat, the reset time read from the vendor's words. Left: the broker and pools. |
| `creds.py`, the sandbox launcher's login step | — | `creds.py`, `appserver.py` | Lifted: a sandbox gets a Codex login with no refresh token, and the host is the one renewer; Claude runs on a setup token. New: a home a seat and a role, a credential for one call. |
| `seat.py` | 193 | — | Left for v2 (several seats of one vendor). |
| the usage reader | 551 | `probe.py` | Rewritten small: probes through the vendor's own CLI or a documented API only. |
| `order.py` | 418 | `order.py` | Lifted nearly whole: one write, fetch, apply, push, refused, again. |
| `minute.py` | 1,700 | `ticks/beat.py` | Lifted: the heartbeat and the dead box's claim. Left: version following, the ring, drift, hardware graphs. |
| `roll.py`, `unclog.py` | 776 | — | Left for v2 (update, and a role that clears stops). |
| `spec.py`, `state.py` | 910 | `spec.py`, `feature.py` | Lifted: one reader of a spec, one status file a feature, atomic writes, the ledger. New: the hold. |
| `review.py` | 756 | `review.py` | Lifted: defects only, four kinds block, findings as JSON. New: the whole answer is checked. Left: the third-family verifier, learned rules, precision measures. |
| `accept.py`, `judge.py`, `night.py`, `findings.py`, `analyze.py` | 2,226 | — | Left for v2 (lock, night, analysers). |
| `board.py`, `notify.py`, `graph.py`, `report.py`, `fixer.py`, `tidy.py`, the rest | 6,000+ | — | Left: board and alerts are v2; the landing removes a feature's folders, so no tidy table is needed yet. |
| `setup/`, `install.sh` | 1,490 | `detect.py`, `verbs/init.py`, `install.sh` | Rewritten: detection instead of an inventory, no root. |
| `roles.conf`, `vendors.conf`, the model notes | — | `vendors.toml`, `roles.toml` | Lifted as data: commands, words and rankings, one plain reason a line. |
| the tests | 27,000 | `tests/` | Rewritten: at most two tests a spec, each a walk through real git and a scripted model; one small suite in real containers. |

Left behind for good: the game pipeline, film and visual checks, the hardware handbook, wallpapers,
settings sync and the review corpus.

## The privacy rule

One rule for every file that reaches the public repository: **it is typed new, and a check has read it.**

1. **No file is copied.** A lifted rule arrives as code and one plain comment of why. It carries no
   date, no quote, no private spec number, no machine name and no project name.
2. **The check runs in the gate** (spec 003). It refuses generic patterns: a tailnet address, a home
   path with a user name, a private IP range, an e-mail address, a key or token shape. It also
   refuses every word in a private list that lives outside the repository, on the owner's machines
   only. The list itself is never committed.
3. **Commit metadata is checked like a file**: author, committer and message.
4. **The first push is one root commit.** The build history holds box names in order lines and
   trailers, so it is dropped: the public repository starts from the tree, authored by `ivansttt`
   at that account's GitHub no-reply address. The account name is the one personal detail that is
   public, by the owner's decision; no mailbox and no other name is.
5. **Before the repository is made public**, a model of another family reads every file with one
   question (does this identify a person, a machine, a network or a private project?), and the owner
   reads the list of file names and the one commit.
6. **The reference copy never ships.** `ref/` is ignored by git and refused by the check.
7. **A report a tester sends** holds numbers and the kit's own words only (spec 042).

## The licence

MIT, as the private repository, with its line: `Copyright (c) 2026 ivansttt`. Contributions come in
under the same licence; there is no contributor agreement. Rudnik ships no vendor CLI and no model:
the sandbox image installs each CLI from its vendor, under the vendor's terms, with the user's own
account.

## The ready bar

Two people outside the owner's house install Rudnik on their own hardware from the README alone, and
it builds and lands a small feature on each. Each run needs two usable model families on the
tester's box: without them nothing lands, by design.

**Before any person is asked**, two things pass: `just real`, the kit's path in real containers
(spec 040); and a rehearsal on three fresh systems (Ubuntu LTS, Fedora, Arch), where a model
session that holds only the README installs the kit and lands the demo feature.

**The run:**
1. The owner lines up four people, so that a spent attempt has a replacement. Each has two model
   families, or is willing to add a key billed by use. Between them: a small machine (8 to 16 GB)
   and a larger one, and one person whose second family is such a key.
2. Each gets the repository address and nothing else. The owner may watch and may not help.
3. Each installs, adds a repository (their own small one, or `rudnik demo`), writes one feature line
   in `PLAN.md` and runs the loop.
4. A pass is a `Land` commit on that repository's `main`, made by Rudnik, with its gate green and its
   reviewer of another family than every builder, within one sitting and with no hand edit in
   between.
5. A question asked is a README defect. It is fixed, and that attempt does not count: the next
   person in line runs the fixed kit.
6. Each run leaves `rudnik report` (machine class, families, timings, stop and wait codes; no text
   the tester or a tool wrote) as `docs/ready/<n>.md`.

When two passes stand, the last privacy read runs on every release the release repository holds, and the
release repository becomes public.

## Risks, and what each costs

| Risk | What it costs if it hits | What limits it |
|---|---|---|
| A vendor forbids or throttles automated use of a subscription seat. | A stranger's account is limited or closed, and the project is blamed. | Only the vendor's own CLI in its headless mode ever presents a login; the kit asks no vendor endpoint with a subscription login; API keys are the safe path, said in the README. |
| A CLI changes its flags, its words, or how its login renews. | Quota is read as a failure and features stop; a Codex login ends unrenewed; worse, a refusal is read as a clean review and defects land. | An answer must fit whole or it is not a review; unknown exits are `failed`; an ended login names its command; `doctor` probes; the tables are data, so a fix is a patch release. |
| The builder's sandbox has the network and one seat's login. | A prompt-injected builder leaks that login or the source. | No push credential in any sandbox; one seat's credential a call, removed after it; a Codex copy cannot renew; the gate has no network; the README states the boundary. |
| Random hardware: rootless containers fail (subuid, cgroups, SELinux, WSL). | The install dies at the first build, and each death spends one tester. | `doctor` starts a real container at install; `just real` and the three-system rehearsal; a stated support list. |
| The port grows toward the private kit's size. | Months of work, and a result nobody can read. | The line budget; specs that land alone; left-behind is the default. |
| A stranger has one model family. | They install, and nothing lands; some of the people asked for the ready bar are in that state. | The README says it before the install; `init` and `doctor` name the cheapest second account; a key billed by use is enough. |
| Two families, and one is out for days. | Features wait at the review, or at the build. | Waits cost no round and end by themselves; `status` says what each waits for and until when; a third family removes the wait. |
| A private name ships in a file, in commit metadata or in a tester's report. | It cannot be taken back: forks and caches keep it. | The privacy rule: new text, the check, one root commit, the last read; a report with no free text. |
| A metered key spends money the user did not expect. | A bill, and an angry first user. | A key is off until a yes; the day's calls are reserved under a lock where every call starts; subscription seats keep a reserve. |
| A push from an unattended service has no credential. | Features build and gate, then wait at the landing forever. | `doctor` tries a dry-run push with prompts off, and names the two fixes. |
| Support load after the repository is public. | The owner's time. | `rudnik report`, `doctor`, a narrow support list, and no promise in the README. |
