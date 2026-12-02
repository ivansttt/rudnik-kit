# Cursor's CLI is two seats of two families, one Cursor key logged out pauses both

## What
Cursor's CLI (`cursor-agent`) is a coding CLI that a Cursor User API Key runs headless, billed by use, and that serves
both Claude's models and GPT's. This spec makes it two seats on that one key: `cursor-claude`, of the family
`anthropic`, and `cursor-gpt`, of the family `openai`, so a box with Cursor alone builds with one family and reviews with
the other. Each is a vendor row the way spec 253 made `gemini` one: found when `cursor-agent` is on PATH and its key is in
the environment or keys.env, run in the call's sandbox behind its proxy, reached only at its API host. Both build, review
and plan. README's "Seats and families" names them, and its metered bullet says why both are metered.

What a trial with cursor-agent 2026.12.02-5c6ebdc settled (its `--help`, its bundle, its installer, and headless runs with
no key and with a bogus key; there is no Cursor login or key on our machines, so no real call was made):
- a prompt on stdin with `-p` (`--print`) and no prompt argument runs it headless; `--force` approves its tools,
  `--trust` trusts the folder (the sandbox's `/work`), `--sandbox disabled` turns its own sandbox off (the kit's is the
  box), `--model` picks the model; the hidden `--new-session-id <uuid>` starts a session and `--resume <id>` resumes it;
- the key goes in `CURSOR_API_KEY` (or `--api-key`). With none it says `Error: Authentication required. Please run 'agent
  login' first, or set CURSOR_API_KEY environment variable.` (exit 1); with a bad one, `⚠ Warning: The provided API key is
  invalid.` (exit 1); with an unknown model, `Cannot use this model: <name>. Available models: ...`;
- its model list is the server's and needs a login, so no model id could be read without one. Its own shortcut commands
  name `opus` (`opus`) and `gpt-5`/`gpt5` (`gpt-5`), the names Cursor moves to its newest models; the seats take those
  names and are `pinned = false`;
- its API is `api2.cursor.sh`; its metrics go to `api3.cursor.sh`, its repo index to `repo42.cursor.sh` and its updates to
  `downloads.cursor.com`, all left out, so the proxy refuses them;
- it reads out no usage left: Cursor shows usage only on its dashboard or with `/usage` inside an interactive session. So
  both seats are `metered = true`: off until the owner's yes, then capped at their calls a day, each seat on its own;
- its installer (`curl https://cursor.com/install`) hardcodes one version and downloads
  `https://downloads.cursor.com/lab/<version>/linux/<x64|arm64>/agent-cli-package.tar.gz`, whose top folder
  `dist-package/` holds `cursor-agent`. Both arches answer for the trial's version; `lab/2026.12.02/...` (the version
  without its build hash) answers 403. So the image's install line downloads that tarball at the host's version, which
  must keep its build hash;
- Cursor's CLI docs (cursor.com/docs/cli/...) now redirect (308) to docs.grok.com, which documents a different CLI,
  `grok` (an `XAI_API_KEY`), and names `cursor-agent` the legacy CLI. Its model table lists Claude's, Grok's and
  Composer's models and no GPT. The trial's words are the binary's own, not the docs'.

One key is one Cursor account. When it is logged out every seat on it is out, so a logged-out pause holds every seat whose
login is the same key (or token or file), not the one that said so: without that, a review on cursor-gpt that finds the
key revoked moves on to cursor-claude on the same key, for one more refused call. A quota pause stays the seat's own: the
kit's own day cap (`quota.door`) pauses a seat as `quota`, and the owner says yes to each seat alone. So a logged-out
pause never shortens a sibling's: a sibling already paused until later than the logged-out pause's end keeps its own
pause (its time, state and reason), so a seat spent until tomorrow is not freed in ten minutes by the other seat's
logout. The seat that said it is always paused as it says, as before.

