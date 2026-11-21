# A project added for every box reaches every box

## What
19 Nov 2026, the parity audit (S5), checked the same day on main e4556b2: `rudnik add <url>` brings a project into one home
only. `project.projects()` lists the clones under that home's state folder, and `rudnik run` ticks each of them. For a ten-box fleet,
adding a second repository to ten boxes means logging in to each box. The kit does this from one settings repository and a
controller. The core has neither, and gets no controller.

The honest seam: a box knows only the remotes of the projects it already holds, so it can learn about a new project only through
one of them. The beats already work that way. `ticks/beat.py` force-pushes one commit per home to `refs/rudnik/beat/<box>-<id>`,
with its JSON as the subject, on each project's remote, and every home fetches `refs/rudnik/beat/*` on its tick. A project
announced the same way reaches every box that shares any project with the box that announced it. A team's rollout adds the
same first repository on every box, so every box shares one.

The change:
- `rudnik add <url> --all` first checks that the url means the same repository on every box, before it clones anything:
  - The url must name its transport: `scheme://...` or scp-like `host:path`. A bare path is refused, because each box would
    resolve it against its own disk. The refusal tells the owner to write it as `file:///<path>` if the folder is shared by every
    box. A `file://` url is accepted as written.
  - The url must carry no password: `urllib.parse.urlsplit(url).password` is None. A user name alone, as in `git@host:x` or
    `https://kit@host/x`, is fine. A url with a password is refused with a line naming `tokens/<name>` (the place `_refusal`
    names), and the line does not repeat the password.
  - Each refusal is a `cli.Refused`, made before `_bring`, so nothing is cloned or pushed.
- Then `--all` does what `add` does now. Once the proposal is on main, or there was nothing to add, it force-pushes the ref
  `refs/rudnik/project/<key>` to each project's remote this home holds.
  - `<key>` is the first 16 hex digits of the sha256 of the url's utf-8 bytes. Git accepts every key as a ref name, so a name
    like `.widget` or `a:b` announces fine. Two different repositories that end in the same name, such as `team-a/widget.git`
    and `team-b/widget.git`, get two refs, and neither replaces the other.
  - The ref is a commit on that remote's `origin/main^{tree}` whose subject is the url, written the way `_beat_if_due` writes a
    beat. Announcing the same url again rewrites the same ref with the same subject.
- A new tick, `rudnik/ticks/spread.py`, fetches `+refs/rudnik/project/*:refs/rudnik/project/*` with `--prune` for the project it
  ticks, then reads each ref's subject as a url:
  - A url `--all` would refuse is skipped, with one line on stderr. A box with push rights could write anything there.
  - A url whose name this home lacks is brought in with `add`'s `_bring`: a clone, and nothing pushed, because the announcing
    box already proposed the check. A clone the remote refuses is one line on stderr, worded by `add`'s `_refusal` (it names
    the token file), and the next tick tries again.
  - A url whose name this home already holds from another origin is one line on stderr that names both urls, using the words
    `_bring` uses ("<name> is already added from <origin>"). Nothing is replaced. One home holds one project per name, so the
    owner settles that clash.
  - A url this home already holds from the same origin does nothing.

## Acceptance
- [x] Test first: extend `test_add_brings_a_project_in_and_proposes_its_check` in `tests/test_add.py`.
  - A second home, `kit.home` on another folder, adds the `just` remote.
  - The first home runs `rudnik add <the npm remote's path> --yes --all`. It is refused, it names `file://`, and the npm
    remote's `refs/rudnik/project/*` stays empty.
  - The first home runs `rudnik add https://kit:s3cret@git.example.invalid/team/widget.git --yes --all`. It is refused before
    any clone, the refusal names `tokens/widget`, and it does not contain `s3cret`.
  - The first home runs `rudnik add file://<npm remote> --yes --all`, which returns 0.
  - Back in the second home, `cli.main(["run", "--once"])` returns 0. After it:
    - the npm project is in `project.projects()`, and its clone's origin is `file://<npm remote>`;
    - the npm remote's main gains no commit from that tick;
    - a third remote that was never announced is not added.
  - On the kit as it is, `--all` is refused with the usage line.
- [x] `tests/test_add.py`, `tests/test_add_edges.py`, `tests/test_beat.py` and `tests/test_module_budget.py` pass.
- [x] Bounded growth: `rudnik/` grows by about 45 lines. That number is a measure the feature lands with, not a bar.
  `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` rises by exactly this spec's measured growth in `rudnik/`, on top of
  167's raise, with a dated comment: "owner 19 Nov 2026: parity, a project reaches every box (168)".

## Files
- rudnik/verbs/add.py
- rudnik/ticks/spread.py
- tests/test_add.py
- tests/test_module_budget.py

## Depends on
- 162-pyproject-names-the-project-ruff-is-clean-and-config-says-nothing-is-set (it names tests/test_add.py)
- 167-rudnik-push-numbers-checks-and-lands-specs-written-by-hand (both raise the budget in tests/test_module_budget.py)

## Size
Measured against add.py and beat.py on main:
- ~20 lines in rudnik/verbs/add.py: `--all` in `_arguments` and the usage line, the url check, and the announce loop.
- ~25 in the new tick: fetch, read the subjects, and the three cases.
- ~35 in tests/test_add.py.
- 2 in tests/test_module_budget.py.

## Out of scope
- Taking a project off every box (the audit's `--drop`). The core has no verb that removes a project from even one home. Dropping
  will be added as one more line form when that verb exists.
- Naming only some boxes (the audit's `[boxes|all]`). A team runs every repository on every box, so the boxes are all or one.
- Handing a new project's token to the other boxes. Tokens never travel on a remote, so a box clones with its own ssh key or its
  own `tokens/<name>` file.
- Settling a name clash between two announced repositories. The receiving box says so on stderr, and the owner removes one
  announcement.
- Telling two urls for one repository apart (ssh and https). Each url gets its own ref, and a box holding one sees the other as
  a clash line.
