# Rudnik makes the board's cert from a company CA, and the README gives three ways in

## What
Spec 372 serves the board over https with a cert the company gives (`[board] cert`, `[board] key`). Some companies do not
issue a cert per service. Instead they give a team an intermediate CA, its key, and a rule: "sign your own internal names". The
README still says the board "listens on 127.0.0.1 only" and gives tailscale as the way to the phone.

After this spec:
1. **Making the cert.** config.toml's `[board] ca_cert` and `[board] ca_key` (PEM paths) can stand in place of `cert`
   and `key`.
   - `rudnik board` first checks the CA and refuses with exit 2, one line naming the fault, when:
     - `cert`/`key` and `ca_cert`/`ca_key` are both set;
     - `ca_key` is readable by group or others (the line gives the `chmod 600 <ca_key>` that fixes it);
     - `ca_cert` or `ca_key` does not load;
     - `ca_key`'s public key is not `ca_cert`'s;
     - `ca_cert` lacks `BasicConstraints(ca=True)`, or has a key usage that leaves out `keyCertSign`;
     - `ca_cert` has expired.
   - It then makes a leaf with `cryptography`:
     - an EC P-256 key;
     - subject CN set to the first `[board] names` entry;
     - one SAN DNS entry for each name (an IP-address SAN for a name that parses as an IP);
     - issuer set to `ca_cert`'s subject;
     - `notBefore` set to now minus 1 hour. `notAfter` is 397 days later (the most Apple's platforms accept for a server
       cert), or `ca_cert`'s own `notAfter` if that comes first;
     - `serverAuth` EKU, `BasicConstraints(ca=False)`, and the key usages `digitalSignature` and `keyEncipherment`;
     - signed by the CA with sha256.
   - It writes the leaf followed by `ca_cert` to the state folder's `board/tls/cert.pem` and the key to
     `board/tls/key.pem`, both 0600. It serves them the way spec 372 serves given ones.
   - It makes a new leaf in any of these cases:
     - there is none;
     - its SANs differ from `[board] names`;
     - its issuer is not `ca_cert`'s subject, or its signature does not verify with `ca_cert`'s public key (the CA was
       replaced);
     - fewer than 30 days are left.
     It checks at start and once a day in the https thread, and reloads the context after a new leaf.
2. **Doctor.** A plug-in's `unset()` (spec 219) can report only a fact that is ok, so rudnik/verbs/doctor.py's `_plugins`
   also reads an optional `check()` from each tick plug-in. `check()` returns `None`, or `(ok, line)`, which doctor yields
   as `plugin-<name>-check`; a `False` is a MISS. The board's `check()` returns `None` when `[board] listen` is not set.
   Otherwise:
   - it connects to the listen address with `server_hostname` set to each name (127.0.0.1 when the host is `0.0.0.0`,
     `::1` when it is `::`);
   - it checks the chain against the system's trust store, plus `ca_cert` when given;
   - it returns `(True, "ok <name> until <date>")`, or `(False, <the one fix>)`, the first that applies of:
     - no listener: `rudnik service install`;
     - a name the cert lacks: that name, and `[board] names` or the company's cert;
     - a chain that does not verify (an unknown issuer, or a missing intermediate): the verify error, and that
       `[board] cert` must hold the leaf followed by its intermediates, or `ca_cert` the company CA;
     - a cert that expires within 14 days: the date, and a new cert from the company (or a restart, with `ca_cert`).
