# A private word never reaches the repository

## Size: ~170 lines

Measured: the stopped build wrote 1282 net code words with `--commits` in it. The file check alone,
with its tests, measures about 1000 words, roughly 170 lines. `--commits` moved to
`44-the-commit-metadata-passes-the-privacy-check`.

## What
After this, the gate refuses a file that names a person, a machine, a network or a secret. This
comes early because the kit is being retyped from a private one, and a name that ships cannot be
taken back. The check is a test, so every later landing has to pass it.

`python3 tools/privacy.py [PATH...]` reads the files git tracks in the repository that holds the
current folder (`git ls-files`, paths relative to its root), or only the PATHs given:
- **Generic rules**. Each has a name, and the output prints that name:
  - `tailnet`: a host name ending in `.ts.net`.
  - `home-path`: `/home/X`, `/Users/X` or `C:\Users\X`, where X is a user name. The placeholders
    `<name>`, `you` and `user` pass.
  - `private-ip`: a dotted IPv4 address in 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 or
    100.64.0.0/10, judged with `ipaddress`. The four numbers must stand alone, with no digit or `.digit`
    on either side, so a version string such as `1.10.0.0.1` does not match.
  - `email`: any address, matched without case, except these:
    - an address at `example.com`, `example.net` or `example.org`, or any subdomain of them;
    - an address under the TLDs `.example`, `.invalid`, `.test` or `.localhost`;
    - the allowed identity.
  - `secret`: any of these shapes:
    - `sk-ant-…`;
    - `sk-` (also `sk-proj-`) followed by 20 or more letters, digits, `_` or `-`;
    - `ghp_`, `gho_`, `ghu_`, `ghs_` or `ghr_` followed by 36 letters or digits;
    - `github_pat_…`;
    - `glpat-` followed by 20 letters, digits, `_` or `-`;
    - `AKIA` followed by 16 capital letters or digits;
    - `xox[abprs]-…`;
    - `AIza` followed by 35 characters;
    - a PEM header `-----BEGIN … PRIVATE KEY-----`.
  - `reference`: a file whose path starts with `ref/`. Text that only mentions `ref/` passes.
  - `binary`: a file that does not decode as UTF-8. No other rule reads it.
- **The allowed identity** is the owner's GitHub account `ivansttt`. It passes as a name and as the
  account's GitHub no-reply address, `ivansttt@users.noreply.github.com` or
  `<digits>+ivansttt@users.noreply.github.com`. The owner chose to publish this one personal detail.
  No other mailbox passes.
- **The private list**: one word or regular expression per line, matched without case. Blank lines
  and lines starting with `#` are skipped, and a line that is not a valid regular expression is
  matched as a plain word. The list is read from the file that `RUDNIK_PRIVATE_WORDS` names, else
  from `~/.config/rudnik/private-words`. It lives outside the repository and is never committed.
  If no list is found, one stderr line says that only the generic rules ran. If
  `RUDNIK_PRIVATE_WORDS` names a file that does not exist, the tool prints one stderr line and
  exits 2.
- Output:
  - Exit 0 when the files are clean.
  - Otherwise exit 1 and print one line per hit, `<path>:<line>: <rule>`, sorted by path and line.
    A file-level hit (`reference`, `binary`) prints line 0.
  - A hit from the private list prints the rule `private-list` and never the word, because a gate
    log may be public.
- Neither `tools/privacy.py` nor its tests may contain a string their own rules match. Patterns are
  written so their source text does not match, and test strings are built from parts.

## Acceptance
- [ ] `test_a_planted_private_detail_is_refused_by_its_rule_and_a_clean_tree_passes` runs on a
  scratch repository from the test kit (`tests/kit.py`), with `RUDNIK_PRIVATE_WORDS` pointing to a
  list file in the test's own folder. It checks each of these:
  - It plants one file for each generic rule. Each is refused with its path, its line (0 for
    `reference` and `binary`) and the rule's name.
  - A word from the private list is refused as `private-list`, and the word does not appear in
    stdout or stderr.
  - These pass: a `/home/<name>/` path, an `example.com` address, the kit's
    `kit@example.invalid` address and `ivansttt@users.noreply.github.com`.
  - If `RUDNIK_PRIVATE_WORDS` names a missing file, the tool exits 2.
  - The same tree without the planted files exits 0.
- [ ] `test_this_repository_passes_its_own_check`: `tools/privacy.py` exits 0 on this repository's
  tracked files, using the private list when the machine has one.
- [ ] `just check` is green.

## Files
- tools/privacy.py
- tests/test_privacy.py

## Depends on
- 002-the-test-kit-plays-a-remote-and-a-model