A new fragment rudnik/vendors.toml.d/369-cursor-cli-is-two-seats.toml, exactly:
```
# Cursor's CLI with a Cursor API key (spec 369): one key is two seats of two families, Claude's and GPT's, so a box with
# Cursor alone builds with one and reviews with the other. The prompt on stdin runs it headless; `--trust` trusts the
# sandbox's folder and `--sandbox disabled` leaves the boxing to the kit. `opus` and `gpt-5` are the names its own `opus`
# and `gpt-5` commands take, moved by Cursor to new models, so both seats are unpinned. It reads no remaining usage, so
# both are metered: off until a yes, then capped a day. `hosts` is its API; its metrics host (api3.cursor.sh) is left out.

[cursor-claude]
family = "anthropic"
writes = true
metered = true
pinned = false
command = ["cursor-agent", "-p", "--force", "--trust", "--sandbox", "disabled", "--model", "{model}"]
install = "arch=$(dpkg --print-architecture | sed 's/amd64/x64/') && mkdir -p /opt/cursor-agent && curl -fsSL https://downloads.cursor.com/lab/{version}/linux/$arch/agent-cli-package.tar.gz | tar -xz -C /opt/cursor-agent --strip-components=1 && ln -s /opt/cursor-agent/cursor-agent /usr/local/bin/cursor-agent"
env = { CURSOR_API_KEY = "{key}" }
hosts = ["api2.cursor.sh"]
models = { build = "opus", review = "opus", plan = "opus" }
session = { start = ["--new-session-id", "{id}"], resume = ["--resume", "{id}"] }
throttle = '(?i)rate.?limit|\b429\b|resource_exhausted|overloaded|\b503\b'
quota = '(?i)usage.?limit|usage_pricing_required|spend(ing)? limit|on-demand usage is off'
logged_out = '(?i)authentication required|api key is invalid|invalid or expired|sign in required|unauthenticated|\b401\b'
refused = '(?i)cannot use this model|model_blocked|bad_model_name|no longer supported|refused to'

[cursor-claude.login]
kind = "key"
name = "CURSOR_API_KEY"
make = "a User API Key from cursor.com/dashboard"

[cursor-gpt]
family = "openai"
writes = true
metered = true
pinned = false
command = ["cursor-agent", "-p", "--force", "--trust", "--sandbox", "disabled", "--model", "{model}"]
install = "arch=$(dpkg --print-architecture | sed 's/amd64/x64/') && mkdir -p /opt/cursor-agent && curl -fsSL https://downloads.cursor.com/lab/{version}/linux/$arch/agent-cli-package.tar.gz | tar -xz -C /opt/cursor-agent --strip-components=1 && ln -s /opt/cursor-agent/cursor-agent /usr/local/bin/cursor-agent"
env = { CURSOR_API_KEY = "{key}" }
hosts = ["api2.cursor.sh"]
models = { build = "gpt-5", review = "gpt-5", plan = "gpt-5" }
session = { start = ["--new-session-id", "{id}"], resume = ["--resume", "{id}"] }
throttle = '(?i)rate.?limit|\b429\b|resource_exhausted|overloaded|\b503\b'
quota = '(?i)usage.?limit|usage_pricing_required|spend(ing)? limit|on-demand usage is off'
logged_out = '(?i)authentication required|api key is invalid|invalid or expired|sign in required|unauthenticated|\b401\b'
refused = '(?i)cannot use this model|model_blocked|bad_model_name|no longer supported|refused to'

[cursor-gpt.login]
kind = "key"
name = "CURSOR_API_KEY"
make = "a User API Key from cursor.com/dashboard"
```
image.py keeps one install line per binary, so the image installs `cursor-agent` once.

rudnik/roles.toml: `"cursor-claude", # Claude's model on a Cursor key, billed by use` and then
`"cursor-gpt", # GPT on the same Cursor key, billed by use` directly below `"kimi"` in `build` and in `plan`;
`"cursor-gpt", # GPT on a Cursor key reviews Claude's branch, billed by use` and then
`"cursor-claude", # Claude's model on a Cursor key reviews GPT's branch, billed by use` directly below `"deepseek"` in
`review`. `second` does not change.

rudnik/quota.py `pause`: its last line `conf.write_atomic(_file(seat, "pause"), json.dumps(record))` becomes the four lines
```
    running = pauses(now) if state == "login" else {}
    for held in _one_login(seat) if state == "login" else [seat]:
        if held == seat or running.get(held, (0.0, "", ""))[0] < until:
            conf.write_atomic(_file(held, "pause"), json.dumps(record))
```
and a new function follows `pause`, after two blank lines, exactly:
```
def _one_login(seat: str) -> list[str]:
    """seat, and every seat on its own login: one key, token or file is one account, out for all of them (spec 369)."""
    rows = {
        name: (row.login.kind, row.login.name, row.login.path)
        for name, row in seats.typed().items()
    }
    mine = rows.get(seat)
    if mine is None or not (mine[1] or mine[2]):
        return [seat]
    return sorted({seat} | {name for name, login in rows.items() if login == mine})
```
Nothing else of quota.py changes (it goes from 338 lines to 353).

rudnik/detect.py: `VERSION = re.compile(r"\d+(?:\.\d+)+")` becomes the two lines
`# A build hash after the version is kept: Cursor names its downloads `2026.12.02-5c6ebdc` (spec 369).` /
`VERSION = re.compile(r"\d+(?:\.\d+)+(?:-[0-9a-f]{7,40}\b)?")`. Nothing else of detect.py changes (210 lines to 211).

