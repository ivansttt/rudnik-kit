# The commit metadata passes the privacy check

## Size: ~50 lines

## What
After this, `tools/privacy.py` reads commit metadata as well as files. The release runs it on the
root commit before the repository goes public. The gate does not, because builders commit under
sandbox identities.

`python3 tools/privacy.py --commits RANGE [PATH...]`:
- It reads each commit that `git rev-list RANGE` lists. For each one it checks the author name and
  address, the committer name and address, and every line of the message. It uses the same generic
  rules, the same allowed identity (`ivansttt` and that account's GitHub no-reply address) and the
  same private list as the file check.
- With `--commits` and no PATH it reads only the commits. With PATHs it reads both.
- Each hit prints one line, `<full sha>:<field>: <rule>`, where the field is `author`, `committer` or
  `message`. A private-list hit prints `private-list` and never the word. Exit codes are those of
  the file check: 0 clean, 1 on a hit, 2 when a named list file is missing.

## Acceptance
- [x] `test_commits_refuses_a_mailbox_and_passes_the_allowed_identity` runs on a scratch repository
  from the test kit (`tests/kit.py`), with test strings built from parts:
  - `--commits` refuses a commit whose author address is a real mailbox, with that commit's sha,
    the field `author` and the rule `email`;
  - a private-list word in a commit message is refused as `<sha>:message: private-list`, and the
    word does not appear in the output;
  - a root commit authored and committed by `ivansttt` at
    `ivansttt@users.noreply.github.com`, with a clean message, exits 0.
- [x] `just check` is green.

## Files
- tools/privacy.py
- tests/test_privacy_commits.py

## Depends on
- 003-a-private-word-never-reaches-the-repository
