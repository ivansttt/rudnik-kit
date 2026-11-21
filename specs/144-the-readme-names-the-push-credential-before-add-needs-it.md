# The README names the push credential before `rudnik add` needs it

## What
Owner, 17 Nov 2026: a stranger installs rudnik-core from the README alone. Setting up its trial, the push credential `rudnik add` needs
(an ssh key without a passphrase, or a token file under `~/.config/rudnik/tokens/`) was named only in `add`'s error message, after the
attempt; the README's step for adding a repository does not say it.

- README.md's "Your first feature" section says, before the `rudnik add` line, what `add` and the kit push with and the two ways to give it,
  one line each, matching the code as it is (rudnik/project.py `_token`, rudnik/verbs/doctor.py `_fixes`):
  - an ssh remote with a key that needs no passphrase (or a deploy key for that one repository);
  - a token on one line in `~/.config/rudnik/tokens/<name>` with `chmod 600`, where `<name>` is the project's name: the last part of the
    git url without `.git` (`https://example.com/team/widget.git` reads `tokens/widget`). A token file readable by others is refused.
- One more line: `rudnik doctor` proves each added project's remote takes a new branch and, when it does not, names both remedies. It
  does not name which credential it found; the README must not claim it does.
- No code changes: the README describes the behaviour on main.

## Acceptance
- [x] Test first: in `tests/test_readme_report.py` (the README's own test), the README text before the `rudnik add` line names `tokens/`,
  `chmod 600` and an ssh key without a passphrase (the word `passphrase`). On the kit as it is it does not.
- [x] The README's token path is `tokens/<name>` keyed by the project's name, not by host; it does not say `rudnik doctor` names the
  credential it found.
- [x] Bounded growth: README.md grows by no more than 6 lines.

## Files
- README.md
- tests/test_readme_report.py

## Size
~10 lines
