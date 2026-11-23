# A model server is a family of its own: one subscription and a local model are enough to land

## What
With one subscription a box has one family, and nothing lands (`route.why_none` says `one-family`): a branch is never
reviewed by the family that wrote it. Many users already run a model server: ollama, llama.cpp's server or vLLM, each
answering OpenAI's `/v1/chat/completions`. This spec makes such a server the seat `local`, of the family `local`: it
reviews (and plans, when `[roles] plan` lists it), it never builds. `rudnik init` finds an ollama that answers on this box
by itself; any other server is two lines under `[seats.local]` in config.toml (`url`, `model`). `rudnik doctor` proves it
with its one tiny call, as it proves every seat.

How the call runs, and why. Every other seat is a CLI the kit starts in a container behind the call's egress proxy
(rudnik/reach.py), because a coding CLI runs tools. A review or a plan is text in and text out: the prompt holds the spec
and the diff (rudnik/review.py `_prompt`), the answer is one JSON object. So the kit POSTs the prompt itself, from
`call.attempt`, with urllib: no process starts, so nothing needs a sandbox, and nothing the model says is run (role's
`check` reads it as data, as it reads every seat's answer). A server on 127.0.0.1 is reached where it listens; a
container would have to reach the host's loopback, and the proxy passes only `CONNECT <host>:443`, so neither the
container nor the proxy is widened for it. The seat's `hosts` names only the default endpoint's host (doctor's `hosts`
check needs one); no proxy reads it. The request asks `response_format: {"type": "json_object"}`, which ollama, vLLM and
llama.cpp's server honour: in a trial against a 0.5B model the same review prompt came back with a trailing comma
without it, and as valid JSON with it.

The `local` row is not in rudnik/vendors.toml.d/: every shipped row is a CLI that writes, with a `command` and a model for
every role, and four tests hold that (tests/test_seats_table.py, tests/test_seats.py, tests/test_readme.py,
tests/test_doctor.py). The row lives in the new module and joins the vendor table only once `[seats.local]` names a url.

A new file rudnik/local.py, exactly:
```python
"""A model server as a seat (spec 249): an OpenAI-compatible endpoint the kit asks itself, with no CLI and no sandbox.

A review is text in and text out, so the kit POSTs the prompt to `<url>/chat/completions` from this box: no process
starts, nothing the model says is run, and a server on 127.0.0.1 is reached where it listens, past no proxy.
"""

import json
import os
import urllib.error
import urllib.request
from http.client import HTTPException

from rudnik import conf

KIND = "url"
NAME = "local"
KEYS = ("url", "model")
# The seat's vendor row, laid into the vendor table once [seats.local] names a url: no CLI, so no command; `hosts`
# names the default endpoint's host, which no proxy ever reads. It reviews (`[roles] plan` may list it too), never builds.
ROW: conf.Table = {
    "family": NAME,
    "writes": False,
    "metered": False,
    "hosts": ["localhost"],
    "throttle": r"(?i)\bHTTP 429\b|\bHTTP 503\b|connection refused|timed out",
    "logged_out": r"(?i)\bHTTP 401\b|\bHTTP 403\b",
    "refused": r"(?i)\bHTTP 404\b|model .{0,40}not found",
    "login": {
        "kind": KIND,
        "make": 'url = "http://127.0.0.1:11434/v1" and model = "<name>" under [seats.local] in config.toml',
    },
}
# Where ollama listens unless OLLAMA_HOST, its own variable, says otherwise.
OLLAMA = "127.0.0.1:11434"
FIND_SECONDS = 2.0
SAID_BYTES = 2000
# A process's own proxy variables never carry a call to a server on this box.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def asks(row: conf.Table) -> bool:
    """Whether the kit asks the row's seat itself: its login is a `url` one."""
    login = row.get("login")
    return conf.is_table(login) and login.get("kind") == KIND


def lay(rows: conf.Table, seats: conf.Table) -> conf.Table:
    """rows with the local seat's row when [seats.local] names a url, its url and model laid on it."""
    given, row = seats.get(NAME), rows.get(NAME, ROW)
    if not (
        conf.is_table(given) and "url" in given and conf.is_table(row) and asks(row)
    ):
        return rows
    return {**rows, NAME: {**row, **{key: given[key] for key in KEYS if key in given}}}


def endpoint(row: conf.Table) -> tuple[str, str]:
    """A url row's (url, model); ("", "") for any other row."""
    return (url(row), str(row.get("model") or "")) if asks(row) else ("", "")


def url(row: conf.Table) -> str:
    """The row's endpoint without a trailing slash; "" when it names no http(s) URL."""
    given = row.get("url")
    if not isinstance(given, str) or not given.startswith(("http://", "https://")):
        return ""
    return given.rstrip("/")


def ask(
    row: conf.Table, model: str, prompt: str, timeout: float
) -> tuple[int | None, bytes, bytes]:
    """(rc, answer, said) as a CLI would end: 0 and the reply's text; the HTTP status or 1 and what failed; None at the clock."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        # Every role a model server takes answers one JSON object: the server keeps a small model's reply to one.
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        f"{url(row)}/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with _OPENER.open(request, timeout=timeout) as answer:
            text = json.load(answer)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as err:
        return err.code, b"", f"HTTP {err.code}: ".encode() + err.read(SAID_BYTES)
    except (OSError, ValueError, LookupError, TypeError, HTTPException) as err:
        reason = err.reason if isinstance(err, urllib.error.URLError) else err
        if isinstance(reason, TimeoutError):
            return None, b"", b""
        return 1, b"", f"{url(row)}: {type(reason).__name__}: {reason}".encode()
    if not isinstance(text, str):
        return 1, b"", b"a reply with no text"
    return 0, text.encode(), b""


def find() -> conf.Table:
    """{"local": {url, model}} when an ollama answers at OLLAMA_HOST (else 127.0.0.1:11434), its first model that is no embedder; {} else."""
    host = os.environ.get("OLLAMA_HOST", "").strip() or OLLAMA
    base = (host if "://" in host else f"http://{host}").rstrip("/") + "/v1"
    try:
        with _OPENER.open(f"{base}/models", timeout=FIND_SECONDS) as answer:
            listed = json.load(answer)["data"]
        ids = [item["id"] for item in listed if isinstance(item, dict)]
    except (OSError, ValueError, LookupError, TypeError, HTTPException):
        return {}
    models = [
        name for name in ids if isinstance(name, str) and name and "embed" not in name
    ]
    return {NAME: {"url": base, "model": models[0]}} if models else {}
```

rudnik/seats.py:
- `from rudnik import cli, conf, detect, local, vendors`.
- directly below `LOGIN_KEYS`: `LOGIN_KEYS[local.KIND] = ()  # a model server's: nothing to carry (spec 249)`.
- `table(found: conf.Table | None = None) -> conf.Table`, docstring
  `"""The shipped vendor table, the user's [vendors.<name>] over it, and the local seat's row (found: init's find)."""`.
  Its first lines become
  `# found.toml, then init's own find, then config.toml: what the user set wins.` and
  `loaded = conf.merge(conf.merge(conf.found(), {"seats": found or {}}), conf.mine())`, then
  `mine, given = loaded.get("vendors", {}), loaded.get("seats", {})`; the `[vendors]` refusal stays; it returns
  `local.lay(conf.merge(shipped, mine), given if conf.is_table(given) else {})`.
- `Vendor` gains a last field `endpoint: tuple[str, str] = ("", "")  # a `url` seat's url and model (spec 249)`.
- `_vendor`: `login = _login(table.get("login"), problems)` moves above the command, then
  `asked = login.kind == local.KIND  # the kit asks it itself: it has no CLI`, and the command is read with
  `required=not asked`; the `Vendor(...)` takes `login=login` and `endpoint=local.endpoint(table)`.
- `typed(found: conf.Table | None = None)` builds its rows from `table(found)`.
- `_relogin`: its last line becomes `return f"set {login.make}" if login.kind == local.KIND else ""`.
- `_need`: after the `token` branch, `if vendor.login.kind == local.KIND: return "" if vendor.endpoint[1] else
  f"no model: {_relogin(vendor.login)}"`.
- `_seat`: the listing reads
  `if vendor.login.kind == local.KIND: listed: object = vendor.endpoint[0]` /
  `else: listed = path if vendor.off else _listed(vendor.login, path, env, keys)` / `if not listed: return None`
  (an off seat's key is still never looked up: tests/test_seats_add.py holds that), and
  `via=vendor.login.kind if vendor.login.kind in ("key", local.KIND) else "cli"`.
- `found(env=os.environ, *, versions=True, endpoints: conf.Table | None = None)` builds its rows from `typed(endpoints)`.

rudnik/call.py: `from rudnik import conf, local, quota`. In `attempt`, `asked = local.asks(row)` and
`cmd = [] if asked else _command(seat, row, model, prompt, session, effort)` (the comment above gains
` A `url` seat runs no command.`); after `started = time.monotonic()`, `if asked: rc, out, err = local.ask(row, model,
prompt, timeout)`, `else:` the whole `with box(seat) ...` block as it is, one level deeper. The doors run before either,
and the state, the `said`, the `until` and the session are read after either exactly as today (`_state` with the row's
`throttle`, `logged_out` and `refused` words).

rudnik/route.py: `_model` is renamed `model` (its two callers in route.py follow), docstring
`"""The vendor table's id for the role; a seat that carries the table's `models` itself keeps them, and a seat` /
`with no `models` takes its one `model` for every role (spec 249)."""`, its last two lines
`named = models.get(role) if isinstance(models, Mapping) else seat.get("model")` /
`return named if isinstance(named, str) else ""`.

rudnik/verbs/doctor.py `_seat`: the three lines reading `models.get(PROOF_ROLE)` become
`model = route.model(PROOF_ROLE, name, row)` / `if not model:` (its message stays).

rudnik/verbs/init.py: `from rudnik import cli, conf, detect, local, quota, route, seats`; in `main`, the `here = ...` line
becomes
`# An ollama that answers is a seat, its url and model written beside it (spec 249).` /
`endpoints = local.find()` / `found = seats.found(endpoints=endpoints)` /
`here = {name: asdict(seat) for name, seat in sorted(found.items())}` /
`for name, endpoint in endpoints.items(): here.get(name, {}).update(endpoint)`.
So found.toml's `[seats.local]` holds `url` and `model` beside the seat's fields, and config.toml's `[seats.local]` is
laid over it key by key, as for every seat.

rudnik/roles.toml: in `review`, directly above `"claude"`:
`    "local",    # free on this box's own model server, though a small model reads less sharply`. No other list changes
(`second` keeps naming DeepSeek first; the README names the model server in a later spec).

## Acceptance
- [x] A new walk `test_a_model_server_init_finds_is_the_second_family_that_reviews_claudes_branch` in
  tests/test_local_seat.py, on tests/test_doctor.py's box: `_box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")`,
  `_fake(tmp, "claude", *[OK] * ANSWERS)`, `_quiet`, `_doctor` and `_checks` (imported as
  `importlib.import_module("test_doctor")`), and `write_private` of tests/test_seats.py. Its model server is a
  `http.server.ThreadingHTTPServer` on `("127.0.0.1", 0)` in a daemon thread: GET (any path) answers 200
  `{"object": "list", "data": [{"id": n} for n in ["nomic-embed-text:latest", "kit-small:1b", "kit-big:8b"]]}`; POST keeps
  `(path, json body)` and answers the next scripted `(status, text)`: 200 with
  `{"choices": [{"message": {"role": "assistant", "content": text}}]}`, any other status with `{"error": {"message": text}}`.
- [x] Same walk: with `OLLAMA_HOST` set to `127.0.0.1:<a port nothing listens on>`, `rudnik init --yes` exits 0,
  `"local" not in role.seats_here(versions=False)`, and `rudnik doctor` exits 1 with its `families` line a MISS.
- [x] Same walk: with the server answering `(200, "ok")`, `(200, '{"findings": []}')`, `(429, "slow down")` and
  `OLLAMA_HOST=127.0.0.1:<its port>`, `rudnik init --yes` exits 0 and `conf.found()["seats"]["local"]` has
  `url == f"http://127.0.0.1:{port}/v1"`, `model == "kit-small:1b"` (the embedder is skipped), `state == "ready"`,
  `family == "local"` and `writes is False`.
- [x] Same walk: `rudnik doctor`'s check lines hold `ok seat-local: kit-small:1b answered` and
  `ok families: claude builds, local reviews`, and the server's POSTs to `/v1/chat/completions` are exactly one, whose
  body has `model == "kit-small:1b"`, `messages == [{"role": "user", "content": "Answer with the single word ok."}]`,
  `stream is False` and `response_format == {"type": "json_object"}`.
- [x] Same walk: `role.ask("review", "Review this diff. Answer one JSON object.", cwd=tree, authors=("anthropic",),
  check=review.check)` returns `state == "ok"`, `seat == "local"`, `family == "local"`, `model == "kit-small:1b"` and
  `answer == {"findings": []}`, its POST's messages holding that prompt; the same ask again (the server answers 429)
  returns `state == "wait"` and `"local" in quota.paused(time.time())`.
- [x] Same walk: with config.toml `[seats.local]` `model = "kit-big:8b"`, `rudnik init --yes` (server still answering)
  leaves `conf.found()["seats"]["local"]["model"] == "kit-small:1b"` while `seats.table()["local"]["model"]` and
  `role.seats_here(versions=False)["local"]["model"]` are `"kit-big:8b"`.
- [x] Same walk: with found.toml deleted, `OLLAMA_HOST` unset and config.toml holding only `[seats.local]`
  `url = "http://127.0.0.1:<port>/v1/"`, `role.seats_here(versions=False)["local"]` has `state == "needs"` and its `need`
  holds `no model: set url = `.
- [x] tests/test_route.py: in `test_a_role_goes_to_the_best_usable_seat_of_another_family`, the expected
  `"review": ["codex", "kimi", "deepseek", "claude"],` becomes `"review": ["codex", "kimi", "deepseek", "local", "claude"],`.
  No other line of that file changes.
- [x] tests/test_module_budget.py: `RUDNIK_LINES_BEFORE_143` rises by exactly the lines this spec adds under rudnik/
  (the trial: 140), and the line `# a model server is a family of its own (249): +<n>.` is added directly below the last
  grant comment that follows the constant on main. No other line of that file changes. rudnik/seats.py stays at 400
  lines or fewer (the trial: 399).
- [x] tests/test_local_seat.py, tests/test_route.py, tests/test_seats.py, tests/test_seats_add.py, tests/test_seats_table.py,
  tests/test_call.py, tests/test_call_edges.py, tests/test_role.py, tests/test_doctor.py, tests/test_init.py,
  tests/test_readme.py and tests/test_module_budget.py pass.

## Inputs
- what: the url and model under [seats.local] in config.toml or found.toml (an http or https base that ends in /v1, a
  trailing slash allowed, and a model name the server lists); OLLAMA_HOST as ollama reads it (host:port, or a URL with a
  scheme); a server's replies to GET <base>/models and POST <base>/chat/completions in OpenAI's shape.
- from: the user; rudnik init's find; ollama, llama.cpp's server, vLLM.
- outside these: a url of any other scheme lists no seat; a reply that is not that JSON shape is a failed call naming
  the error's type; no reply within the role's time is a timeout.

## Files
- rudnik/local.py
- rudnik/seats.py
- rudnik/call.py
- rudnik/route.py
- rudnik/roles.toml
- rudnik/verbs/init.py
- rudnik/verbs/doctor.py
- tests/test_local_seat.py
- tests/test_route.py
- tests/test_module_budget.py

## Depends on
-

## Size
+140 lines under rudnik/ (a trial build: local.py 114 lines, the rest 26; `just check` passed on it, 451 tests, all
but tests/test_conf.py's format check, which fails the same way on main for files this spec does not touch), about +175
in the walk. The diff only grows: a seat that is no CLI is new, and it reuses the door, the routing, the pause and doctor.

## Out of scope
- A Gemini CLI seat (the next spec of this group), and README's "Seats and families" naming both (the one after).
- Building with a local model: the row has `writes = false`; a local coding agent is a CLI seat, a later spec.
- A key for a server behind a login (an `Authorization` header): the server is the user's own, on their network.
- More than one model server: the seat is `local` alone; another server is the same two lines with a new url.
- A server that stops answering after `rudnik init` wrote it: its calls are throttled (the `connection refused` word)
  and paused like any outage, and doctor names it; the next `rudnik init` with no answer drops the url from found.toml.
- `second`'s order: a one-family box is still told DeepSeek first.
