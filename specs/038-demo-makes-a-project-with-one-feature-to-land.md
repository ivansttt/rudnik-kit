# `demo` makes a project with one feature to land

## Size: ~90 lines

## What
After this, a person with no repository at hand can watch Rudnik land a feature ten minutes after
the install: `rudnik demo`, then `rudnik run`. The README's first walk and the ready bar both use
it. Why a local remote: the demo must need no account on any git host and must touch nothing the
user owns.

Why its tests use the standard library: the demo is the first thing a stranger's box gates, in
the default image, with no network. That image holds no pytest (spec 013). A demo that needs one
passes on its author's machine and fails on every other. So the demo's check is `python3 -m
unittest`, it declares no `setup`, and its landing is proven in a real container (spec 040).

Why a fixed identity and a fixed HEAD: the demo runs on a fresh machine, where git often has no
`user.name`/`user.email` and `init.defaultBranch` may be `master`. A plain `git commit` fails
there, and a bare repository whose HEAD names `master` clones to an empty folder even though
`main` was pushed. The test kit's home supplies an identity, so only a test that takes it away
proves this.

`rudnik demo [folder]` (default `~/rudnik-demo`):
1. It refuses a folder that exists and is not empty.
2. It makes `<folder>/origin.git`, a bare repository whose `HEAD` is `refs/heads/main` whatever
   the user's `init.defaultBranch` says (`git init --bare` then `git symbolic-ref HEAD
   refs/heads/main`), and pushes one commit to its `main`:
   - `words.py`: a function that counts the words of a text, and a command line that prints the
     count for a file;
   - `tests/test_words.py`: two `unittest` tests of it, importing nothing outside the standard
     library;
   - `.rudnik.toml`: `check = "python3 -m unittest discover -s tests -q"`, and no `setup`;
   - `specs/ORDER.md`: `next 1`;
   - `PLAN.md`: a heading and one line, `- [ ] words.py --top N prints the N most frequent words
     of a file, one a line with its count, most frequent first`;
   - `AGENTS.md`: two lines for the builder: tests are `unittest`, and nothing may be installed;
   - `README.md`: four lines on what this folder is.
   The commit is the kit's, not the user's: it is written with `gate.MERGE_IDENTITY` (author and
   committer `rudnik <rudnik@localhost>`) set in the environment of the git calls that make it,
   whatever git config says. The demo writes no git config, global or system; any branch it
   names is `main` explicitly, never the user's default.
3. It adds the project (`rudnik add <folder>/origin.git --yes`, spec 018).
4. It prints what to do next: `rudnik run`, `rudnik status`, and that `git clone
   <folder>/origin.git` shows the result. With one model family it adds the line of
   `route.why_none` (spec 009): the demo is made, and will build when a second family is here.

It makes no model call and needs no network.

## Acceptance
- [x] `test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line`, under the
  kit's home with no sandbox:
  - `demo <tmp>/d` exits 0; `project.projects()` lists `origin`'s project; its `settings` give
    the check and no `setup`;
  - the bare repository's `main` holds the seven files, and `PLAN.md` has exactly one `- [ ]`
    line;
  - the check answers `green` from `gate.run` on a feature started at `main` with an empty
    commit on its branch, with a `PATH` that holds no `pytest` and a Python that cannot import it;
  - no file of the demo names `pytest`;
  - a second `demo <tmp>/d` is refused and changes nothing;
  - no fake model was called.
- [x] `test_demo_needs_no_git_identity_and_its_clone_checks_out_main`, under the kit's home with
  every `GIT_AUTHOR_*`/`GIT_COMMITTER_*` and `EMAIL` removed, and `GIT_CONFIG_GLOBAL` pointing at a
  file under tmp that holds `[init] defaultBranch = master` and `[user] useConfigOnly = true` and
  no name or email:
  - `demo <tmp>/d` exits 0;
  - `git -C <tmp>/d/origin.git symbolic-ref HEAD` prints `refs/heads/main`;
  - the commit on `main` has author and committer `rudnik <rudnik@localhost>`;
  - the printed `git clone <tmp>/d/origin.git <tmp>/c` checks out `main` with the seven files in
    `<tmp>/c`;
  - the global config file is byte-for-byte unchanged and no `.gitconfig` appeared in `HOME`.
- [x] `just check` is green.

## Files
- rudnik/verbs/demo.py
- tests/test_demo.py

## Depends on
- 009-a-role-goes-to-the-best-usable-seat-of-another-family
- 018-add-brings-a-project-in
- 022-the-gate-runs-the-projects-check-with-no-network