README.md, two edits, and it stays at 152 lines (tests/test_creds.py `README_MAX_LINES`, tests/test_readme.py,
tests/test_gemini_seat.py):
- one row directly below the `| gemini |` row of the "Seats and families" table:
  `| cursor-claude, cursor-gpt | a User API Key from cursor.com/dashboard (in `CURSOR_API_KEY`): one key, two seats, families anthropic and openai; logged out, both pause |`
- the two lines that start `- A metered key spends nothing until you say yes` and `` `[seats.<seat>]` in the config
  folder's`` become one line, their words unchanged, followed on that line by
  ` Cursor reads out no usage left, so each of its two seats is metered.`

## Acceptance
- [x] A new walk `test_one_cursor_key_builds_with_one_family_and_reviews_with_the_other` in tests/test_cursor_seats.py, on
  tests/test_doctor.py's box (`_box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")`, `_fake(tmp, "claude",
  *[OK] * ANSWERS)`, `_quiet`, `_doctor`, imported as `importlib.import_module("test_doctor")`), with `CURSOR_API_KEY`
  taken out of the environment. Its `cursor-agent` is tests/kit.py's `model` behind a shim in `tmp/bin` that prints
  `2026.12.02-5c6ebdc` for `--version`; each scripted answer first keeps, under `tmp/seen/<n>/key`, the value of
  `${CURSOR_API_KEY-unset}` it saw (sh, mkdir and printf alone). The answers are `echo ok`, `echo ok`,
  `echo '{"findings": []}'` and one that prints `Error: Authentication required. Please run 'agent login' first, or set
  CURSOR_API_KEY environment variable.` on stderr and exits 1.
- [x] Same walk: with no key, `rudnik init --yes` lists neither `cursor-claude` nor `cursor-gpt` in found.toml's `[seats]`.
- [x] Same walk: with `CURSOR_API_KEY=kit-cursor-key` appended to keys.env (`seats.keys_path()`), `rudnik init --yes` lists
  both, each with `state == "ready"`, its family (`anthropic`, `openai`), `version == "2026.12.02-5c6ebdc"`,
  `metered is True`, `use is False` and `writes is True`; `image.containerfile(seats.found())` holds
  `https://downloads.cursor.com/lab/2026.12.02-5c6ebdc/linux/$arch/agent-cli-package.tar.gz` exactly once.
- [x] Same walk: with `use = true` under `[seats.cursor-claude]` and `[seats.cursor-gpt]` in `conf.mine_path()`,
  `rudnik doctor`'s lines hold `ok seat-cursor-claude: opus answered`, `ok seat-cursor-gpt: gpt-5 answered` and
  `ok families: claude builds, cursor-gpt reviews`; its two cursor calls' arguments, sorted, are exactly `-p`, `--force`,
  `--trust`, `--sandbox`, `disabled`, `--model` and then `opus` for one and `gpt-5` for the other; both saw
  `CURSOR_API_KEY` `kit-cursor-key`.
- [x] Same walk: with `tree = conf.state_dir() / "tree"` and `box = creds.box(tree, "read", conf.state_dir() / "homes",
  "review")` (both folders made first; review.py's own box), `role.ask("review", "Review this diff. Answer one JSON
  object.", cwd=tree, authors=("anthropic",), check=review.check, box=box)` returns `state == "ok"`,
  `seat == "cursor-gpt"`, `family == "openai"`, `model == "gpt-5"` and `answer == {"findings": []}`; the same ask again
  (the logged-out answer) returns `state == "wait"`, `quota.paused(time.time())` holds both `cursor-claude` and
  `cursor-gpt` with a reason holding `put a User API Key from cursor.com/dashboard in`, and does not hold `claude`; both
  calls saw `CURSOR_API_KEY` `kit-cursor-key`.
- [x] Same walk, then, with `now = time.time()`: `quota.pause("cursor-claude", "quota", "usage limit reached", now,
  until=now + 86400)` and then `quota.pause("cursor-gpt", "login", "authentication required", now)` leave
  `quota.pauses(now)["cursor-claude"] == (now + 86400, "quota", "usage limit reached")` and
  `quota.pauses(now)["cursor-gpt"]` with state `"login"`: a logged-out sibling never shortens a longer pause.
- [x] Same walk: README.md has 152 lines, the cursor row above as a whole line, and a line holding `Cursor reads out no usage
  left, so each of its two seats is metered.`; the grant below's n equals the fragment's lines plus roles.toml's lines
  that start `"cursor-claude",` or `"cursor-gpt",` plus what quota.py grew by (from 338) plus what detect.py grew by (from
  210).
- [x] tests/test_route.py `test_a_role_goes_to_the_best_usable_seat_of_another_family`: its expected `"build"`, `"review"`
  and `"plan"` lists become `["claude", "codex", "gemini", "kimi", "cursor-claude", "cursor-gpt", "deepseek"]`,
  `["codex", "gemini", "kimi", "deepseek", "cursor-gpt", "cursor-claude", "local", "claude"]` and
  `["claude", "codex", "gemini", "kimi", "cursor-claude", "cursor-gpt", "deepseek"]`; tests/test_route_ranks.py's
  `ranks["build"]` list becomes the same build list. No other line of either file changes (`just fmt` may wrap them).
- [x] tests/test_seats_table.py `test_the_kimi_seat_calls_the_kimi_code_plan_whose_usages_the_probe_reads`: the shipped
  unpinned tables are four, `assert unpinned == {"deepseek", "kimi", "cursor-claude", "cursor-gpt"}, unpinned`, and the
  comment above it says Cursor's two are unpinned since spec 369. No other line of the file changes (the gate's first
  stop: it held exactly `{"deepseek", "kimi"}`).
