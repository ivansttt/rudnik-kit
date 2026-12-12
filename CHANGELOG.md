# Changelog

## 0.5.0 — 12 Dec 2026

- A project names the only model families its code may reach: `families = ["anthropic", "local"]` in `.rudnik.toml` keeps
  every build, review and plan call of that project on seats of those families, and a list that leaves one family holds
  the project and says so. Unset, nothing changes.
- A build round is told its clock: each prompt says the minutes the round is cut at, so a builder commits before the cut.
- `rudnik retry` says what it did: retried on this box, or written on the spec's line for the box that holds it.
- A spec that names several specs on one `## Depends on` line, with commas between, waits for each of them; before, it
  waited for ever or was taken early.
- A fault spec the kit writes asks for an existing walk to go on, a new test only where none reaches the fault.
- The release's private list hits whole words only, so a short entry no longer refuses a harmless longer word.
- docs/design/people.md says what a later version must do for several people on one fleet. It is a design; none of it is built.

## 0.4.4 — 11 Dec 2026

- The lock counts only the tests its writer wrote: a spec that names a test file main already holds tests in is locked, where
  the file's own tests were counted against the two a spec may have and proved red with them.
- The README's **A company box** gives Ubuntu's line beside Arch's for a model server, the reviewer's build tools and an
  emulator's libraries.

## 0.4.3 — 10 Dec 2026

- A local model's finding that its verifier does not confirm no longer stops the feature: the verifier is told the answer for
  no finding, where a small model answered `{}` and the review counted as none.

## 0.4.2 — 10 Dec 2026

- A box with no project yet still takes releases: the loop runs the update pass before the first `rudnik add`.
- `rudnik seat add` writes only the seat, so a box with a second seat still gets the role ranks a later release ships.
- The README's **A company box** says in order what a box on a company network needs, from the token to the board.
- `rudnik status` says when main is red and the newest green gate carried it.
- A push made by hand to main is judged as a feature's is.
- A power loss no longer leaves an empty git file in the kit's clones.

## 0.4.1 — 2 Dec 2026

- A box proves the next release: the tree names no word its own privacy test refuses, so `rudnik update` no longer
  rejects every release cut after 0.4.0, and a box on 0.4.0 takes this one through `rudnik update`.
- `rudnik init` counts a local model's memory out of the build limits, so builds and the gate fit beside the model on a
  32 GB box.
- A seat turned off with `use = false` leaves its CLI to the other seats that run through it.

## 0.4.0 — 2 Dec 2026

- The board serves https on a company network behind a login: `[board] listen` adds an https listener beside the
  loopback one, with the company's cert (`[board] cert` and `key`) or a leaf the kit makes and renews from the company's
  CA (`[board] ca_cert` and `ca_key`). A phone logs in once with the code `rudnik board --pair` prints, `rudnik board
  --forget` logs every phone out, and `rudnik doctor` checks the listener's cert. The README's board row gives three ways in.
- Cursor's CLI is two seats of two families on one Cursor key, `cursor-claude` and `cursor-gpt`.
- `tools/release.py --if-new` releases the version main names only when it has no tag, so a timer can release on its own.

## 0.3.0 — 2 Dec 2026

- Seats are read before they are tried: a Claude seat from its rate-limit headers first, a Codex seat is held until it is
  read, Kimi is the Kimi Code plan, a seat read as spent is paused until its window resets, one is tried only with its
  reserve left, and a 429 holds its seat until its Retry-After; `rudnik doctor` pauses a spent seat and passes its line.
- Every analyser runs in a sandbox, none over the branch's tree on the host, its pinned downloads too; new are actionlint,
  hadolint, biome, sqlfluff, squawk and trivy, notes on import cycles, dead code and complexity, a block on a live secret and
  a note on copied code; semgrep's registry rules are gone.
- Releases: a release is proved only when its own tests pass in the sandbox, a switched kit whose loop faults within the
  hour is put back, `rudnik update --back` puts the last release back by hand, `rudnik update --again <tag>` takes a tag out
  of rejected, a release whose doctor misses only seats waits rather than being rejected, and each kit it installs restarts
  a running board.
- The board answers the names `[board] names` lists, serves a service worker and keeps a phone's push subscription;
  `rudnik answer` answers the planner's question and `rudnik health` says whether each box is fit to build.
- Each alert also reaches the phone by standard Web Push: the board page's **phone alerts** button subscribes, the kit
  makes its VAPID key on first need, and ntfy still goes alongside; the board plug-in installs `cryptography` for it.
