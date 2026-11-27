# Changelog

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