3. **README.** The board's Plug-ins row gives three ways to reach the page, none of them the default. The README gains
   no line: all of this goes into the board's one table row and its existing lines. The README stays at most 152 lines
   (tests/test_creds.py's `README_MAX_LINES`, which this spec does not change). As spec 219 says, no backticked span holds
   a `[table]` header and `=` together: a setting is named `[board] listen`, and its example is `listen = "0.0.0.0:8443"`
   under `[board]` in `config.toml`.
   - **On this box or over SSH:** `rudnik board --port 8787`, then `ssh -L 8787:127.0.0.1:8787 <box>`.
   - **On a company network:** `[board] listen` and `[board] names` (`listen = "0.0.0.0:8443"`,
     `names = ["board.corp.lan"]` under `[board]`). Add either `cert` and `key` (the company's cert) or `ca_cert` and
     `ca_key` (the company's CA; rudnik makes the cert). Then run `rudnik board --pair` on the box. On the phone, open
     `https://board.corp.lan:8443`, type the code, and tap **Add to Home Screen**. The phone must trust the company CA,
     through its MDM profile or by installing the CA by hand and giving it full trust.
   - **On a tailnet:** `tailscale serve --bg 8787` and `[board] names` with `<box>.<tailnet>.ts.net`, as today.
   The same row says what Web Push needs. On iOS it needs an installed home-screen app on 16.4 or later. The box must
   reach the push services (`*.push.apple.com`, `fcm.googleapis.com`, `updates.push.services.mozilla.com`) through the
   company's egress. The module docstring of plugins/board says the same three ways.

## Acceptance
- [x] tests/test_board.py's new `test_the_board_makes_its_cert_from_a_company_ca_and_a_phone_chain_verifies` makes a CA
  in tmp (`BasicConstraints(ca=True)`). It sets `[board] listen`, `ca_cert`, `ca_key` (0600) and
  `names = ["board.corp.test", "192.0.2.7"]`. Then:
  - `rudnik board` serves, and an `ssl` client that trusts only the CA completes a handshake for `board.corp.test`.
  - The served leaf has both SANs (the second an IP SAN), `serverAuth`, `ca=False`, and a lifetime of at most 397 days.
  - `board/tls/key.pem` is 0600.
  - With `names` changed to add `b.corp.test`, a restart serves a leaf naming all three.
  - With `ca_cert`/`ca_key` replaced by a second CA, a restart serves a leaf that a client trusting only the second CA
    verifies.
  - With `ca_key` at 0644, the start exits 2 and stderr names `chmod 600`.
  - With `ca_key` set to a key that is not `ca_cert`'s, the start exits 2 with one line.
  It fails at the base.
- [x] The same test, after the restart: `rudnik doctor` holds `plugin-board-check` ok naming `board.corp.test`; with the
  board stopped it holds a MISS naming `rudnik service install`.
- [x] tests/test_readme.py's board row check passes:
  - the row holds `ssh -L`, `[board] listen`, `ca_cert`, `--pair`, `tailscale serve` and `push.apple.com`;
  - it no longer holds the words `listens on 127.0.0.1 only`;
  - the README is still at most 152 lines;
  - no Plug-ins span holds a `[table]` header and `=` together.
- [x] `tests/test_privacy.py::test_this_repository_passes_its_own_check` passes. Names in tests and the README are
  `.test` names or `board.corp.lan`.
- [ ] `just check` is green.
- [ ] **you:** (hands-on) On your phone, on the company Wi-Fi or VPN, open `https://board.corp.lan:8443`. Check that it
  shows no warning, takes the code and installs to the home screen. Then press **phone alerts**, run
  `rudnik alerts --test`, and check that the phone rings.

## Inputs
- what: config.toml's `[board]` table; a company CA's PEM cert and key (an RSA or EC key, unencrypted)
- from: the owner's config.toml; the company's PKI

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/tls.py (new: check the CA; make, check and renew the leaf)
- rudnik/verbs/doctor.py
- README.md
- tests/test_board.py
- tests/test_readme.py
- tests/grants/373-rudnik-makes-the-boards-cert-from-a-company-ca-and-the-readme-gives-three-ways-in.txt

## Depends on
- 372-the-board-serves-https-on-the-company-network-behind-a-login

## Size
- plugins/board: about +90 (tls.py with the CA checks, plus the board's `check()`).
- rudnik: +15 (doctor's optional `check()` line).
- README: +0 lines, since the board row grows in place and the file stays at 152 lines at most.

## Out of scope
- ACME or an internal ACME server. A company that runs one can point `cert` and `key` at what its client writes.
- An encrypted CA key. The owner can keep the CA's key in a file only this user can read, or ask the company for a leaf.
- Installing the CA on the phone. That is done by the company's MDM, or by the owner's hands.
- Raising the README's 152-line ceiling (tests/test_creds.py).