- A kit stop becomes a fault spec the fleet can take, one for each known fault, and a full box still takes one.
- Upkeep: the daily tidy takes dead mount links, the kit's day-old temporary trees and the night's and analysers' temps, and
  shows what it cannot remove; the tools that update themselves are upgraded once a day; `rudnik service` keeps the local
  seat's ollama running; `./install.sh --join` turns lingering on before it installs the service.
- Fixes: a cut waits on an open spec's file only when it needs that spec; a hand-written spec's bare file lines keep two
  builds apart; a local reviewer's finding blocks only when its verifier confirms it; `just check` sizes its workers by the
  cgroup's CPU limit; a push refuses an open rebase, and a landing removes a read-only cache; the default image has ps.

## 0.2.2 — 27 Nov 2026

- `rudnik push` in a clone finds its project by the clone's origin, on a box that holds more than one project.
- The README says what `rudnik add` and `rudnik push` push to your `main`, that only the `plugins/analysers` plug-in runs the
  analysers, and how to get them on Ubuntu and Fedora as well as Arch; Developing names Ubuntu's `python3-venv`.
- The suite passes on a host with SELinux on, such as a stock Fedora.
- The ready bar's last step goes public by the release repository, which ships the tree whole.

## 0.2.1 — 25 Nov 2026

- Fix: on a busy box two git processes raced on a project's shared clone, and a feature was charged a build turn it never had;
  fetches, pushes and ref updates there now wait for the clone's lock.
- A release is proved by the gate's own landing of its commit (`Land <spec>`), not by a GitHub check run.

## 0.2.0 — 23 Nov 2026

- A second family without a second subscription: a model server on your own machine (ollama, llama.cpp, vLLM) is a seat and
  family of its own, `local`, that reviews; `rudnik init` finds an ollama, `rudnik doctor` proves it. Gemini CLI is a seat too.
- A word to the loop: `rudnik note` tells a building feature something, `rudnik reject` sends a landing back with a note,
  `rudnik withdraw` drops a spec nobody wants, `rudnik hold` stops a project taking new work, `rudnik pause` does it for one box,
  and `rudnik remove` takes a project off a box.
- The loop mends its own stops: a third red or findings round, and a build that made no commit, go to the planner once; the last
  round's leftover findings land as a spec of their own; a spec stopped three times is split; a broken npm cache is rebuilt.
- Fewer wasted rounds: another family reads each spec before its build (`[review] spec = false` turns it off); opt-in, a third
  family confirms a blocking finding (`[review] confirm`) and judges a red the reruns leave (`[review] red`); the lock plug-in
  hears a builder's dispute of a locked test once.
- Sessions: `rudnik add` also installs a `rudnik-plan` skill that turns an idea into PLAN.md lines, and `rudnik push` takes a
  hand-written commit through the gate to `main`.
- The board page acts from a phone: answer the planner, note, withdraw, reject, retry, stop and hold; it installs as a web app,
  says which box is unfit, lists the `**you:**` boxes to judge with their screenshots, and shows each feature's ledger.
- The gate fits the project: a Node project runs the Node its package.json or .nvmrc asks for; gitleaks and osv-scanner block a
  secret or a vulnerable package the branch added; doctor names only the analysers a project needs; opt-in, a gate runs the units
  a branch's files reach first (`[workers] reach`), and a spec that names a bench gets it measured (`plugins/bench`).
- Many boxes: one box tries a new release first and the others follow its card; a kit that cannot start is put back; each card
  carries its tools' versions; `plugins/settings` keeps `~/.claude` the same on each box; a Mac runs `rudnik service` as launchd
  agents, and a WSL box without systemd is told the switch.
- Fixes: a call's proxy on podman 5.8 and newer, the README's pmd and uninstall, the lock on a project whose check runs no named
  file alone, and many smaller ones.

## 0.1.0 — 20 Nov 2026

- The loop: a plan cut into specs, each built in a sandbox, gated with `just check`, reviewed by another model family and landed.
- The seats: the work runs on the model seats a developer already has, on the hardware `rudnik doctor` detects.
- The plug-ins in `plugins/`: alerts, analysers, board, gpu, lock, night, update and workers, each a package of its own.
- `rudnik update`: proves the newest release tag on origin beside the running kit, switches to it when the box is idle and puts
  the running release back when the new one fails.
