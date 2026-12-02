# The board serves https on the company network behind a login

## What
The board (specs 101, 228, 313) listens on 127.0.0.1 only. A phone reaches it through an SSH tunnel or `tailscale serve`.
A company box often has neither. Its network is a LAN or VPN with internal names (`board.corp.lan`) and a company CA that
the staff's phones already trust. Today the only way onto that network is a reverse proxy set up by hand. That proxy
would also hand the page, and the token the page carries, to anyone on the LAN, because the board trusts whoever can
reach it.

After this spec the board has one built-in way onto a company network.

1. **Listen.** config.toml's `[board] listen = "<address>:<port>"` (for example `"0.0.0.0:8443"`) makes `rudnik board`
   also serve https on that address, beside the loopback one. The loopback listener on `--port` is unchanged: plain
   http, no login, for the box itself and for `tailscale serve`. The https listener runs in a thread of its own, with
   its own `_Board`, so a slow LAN client never holds the loopback page. `rudnik board` refuses to start, with one line
   on stderr and exit 2, in these cases:
   - `listen` is set and `[board] cert` and `[board] key` do not both name readable PEM files;
   - the key does not load without a password (an encrypted key), or does not match the cert;
   - the cert does not cover every `[board] names` entry (its SANs);
   - the cert's `notAfter` has passed.
   The https listener never serves plain http.
2. **Cert.** `[board] cert` and `[board] key` are paths to the PEM chain and key the company gives, for the names in
   `[board] names`. The context is `ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)` with TLS 1.2 at least, loaded
   with `load_cert_chain(cert, key, password=lambda: b"")`. The password callable means an encrypted key never prompts
   on a terminal: it fails to load with `ssl.SSLError`, and the board refuses as in 1. Each accepted socket is wrapped
   with `do_handshake_on_connect=False`, so the handshake happens on the handler's first read, under its `timeout = 5`.
   A client that connects and never says hello holds one handler thread for 5 seconds, never the server. Spec 373 adds
   a cert rudnik makes from a company CA.
3. **Login.** On the https listener, every request but `GET /login`, `POST /login`, `GET /manifest.webmanifest` and
   `GET /sw.js` needs a session cookie, `rudnik_session`. A request without a valid cookie is handled this way:
   - `GET /` gets 303 to `/login`;
   - any other request gets 401 `log in first\n`.
   - `rudnik board --pair` (run on the box, by its user) prints one line: a code of 4 words from a fixed list of 2048,
     44 bits. The code is good for 10 minutes and for one login. It is kept as a sha256 in the state folder's
     `board/pair.json` (0600). A new `--pair` replaces the old code.
   - `GET /login` is a small page with one field and a button. `POST /login` with `{"code": "..."}` checks the code,
     using `secrets.compare_digest` on the hashes.
     - When the code matches, the code is spent and a 32-byte session is added to `board/sessions.json` (0600) as its
       sha256 and the time it was made. The reply is 303 to `/` with
       `Set-Cookie: rudnik_session=<session>; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=34560000` (400 days,
       the longest a browser keeps).
     - Each failed `POST /login` adds one to a count in `pair.json`. The fifth spends the code. The reply is 403
       `no such code\n`.
   - A session is valid while its sha256 is in `sessions.json` and it was made less than 34560000 seconds (400 days)
     ago. The server checks that age itself; it never trusts the browser to drop the cookie. A session past it is
     treated as no cookie, and the next write of `sessions.json` drops it.
   - `rudnik board --forget` empties `sessions.json` and `pair.json`. Every phone then logs in again.
   - A logged-in request still checks its `Host` against the names (spec 313). Its POSTs still need `X-Rudnik-Token`
     (spec 228), and only a logged-in page carries it.
4. **Phone.** The manifest, the service worker and Web Push (specs 257, 322) are unchanged. They need a secure context,
   and the https listener with a cert the phone trusts is one. The page's `<link rel="manifest">` gets
   `crossorigin="use-credentials"`, so an installed app that has logged in fetches it with its cookie.
   `/manifest.webmanifest` and `/sw.js` stay open without a cookie in any case (the exemptions in 3); its icon is a
   `data:` URI and needs no route.

## Acceptance
- [x] tests/test_board.py's new `test_the_board_serves_https_on_its_listen_address_only_after_a_login` makes a
  self-signed cert for `board.corp.test` in tmp with `cryptography`. It sets `[board] listen = "127.0.0.1:<free port>"`,
  `cert`, `key` and `names = ["board.corp.test"]`, and runs `rudnik board` in a thread. Each check below uses an
  `ssl` context that trusts that cert and `server_hostname="board.corp.test"`:
  - `GET /` is 303 to `/login`, `GET /board.json` is 401, and `GET /manifest.webmanifest` is 200 with no cookie.
  - `POST /login` with a wrong code five times, then the right one, is 403 each time: the code is spent.
  - After a new `--pair`, the printed code gives 303 and a `Set-Cookie` holding `Secure`, `HttpOnly` and
    `SameSite=Strict`.
  - With that cookie, `GET /` is 200 and carries the token, and a tokened `POST /hold` is 200.
  - With that session's made time in `sessions.json` set 401 days back, the same cookie gets 303 to `/login`.
  - After a new `--pair` and login, then `--forget`, the new cookie gets 303 again.
  - A plain-http request to the listen port gets no 200.
  - The loopback port still answers `GET /` with 200 and no cookie.
  It fails at the base (`listen` is ignored).
- [x] The same file's `test_the_board_refuses_a_listen_without_a_cert_that_names_it` covers four cases, each exiting 2
  with one stderr line and no listener on the port: `listen` with no cert; a cert whose SANs lack a listed name; an
  expired cert; a key encrypted with `BestAvailableEncryption(b"pw")` (the start returns, it never waits on stdin).
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` passes with its bounded-growth block
  changed in these three ways and no other: the sum's end `most + 13 + 15 + 8` gains ` + 45`; the module tuple gains
  `("login.py", 90)`; its comment gains `By 45 more for the https listener on a company network, whose login module
  login.py holds 90 at most (spec 372).` Every other assert of the walk holds unchanged. Spec 313's test passes
  unchanged.
- [ ] `just check` is green.

## Inputs
- what: config.toml's `[board]` table (`listen`, `cert`, `key`, `names`); PEM files at the paths it names; HTTP requests
  from the LAN, each with its body at most `BODY_MOST_BYTES`
- from: the owner's config.toml; the company's PKI; any client the LAN lets reach the port

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/login.py (new: pair codes, sessions, the login page)
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on

## Size
plugins/board about +125 (login.py about 85, at most 90; `__init__.py` plus page.html about +40, at most +45 over
main's 700, which the walk's bound grants). No rudnik/ or tools/ lines. Two new tests, and the walk's bound.

## Out of scope
- Making the cert (spec 373), and the README (spec 373).
- An account system, passwords, or SSO. One owner, a code made on the box, a cookie per phone.
- A password for the key. An encrypted key is refused; the owner decrypts it to a 0600 file.
- Rate limits beyond the five tries a code. The 44-bit code lives 10 minutes.
- Port 443. Binding it needs a privilege the user service lacks. The company can map 443 to 8443, or the owner can lower
  `net.ipv4.ip_unprivileged_port_start`.