- [x] tests/grants/369-cursor-cli-is-two-seats-of-two-families.txt is new and holds the one line
  `rudnik +<n> Cursor CLI is two seats of two families`, n exactly the lines this spec adds under rudnik/ (by ## Size: 69).
  tests/test_module_budget.py does not change.
- [x] tests/test_cursor_seats.py, tests/test_route.py, tests/test_route_ranks.py, tests/test_gemini_seat.py,
  tests/test_doctor.py, tests/test_quota.py, tests/test_quota_clock.py, tests/test_detect.py, tests/test_image.py,
  tests/test_creds.py, tests/test_readme.py, tests/test_seats.py, tests/test_split_vendors_toml.py, tests/test_role.py,
  tests/test_review.py, tests/test_report.py, tests/test_seats_table.py, tests/test_board.py, tests/test_probe.py, tests/test_note.py,
  tests/test_push_commit.py, tests/test_remove.py and tests/test_module_budget.py pass.

## Inputs
- what: the cursor-agent binary on PATH (the version line `2026.12.02-5c6ebdc` form, a date and a build hash), a Cursor
  User API Key in `CURSOR_API_KEY` (environment or keys.env), and the CLI's own words on stdout and stderr.
- from: Cursor's installer on the host; the image downloads the same version's tarball from downloads.cursor.com.
- outside these: `agent login`'s browser login (a file under ~/.cursor) is not used, one login per vendor; a version
  without a build hash installs a tarball path Cursor answers 403 to, and the image build says so.

## Files
- rudnik/vendors.toml.d/369-cursor-cli-is-two-seats.toml
- rudnik/roles.toml
- rudnik/quota.py
- rudnik/detect.py
- README.md
- tests/test_cursor_seats.py
- tests/test_route.py
- tests/test_route_ranks.py
- tests/test_seats_table.py
- tests/grants/369-cursor-cli-is-two-seats-of-two-families.txt

## Depends on
253-gemini-cli-is-a-seat-of-its-own-family   # README's gemini row and the route lists' "gemini" are 253's; the walk stands on the same box
262-a-specs-line-grant-is-a-file-of-its-own   # the line grant is its file in tests/grants/

## Size
+69 lines under rudnik/ (the fragment 47, roles.toml 6, quota.py 15, detect.py 1). A trial on main at ade2bed3 with
quota.py at +13 (before the longer-pause guard's two lines; with them the walk passes at +69): the walk and the 21 suites above passed (60 tests),
`ruff check` and `ruff format --check` clean. About +220 in the walk.

## Out of scope
- A real Cursor call: no Cursor key was used; the row's words are cursor-agent 2026.12.02-5c6ebdc's own, read from it.
- Real model ids: Cursor lists them only to a login. If `opus` or `gpt-5` is refused, the seat says `refused` and the
  role moves on; a later spec pins ids read with a key.
- A quota pause shared by both seats: Cursor's pools may differ by model and the kit's day cap is per seat; a spent key
  costs the sibling one refused call.
- report.py's `_version` (a fullmatch of `\d+(?:\.\d+)*`) shows a hashed version as unknown; the seat and image are right.
- The `grok` CLI that Cursor's docs now describe, and Cursor's new Teams plans, which may restrict the legacy CLI or GPT.
- Hosts the proxy refuses: api3.cursor.sh (metrics), repo42.cursor.sh (repo index), downloads.cursor.com (self-update).
